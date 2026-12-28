package dev.kishilab.diagnostics;

/** Bounded 48 kHz stereo PCM input for continuous HyperSense playback. */
public final class LivePcmBuffer {
    public static final int CORTEX_RATE = 4000;
    private final int rate, capacity, highWaterPairs, primePairs;
    private static final long PRIME_WAIT_NS = 15_000_000;
    private static final long MAX_AGE_NS = 40_000_000;

    private static final int MAX_CONCEALED_PACKETS = 4;
    private final double[] ring;
    private final NativeStereoStream nativeStream;
    private final long[] arrival;
    private LiveLatency.Mark[] timingMarks;
    private int[] timingIndices;
    private volatile LiveLatency latency;
    private LiveLatency.Mark firstMark, lastMark;
    private int firstIndex;

    public synchronized void setLatency(LiveLatency timing) {
        timingMarks = new LiveLatency.Mark[capacity];
        timingIndices = new int[capacity];
        latency = timing;
    }

    LiveLatency activeLatency() {
        LiveLatency current = latency;
        return current != null && current.enabled(LiveLatency.HAPTIC) ? current : null;
    }

    boolean hasTimedPacket() { return firstMark != null && lastMark != null; }

    LiveLatency.Receipt receipt(long dequeue, long processed, long submit, long complete, long schedulingLate) {
        return new LiveLatency.Receipt(firstMark, lastMark, firstIndex, dequeue, processed, submit, complete, schedulingLate);
    }
    private final java.util.function.LongSupplier now;
    private final HapticSignalStats signalStats;
    private int read;
    private int count;
    private long lastInputAt = Long.MIN_VALUE;

    private boolean closed;
    private long dropped;
    private long underruns;
    private long idlePairs;
    private long timingRecoveries;
    private long concealedPairs;
    private boolean idle = true;
    private boolean needsPrime = true;

    private CalibrationCurve.Filter calibration;
    private int strength = 100;
    private int leftStrength = 100, rightStrength = 100;

    public LivePcmBuffer() { this(null, System::nanoTime); }

    public static LivePcmBuffer firmwareNative(HapticSignalStats signalStats) {
        return firmwareNative(signalStats, System::nanoTime);
    }

    public static LivePcmBuffer firmwareNative(HapticSignalStats signalStats, java.util.function.LongSupplier now) {
        return new LivePcmBuffer(signalStats, now);
    }


    public int sampleRate() { return rate; }
    public long packetPeriodNs() { return 1_000_000_000L * PcmPlayback.PAIRS_PER_PACKET / rate; }

    LivePcmBuffer(HapticSignalStats signalStats, java.util.function.LongSupplier now) {
        this.now = now;
        this.signalStats = signalStats;
        rate = CORTEX_RATE;
        nativeStream = new NativeStereoStream();
        capacity = rate * 40 / 1000;
        highWaterPairs = rate * 30 / 1000;
        // Leave one extra coarse USB slot of headroom across short TCP bursts.
        primePairs = rate * 18 / 1000;
        ring = new double[capacity * 2];
        arrival = new long[capacity];
    }

    /** Input is interleaved signed 16-bit stereo at 48 kHz. */
    public void submit(short[] samples) { submit(samples, null); }

    public synchronized void submit(short[] samples, LiveLatency.Mark mark) {
        if (samples == null || (samples.length & 1) != 0) throw new IllegalArgumentException("Incomplete stereo PCM.");
        if (closed) return;
        if (samples.length != 0) idle = false;
        long receivedAt = now.getAsLong();
        if (samples.length != 0) {
            discardExpiredHistory(receivedAt);
            lastInputAt = receivedAt;
        }
        if (signalStats != null) signalStats.received(samples);
        for (int i = 0; i < samples.length; i += 2) {
            if (nativeStream.push(samples[i], samples[i + 1]))
                enqueue(nativeStream.left, nativeStream.right, receivedAt, mark, i / 2);
        }
        if (mark != null) mark.decoded = System.nanoTime();
    }

    private void enqueue(double left, double right, long receivedAt, LiveLatency.Mark mark, int position) {
        if (count == capacity) skip(1);
        int write = (read + count) % capacity;
        ring[2 * write] = left;
        ring[2 * write + 1] = right;
        arrival[write] = receivedAt;
        if (timingMarks != null) {
            timingMarks[write] = mark;
            if (mark != null) timingIndices[write] = position;
        }
        count++;
    }

    private void skip(int pairs) {
        read = (read + pairs) % capacity;
        count -= pairs;
        dropped += pairs;
        if(pairs>0&&calibration!=null)calibration.reset();
    }

    private void expire(long maximumAgeNs) {
        long threshold = now.getAsLong() - maximumAgeNs;
        while (count > 0 && arrival[read] < threshold) skip(1);
    }

    /** Read exactly one USB frame. Missing data becomes silence. */
    public synchronized void read(short[] output) {
        readFrame(output, count);
    }

    synchronized void readForPlayback(short[] output) {
        readForPlayback(output, PcmPlayback.PAIRS_PER_PACKET);
    }

    private boolean readForPlayback(short[] output, int pairs) {
        expire(MAX_AGE_NS);
        if (count > highWaterPairs) skip(count - highWaterPairs);
        // The Windows idle marker can arrive well after the queue drains.
        // Close the native FIR segment before sending underrun silence so its
        // last few samples cannot play later as a detached tail.
        if (!needsPrime && count < pairs && !idle) {
            finishNativeSegment();
            idle = true;
        }
        if (count < pairs) needsPrime = true;
        if (count > 0 && (idle || count >= primePairs || now.getAsLong() - arrival[read] >= PRIME_WAIT_NS))
            needsPrime = false;
        int ready = needsPrime ? 0 : count;
        readFrame(output, ready);
        return !closed && ready >= pairs;
    }

    synchronized boolean readExtendedSensa(short[] frame) {
        return readForPlayback(frame, frame.length / 2);
    }

    synchronized boolean readForSensa(short[] frame, short[] scratch) {
        if (frame.length != SensaHdRenderer.PAIRS * 2)
            throw new IllegalArgumentException("Expected one 30 ms stereo slot.");
        // The 30 ms consumer needs 120 complete 4 kHz pairs in one slot.
        // Splitting this into ten 3 ms reads drained partial refills, reset
        // the FIR at ordinary packet timing, and could repeatedly reset
        // the long-frame spectral renderer. Keep the existing 40 ms
        // age/capacity bound, but allow its extra 10 ms of headroom.
        expire(MAX_AGE_NS);
        int pairs = frame.length / 2;
        if (closed) { readFrame(frame, 0); return false; }
        if (count >= pairs) {
            needsPrime = false;
            readFrame(frame, count);
            return true;
        }
        // Real idle/tail may be read and padded. Close quiescent or stale
        // segments; an incomplete freshly arriving slot is not a capture
        // discontinuity and must not consume/flush the FIR history.
        if (!idle && lastInputAt != Long.MIN_VALUE) {
            long sinceInput = now.getAsLong() - lastInputAt;
            if (sinceInput > MAX_AGE_NS) {
                resetFilter();
                idle = true;
            } else if (sinceInput >= PRIME_WAIT_NS) {
                // A short cue can be the last capture callback, while the
                // network idle marker arrives only after 100 ms. Close only
                // genuinely quiet segments after the existing prime timeout
                // so their fresh tail can play before the 40 ms age limit.
                finishNativeSegment();
                idle = true;
            }
        }
        if (idle) {
            readFrame(frame, count);
            needsPrime = true;
            return false;
        }
        needsPrime = true;
        readFrame(frame, 0);
        return false;
    }

    synchronized void recoverSensa(short[] scratch) {
        recoverTiming(scratch);
        discard();
    }

    private void readFrame(short[] output, int readyPairs) {
        int pairs = output.length / 2;
        int available = closed ? 0 : Math.min(readyPairs, pairs);
        firstMark = lastMark = null;
        boolean correlate = timingMarks != null && available == pairs && activeLatency() != null;
        if (correlate) {
            firstMark = timingMarks[read];
            firstIndex = timingIndices[read];
        }
        for (int pair = 0; pair < available; pair++) {
            if (correlate) {
                LiveLatency.Mark next = timingMarks[read];
                if (next == null || firstMark == null || next.controlled != firstMark.controlled ||
                        (lastMark != null && (next.sequence < lastMark.sequence || next.sequence > lastMark.sequence + 1))) correlate = false;
                else lastMark = next;
            }
            double left = ring[2 * read], right = ring[2 * read + 1];
            int i = 2 * pair;
            output[i] = FirmwareNativePreview.encodeSample(left, strength, leftStrength);
            output[i + 1] = FirmwareNativePreview.encodeSample(right, strength, rightStrength);
            if(calibration!=null){
                output[i]=calibration.process(output[i],0);
                output[i+1]=calibration.process(output[i+1],1);
            }
            if (signalStats != null) {
                double gainedLeft = left * strength / 100 * leftStrength / 100;
                double gainedRight = right * strength / 100 * rightStrength / 100;
                signalStats.processed(gainedLeft, gainedRight, output[i], output[i + 1]);
            }
            read = (read + 1) % capacity;
        }
        count -= available;
        if (!correlate) firstMark = lastMark = null;
        if (idle || closed) idlePairs += pairs - available;
        else underruns += pairs - available;
        java.util.Arrays.fill(output, available * 2, output.length, (short)0);
        if(available<pairs&&calibration!=null)calibration.reset();
    }

    public synchronized void setCalibration(CalibrationCurve curve) {
        calibration=curve==null?null:curve.newFilter(rate);
    }

    public synchronized void setStrength(int percent) {
        if (percent < 0 || percent > 100) throw new IllegalArgumentException("Strength must be 0–100%.");
        strength = percent;
    }

    public synchronized void setGripStrength(int left, int right) {
        if (left < 0 || left > 100 || right < 0 || right > 100)
            throw new IllegalArgumentException("Grip strength must be 0–100%.");
        leftStrength = left;
        rightStrength = right;
    }

    public synchronized void close() {
        closed = true;
        count = 0;
        java.util.Arrays.fill(ring, 0);
    }

    public synchronized void discard() {
        skip(count);
        needsPrime = true;
        resetFilter();
    }

    // The FIR retains seven pairs outside the timed queue. Never re-stamp a stale tail as fresh input.
    private void discardExpiredHistory(long time) {
        if (lastInputAt != Long.MIN_VALUE && time - lastInputAt > MAX_AGE_NS) resetFilter();
    }

    private void resetFilter() {
        lastInputAt = Long.MIN_VALUE;
        nativeStream.reset();
        if(calibration!=null)calibration.reset();
    }

    public synchronized void markIdle() {
        if (closed) return;
        expire(MAX_AGE_NS);
        finishNativeSegment();
        idle = true;
    }

    private void finishNativeSegment() {
        long endedAt = now.getAsLong();
        discardExpiredHistory(endedAt);
        while (nativeStream.finish()) enqueue(nativeStream.left, nativeStream.right, endedAt, null, 0);
        resetFilter();
    }

    /** Keep valid queued PCM around brief gaps. Preserve the duration of missing network frames. */
    public synchronized void concealGap(long packets) {
        if (closed || packets <= 0) return;
        expire(MAX_AGE_NS);
        if (packets > MAX_CONCEALED_PACKETS) {
            discard();
            return;
        }
        long receivedAt = now.getAsLong();
        discardExpiredHistory(receivedAt);
        // A lost record represents 5 ms of missing input, including filter history.
        // Run silence through the same filters so queued peaks retain their decaying tail.
        int inputPairs = (int)packets * 240;
        for (int i = 0; i < inputPairs; i++) {
            if (nativeStream.push((short)0, (short)0))
                enqueue(nativeStream.left, nativeStream.right, receivedAt, null, 0);
        }
        concealedPairs += packets * (rate / 200);
    }

    synchronized void recoverTiming(short[] silence) {
        timingRecoveries++;
        expire(20_000_000);
        needsPrime = count < primePairs;
        readFrame(silence, 0);
    }

    public synchronized String takeSignalStats() {
        return signalStats == null ? "" : signalStats.take(rate);
    }

    public synchronized int bufferedPairs() { return count; }
    public synchronized long droppedPairs() { return dropped; }
    public synchronized long underrunPairs() { return underruns; }
    public synchronized long idlePairs() { return idlePairs; }
    public synchronized long timingRecoveries() { return timingRecoveries; }
    public synchronized long concealedPairs() { return concealedPairs; }

}
