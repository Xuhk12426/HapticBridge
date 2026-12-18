package dev.kishilab.diagnostics;

/** Bounded 48 kHz stereo PCM input for continuous HyperSense playback. */
public final class LivePcmBuffer {
    public static final int CORTEX_RATE = 4000;
    private final int rate, capacity, highWaterPairs, primePairs, window;
    static final int LIVE_PEAK_LIMIT = PcmClip.PEAK_LIMIT;
    private static final long PRIME_WAIT_NS = 15_000_000;
    private static final double LEVEL_RELEASE = Math.exp(-1.0 / 8);
    private final double dcAlpha, energyBudget;
    private static final double LEVEL_TARGET = 6300;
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
    private final int[] pending = new int[PcmPlayback.PAIRS_PER_PACKET * 2];
    private final Observer observer;
    private final java.util.function.LongSupplier now;
    private final int peakLimit;
    private final boolean sustainedConditioning;
    private final boolean comparison;
    private final HapticSignalStats signalStats;
    private final double[] detailBlend = new double[2];
    private final StereoDecimator decimator;
    private final double[] previous = new double[2];
    private final double[] filtered = new double[2];
    private final double[][] energy;
    private final double[] sums = new double[2];
    private int read;
    private int count;
    private long lastInputAt = Long.MIN_VALUE;

    private int energyPosition;
    private boolean closed;
    private long dropped;
    private long underruns;
    private long idlePairs;
    private long timingRecoveries;
    private long concealedPairs;
    private boolean idle = true;
    private boolean needsPrime = true;
    private final double[] levelEnvelope = new double[2];
    private final double[] peakGain = new double[2];
    private final double[] sustainedGain = new double[2];

    private int strength = 100;
    private int leftStrength = 100, rightStrength = 100;

    interface Observer {
        void resampled(double left, double right);
        void dcFiltered(int left, int right);
        default void limited(double strengthLeft, double strengthRight, double peakLeft, double peakRight,
                short sustainedLeft, short sustainedRight) { }
    }

    public LivePcmBuffer() { this(null); }

    public LivePcmBuffer(boolean comparison, HapticSignalStats signalStats) {
        this(null, System::nanoTime, LIVE_PEAK_LIMIT, comparison, signalStats);
    }

    public static LivePcmBuffer cortexRate(HapticSignalStats signalStats) {
        return new LivePcmBuffer(null, System::nanoTime, LIVE_PEAK_LIMIT, false, signalStats, CORTEX_RATE);
    }

    public static LivePcmBuffer firmwareNative(HapticSignalStats signalStats) {
        return firmwareNative(signalStats, System::nanoTime);
    }

    public static LivePcmBuffer firmwareNative(HapticSignalStats signalStats, java.util.function.LongSupplier now) {
        return new LivePcmBuffer(null, now, LIVE_PEAK_LIMIT, false, signalStats, CORTEX_RATE, true, new NativeStereoStream());
    }

    boolean isFirmwareNative() { return nativeStream != null; }

    public int sampleRate() { return rate; }
    public long packetPeriodNs() { return 1_000_000_000L * PcmPlayback.PAIRS_PER_PACKET / rate; }

    LivePcmBuffer(Observer observer) { this(observer, System::nanoTime); }

    LivePcmBuffer(Observer observer, java.util.function.LongSupplier now) {
        this(observer, now, LIVE_PEAK_LIMIT);
    }

    // The alternate ceiling is for the host diagnostic sink only.
    LivePcmBuffer(Observer observer, java.util.function.LongSupplier now, int peakLimit) {
        this(observer, now, peakLimit, false, null);
    }

    LivePcmBuffer(Observer observer, java.util.function.LongSupplier now, int peakLimit,
            boolean comparison, HapticSignalStats signalStats) {
        this(observer, now, peakLimit, comparison, signalStats, PcmClip.RATE);
    }

    LivePcmBuffer(Observer observer, java.util.function.LongSupplier now, int peakLimit,
            boolean comparison, HapticSignalStats signalStats, int rate) {
        this(observer, now, peakLimit, comparison, signalStats, rate, true);
    }

    // Offline traces can bypass either conditioning stage. The playback encoder still
    // imposes its own transport ceiling before any hardware write.
    LivePcmBuffer(Observer observer, java.util.function.LongSupplier now, int peakLimit,
            boolean comparison, HapticSignalStats signalStats, int rate, boolean sustainedConditioning) {
        this(observer, now, peakLimit, comparison, signalStats, rate, sustainedConditioning, null);
    }

    private LivePcmBuffer(Observer observer, java.util.function.LongSupplier now, int peakLimit,
            boolean comparison, HapticSignalStats signalStats, int rate, boolean sustainedConditioning,
            NativeStereoStream nativeStream) {
        if (peakLimit < 1 || peakLimit > (observer == null ? HyperSenseProtocol.PEAK_LIMIT : 32768)
                || (!sustainedConditioning && observer == null))
            throw new IllegalArgumentException("Invalid USB peak ceiling.");
        this.observer = observer;
        this.now = now;
        this.peakLimit = peakLimit;
        this.sustainedConditioning = sustainedConditioning;
        this.comparison = comparison;
        this.signalStats = signalStats;
        this.rate = rate;
        this.nativeStream = nativeStream;
        decimator = nativeStream == null ? new StereoDecimator(rate) : null;
        capacity = rate * 40 / 1000;
        highWaterPairs = rate * 30 / 1000;
        // Leave one extra coarse USB slot of headroom across short TCP bursts.
        primePairs = rate * (rate == CORTEX_RATE ? 18 : 15) / 1000;
        window = rate / 10;
        energyBudget = (double) PcmClip.RMS_LIMIT * PcmClip.RMS_LIMIT * window;
        ring = new double[capacity * 2];
        arrival = new long[capacity];
        energy = new double[2][window];

        dcAlpha = Math.exp(-2 * Math.PI * 10 / rate);
    }

    /** Input is interleaved signed 16-bit stereo at 48 kHz. */
    public void submit(short[] samples) { submit(samples, null); }

    public synchronized void submit(short[] samples, LiveLatency.Mark mark) {
        if (samples == null || (samples.length & 1) != 0) throw new IllegalArgumentException("Incomplete stereo PCM.");
        if (closed) return;
        if (samples.length != 0) idle = false;
        long receivedAt = now.getAsLong();
        if (samples.length != 0) lastInputAt = receivedAt;
        if (signalStats != null) signalStats.received(samples);
        for (int i = 0; i < samples.length; i += 2) {
            if (nativeStream != null) {
                if (nativeStream.push(samples[i], samples[i + 1]))
                    enqueue(nativeStream.left, nativeStream.right, receivedAt, mark, i / 2);
                continue;
            }
            if (!decimator.push(samples[i], samples[i + 1])) continue;
            double left = decimator.left, right = decimator.right;
            int filteredLeft = filter(left, 0), filteredRight = filter(right, 1);
            enqueue(filteredLeft, filteredRight, receivedAt, mark, i / 2);
            if (observer != null) {
                observer.resampled(left, right);
                observer.dcFiltered(filteredLeft, filteredRight);
            }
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
    }

    private void expire(long maximumAgeNs) {
        long threshold = now.getAsLong() - maximumAgeNs;
        while (count > 0 && arrival[read] < threshold) skip(1);
    }

    private int filter(double input, int channel) {
        filtered[channel] = dcAlpha * (filtered[channel] + input - previous[channel]);
        previous[channel] = input;
        // Avoid a second truncation dead zone after 48 kHz PCM16 conversion.
        return (int)(rate == CORTEX_RATE ? Math.rint(filtered[channel]) : filtered[channel]);
    }

    private void account(short sample, int channel) {
        double square = (double)sample * sample;
        sums[channel] += square - energy[channel][energyPosition];
        energy[channel][energyPosition] = square;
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
        if (nativeStream != null && !needsPrime && count < pairs && !idle) {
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
        boolean continuous = true;
        for (int offset = 0; offset < frame.length; offset += scratch.length) {
            continuous &= readForPlayback(scratch, PcmPlayback.PAIRS_PER_PACKET);
            System.arraycopy(scratch, 0, frame, offset, scratch.length);
        }
        return continuous;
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
            if (nativeStream != null) {
                double left = ring[2 * read], right = ring[2 * read + 1];
                int i = 2 * pair;
                output[i] = FirmwareNativePreview.encodeSample(left, strength, leftStrength);
                output[i + 1] = FirmwareNativePreview.encodeSample(right, strength, rightStrength);
                if (signalStats != null) {
                    double gainedLeft = left * strength / 100 * leftStrength / 100;
                    double gainedRight = right * strength / 100 * rightStrength / 100;
                    signalStats.processed(gainedLeft, gainedRight, gainedLeft, gainedRight, output[i], output[i + 1]);
                }
            } else {
                pending[2 * pair] = (int)ring[2 * read];
                pending[2 * pair + 1] = (int)ring[2 * read + 1];
            }
            read = (read + 1) % capacity;
        }
        count -= available;
        if (!correlate) firstMark = lastMark = null;
        if (idle || closed) idlePairs += pairs - available;
        else underruns += pairs - available;
        if (nativeStream != null) {
            java.util.Arrays.fill(output, available * 2, output.length, (short)0);
            return;
        }
        java.util.Arrays.fill(pending, available * 2, pending.length, 0);

        // Limit in 1 ms blocks at both output rates. A 3 ms USB packet carries three blocks at 4 kHz.
        double strengthGain = strength / 100.0;
        double leftGain = strengthGain * (leftStrength / 100.0);
        double rightGain = strengthGain * (rightStrength / 100.0);
        int blockPairs = rate / 1000;
        for (int pair = 0; pair < pairs; pair++) {
            if (pair % blockPairs == 0) {
                int active = Math.max(0, Math.min(blockPairs, available - pair));
                if (sustainedConditioning) updateLevelEnvelope(pair, active, available);
                calculateGains(pair, active);
            }
            int i = 2 * pair;
            short left = limitPcm(pending[i] * sustainedGain[0]);
            short right = limitPcm(pending[i + 1] * sustainedGain[1]);
            double peakLeft = pending[i] * peakGain[0];
            double peakRight = pending[i + 1] * peakGain[1];
            if (comparison) {
                peakLeft = restoreDetail(pending[i], peakLeft, 0);
                peakRight = restoreDetail(pending[i + 1], peakRight, 1);
                if (detailBlend[0] > 0) left = withinBudget(peakLeft, 0);
                if (detailBlend[1] > 0) right = withinBudget(peakRight, 1);
            }
            output[i] = (short)(left * leftGain);
            output[i + 1] = (short)(right * rightGain);
            account(left, 0);
            account(right, 1);
            if (observer != null || signalStats != null) {
                double preLeft = pending[i] * leftGain, preRight = pending[i + 1] * rightGain;
                if (observer != null)
                    observer.limited(preLeft, preRight, peakLeft * leftGain, peakRight * rightGain, output[i], output[i + 1]);
                if (signalStats != null)
                    signalStats.processed(preLeft, preRight, peakLeft * leftGain, peakRight * rightGain, output[i], output[i + 1]);
            }
            energyPosition = (energyPosition + 1) % window;
        }
    }

    private short limitPcm(double sample) {
        // Normal playback is already in range. Experimental trace input can overshoot after filtering.
        if (peakLimit <= HyperSenseProtocol.PEAK_LIMIT) return (short)sample;
        return (short)Math.max(Short.MIN_VALUE, Math.min(Short.MAX_VALUE, sample));
    }

    private void updateLevelEnvelope(int offset, int pairs, int available) {
        if (pairs == 0) {
            levelEnvelope[0] *= LEVEL_RELEASE;
            levelEnvelope[1] *= LEVEL_RELEASE;
            return;
        }
        // Reserve energy for the rest of the effect before using the hard rolling cap.
        // Measure both grips through the next queued 10 ms and release the gain gradually.
        int pendingAhead = Math.min(available - offset, rate / 100);
        int ahead = Math.min(count, rate / 100 - pendingAhead);
        double left = 0, right = 0;
        for (int pair = offset; pair < offset + pendingAhead; pair++) {
            left += (double)pending[2 * pair] * pending[2 * pair];
            right += (double)pending[2 * pair + 1] * pending[2 * pair + 1];
        }
        for (int pair = 0; pair < ahead; pair++) {
            int index = 2 * ((read + pair) % capacity);
            left += (double)ring[index] * ring[index];
            right += (double)ring[index + 1] * ring[index + 1];
        }
        levelEnvelope[0] = Math.max(Math.sqrt(left / (pendingAhead + ahead)), levelEnvelope[0] * LEVEL_RELEASE);
        levelEnvelope[1] = Math.max(Math.sqrt(right / (pendingAhead + ahead)), levelEnvelope[1] * LEVEL_RELEASE);
    }



    private double restoreDetail(int input, double peakSample, int channel) {
        // Restore a portion of the quieter samples sharing a packet with an isolated peak.
        // Fade towards the legacy gain as sample level or window energy increases.
        double fraction = Math.max(0, 1 - Math.abs(input) / (double)peakLimit);
        return peakSample + (input - peakSample) * fraction * detailBlend[channel];
    }

    private short withinBudget(double sample, int channel) {
        double room = Math.max(0, energyBudget - sums[channel] + energy[channel][energyPosition]);
        double magnitude = Math.abs(sample);
        if (magnitude * magnitude <= room) return (short)sample;
        return (short)Math.copySign(Math.sqrt(room), sample);
    }

    private void calculateGains(int offset, int pairs) {
        double budget = energyBudget;
        for (int channel = 0; channel < 2; channel++) {
            int peak = 0;
            for (int pair = 0; pair < pairs; pair++)
                peak = Math.max(peak, Math.abs(pending[2 * (offset + pair) + channel]));
            double gain = peak > peakLimit ? (double)peakLimit / peak : 1;
            peakGain[channel] = gain;
            if (!sustainedConditioning) {
                sustainedGain[channel] = gain;
                continue;
            }
            // Distribute the budget across the effect before enforcing every exact RMS boundary.
            double used = sums[channel] / budget;
            double blend = Math.max(0, Math.min(1, (used - 0.25) / 0.40));
            if (levelEnvelope[channel] * gain > LEVEL_TARGET)
                gain = gain * (1 - blend) + (LEVEL_TARGET / levelEnvelope[channel]) * blend;
            double prior = sums[channel];
            double incoming = 0;
            for (int pair = 0; pair < pairs; pair++) {
                int sample = pending[2 * (offset + pair) + channel];
                prior -= energy[channel][(energyPosition + pair) % window];
                incoming += (double)sample * sample;
                if (incoming != 0) gain = Math.min(gain, Math.sqrt(Math.max(0, budget - prior) / incoming));
            }
            sustainedGain[channel] = gain;
            if (comparison) detailBlend[channel] = gain == peakGain[channel] && gain < 1
                    ? Math.max(0, 1 - used / .25) : 0;
        }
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

    private void resetFilter() {
        lastInputAt = Long.MIN_VALUE;
        if (nativeStream == null) decimator.reset();
        else nativeStream.reset();
        java.util.Arrays.fill(previous, 0);
        java.util.Arrays.fill(filtered, 0);
    }

    public synchronized void markIdle() {
        if (closed) return;
        expire(MAX_AGE_NS);
        if (nativeStream != null) finishNativeSegment();
        else resetFilter();
        idle = true;
    }

    private void finishNativeSegment() {
        long endedAt = now.getAsLong();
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
        if (lastInputAt != Long.MIN_VALUE && receivedAt - lastInputAt > MAX_AGE_NS) resetFilter();
        // A lost record represents 5 ms of missing input, including filter history.
        // Run silence through the same filters so queued peaks retain their decaying tail.
        int inputPairs = (int)packets * 240;
        for (int i = 0; i < inputPairs; i++) {
            if (nativeStream != null) {
                if (nativeStream.push((short)0, (short)0))
                    enqueue(nativeStream.left, nativeStream.right, receivedAt, null, 0);
            } else if (decimator.push(0, 0))
                enqueue(filter(decimator.left, 0), filter(decimator.right, 1), receivedAt, null, 0);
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
