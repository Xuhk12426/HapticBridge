package dev.kishilab.diagnostics;

import java.util.Arrays;

/** Profile G custom provider: common PCM analysis and logical frames, qualified transport at the edge. */
final class SensaUniversalProvider {
    private final SensaHdCapabilities capabilities;
    private final SensaSpectralRenderer renderer = new SensaSpectralRenderer();
    private final SensaExtendedReport.Frame frame;
    private final int[] ultraAmplitudes = new int[8], ultraFrequencies = new int[2];

    SensaUniversalProvider(SensaHdCapabilities capabilities) {
        if (capabilities == null) throw new IllegalArgumentException("Missing negotiated capabilities.");
        this.capabilities = capabilities;
        frame = new SensaExtendedReport.Frame(capabilities.mode.duration);
    }

    void reset() { renderer.reset(); clear(); }

    SensaExtendedReport.Frame render(short[] stereo, boolean continuous) {
        return render(stereo, continuous, 1);
    }

    SensaExtendedReport.Frame render(short[] stereo, boolean continuous, double gain) {
        renderer.setOutputGain(gain);
        if (!continuous) renderer.reset();
        if (capabilities.frameMillis == 30)
            renderer.renderXlStream(stereo, frame);
        else renderer.renderLimited(stereo, frame, capabilities.transients > 0, capabilities.bands);
        if (!continuous) renderer.reset();
        for (SensaExtendedReport.Grip grip : frame.grips) {
            if (grip.bandCount > capabilities.bands) grip.bandCount = capabilities.bands;
            if (grip.transientCount > capabilities.transients) grip.transientCount = capabilities.transients;
        }
        return frame;
    }

    boolean audible() {
        for (SensaExtendedReport.Grip grip : frame.grips)
            if (grip.bandCount != 0 || grip.transientCount != 0) return true;
        return false;
    }

    byte[] encode(byte[] output) {
        if (capabilities.route == SensaHdProtocol.Route.ULTRA) {
            Arrays.fill(ultraAmplitudes, 0);
            Arrays.fill(ultraFrequencies, 0);
            for (int side = 0; side < 2; side++) {
                SensaExtendedReport.Grip grip = frame.grips[side];
                if (grip.bandCount != 0) {
                    SensaExtendedReport.Band band = grip.bands[0];
                    ultraFrequencies[side] = band.frequencies[0];
                    System.arraycopy(band.amplitudes, 0, ultraAmplitudes, side * 4, 4);
                }
            }
            SensaHdProtocol.encode(output, ultraAmplitudes, ultraFrequencies, capabilities.mode.duration);
        } else {
            // The XL 30 ms stream has two bands. Other extended routes accept the full frame.
            for (SensaExtendedReport.Grip grip : frame.grips) {
                if (grip.bandCount == 0 && capabilities.route == SensaHdProtocol.Route.XL_ANDROID) {
                    grip.bandCount = 1;
                    Arrays.fill(grip.bands[0].amplitudes, 0);
                    Arrays.fill(grip.bands[0].frequencies, 0);
                }
            }
            SensaExtendedReport.encode(frame, output);
        }
        return output;
    }

    private void clear() {
        for (SensaExtendedReport.Grip grip : frame.grips) {
            grip.bandCount = 0;
            grip.transientCount = 0;
        }
    }
}
