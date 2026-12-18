package dev.kishilab.diagnostics;

import java.io.IOException;
import java.io.InputStream;
import java.util.Locale;

/** Bounded immutable input retained for replay. */
public final class LocalHapticSource {
    final short[] samples;
    private final int rate;

    LocalHapticSource(short[] samples, int rate) {
        this.samples = samples;
        this.rate = rate;
    }

    public static LocalHapticSource test(short[] pcm) {
        if (pcm == null || pcm.length == 0 || pcm.length % 2 != 0 || pcm.length > 2 * PcmClip.RATE * PcmClip.MAX_SECONDS)
            throw new IllegalArgumentException("Expected up to eight seconds of stereo PCM.");
        return new LocalHapticSource(pcm.clone(), PcmClip.RATE);
    }

    public static LocalHapticSource read(InputStream stream) throws IOException {
        return PcmClip.readSource(stream);
    }

    int sampleRate() { return rate; }

    public String description() {
        return String.format(Locale.ROOT, "%d Hz stereo PCM16 · %.3f s", rate, samples.length / (2.0 * rate));
    }

    public int peakInPacket(int packet, int outputRate, int channel) {
        return peakInPacket(packet, outputRate, channel, PcmPlayback.PAIRS_PER_PACKET);
    }

    public int peakInPacket(int packet, int outputRate, int channel, int pairsPerPacket) {
        int start = Math.max(0, packet - 1) * pairsPerPacket * rate / outputRate;
        int end = Math.min(samples.length / 2, start + pairsPerPacket * rate / outputRate);
        int peak = 0;
        for (int frame = start; frame < end; frame++)
            peak = Math.max(peak, Math.abs((int)samples[frame * 2 + channel]));
        return peak;
    }

    public String statistics() { return statistics(samples); }

    int peak() {
        int peak = 0;
        for (short value : samples) peak = Math.max(peak, Math.abs((int)value));
        return peak;
    }

    static String statistics(short[] pcm) {
        int[] peaks = new int[2];
        long[] power = new long[2];
        for (int i = 0; i < pcm.length; i++) {
            int grip = i & 1, value = pcm[i];
            peaks[grip] = Math.max(peaks[grip], Math.abs(value));
            power[grip] += (long)value * value;
        }
        return String.format(Locale.ROOT, "peak L/R %d/%d · RMS L/R %.0f/%.0f PCM",
                peaks[0], peaks[1], Math.sqrt(power[0] / (pcm.length / 2.0)), Math.sqrt(power[1] / (pcm.length / 2.0)));
    }

}
