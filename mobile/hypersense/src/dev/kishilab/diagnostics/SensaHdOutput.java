package dev.kishilab.diagnostics;

import android.hardware.usb.UsbDevice;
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
        UsbInterface face = findInterface(device);
        if (face == null || !manager.hasPermission(device) ||
                !device.equals(manager.getDeviceList().get(device.getDeviceName())))
            throw new IOException("The confirmed V3 Pro HID attachment is unavailable.");
        if (clip != null && (!clip.firmwareNative || clip.configuration != null || clip.sampleRate() != SensaHdRenderer.RATE))
            throw new IOException("Profile F requires full-range 4 kHz stereo PCM.");
        if (live != null && !live.isFirmwareNative()) throw new IOException("Profile F requires the full-range live PCM buffer.");
        if (stop.requestedAt() >= 0) return;
        UsbDeviceConnection connection = manager.openDevice(device);
        if (connection == null) throw new IOException("Android could not open the V3 Pro.");

        boolean claimed = false;
        try {
            claimed = connection.claimInterface(face, false) || connection.claimInterface(face, true);
            if (!claimed) throw new IOException("Could not claim the V3 Pro haptics interface.");
            UsbEndpoint out = endpoint(face, SensaHdProtocol.OUT), in = endpoint(face, SensaHdProtocol.IN);
            byte[] reply = new byte[SensaHdProtocol.ENDPOINT_BYTES];
            PcmPlayback.Writer writer = new PcmPlayback.Writer() {
                private boolean ready;

                @Override public int write(byte[] packet) {
                    try {
                        int sent = connection.bulkTransfer(out, packet, packet.length, TRANSFER_TIMEOUT_MS);
                        int received = sent == packet.length ?
                                connection.bulkTransfer(in, reply, reply.length, TRANSFER_TIMEOUT_MS) : -1;
                        boolean acknowledged = mode == SensaHdProtocol.Mode.BASELINE ?
                                SensaHdProtocol.acknowledges(packet, reply, received) :
                                SensaExtendedReport.acknowledges(packet, reply, received);
                        if (acknowledged) {
                            if (!ready) {
                                ready = true;
                                events.initialized();
                            }
                            return sent;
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
                        if (mode == SensaHdProtocol.Mode.BASELINE) live.readForSensa(stereo, scratch);
                        else continuous = live.readExtendedSensa(stereo);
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
                };
            }
            PcmPlayback.Result result = SensaHdPlayback.play(mode, source, frames, CLOCK, writer, stop, events::progress);
            events.finished(result);
            if (result.error != null) throw new IOException(result.error);
        } finally {
            try {
                if (claimed) connection.releaseInterface(face);
            } finally {
                connection.close();
            }
        }
    }

    private static UsbInterface findInterface(UsbDevice device) {
        if (device == null || !SensaHdProtocol.isV3Pro(device.getVendorId(), device.getProductId()) ||
                device.getConfigurationCount() != 1) return null;
        for (int i = 0; i < device.getInterfaceCount(); i++) {
            UsbInterface face = device.getInterface(i);
            UsbEndpoint out = endpoint(face, SensaHdProtocol.OUT), in = endpoint(face, SensaHdProtocol.IN);
            if (out != null && in != null && SensaHdProtocol.matchesInterface(face.getId(), face.getAlternateSetting(),
                    face.getInterfaceClass(), face.getEndpointCount(), out.getAddress(), out.getType(), out.getMaxPacketSize(),
                    in.getAddress(), in.getType(), in.getMaxPacketSize())) return face;
        }
        return null;
    }

    private static UsbEndpoint endpoint(UsbInterface face, int address) {
        for (int i = 0; i < face.getEndpointCount(); i++) {
            UsbEndpoint endpoint = face.getEndpoint(i);
            if (endpoint.getAddress() == address) return endpoint;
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
