package dev.kishilab.diagnostics;

/** Original finite waveforms calibrated against measured DualSense gameplay statistics. */
public enum GameplayCue {
    LEFT_GRIP("Left grip", 480),
    RIGHT_GRIP("Right grip", 480),
    STEREO("Stereo", 980),
    SWING("Swing", 720),
    SCAN("Scan", 1400),
    PULSE("Pulse", 440);

    private static final int FRAMES_PER_MS = PcmClip.RATE / 1000;
    public final String label;
    private final int durationMs;

    GameplayCue(String label, int durationMs) {
        this.label = label;
        this.durationMs = durationMs;
    }

    public LocalHapticSource source() {
        short[] pcm = new short[durationMs * FRAMES_PER_MS * 2];
        switch (this) {
            case LEFT_GRIP:
            case RIGHT_GRIP:
                int grip = this == LEFT_GRIP ? 0 : 1;
                burst(pcm, grip, 80, 255, 31500, 216, 166, 7, 85);
                burst(pcm, grip, 350, 70, 4100, 235, 183, 8, 27);
                break;
            case STEREO:
                burst(pcm, 0, 70, 255, 30100, 199, 151, 8, 79);
                burst(pcm, 1, 155, 175, 15400, 148, 111, 14, 67);
                burst(pcm, 0, 400, 152, 5400, 223, 182, 18, 68);
                burst(pcm, 1, 458, 290, 31700, 255, 185, 7, 98);
                burst(pcm, 1, 776, 120, 3800, 154, 130, 15, 53);
                break;
            case SWING:
                burst(pcm, 0, 55, 68, 4400, 119, 183, 15, 32);
                burst(pcm, 1, 69, 70, 5700, 135, 196, 15, 32);
                burst(pcm, 0, 134, 255, 29100, 213, 167, 7, 85);
                burst(pcm, 1, 151, 300, 32200, 239, 176, 6, 99);
                burst(pcm, 0, 410, 98, 4200, 280, 222, 12, 42);
                burst(pcm, 1, 466, 164, 6700, 169, 115, 11, 63);
                break;
            case SCAN:
                burst(pcm, 0, 65, 365, 18400, 189, 146, 30, 125);
                burst(pcm, 1, 91, 307, 14800, 205, 178, 41, 106);
                burst(pcm, 0, 472, 430, 9500, 166, 122, 65, 180);
                burst(pcm, 1, 436, 508, 12200, 177, 130, 74, 190);
                burst(pcm, 0, 975, 220, 3600, 174, 142, 29, 90);
                burst(pcm, 1, 1020, 260, 5150, 156, 121, 22, 98);
                break;
            case PULSE:
                burst(pcm, 0, 85, 98, 26600, 222, 174, 5, 39);
                burst(pcm, 1, 102, 113, 28100, 244, 183, 5, 47);
                break;
        }
        return LocalHapticSource.test(pcm);
    }

    // Each grip has non-overlapping events. The base carrier sweeps downward
    // through the impact while a faster-decaying overtone adds onset texture.
    private void burst(short[] pcm, int grip, int startMs, int durationMs, int amplitude,
            double startHz, double endHz, double attackMs, double decayMs) {
        int start = startMs * FRAMES_PER_MS;
        int frames = durationMs * FRAMES_PER_MS;
        double textureWeight = this == SCAN ? 0.38 : 0.31;
        double carrierWeight = 0.92 - textureWeight;
        int bodyMs = this == SCAN || this == PULSE ? 12 : 36;
        for (int frame = 0; frame < frames; frame++) {
            double timeMs = frame / (double)FRAMES_PER_MS;
            double progress = timeMs / durationMs;
            double phase = 2 * Math.PI * timeMs * (startHz + 0.5 * (endHz - startHz) * progress) / 1000;
            double age = Math.max(0, timeMs - attackMs - bodyMs);
            double envelope = smooth(timeMs / attackMs)
                    * Math.exp(-age / decayMs)
                    * smooth((frames - 1 - frame) / (24.0 * FRAMES_PER_MS));
            double texture = textureWeight * Math.exp(-timeMs / 320) * Math.sin(2.14 * phase + 0.65);
            double body = 0.08 * Math.sin(0.68 * phase);
            pcm[(start + frame) * 2 + grip] = (short)Math.round(amplitude * envelope
                    * (carrierWeight * Math.sin(phase) + texture + body));
        }
    }

    private static double smooth(double fraction) {
        double x = Math.min(1, fraction);
        return x * x * (3 - 2 * x);
    }
}
