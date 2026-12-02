package dev.kishilab.diagnostics;

public final class LivePcmTests {
    public static void main(String[] args) throws java.io.IOException {
        short[] input = new short[480 * 2];
        for (int i = 0; i < 480; i++) input[i * 2] = (short)(32000 * Math.sin(i * 0.1));
        LivePcmBuffer one = new LivePcmBuffer();
        one.submit(input);
        LivePcmBuffer split = new LivePcmBuffer();
        split.submit(java.util.Arrays.copyOfRange(input, 0, 242));
        split.submit(java.util.Arrays.copyOfRange(input, 242, input.length));
        short[] a = new short[24];
        short[] b = new short[24];
        boolean heard = false;
        for (int i = 0; i < 10; i++) {
            one.read(a);
            split.read(b);
            if (!java.util.Arrays.equals(a, b)) throw new AssertionError("Packet boundary changed resampling.");
            for (int j = 0; j < a.length; j += 2) {
                if (a[j + 1] != 0 || Math.abs((int)a[j]) > LivePcmBuffer.LIVE_PEAK_LIMIT)
                    throw new AssertionError("Stereo isolation or peak limit failed.");
                heard |= a[j] != 0;
            }
        }
        if (!heard) throw new AssertionError("Missing left channel.");
        one.submit(new short[4800 * 2]);
        if (one.bufferedPairs() > 480 || one.droppedPairs() == 0) throw new AssertionError("Buffer not bounded.");
        one.close();
        one.read(a);
        for (short sample : a) if (sample != 0) throw new AssertionError("Close did not silence.");
        LivePcmBuffer live = new LivePcmBuffer();
        live.submit(input);
        PcmPlayback.Stop stop = new PcmPlayback.Stop();
        final int[] writes = {0};
        PcmPlayback.Clock clock = new PcmPlayback.Clock() {
            long now;
            public long now() { return now; }
            public void waitUntil(long deadline, PcmPlayback.Stop token) { now = deadline; }
        };
        PcmPlayback.Result result = PcmPlayback.playLive(live, clock, packet -> {
            writes[0]++;
            if (writes[0] == 4) stop.request(clock.now());
            if (writes[0] > 4 && !java.util.Arrays.equals(packet, HyperSenseProtocol.silentFrame()))
                throw new AssertionError("Waveform followed cancellation.");
            return packet.length;
        }, stop, (completed, first, last) -> { });
        if (result.completed != 3 || result.stopWrites != 3 || result.error != null || live.bufferedPairs() != 0)
            throw new AssertionError("Live USB cancellation or cleanup failed.");
        checkRollingLimit(false);
        checkRollingLimit(true);
        checkComparisonDetail();
        checkCortexRate();
        checkTransparentReference();
        checkLateWakeRecovery(input);
        checkJitterBuffer(input);
        checkSteadyDcRejected();
        checkQuietGripAndVolume();
        checkResamplerBandAndOrdering();
        System.out.println("Live PCM buffer tests passed.");
    }

    private static void checkResamplerBandAndOrdering() {
        final int rawPairs = 4800;
        final int[] produced = {0};
        final double[] power = new double[2];
        LivePcmBuffer buffer = new LivePcmBuffer(new LivePcmBuffer.Observer() {
            public void resampled(double left, double right) {
                if (produced[0]++ < 120) return; // Exclude the FIR's initial settling.
                power[0] += left * left;
                power[1] += right * right;
            }
            public void dcFiltered(int left, int right) { }
        });
        short[] block = new short[480];
        for (int position = 0; position < rawPairs; position += 240) {
            for (int pair = 0; pair < 240; pair++) {
                double time = (position + pair) / 48000.0;
                block[2 * pair] = (short)(10000 * Math.sin(2 * Math.PI * 400 * time));
                block[2 * pair + 1] = (short)(10000 * Math.sin(2 * Math.PI * 9000 * time));
            }
            buffer.submit(block);
        }
        double reference = 10000 / Math.sqrt(2);
        double pass = Math.sqrt(power[0] / 1080);
        double stop = Math.sqrt(power[1] / 1080);
        if (produced[0] != rawPairs / 4 || Math.abs(pass / reference - 1) > 0.01 ||
                stop > reference * 0.02)
            throw new AssertionError("Decimation changed duration, attenuated the passband, or leaked alias energy.");
    }

    private static void checkQuietGripAndVolume() {
        LivePcmBuffer full = new LivePcmBuffer(), half = new LivePcmBuffer(), quietOnly = new LivePcmBuffer();
        LivePcmBuffer leftTrimmed = new LivePcmBuffer();
        leftTrimmed.setGripStrength(50, 100);
        half.setStrength(50);
        short[] mixed = new short[480], quiet = new short[480];
        short[] fullOutput = new short[24], halfOutput = new short[24], isolated = new short[24];
        short[] trimmed = new short[24];
        for (int i = 0; i < 240; i++) {
            double tone = Math.sin(2 * Math.PI * 400 * i / 48000);
            mixed[2 * i] = (short)(29_000 * tone);
            mixed[2 * i + 1] = quiet[2 * i + 1] = (short)(1700 * tone);
        }
        for (int packet = 0; packet < 60; packet++) {
            full.submit(mixed);
            half.submit(mixed);
            quietOnly.submit(quiet);
            leftTrimmed.submit(mixed);
            for (int millisecond = 0; millisecond < 5; millisecond++) {
                full.read(fullOutput);
                half.read(halfOutput);
                quietOnly.read(isolated);
                leftTrimmed.read(trimmed);
                for (int i = 0; i < fullOutput.length; i++) {
                    if (halfOutput[i] != fullOutput[i] / 2)
                        throw new AssertionError("Strength was not a true attenuation control.");
                    if ((i & 1) != 0 && fullOutput[i] != isolated[i])
                        throw new AssertionError("An overloaded left grip suppressed the right grip.");
                    if (trimmed[i] != ((i & 1) == 0 ? fullOutput[i] / 2 : fullOutput[i]))
                        throw new AssertionError("Trimming one grip changed the other grip or the limiter history.");
                }
            }
        }
    }

    private static void checkSteadyDcRejected() {
        LivePcmBuffer buffer = new LivePcmBuffer();
        short[] input = new short[480];
        for (int i = 0; i < input.length; i += 2) input[i] = 32_000;
        short[] output = new short[24];
        for (int packet = 0; packet < 60; packet++) {
            buffer.submit(input);
            for (int millisecond = 0; millisecond < 5; millisecond++) buffer.read(output);
        }
        for (short sample : output) {
            if (Math.abs((int)sample) > 2) throw new AssertionError("Steady DC leaked through the live filter.");
        }
    }

    private static void checkLateWakeRecovery(short[] input) {
        long[] elapsed = {0};
        LivePcmBuffer source = new LivePcmBuffer(null, () -> elapsed[0]);
        source.submit(input);
        PcmPlayback.Stop stop = new PcmPlayback.Stop();
        PcmPlayback.Clock clock = new PcmPlayback.Clock() {
            long now;
            boolean first = true;
            @Override public long now() { return now; }
            @Override public void waitUntil(long deadline, PcmPlayback.Stop token) {
                now = first ? deadline + 40_000_000 : deadline;
                elapsed[0] = now;
                first = false;
            }
        };
        byte[] silence = HyperSenseProtocol.silentFrame();
        int[] writes = {0};
        PcmPlayback.Result result = PcmPlayback.playLive(source, clock, packet -> {
            if (++writes[0] == 2) {
                if (!java.util.Arrays.equals(silence, packet) || source.bufferedPairs() != 0)
                    throw new AssertionError("Late wake replayed stale PCM.");
                source.submit(input);
                source.submit(input);
            } else if (writes[0] == 3) {
                if (java.util.Arrays.equals(silence, packet))
                    throw new AssertionError("Fresh PCM did not resume after a late wake.");
                stop.request(clock.now());
            }
            return packet.length;
        }, stop, (completed, first, last) -> { });
        if (result.error != null || result.completed != 2 || result.stopWrites != 3 || source.timingRecoveries() != 1)
            throw new AssertionError("Late USB wake did not recover within its original session.");
    }

    private static void checkJitterBuffer(short[] input) {
        long[] now = {0};
        LivePcmBuffer buffer = new LivePcmBuffer(null, () -> now[0]);
        short[] pcm = new short[24];
        for (int n = 0; n < 3; n++) buffer.submit(input);
        if (buffer.bufferedPairs() != 360) throw new AssertionError("Expected 30 ms of PCM.");
        buffer.readForPlayback(pcm);
        if (buffer.bufferedPairs() != 348 || buffer.droppedPairs() != 0)
            throw new AssertionError("Jitter buffer discarded a usable burst.");
        now[0] = 45_000_000;
        buffer.readForPlayback(pcm);
        if (buffer.droppedPairs() != 348 || buffer.underrunPairs() != 12)
            throw new AssertionError("Expired waveform remained playable.");
        buffer.submit(input);
        buffer.readForPlayback(pcm);
        if (buffer.bufferedPairs() != 120) throw new AssertionError("Rebuffer consumed an incomplete refill.");
        buffer.submit(input);
        buffer.readForPlayback(pcm);
        if (buffer.bufferedPairs() != 228) throw new AssertionError("Rebuffer did not resume.");
        now[0] += 5_000_000;
        buffer.recoverTiming(pcm);
        if (buffer.bufferedPairs() != 228) throw new AssertionError("Recovery discarded freshly received PCM.");

        LivePcmBuffer brief = new LivePcmBuffer(null, () -> now[0]);
        brief.submit(java.util.Arrays.copyOf(input, 480)); // a single 5 ms packet
        brief.readForPlayback(pcm);
        if (brief.bufferedPairs() != 60) throw new AssertionError("Short cue did not prebuffer.");
        now[0] += 15_000_000;
        brief.readForPlayback(pcm);
        if (brief.bufferedPairs() != 48) throw new AssertionError("Short cue never escaped priming.");
    }

    private static void checkComparisonDetail() {
        HapticSignalStats stats = new HapticSignalStats();
        LivePcmBuffer legacy = new LivePcmBuffer(), comparison = new LivePcmBuffer(true, stats);
        short[] input = new short[480];
        short[] a = new short[24], b = new short[24];
        for (int i = 30; i < 65; i++)
            input[2 * i] = (short)(29000 * Math.sin(i * .4));
        legacy.submit(input);
        comparison.submit(input);
        boolean restored = false;
        for (int packet = 0; packet < 5; packet++) {
            legacy.read(a);
            comparison.read(b);
            for (int i = 0; i < a.length; i += 2) {
                if (Math.abs((int)b[i]) > LivePcmBuffer.LIVE_PEAK_LIMIT || b[i + 1] != 0)
                    throw new AssertionError("Comparison changed the peak cap or quiet grip");
                restored |= Math.abs(b[i]) > Math.abs(a[i]);
            }
        }
        if (!restored) throw new AssertionError("An isolated peak suppressed all nearby detail as before");
        String window = comparison.takeSignalStats();
        if (!window.contains("received48k[n/peakL/peakR/rmsL/rmsR]=240/")
                || !window.contains("usbPrepared12k[n/peakL/peakR/rmsL/rmsR]=60/")
                || !comparison.takeSignalStats().contains("received48k=none"))
            throw new AssertionError("Signal stats did not report and reset the sampling window");
    }

    private static void checkTransparentReference() throws java.io.IOException {
        java.nio.ByteBuffer input = java.nio.ByteBuffer.allocate(96 * 4 * 8).order(java.nio.ByteOrder.LITTLE_ENDIAN);
        while (input.remaining() >= 8) input.putFloat(1.125f).putFloat(-.75f);
        input.flip();
        java.io.ByteArrayOutputStream bytes = new java.io.ByteArrayOutputStream();
        TransparentWaveReference.Summary summary = TransparentWaveReference.write(input, bytes);
        byte[] frames = bytes.toByteArray();
        int tail = frames.length - HyperSenseProtocol.FRAME_BYTES;
        java.nio.ByteBuffer encoded = java.nio.ByteBuffer.wrap(frames).order(java.nio.ByteOrder.LITTLE_ENDIAN);
        if (summary.pairs != 96 || summary.clipped == 0 || frames.length != 8 * 64
                || encoded.getShort(tail + 10) != Short.MAX_VALUE || encoded.getShort(tail + 12) != -24576)
            throw new AssertionError("Offline reference lost numerical range, channel ordering or duration");
        byte crc = 0;
        for (int i = 2; i < 62; i++) crc ^= frames[tail + i];
        if (crc != frames[tail + 62]) throw new AssertionError("Reference CRC differs from packet protocol");
        byte[] physical = new byte[HyperSenseProtocol.FRAME_BYTES];
        HyperSenseProtocol.encode(physical, new short[] {Short.MAX_VALUE, Short.MIN_VALUE}, 0);
        if (java.nio.ByteBuffer.wrap(physical).order(java.nio.ByteOrder.LITTLE_ENDIAN).getShort(10) != HyperSenseProtocol.PEAK_LIMIT)
            throw new AssertionError("Offline output relaxed hardware packet protection");
    }

    private static void checkCortexRate() {
        StereoDecimator filter = new StereoDecimator(LivePcmBuffer.CORTEX_RATE);
        double pass = 0, stopPower = 0;
        int count = 0;
        for (int i = 0; i < 4800; i++) {
            double t = i / 48000.0;
            if (filter.push(10000 * Math.sin(2 * Math.PI * 240 * t),
                    10000 * Math.sin(2 * Math.PI * 3500 * t)) && ++count > 40) {
                pass += filter.left * filter.left;
                stopPower += filter.right * filter.right;
            }
        }
        if (count != 400 || Math.abs(Math.sqrt(pass / 360) / (10000 / Math.sqrt(2)) - 1) > .01 ||
                Math.sqrt(stopPower / 360) > 100)
            throw new AssertionError("4 kHz filter lost passband, ordering or alias protection");

        final long[] clock = {0};
        LivePcmBuffer live = new LivePcmBuffer(null, () -> clock[0], PcmClip.PEAK_LIMIT, false, null,
                LivePcmBuffer.CORTEX_RATE);
        short[] slab = new short[480];
        for (int i = 0; i < 240; i++) slab[2 * i] = (short)(30000 * Math.sin(2 * Math.PI * 400 * i / 48000));
        for (int i = 0; i < 4; i++) live.submit(slab);
        int[] nextMs = {5};
        PcmPlayback.Stop stop = new PcmPlayback.Stop();
        PcmPlayback.Clock scheduler = new PcmPlayback.Clock() {
            public long now() { return clock[0]; }
            public void waitUntil(long deadline, PcmPlayback.Stop token) {
                for (; nextMs[0] <= 280 && nextMs[0] * 1_000_000L <= deadline; nextMs[0] += 5) {
                    clock[0] = nextMs[0] * 1_000_000L;
                    live.submit(slab);
                }
                clock[0] = deadline;
                if (deadline == 300_000_000L) token.request(deadline);
            }
        };
        long[] energy = new long[400];
        long[] sum = {0};
        int[] writes = {0}, position = {0};
        PcmPlayback.Result result = PcmPlayback.playLive(live, scheduler, frame -> {
            int write = writes[0]++;
            if (write == 0 || write > 100) {
                if (!java.util.Arrays.equals(frame, HyperSenseProtocol.silentFrame()))
                    throw new AssertionError("4 kHz playback did not start or stop with silence");
                return frame.length;
            }
            if (clock[0] != (write - 1) * 3_000_000L) throw new AssertionError("4 kHz cadence mismatch");
            for (int i = 10; i < 58; i += 4) {
                int l = (short)((frame[i] & 255) | ((frame[i + 1] & 255) << 8));
                if (Math.abs(l) > PcmClip.PEAK_LIMIT || frame[i + 2] != 0 || frame[i + 3] != 0)
                    throw new AssertionError("4 kHz packet exceeded peak or mixed channels");
                int slot = position[0]++ % energy.length;
                long square = (long)l * l;
                sum[0] += square - energy[slot];
                energy[slot] = square;
                if (sum[0] > (long)energy.length * PcmClip.RMS_LIMIT * PcmClip.RMS_LIMIT)
                    throw new AssertionError("4 kHz packet exceeded 100 ms RMS");
            }
            return frame.length;
        }, stop, (completed, first, last) -> { });
        if (result.completed != 100 || result.stopWrites != 3 || live.droppedPairs() != 0 ||
                live.underrunPairs() != 0 || result.error != null || position[0] != 1200)
            throw new AssertionError("4 kHz pacing, shutdown or buffer continuity regressed");
    }

    private static void checkRollingLimit(boolean comparison) {
        LivePcmBuffer live = new LivePcmBuffer(comparison, null);
        short[] usb = new short[24];
        live.read(usb);
        if (live.idlePairs() != 12 || live.underrunPairs() != 0) throw new AssertionError("Idle counted as loss.");
        long[][] energy = new long[2][1200];
        long[] sum = new long[2];
        int position = 0;
        short[] input = new short[480];
        for (int i = 0; i < 240; i++) {
            short sample = (short)(30000 * Math.sin(2 * Math.PI * 800 * i / 48000));
            input[2 * i] = sample;
            input[2 * i + 1] = (short)(sample / 2);
        }
        for (int packet = 0; packet < 60; packet++) {
            live.submit(input);
            for (int millisecond = 0; millisecond < 5; millisecond++) {
                live.read(usb);
                for (int i = 0; i < usb.length; i += 2) {
                    for (int channel = 0; channel < 2; channel++) {
                        int sample = usb[i + channel];
                        if (Math.abs(sample) > PcmClip.PEAK_LIMIT) throw new AssertionError("Peak limit exceeded.");
                        sum[channel] -= energy[channel][position];
                        energy[channel][position] = (long)sample * sample;
                        sum[channel] += energy[channel][position];
                        if (sum[channel] > 1200L * PcmClip.RMS_LIMIT * PcmClip.RMS_LIMIT)
                            throw new AssertionError("Rolling RMS limit exceeded.");
                    }
                    position = (position + 1) % energy[0].length;
                }
            }
        }
        LivePcmBuffer transientCue = new LivePcmBuffer(null, System::nanoTime, HyperSenseProtocol.PEAK_LIMIT);
        short[] impulse = new short[960];
        for (int pair = 0; pair < 8; pair++) impulse[2 * pair] = 30_000;
        transientCue.submit(impulse);
        boolean usedTransientHeadroom = false;
        for (int millisecond = 0; millisecond < 8; millisecond++) {
            transientCue.read(usb);
            for (short sample : usb) usedTransientHeadroom |= Math.abs((int)sample) > PcmClip.PEAK_LIMIT;
        }
        if (!usedTransientHeadroom) throw new AssertionError("Brief transient lost verified peak headroom.");
        live.read(usb);
        if (live.underrunPairs() != 12) throw new AssertionError("Missing active PCM was not counted.");
        live.markIdle();
        live.read(usb);
        if (live.underrunPairs() != 12 || live.idlePairs() != 24) throw new AssertionError("Idle counts changed.");
    }
}
