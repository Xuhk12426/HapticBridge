package dev.kishilab.diagnostics;

public final class LivePcmTests {
    private static void checkGapFilterContinuity(LivePcmBuffer expected, LivePcmBuffer lost) {
        short[] burst = new short[480];
        for (int i = 0; i < 240; i++) burst[2 * i] = (short)(18000 * Math.sin(i * .06));
        for (LivePcmBuffer buffer : new LivePcmBuffer[]{expected, lost}) buffer.submit(burst);
        expected.submit(new short[480]);
        lost.concealGap(1);
        for (LivePcmBuffer buffer : new LivePcmBuffer[]{expected, lost}) buffer.submit(burst);
        short[] a = new short[24], b = new short[24];
        while (expected.bufferedPairs() != 0) {
            expected.read(a);
            lost.read(b);
            if (!java.util.Arrays.equals(a, b)) throw new AssertionError("Short-gap PCM broke filter continuity");
            for (int i = 1; i < b.length; i += 2)
                if (b[i] != 0) throw new AssertionError("Gap introduced opposite-grip output");
        }
        lost.concealGap(5);
        lost.read(b);
        for (short value : b) if (value != 0) throw new AssertionError("Long outage retained output");
    }
    public static void main(String[] args) {
        checkGapFilterContinuity(new LivePcmBuffer(), new LivePcmBuffer());
        short[] signal = new short[960];
        java.util.Arrays.fill(signal, Short.MAX_VALUE);
        checkLateWakeRecovery(signal);
        checkJitterBuffer(signal);
        checkLongSensaSlots();
        checkIsolatedLongSlotCue();
        checkLatencyCorrelation();
        checkRemoteLatencyReset();
        System.out.println("Native PCM gap continuity and latency tests passed.");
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
        if (buffer.bufferedPairs() != 113) throw new AssertionError("Expected 30 ms of PCM minus FIR delay.");
        buffer.readForPlayback(pcm);
        if (buffer.bufferedPairs() != 101 || buffer.droppedPairs() != 0)
            throw new AssertionError("Jitter buffer discarded a usable burst.");
        now[0] = 45_000_000;
        buffer.readForPlayback(pcm);
        if (buffer.droppedPairs() != 101 || buffer.bufferedPairs() != 0 || pcm[0] != 0)
            throw new AssertionError("Expired waveform remained playable.");
        buffer.submit(input);
        buffer.readForPlayback(pcm);
        if (buffer.bufferedPairs() != 33) throw new AssertionError("Rebuffer consumed an incomplete refill.");
        buffer.submit(input);
        buffer.readForPlayback(pcm);
        if (buffer.bufferedPairs() != 61) throw new AssertionError("Rebuffer did not resume.");
        now[0] += 5_000_000;
        buffer.recoverTiming(pcm);
        if (buffer.bufferedPairs() != 61) throw new AssertionError("Recovery discarded freshly received PCM.");

        LivePcmBuffer brief = new LivePcmBuffer(null, () -> now[0]);
        brief.submit(java.util.Arrays.copyOf(input, 480)); // a single 5 ms packet
        brief.readForPlayback(pcm);
        if (brief.bufferedPairs() != 13) throw new AssertionError("Short cue did not prebuffer.");
        now[0] += 15_000_000;
        brief.readForPlayback(pcm);
        if (brief.bufferedPairs() != 1) throw new AssertionError("Short cue never escaped priming.");
    }

    private static void checkLongSensaSlots() {
        long[] now={0};
        LivePcmBuffer buffer=new LivePcmBuffer(null,()->now[0]);
        short[] pcm=new short[480],frame=new short[240],scratch=new short[24];
        for(int i=0;i<240;i++)pcm[2*i+1]=1234;
        for(int i=0;i<6;i++){now[0]+=5_000_000;buffer.submit(pcm);}
        if(buffer.readForSensa(frame,scratch)||buffer.bufferedPairs()!=113)
            throw new AssertionError("30 ms startup must keep the partial refill");
        for(short v:frame)if(v!=0)throw new AssertionError("Incomplete long slot replayed");
        int complete=0;
        for(int cycle=0;cycle<12;cycle++){
            // Controlled 5ms delivery, plus independently varying
            // producer/consumer phase. Max queue age remains 40ms.
            for(int i=0;i<6;i++){now[0]+=5_000_000;buffer.submit(pcm);}
            if(buffer.readForSensa(frame,scratch)){
                complete++;
                for(int i=0;i<frame.length;i+=2)if(frame[i]!=0||frame[i+1]!=1234)
                    throw new AssertionError("Long slot changed stereo PCM");
            }
            if(buffer.bufferedPairs()>160)throw new AssertionError("40 ms bounded queue");
        }
        if(complete<11)throw new AssertionError("Long slots did not recover after prime: "+complete);
        now[0]+=45_000_000;
        if(buffer.readForSensa(frame,scratch))throw new AssertionError("Stale long slot admitted");
        for(short v:frame)if(v!=0)throw new AssertionError("Stale long slot replayed");
    }

    // Different arrival pattern from the full-slot jitter test: some
    // WASAPI capture clients stop invoking callbacks after a short cue.
    // Their explicit network idle record may not arrive until 100 ms.
    private static void checkIsolatedLongSlotCue() {
        long[] now={0};
        LivePcmBuffer buffer=new LivePcmBuffer(null,()->now[0]);
        short[] source=new short[480],frame=new short[240],scratch=new short[24];
        for(int i=0;i<240;i++) source[2*i]=2345;
        buffer.submit(source);
        now[0]=2_000_000;
        if(buffer.readForSensa(frame,scratch)||buffer.bufferedPairs()!=13)
            throw new AssertionError("Recently started cue should wait for a refill");
        now[0]=32_000_000;
        // No more callbacks and no explicit idle marker yet; the cue must
        // reach the physical report scheduler within its bounded age.
        if(buffer.readForSensa(frame,scratch))
            throw new AssertionError("An isolated padded cue is not a continuous slot");
        int active=0;
        for(int i=0;i<frame.length;i+=2){
            if(frame[i]!=0)active++;
            if(frame[i+1]!=0)throw new AssertionError("Isolated cue leaked across grips");
        }
        if(active!=20)throw new AssertionError("Short live XL cue lost: "+active+" of 20 pairs");
        now[0]=62_000_000;
        buffer.readForSensa(frame,scratch);
        for(short x:frame)if(x!=0)throw new AssertionError("Isolated cue played twice");
        now[0]=102_000_000;
        buffer.markIdle();
        buffer.readForSensa(frame,scratch);
        for(short x:frame)if(x!=0)throw new AssertionError("Late idle resurrected a cue");
    }

    private static void checkLatencyCorrelation() {
        LiveLatency diagnostics = new LiveLatency();
        diagnostics.begin(false, true);
        diagnostics.selected = LiveLatency.HAPTIC;
        String waiting = diagnostics.headlines(false);
        if (!waiting.contains("waiting for samples") || waiting.contains("(cue)") || waiting.contains("(callback)"))
            throw new AssertionError("Missing samples were given a measurement endpoint");
        LivePcmBuffer buffer = LivePcmBuffer.firmwareNative(null);
        buffer.setLatency(diagnostics);
        long source = System.nanoTime();
        LiveLatency.Mark before = new LiveLatency.Mark(12, source, source, source, source, source, true);
        LiveLatency.Mark after = new LiveLatency.Mark(14, source + 10_000_000, source, source, source, source, true);
        short[] input = new short[480], output = new short[24];
        buffer.submit(input, before);
        buffer.concealGap(1);
        buffer.submit(input, after);
        buffer.markIdle();
        for (int packet = 0; packet < 5; packet++) {
            buffer.read(output);
            boolean measured = packet == 0 || packet == 3;
            if (buffer.hasTimedPacket() != measured)
                throw new AssertionError("Concealed or mixed packet was correlated to physical input");
            if (measured) {
                LiveLatency.Receipt timeline = buffer.receipt(source, source, source, source, 0);
                long expected = packet == 0 ? 12 : 14;
                long first = packet == 0 ? before.source : after.source;
                if (timeline.firstSequence != expected || timeline.lastSequence != expected ||
                        timeline.source < first || timeline.source >= first + 5_000_000)
                    throw new AssertionError("USB source sequence or sample time was not preserved");
            }
        }

        LiveLatency.Clock clock = LiveLatency.Clock.sample(100_000_000, 131_000_000, 134_000_000, 109_000_000);
        if (clock == null || clock.offset != 28_000_000 || clock.error(1_109_000_000) != 3_500_100 ||
                clock.error(61_109_000_000L) >= 0)
            throw new AssertionError("Android clock bounds differ from the measured causal interval");
        diagnostics.add("USB transfer", 12, 1_000_000, 0);
        for (int i = 1; i <= 1500; i++) diagnostics.add("Input queue", i, i <= 1372 ? 20_000_000 : 100, 0);
        if (!diagnostics.summary(true).contains("USB transfer,12,") ||
                !diagnostics.summary(false).contains("retained 129") ||
                !diagnostics.summary(false).contains("n=1500") ||
                !diagnostics.summary(false).contains("min/max 0.00/20.00") ||
                diagnostics.summary(true).contains("Input queue,1372,"))
            throw new AssertionError("Input rows evicted haptic data");
        long beforeReset = System.nanoTime();
        diagnostics.reset();
        diagnostics.add("test", 12, 1_000_000, 0, beforeReset - 1);
        if (diagnostics.summary(true).contains("test,12,"))
            throw new AssertionError("Pre-reset observation entered the new window");
        diagnostics.add("test", 12, 1_000_000, 0);
        diagnostics.end();
        diagnostics.begin(false, true);
        if (diagnostics.summary(true).contains("test,12,"))
            throw new AssertionError("Reconnect mixed the previous windows' samples");
    }

    private static void checkRemoteLatencyReset() {
        LiveLatency trace = new LiveLatency();
        trace.begin(false, true);
        trace.selected = LiveLatency.HAPTIC;
        long before = System.nanoTime();
        trace.reset();
        long after = System.nanoTime();
        clockReply(trace, 100_000_000, before);
        completeReceipt(trace, 1, 120_000_000, after + 10_000_000);
        clockReply(trace, 110_000_000, after);
        completeReceipt(trace, 2, 119_999_999, after + 30_000_000);
        completeReceipt(trace, 3, 120_000_000, after + 50_000_000);
        clockReply(trace, 150_000_000, after + 40_000_000);
        completeReceipt(trace, 4, 140_000_000, after + 70_000_000);
        String data = trace.summary(true);
        if (data.contains("Haptic USB transfer,1,") || data.contains("Haptic USB transfer,2,") ||
                !data.contains("Haptic USB transfer,3,") || !data.contains("Haptic USB transfer,4,"))
            throw new AssertionError("Android reset did not isolate Windows queued PCM");
    }

    private static void clockReply(LiveLatency trace, long windows, long android) {
        java.nio.ByteBuffer reply = java.nio.ByteBuffer.allocate(LiveLatency.BYTES);
        reply.putLong(14 * 8, windows);
        reply.putLong(15 * 8, android);
        reply.putLong(16 * 8, android);
        reply.putLong(17 * 8, windows + 10_000_000);
        trace.updateClock(reply, android);
    }

    private static void completeReceipt(LiveLatency trace, long id, long windows, long android) {
        LiveLatency.Mark mark = new LiveLatency.Mark(id, windows, windows, windows, windows, android, false);
        mark.decoded = android;
        trace.completed(new LiveLatency.Receipt(mark, mark, 0, android, android, android, android + 1000, 0));
    }

}
