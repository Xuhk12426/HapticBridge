package dev.kishilab.diagnostics;

import java.io.IOException;

/** Kishi V2 Pro setter values observed in Cortex's Protocol 2.5 control path. */
public final class CortexConfiguration {
    public enum Sensitivity {
        LOW(33), MEDIUM(66), HIGH(100);

        public final int value;
        Sensitivity(int value) { this.value = value; }
    }

    public final Sensitivity sensitivity;
    public final int masterVolume;

    public CortexConfiguration(Sensitivity sensitivity, int masterVolume) {
        if (sensitivity == null || masterVolume < 0 || masterVolume > 100)
            throw new IllegalArgumentException("Unsupported Kishi sensitivity or master volume.");
        this.sensitivity = sensitivity;
        this.masterVolume = masterVolume;
    }

    interface Writer {
        int write(byte[] report);
    }

    interface Observer {
        void completed(String command, boolean fullTransfer);
    }

    public static final class TransferFailure extends IOException {
        TransferFailure(String command) { super("Kishi configuration transfer failed: " + command); }
    }

    /** A completed USB write confirms transport only. State readback is not part of these setters. */
    boolean apply(PcmPlayback.Stop stop, Writer writer, Observer observer) throws IOException {
        if (!send(stop, writer, observer, "master-volume",
                HyperSenseProtocol.featureReport(0x08, 0x06, 0, masterVolume))) return false;
        byte[][] baseline = HyperSenseProtocol.startupReports();
        for (int i = 1; i < baseline.length; i++) {
            if (!send(stop, writer, observer, "startup-report-" + (i + 1), baseline[i])) return false;
        }
        // The 02.02.00.00 firmware uses one shared gain. Preserve both Cortex writes
        // for older firmware, always sending the same value for both report selectors.
        return send(stop, writer, observer, "sensitivity-selector-1",
                    HyperSenseProtocol.featureReport(0x11, 0x02, 0, 1, sensitivity.value))
                && send(stop, writer, observer, "sensitivity-selector-2",
                    HyperSenseProtocol.featureReport(0x11, 0x02, 0, 2, sensitivity.value))

                && stop.requestedAt() < 0;
    }

    private static boolean send(PcmPlayback.Stop stop, Writer writer, Observer observer,
            String command, byte[] report) throws IOException {
        if (stop.requestedAt() >= 0) return false;
        boolean complete;
        try {
            complete = writer.write(report) == report.length;
        } catch (SecurityException error) {
            observer.completed(command, false);
            TransferFailure failure = new TransferFailure(command);
            failure.initCause(error);
            throw failure;
        }
        observer.completed(command, complete);
        if (!complete) throw new TransferFailure(command);
        return true;
    }
}
