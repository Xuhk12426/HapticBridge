package dev.kishilab.diagnostics;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;

/** Finite stereo PCM for the measured Kishi USB cadence. */
public final class PcmClip {
    public static final int RATE = 12_000;
    public static final int MAX_SECONDS = 8;
    public static final int PEAK_LIMIT = 8500;
    public static final int RMS_LIMIT = 6000;
    private static final int MAX_WORDS = RATE * MAX_SECONDS * 2;
    private static final int WINDOW = RATE / 10;

    final short[] samples;
    final int rate;
    final CortexConfiguration configuration;
    final int sourcePeak;
    final int outputPeak;
    final double gain;
    final boolean firmwareNative;

    private PcmClip(short[] samples, int sourcePeak, int outputPeak, double gain) {
        this(samples, sourcePeak, outputPeak, gain, RATE);
    }

    PcmClip(short[] samples, int sourcePeak, int outputPeak, double gain, int rate) {
        this(samples, sourcePeak, outputPeak, gain, rate, null);
    }

    PcmClip(short[] samples, int sourcePeak, int outputPeak, double gain, int rate,
            CortexConfiguration configuration) {
        this(samples, sourcePeak, outputPeak, gain, rate, configuration, false);
    }

    PcmClip(short[] samples, int sourcePeak, int outputPeak, double gain, int rate,
            CortexConfiguration configuration, boolean firmwareNative) {
        this.samples = samples;
        this.rate = rate;
        this.configuration = configuration;
        this.sourcePeak = sourcePeak;
        this.outputPeak = outputPeak;
        this.gain = gain;
        this.firmwareNative = firmwareNative;
    }

    public int sampleRate() { return rate; }
    public double gainFraction() { return gain; }

    public int peakInPacket(int packet, int channel) {
        return peakInPacket(packet, channel, PcmPlayback.PAIRS_PER_PACKET);
    }

    public int peakInPacket(int packet, int channel, int pairsPerPacket) {
        int peak = 0;
        int start = Math.max(0, (packet - 1) * pairsPerPacket);
        int end = Math.min(pairCount(), start + pairsPerPacket);
        for (int frame = start; frame < end; frame++)
            peak = Math.max(peak, Math.abs((int)samples[frame * 2 + channel]));
        return peak;
    }

    public String statistics() { return LocalHapticSource.statistics(samples); }

    public int pairCount() {
        return samples.length / 2;
    }

    /** Attenuate a conditioned clip without reapplying the filter or raising its safety limits. */
    public PcmClip atStrength(int percent) {
        if (percent < 0 || percent > 100) throw new IllegalArgumentException("Strength must be 0–100%.");
        if (percent == 100) return this;
        short[] scaled = new short[samples.length];
        int peak = 0;
        for (int i = 0; i < scaled.length; i++) {
            scaled[i] = (short) (samples[i] * percent / 100);
            peak = Math.max(peak, Math.abs((int) scaled[i]));
        }
        return new PcmClip(scaled, sourcePeak, peak, gain * percent / 100, rate, configuration, firmwareNative);
    }

    public static PcmClip readWave(InputStream input) throws IOException {
        return fromStereo(readSource(input, false).samples);
    }

    static LocalHapticSource readSource(InputStream input, boolean commonRates) throws IOException {
        final int maxBytes = (commonRates ? 48_000 * MAX_SECONDS * 4 : MAX_WORDS * 2) + 65_536;
        ByteArrayOutputStream bytes = new ByteArrayOutputStream();
        byte[] buffer = new byte[4096];
        for (int n; (n = input.read(buffer)) != -1;) {
            if (n == 0 || bytes.size() > maxBytes - n) throw new IOException("WAV file exceeds the lab size limit.");
            bytes.write(buffer, 0, n);
        }
        byte[] wav = bytes.toByteArray();
        if (wav.length < 12 || !tag(wav, 0, "RIFF") || !tag(wav, 8, "WAVE") ||
                uint(wav, 4) + 8 != wav.length) throw new IOException("Invalid or incomplete RIFF/WAVE file.");
        int rate = 0;
        short[] pcm = null;
        for (int offset = 12; offset < wav.length;) {
            if (wav.length - offset < 8) throw new IOException("Incomplete WAV chunk header.");
            long length = uint(wav, offset + 4);
            int contents = offset + 8;
            long end = contents + length + (length & 1);
            if (end > wav.length) throw new IOException("Incomplete WAV chunk.");
            if (tag(wav, offset, "fmt ")) {
                long requested = length < 16 ? 0 : uint(wav, contents + 4);
                boolean supported = requested == RATE || (commonRates && (requested == 4000 || requested == 48000));
                if (rate != 0 || length < 16 || !supported || ushort(wav, contents) != 1 ||
                        ushort(wav, contents + 2) != 2 || uint(wav, contents + 8) != requested * 4 ||
                        ushort(wav, contents + 12) != 4 || ushort(wav, contents + 14) != 16) {
                    throw new IOException(commonRates ? "Choose a 4, 12 or 48 kHz stereo 16-bit PCM WAV file."
                            : "Choose a 12 kHz stereo 16-bit PCM WAV file.");
                }
                rate = (int)requested;
            } else if (tag(wav, offset, "data")) {
                if (rate == 0 || pcm != null || length == 0 || length % 4 != 0 || length > rate * MAX_SECONDS * 4L) {
                    throw new IOException("Use one complete stereo PCM clip, from one sample pair to 8 seconds.");
                }
                pcm = new short[(int) length / 2];
                for (int i = 0; i < pcm.length; i++) pcm[i] = (short) ushort(wav, contents + i * 2);
            }
            offset = (int) end;
        }
        if (pcm == null) throw new IOException("The WAV has no stereo PCM data.");
        return new LocalHapticSource(pcm, rate);
    }

    public static PcmClip fromStereo(short[] pcm) {
        if (pcm == null || pcm.length == 0 || (pcm.length & 1) != 0 || pcm.length > MAX_WORDS) {
            throw new IllegalArgumentException("PCM must contain 1 to 96,000 complete stereo pairs.");
        }
        // Reject persistent DC through a per-channel high-pass. Apply one gain to retain stereo balance.
        double[] shaped = new double[pcm.length];
        double[] state = new double[2];
        int pairs = pcm.length / 2;
        int sourcePeak = 0;
        double peak = 0;
        double rms = 0;
        double[] energy = new double[2];
        double alpha = Math.exp(-2 * Math.PI * 25 / RATE);
        for (int frame = 0; frame < pairs; frame++) {
            double fade = Math.min(1, Math.min(frame, pairs - 1 - frame) / 180.0);
            for (int channel = 0; channel < 2; channel++) {
                int i = frame * 2 + channel;
                sourcePeak = Math.max(sourcePeak, Math.abs((int) pcm[i]));
                int previous = frame == 0 ? pcm[i] : pcm[i - 2];
                state[channel] = alpha * (state[channel] + pcm[i] - previous);
                double sample = state[channel] * fade;
                shaped[i] = sample;
                peak = Math.max(peak, Math.abs(sample));
                energy[channel] += sample * sample;
                if (frame >= WINDOW) {
                    double expired = shaped[i - WINDOW * 2];
                    energy[channel] -= expired * expired;
                }
                rms = Math.max(rms, Math.sqrt(Math.max(0, energy[channel]) / Math.min(frame + 1, WINDOW)));
            }
        }
        double gain = Math.min(1, Math.min(PEAK_LIMIT / peak, RMS_LIMIT / rms));
        short[] output = new short[pcm.length];
        int outputPeak = 0;
        for (int i = 0; i < output.length; i++) {
            // Truncate toward zero so quantization cannot increase peak or RMS.
            output[i] = (short) (shaped[i] * gain);
            outputPeak = Math.max(outputPeak, Math.abs((int) output[i]));
        }
        return new PcmClip(output, sourcePeak, outputPeak, gain);
    }

    private static boolean tag(byte[] data, int at, String tag) {
        return Arrays.equals(Arrays.copyOfRange(data, at, at + 4), tag.getBytes(StandardCharsets.US_ASCII));
    }

    private static int ushort(byte[] data, int at) {
        return (data[at] & 255) | (data[at + 1] & 255) << 8;
    }

    private static long uint(byte[] data, int at) {
        return ushort(data, at) | (long) ushort(data, at + 2) << 16;
    }
}
