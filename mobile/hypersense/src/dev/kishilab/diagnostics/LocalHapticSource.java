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
        return new LocalHapticSource(pcm.clone(), PcmClip.RATE);
    }

    public static LocalHapticSource read(InputStream stream) throws IOException {
        return PcmClip.readSource(stream, true);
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

    public PcmClip prepare(boolean legacy, CortexConfiguration matchedSettings) {
        return prepare(legacy, matchedSettings, false);
    }

    public PcmClip prepare(boolean legacy, CortexConfiguration matchedSettings, boolean configureLegacy) {
        if (legacy) {
            int frames = Math.max(1, (int)Math.round(samples.length / 2.0 * PcmClip.RATE / rate));
            short[] pcm = new short[frames * 2];
            for (int frame = 0; frame < frames; frame++) {
                pcm[frame * 2] = sample(frame, PcmClip.RATE, 0);
                pcm[frame * 2 + 1] = sample(frame, PcmClip.RATE, 1);
            }
            PcmClip clip = PcmClip.fromStereo(pcm);
            return configureLegacy ? new PcmClip(clip.samples, clip.sourcePeak, clip.outputPeak,
                    clip.gain, clip.sampleRate(), matchedSettings) : clip;
        }

        // Supply the same 48 kHz input representation as live playback. Prime the
        // lookahead and let the bounded production buffer shape each 4 kHz packet.
        int frames = Math.max(1, (int)Math.round(samples.length / 2.0 * LivePcmBuffer.CORTEX_RATE / rate));
        short[] result = new short[frames * 2];
        short[] input = new short[480], output = new short[2 * PcmPlayback.PAIRS_PER_PACKET];
        LivePcmBuffer buffer = LivePcmBuffer.cortexRate(null);
        int submitted = 0, peak = 0, outputPeak = 0;
        for (int frame = 0; frame < frames; frame += PcmPlayback.PAIRS_PER_PACKET) {
            while (submitted < (frame + 60) * 12 && submitted < frames * 12) {
                int count = Math.min(input.length / 2, frames * 12 - submitted);
                for (int i = 0; i < count; i++)
                    for (int grip = 0; grip < 2; grip++)
                        input[i * 2 + grip] = sample(submitted + i, 48000, grip);
                buffer.submit(count * 2 == input.length ? input : java.util.Arrays.copyOf(input, count * 2));
                submitted += count;
            }
            buffer.read(output);
            int copied = Math.min(output.length, result.length - frame * 2);
            System.arraycopy(output, 0, result, frame * 2, copied);
            for (int i = 0; i < copied; i++) outputPeak = Math.max(outputPeak, Math.abs((int)output[i]));
        }
        for (short value : samples) peak = Math.max(peak, Math.abs((int)value));
        return new PcmClip(result, peak, outputPeak, 1, LivePcmBuffer.CORTEX_RATE, matchedSettings);
    }

    private short sample(int frame, int targetRate, int channel) {
        int at = (int)((long)frame * rate / targetRate);
        int last = samples.length / 2 - 1;
        at = Math.min(at, last);
        if (at == last) return samples[at * 2 + channel];
        if (rate > targetRate) {
            // Average the source span when preparing legacy output from 48 kHz PCM.
            int end = Math.min(last + 1, at + rate / targetRate);
            int sum = 0;
            for (int i = at; i < end; i++) sum += samples[i * 2 + channel];
            return (short)(sum / (end - at));
        }
        float fraction = ((long)frame * rate % targetRate) / (float)targetRate;
        return (short)Math.round(samples[at * 2 + channel] * (1 - fraction) +
                samples[(at + 1) * 2 + channel] * fraction);
    }
}
