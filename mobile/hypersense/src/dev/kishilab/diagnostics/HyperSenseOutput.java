package dev.kishilab.diagnostics;

import android.hardware.usb.UsbConstants;
import android.hardware.usb.UsbDevice;
import android.hardware.usb.UsbDeviceConnection;
import android.hardware.usb.UsbEndpoint;
import android.hardware.usb.UsbInterface;
import android.hardware.usb.UsbManager;
import android.os.SystemClock;
import java.io.IOException;
import java.util.concurrent.locks.LockSupport;

/** Android USB adapter derived from the synchronous Kishi USB Lab 0.1.6 PCM path. */
public final class HyperSenseOutput {
    public static final int VENDOR_ID = 0x1532;
    public static final int PRODUCT_ID = 0x0717;
    private static final int CONTROL_TIMEOUT_MS = 500;
    private static final int WAVEFORM_TIMEOUT_MS = 20;

    public interface Events {
        void initialized();
        void progress(int packets, long firstNs, long lastNs);
        void transferFailed();
        default void finished(PcmPlayback.Result result) { }
        default void configurationTransfer(String command, boolean complete) { }
        default void intervals(int subHalf, int halfToOne, int oneToTwo, int twoPlus, long maxNs) { }
    }

    private HyperSenseOutput() { }

    public static boolean isCompatible(UsbDevice device) {
        return device.getVendorId() == VENDOR_ID && device.getProductId() == PRODUCT_ID &&
                "1.01".equals(device.getVersion()) && device.getConfigurationCount() == 1 &&
                findInterface(device, 3, 0x02, 16) != null && findInterface(device, 4, 0x03, 64) != null;
    }

    /** A null clip initializes with one silent frame. Every operation owns and releases its USB claims. */
    public static void run(UsbManager usb, UsbDevice device, PcmClip clip, int rate,
            PcmPlayback.Stop stop, Events events) throws IOException {
        run(usb, device, clip, null, rate, clip == null ? null : clip.configuration, stop, events);
    }

    public static void runLive(UsbManager usb, UsbDevice device, LivePcmBuffer live,
            CortexConfiguration configuration, PcmPlayback.Stop stop, Events events) throws IOException {
        if (live == null) throw new IllegalArgumentException("Live buffer is required.");
        if (configuration != null && live.sampleRate() != LivePcmBuffer.CORTEX_RATE)
            throw new IllegalArgumentException("Cortex configuration needs the 4 kHz playback profile.");
        run(usb, device, null, live, PcmPlayback.PACKETS_PER_SECOND, configuration, stop, events);
    }

    /** Explicit evaluation mode. The USB initialization and PCM transport remain the V2 Pro path. */
    public static void runPreview(UsbManager usb, UsbDevice device, PcmClip clip, LivePcmBuffer live,
            CortexConfiguration configuration, SensaPreviewTarget target, PcmPlayback.Stop stop,
            Events events) throws IOException {
        if (target == null) throw new IllegalArgumentException("A preview target is required.");
        run(usb, device, clip, live, PcmPlayback.PACKETS_PER_SECOND,
                clip == null ? configuration : clip.configuration, target, stop, events);
    }

    private static synchronized void run(UsbManager usb, UsbDevice device, PcmClip clip, LivePcmBuffer live, int rate,
            CortexConfiguration configuration, PcmPlayback.Stop stop, Events events) throws IOException {
        run(usb, device, clip, live, rate, configuration, null, stop, events);
    }

    private static synchronized void run(UsbManager usb, UsbDevice device, PcmClip clip, LivePcmBuffer live, int rate,
            CortexConfiguration configuration, SensaPreviewTarget preview, PcmPlayback.Stop stop, Events events) throws IOException {
        if (!isCompatible(device)) throw new IOException("Unsupported Kishi USB profile.");
        if (!usb.hasPermission(device)) throw new IOException("Grant Kishi USB permission first.");
        if (preview != null && (clip != null && clip.sampleRate() != SensaSpectralRenderer.RATE ||
                live != null && live.sampleRate() != SensaSpectralRenderer.RATE))
            throw new IOException("The reconstruction preview requires 4 kHz stereo PCM.");
        UsbInterface control = findInterface(device, 3, 0x02, 16);
        UsbInterface output = findInterface(device, 4, 0x03, 64);
        if (stop.requestedAt() >= 0) return;
        UsbDeviceConnection connection = usb.openDevice(device);
        if (connection == null) throw new IOException("Android could not open the Kishi.");

        boolean controlClaimed = false;
        boolean outputClaimed = false;
        boolean outputReleased = true;
        try {
            if (stop.requestedAt() >= 0) return;
            controlClaimed = claim(connection, control);
            if (!controlClaimed) throw new IOException("Could not claim haptics control interface 3.");
            if (configuration != null) {
                if (!configuration.apply(stop, report -> writeControl(connection, control, report),
                        events::configurationTransfer)) return;
            } else if (!initializeLegacy(connection, control, stop, events)) return;
            if (!connection.releaseInterface(control)) {

                throw new IOException("Could not release haptics control interface 3.");
            }
            controlClaimed = false;
            if (stop.requestedAt() >= 0) return;
            outputClaimed = claim(connection, output);
            if (!outputClaimed) throw new IOException("Could not claim haptics output interface 4.");
            if (stop.requestedAt() >= 0) return;
            UsbEndpoint endpoint = output.getEndpoint(0);
            PcmPlayback.Writer writer = new PcmPlayback.Writer() {
                private boolean ready;

                @Override public int write(byte[] bytes) {
                    int written;
                    try {
                        written = connection.bulkTransfer(endpoint, bytes, bytes.length, WAVEFORM_TIMEOUT_MS);
                    } catch (SecurityException exception) {
                        events.transferFailed();
                        throw exception;
                    }
                    if (written != bytes.length) {
                        events.transferFailed();
                    } else if (!ready) {
                        ready = true;
                        events.initialized();
                    }
                    return written;
                }
            };

            if (preview != null && (live != null || clip != null)) {
                PcmPlayback.Result result = SensaPcmPreviewPlayback.play(preview, clip, live, CLOCK, writer, stop, events::progress);
                events.finished(result);
                if (result.error != null) throw new IOException(result.error);
            } else if (live != null) {
                PcmPlayback.Progress progress = new PcmPlayback.Progress() {
                    @Override public void update(int completed, long firstNs, long lastNs) {
                        events.progress(completed, firstNs, lastNs);
                    }
                    @Override public void intervals(int subHalf, int halfToOne, int oneToTwo, int twoPlus, long maxNs) {
                        events.intervals(subHalf, halfToOne, oneToTwo, twoPlus, maxNs);
                    }
                };
                PcmPlayback.Result result = PcmPlayback.playLive(live, CLOCK, writer, stop, progress, false);
                events.finished(result);
                if (result.error != null) throw new IOException(result.error);
            } else if (clip == null) {
                if (writer.write(HyperSenseProtocol.silentFrame()) != HyperSenseProtocol.FRAME_BYTES) {
                    throw new IOException("The initial silent packet was incomplete.");
                }
            } else {
                PcmPlayback.Result result = PcmPlayback.play(clip, rate, CLOCK, writer, stop, events::progress);
                events.finished(result);
                if (result.error != null) throw new IOException(result.error);
            }
        } finally {
            try {
                if (outputClaimed) outputReleased = connection.releaseInterface(output);
            } finally {
                try {
                    if (controlClaimed) connection.releaseInterface(control);
                } finally {
                    connection.close();
                }
            }
        }
        if (!outputReleased) throw new IOException("Android could not release haptics output interface 4.");
    }

    private static boolean initializeLegacy(UsbDeviceConnection connection, UsbInterface control,
            PcmPlayback.Stop stop, Events events) throws IOException {
        int reportNumber = 0;
        for (byte[] command : HyperSenseProtocol.startupReports()) {
            if (stop.requestedAt() >= 0) return false;
            reportNumber++;
            int sent;
            try {
                sent = writeControl(connection, control, command);
            } catch (SecurityException exception) {
                events.transferFailed();
                throw exception;
            }
            if (sent != command.length) {
                events.transferFailed();
                throw new IOException("Initialization report " + reportNumber + " was incomplete.");
            }
        }
        return true;
    }

    private static int writeControl(UsbDeviceConnection connection, UsbInterface control, byte[] report) {
        return connection.controlTransfer(0x21, 0x09, 0x0300, control.getId(),
                report, report.length, CONTROL_TIMEOUT_MS);
    }

    private static boolean claim(UsbDeviceConnection connection, UsbInterface face) {
        return connection.claimInterface(face, false) || connection.claimInterface(face, true);
    }

    private static UsbInterface findInterface(UsbDevice device, int number, int address, int size) {
        for (int i = 0; i < device.getInterfaceCount(); i++) {
            UsbInterface face = device.getInterface(i);
            if (face.getId() != number || face.getAlternateSetting() != 0 ||
                    face.getInterfaceClass() != UsbConstants.USB_CLASS_HID || face.getEndpointCount() != 1) continue;
            UsbEndpoint endpoint = face.getEndpoint(0);
            if (endpoint.getAddress() == address && endpoint.getType() == UsbConstants.USB_ENDPOINT_XFER_INT &&
                    endpoint.getMaxPacketSize() == size) return face;
        }
        return null;
    }

    private static final PcmPlayback.Clock CLOCK = new PcmPlayback.Clock() {
        @Override public long now() { return SystemClock.elapsedRealtimeNanos(); }

        @Override public void waitUntil(long deadline, PcmPlayback.Stop stop) {
            long remaining = deadline - now();
            while (remaining > 0 && stop.requestedAt() < 0) {
                LockSupport.parkNanos(remaining);
                remaining = deadline - now();
            }
        }
    };
}
