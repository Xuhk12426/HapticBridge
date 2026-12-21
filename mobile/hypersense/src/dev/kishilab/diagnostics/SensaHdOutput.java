package dev.kishilab.diagnostics;

import android.hardware.usb.UsbDevice;
import dev.kishilab.diagnostics.SensaHdProtocol.Route;
import android.hardware.usb.UsbDeviceConnection;
import android.hardware.usb.UsbEndpoint;
import android.hardware.usb.UsbInterface;
import android.hardware.usb.UsbManager;
import android.os.SystemClock;
import java.io.IOException;
import java.util.Arrays;
import java.util.concurrent.locks.LockSupport;

/** Dedicated HID haptics interface. Does not claim the gamepad input interface. */
public final class SensaHdOutput {
    private static final int TRANSFER_TIMEOUT_MS = 30;

    private SensaHdOutput() { }

    public static boolean isCandidate(UsbDevice device) { return findInterface(device) != null; }

    public static PcmClip prepare(LocalHapticSource source, int strength) {
        // Reuse the full-range 4 kHz PCM front end. A null configuration never sends Cortex controls.
        return FirmwareNativePreview.prepare(source, strength, null);
    }

    public static synchronized void run(UsbManager manager, UsbDevice device, PcmClip clip, LivePcmBuffer live,
            SensaHdProtocol.Mode mode, PcmPlayback.Stop stop, HyperSenseOutput.Events events) throws IOException {
        runInternal(manager, device, clip, live, mode, null, stop, events);
    }

    /** Custom Profile G provider; output is still routed only to the explicitly qualified model transport. */
    public static synchronized void runUniversal(UsbManager manager, UsbDevice device, PcmClip clip,
            LivePcmBuffer live, PcmPlayback.Stop stop, HyperSenseOutput.Events events) throws IOException {
        Route route = device == null ? null : Route.identify(device.getVendorId(), device.getProductId());
        SensaHdCapabilities capabilities;
        try { capabilities = SensaHdCapabilities.forApprovedRoute(route); }
        catch (IllegalArgumentException unsupported) { throw new IOException("No qualified Profile G transport is available."); }
        runInternal(manager, device, clip, live, capabilities.mode, capabilities, stop, events);
    }

    private static void runInternal(UsbManager manager, UsbDevice device, PcmClip clip, LivePcmBuffer live,
            SensaHdProtocol.Mode mode, SensaHdCapabilities capabilities, PcmPlayback.Stop stop,
            HyperSenseOutput.Events events) throws IOException {
        UsbDevice current = device == null ? null : manager.getDeviceList().get(device.getDeviceName());
        UsbInterface face = findInterface(current);
        Route route = device == null ? null : Route.identify(device.getVendorId(), device.getProductId());
        if (face == null || route == null || !route.accepts(mode) || !device.equals(current) ||
                device.getVendorId() != current.getVendorId() || device.getProductId() != current.getProductId() ||
                !device.getVersion().equals(current.getVersion()) || !manager.hasPermission(current))
            throw new IOException("The approved experimental Sensa attachment is unavailable.");
        if (clip != null && (clip.configuration != null || clip.sampleRate() != SensaHdRenderer.RATE))
            throw new IOException("Sensa HD requires full-range 4 kHz stereo PCM.");
        if (stop.requestedAt() >= 0) return;
        UsbDeviceConnection connection = manager.openDevice(current);
        if (connection == null) throw new IOException("Android could not open the Kishi.");

        boolean claimed = false;
        try {
            claimed = connection.claimInterface(face, false) || connection.claimInterface(face, true);
            if (!claimed) throw new IOException("Could not claim the Kishi haptics interface.");
            UsbEndpoint out = endpoint(face, 0), in = endpoint(face, 128);
            SensaDesignSession.Exchange exchange = (packet, response) -> {
                int timeout = packet[4] == 14 ? TRANSFER_TIMEOUT_MS : 100;
                if (connection.bulkTransfer(out, packet, packet.length, timeout) != packet.length) return -1;
                return connection.bulkTransfer(in, response, response.length, timeout);
            };
            byte[] reply = new byte[SensaHdProtocol.ENDPOINT_BYTES];
            PcmPlayback.Writer writer = new PcmPlayback.Writer() {
                private boolean ready;

                @Override public int write(byte[] packet) throws IOException {
                    try {
                        int received = exchange.transfer(packet, reply);
                        boolean acknowledged = packet.length == SensaHdProtocol.REPORT_BYTES ?
                                SensaHdProtocol.acknowledges(packet, reply, received) :
                                SensaExtendedReport.acknowledges(packet, reply, received);
                        if (acknowledged) {
                            if (!ready) {
                                ready = true;
                                events.initialized();
                            }
                            return packet.length;
                        }
                    } catch (SecurityException error) {
                        events.transferFailed();
                        throw error;
                    }
                    events.transferFailed();
                    return -1;
                }
            };

            SensaHdPlayback.Source source = null;
            int frames = 0;
            if (live != null) {
                short[] scratch = new short[2 * PcmPlayback.PAIRS_PER_PACKET];
                live.discard();
                source = new SensaHdPlayback.Source() {
                    private boolean continuous = true;
                    @Override public void read(short[] stereo, int frame) {
                        if (mode.periodMs == 30) continuous = live.readForSensa(stereo, scratch);
                        else continuous = live.readExtendedSensa(stereo);
                        PcmPlayback.recordSignal(stereo, 0, stereo.length);
                    }
                    @Override public boolean continuous() { return continuous; }
                    @Override public void recover() { live.recoverSensa(scratch); }
                };
                frames = -1;
            } else if (clip != null) {
                frames = (clip.pairCount() + mode.pairs() - 1) / mode.pairs();
                source = (stereo, frame) -> {
                    Arrays.fill(stereo, (short)0);
                    int offset = frame * stereo.length;
                    System.arraycopy(clip.samples, offset, stereo, 0, Math.min(stereo.length, clip.samples.length - offset));
                    PcmPlayback.recordSignal(stereo, 0, stereo.length);
                };
            }
            try (SensaDesignSession design = route == Route.XL_HID ? new SensaDesignSession(exchange, stop) : null) {
                if (design != null) design.open();
                PcmPlayback.Result result = capabilities == null ?
                        SensaHdPlayback.play(mode, source, frames, CLOCK, writer, stop, events::progress) :
                        SensaHdPlayback.playUniversal(capabilities, source, frames, CLOCK, writer, stop, events::progress);
                events.finished(result);
                if (result.error != null) throw new IOException(result.error);
            }
        } finally {
            try {
                if (claimed) connection.releaseInterface(face);
            } finally {
                connection.close();
            }
        }
    }

    private static UsbInterface findInterface(UsbDevice device) {
        if (device == null || device.getConfigurationCount() != 1) return null;
        Route route = Route.identify(device.getVendorId(), device.getProductId());
        if (route == null) return null;
        UsbInterface match = null;
        for (int i = 0; i < device.getInterfaceCount(); i++) {
            UsbInterface face = device.getInterface(i);
            if (face.getId() != SensaHdProtocol.INTERFACE) continue;
            UsbEndpoint out = endpoint(face, 0), in = endpoint(face, 128);
            if (match != null || out == null || in == null || !route.matches(face.getName(), face.getId(),
                    face.getAlternateSetting(), face.getInterfaceClass(), face.getEndpointCount(),
                    out.getAddress(), out.getType(), out.getMaxPacketSize(),
                    in.getAddress(), in.getType(), in.getMaxPacketSize())) return null;
            match = face;
        }
        return match;
    }

    private static UsbEndpoint endpoint(UsbInterface face, int direction) {
        for (int i = 0; i < face.getEndpointCount(); i++) {
            UsbEndpoint endpoint = face.getEndpoint(i);
            if (endpoint.getDirection() == direction) return endpoint;
        }
        return null;
    }

    private static final PcmPlayback.Clock CLOCK = new PcmPlayback.Clock() {
        @Override public long now() { return SystemClock.elapsedRealtimeNanos(); }
        @Override public void waitUntil(long deadline, PcmPlayback.Stop stop) {
            long remaining;
            while (stop.requestedAt() < 0 && (remaining = deadline - now()) > 0) LockSupport.parkNanos(remaining);
        }
    };
}
