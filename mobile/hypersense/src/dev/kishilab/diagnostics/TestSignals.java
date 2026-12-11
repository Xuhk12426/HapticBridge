package dev.kishilab.diagnostics;

/** The bounded Phase 0 sustained cue, with optional isolation to one grip. */
public final class TestSignals {
    private TestSignals() { }

    public static short[] sustained(boolean left, boolean right) {
        short[] samples = new short[PcmClip.RATE * PcmClip.MAX_SECONDS * 2];
        for (int i = 0; i < samples.length / 2; i++) {
            int position = i % PcmClip.RATE;
            if (position >= 7800) continue;
            double fade = Math.min(1, Math.min(position, 7799 - position) / 240.0);
            short value = (short) (7900 * fade * Math.sin(2 * Math.PI * 240 * i / PcmClip.RATE));
            int section = i / PcmClip.RATE % 3;
            if (left && (!right || section != 1)) samples[2 * i] = value;
            if (right && (!left || section != 0)) samples[2 * i + 1] = value;
        }
        return samples;
    }

    public static short[] calibration(boolean sweep) { return calibration(sweep, 170); }

    public static short[] calibration(boolean sweep, int pulseHz) {
        if (pulseHz < 65 || pulseHz > 300) throw new IllegalArgumentException("Test frequency must be 65–300 Hz.");
        int duration = sweep ? PcmClip.RATE : PcmClip.RATE / 20;
        int gap = PcmClip.RATE / 4;
        short[] wave = new short[(2 * duration + gap) * 2];
        double phase = 0;
        for (int i = 0; i < duration; i++) {
            double frequency = sweep ? 65 + 235.0 * i / duration : pulseHz;
            phase += 2 * Math.PI * frequency / PcmClip.RATE;
            double fade = Math.min(1, Math.min(i, duration - 1 - i) / 96.0);
            short value = (short)(4000 * fade * Math.sin(phase));
            wave[i * 2] = value;
            wave[(i + duration + gap) * 2 + 1] = value;
        }
        return wave;
    }
}
