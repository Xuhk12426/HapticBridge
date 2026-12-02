package dev.kishilab.diagnostics;

import java.io.IOException;
import java.io.OutputStream;
import java.nio.ByteBuffer;

/** Host-only PCM reference with no route to Android USB transmission. */
final class TransparentWaveReference {
    private TransparentWaveReference() { }

    static Summary write(ByteBuffer source, OutputStream output) throws IOException {
        return write(source, output, PcmClip.RATE);
    }

    static Summary write(ByteBuffer source, OutputStream output, int rate) throws IOException {
        StereoDecimator decimator = new StereoDecimator(rate);
        short[] stereo = new short[HyperSenseProtocol.PAIRS_PER_FRAME * 2];
        byte[] packet = new byte[HyperSenseProtocol.FRAME_BYTES];
        Summary summary = new Summary(rate);
        int used = 0;
        while (source.remaining() >= 8) {
            double left = source.getFloat(), right = source.getFloat();
            if (!Double.isFinite(left) || !Double.isFinite(right)) throw new IOException("Non-finite capture sample.");
            if (!decimator.push(left * 32768, right * 32768)) continue;
            short l = pcm16(decimator.left), r = pcm16(decimator.right);
            summary.add(l, r, decimator.left, decimator.right);
            stereo[used++] = l;
            stereo[used++] = r;
            if (used == stereo.length) {
                HyperSenseProtocol.framePcm(packet, stereo, 0, Short.MIN_VALUE, Short.MAX_VALUE);
                output.write(packet);
                used = 0;
            }
        }
        if (used != 0) {
            java.util.Arrays.fill(stereo, used, stereo.length, (short)0);
            HyperSenseProtocol.framePcm(packet, stereo, 0, Short.MIN_VALUE, Short.MAX_VALUE);
            output.write(packet);
        }
        return summary;
    }

    private static short pcm16(double value) {
        return (short)Math.max(Short.MIN_VALUE, Math.min(Short.MAX_VALUE, Math.round(value)));
    }

    static final class Summary {
        final int rate;
        private final int[][] history;
        private final long[] windowPower = new long[2], highestPower = new long[2];
        final long[] overLegacyPeak = new long[2];

        Summary(int rate) {
            this.rate = rate;
            history = new int[2][rate / 10];
        }

        double maximumRollingRms(int channel) {
            return Math.sqrt(highestPower[channel] / (double)history[channel].length);
        }

        private void observe(int channel, short value, int index) {
            int square = value * value;
            windowPower[channel] += (long)square - history[channel][index];
            history[channel][index] = square;
            highestPower[channel] = Math.max(highestPower[channel], windowPower[channel]);
            if (Math.abs((int)value) > PcmClip.PEAK_LIMIT) overLegacyPeak[channel]++;
        }
        long pairs, clipped;
        double peak, powerL, powerR, stereoDot, refPower, refDot;

        private void add(short l, short r, double rawL, double rawR) {
            int index = (int)(pairs++ % history[0].length);
            observe(0, l, index);
            observe(1, r, index);
            if (Math.round(rawL) < Short.MIN_VALUE || Math.round(rawL) > Short.MAX_VALUE) clipped++;
            if (Math.round(rawR) < Short.MIN_VALUE || Math.round(rawR) > Short.MAX_VALUE) clipped++;
            peak = Math.max(peak, Math.max(Math.abs((int)l), Math.abs((int)r)));
            powerL += (double)l * l;
            powerR += (double)r * r;
            stereoDot += (double)l * r;
            refPower += rawL * rawL + rawR * rawR;
            refDot += rawL * l + rawR * r;
        }
    }
}
