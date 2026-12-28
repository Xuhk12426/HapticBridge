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

    final short[] samples;
    final int rate;
    final CortexConfiguration configuration;
    final int sourcePeak;
    final int outputPeak;
    final double gain;

    PcmClip(short[] samples, int sourcePeak, int outputPeak, double gain, int rate,
            CortexConfiguration configuration) {
        this.samples = samples;
        this.rate = rate;
        this.configuration = configuration;
        this.sourcePeak = sourcePeak;
        this.outputPeak = outputPeak;
        this.gain = gain;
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

    /** Apply a user strength adjustment once. */
    public PcmClip atStrength(int percent) {
        if (percent < 0 || percent > 100) throw new IllegalArgumentException("Strength must be 0–100%.");
        if (percent == 100) return this;
        short[] scaled = new short[samples.length];
        int peak = 0;
        for (int i = 0; i < scaled.length; i++) {
            scaled[i] = (short) (samples[i] * percent / 100);
            peak = Math.max(peak, Math.abs((int) scaled[i]));
        }
        return new PcmClip(scaled, sourcePeak, peak, gain * percent / 100, rate, configuration);
    }

    /** Apply explicitly requested grip trims. Unity preserves the original PCM. */
    public PcmClip atGrips(int left, int right) {
        if (left < 0 || left > 100 || right < 0 || right > 100)
            throw new IllegalArgumentException("Grip strength must be 0-100%.");
        if (left == 100 && right == 100) return this;
        short[] scaled = samples.clone();
        int peak = 0;
        for (int i = 0; i < scaled.length; i++) {
            scaled[i] = (short)(scaled[i] * (i % 2 == 0 ? left : right) / 100);
            peak = Math.max(peak, Math.abs((int)scaled[i]));
        }
        return new PcmClip(scaled, sourcePeak, peak, gain, rate, configuration);
    }

    /** Optional conservative calibration. Exact identity keeps signed PCM unchanged. */
    public PcmClip atCalibration(CalibrationCurve curve) {
        CalibrationCurve.Filter filter=curve==null?null:curve.newFilter(rate);
        if(filter==null)return this;
        short[] calibrated=new short[samples.length]; int peak=0;
        for(int i=0;i<samples.length;i++){
            calibrated[i]=filter.process(samples[i],i&1);
            peak=Math.max(peak,Math.abs((int)calibrated[i]));
        }
        return new PcmClip(calibrated,sourcePeak,peak,gain,rate,configuration);
    }

    static LocalHapticSource readSource(InputStream input) throws IOException {
        final int maxBytes = 48000 * MAX_SECONDS * 4 + 65536;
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
                boolean supported = requested == RATE || requested == 4000 || requested == 48000;
                if (rate != 0 || length < 16 || !supported || ushort(wav, contents) != 1 ||
                        ushort(wav, contents + 2) != 2 || uint(wav, contents + 8) != requested * 4 ||
                        ushort(wav, contents + 12) != 4 || ushort(wav, contents + 14) != 16) {
                    throw new IOException("Choose a 4, 12 or 48 kHz stereo 16-bit PCM WAV file.");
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
