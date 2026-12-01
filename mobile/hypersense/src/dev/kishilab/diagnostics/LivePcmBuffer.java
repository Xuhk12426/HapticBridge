package dev.kishilab.diagnostics;

/** Bounded 48 kHz stereo PCM input, continuously converted to 12 kHz haptic PCM. */
public final class LivePcmBuffer {
    private static final int CAPACITY = 480;
    private static final int HIGH_WATER_PAIRS = 360;
    private static final int PRIME_PAIRS = 180;
    static final int LIVE_PEAK_LIMIT = PcmClip.PEAK_LIMIT;
    private static final long PRIME_WAIT_NS = 15_000_000;
    private static final int WINDOW = PcmClip.RATE / 10;
    private static final int LEVEL_LOOKAHEAD_PAIRS = PcmClip.RATE / 100;
    private static final double LEVEL_RELEASE = Math.exp(-1.0 / 8);
    private static final double LEVEL_TARGET = 6300;
    private static final long MAX_AGE_NS = 40_000_000;
    private static final int NETWORK_PACKET_PAIRS = 60;
    private static final int MAX_CONCEALED_PACKETS = 4;
    private final int[] ring = new int[CAPACITY * 2];
    private final long[] arrival = new long[CAPACITY];
    private final int[] pending = new int[PcmPlayback.PAIRS_PER_PACKET * 2];
    private final Observer observer;
    private final java.util.function.LongSupplier now;
    private final int peakLimit;
    private static final int TAPS = 63;
    private static final double[] LOW_PASS = lowPass();
    private final double[][] history = new double[2][TAPS];
    private int historyPosition;
    private final double[] previous = new double[2];
    private final double[] filtered = new double[2];
    private final double[][] energy = new double[2][WINDOW];
    private final double[] sums = new double[2];
    private int read;
    private int count;
    private int phase;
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
    private static final double ALPHA = Math.exp(-2 * Math.PI * 10 / PcmClip.RATE);
    private int strength = 100;
    private int leftStrength = 100, rightStrength = 100;

    interface Observer {
        void resampled(double left, double right);
        void dcFiltered(int left, int right);
        default void limited(double strengthLeft, double strengthRight, double peakLeft, double peakRight,
                short sustainedLeft, short sustainedRight) { }
    }

    public LivePcmBuffer() { this(null); }

    LivePcmBuffer(Observer observer) { this(observer, System::nanoTime); }

    LivePcmBuffer(Observer observer, java.util.function.LongSupplier now) {
        this(observer, now, LIVE_PEAK_LIMIT);
    }

    // The alternate ceiling is for the host diagnostic sink only.
    LivePcmBuffer(Observer observer, java.util.function.LongSupplier now, int peakLimit) {
        if (peakLimit < 1 || peakLimit > HyperSenseProtocol.PEAK_LIMIT)
            throw new IllegalArgumentException("Invalid USB peak ceiling.");
        this.observer = observer;
        this.now = now;
        this.peakLimit = peakLimit;
    }

    /** Input is interleaved signed 16-bit stereo at 48 kHz. */
    public synchronized void submit(short[] samples) {
        if (samples == null || (samples.length & 1) != 0) throw new IllegalArgumentException("Incomplete stereo PCM.");
        if (closed) return;
        if (samples.length != 0) idle = false;
        long receivedAt = now.getAsLong();
        for (int i = 0; i < samples.length; i += 2) {
            history[0][historyPosition] = samples[i];
            history[1][historyPosition] = samples[i + 1];
            historyPosition = (historyPosition + 1) % TAPS;
            if (++phase != 4) continue;
            phase = 0;
            double left = 0;
            double right = 0;
            for (int tap = 0; tap < TAPS; tap++) {
                int position = (historyPosition + tap) % TAPS;
                left += history[0][position] * LOW_PASS[tap];
                right += history[1][position] * LOW_PASS[tap];
            }
            int filteredLeft = filter(left, 0), filteredRight = filter(right, 1);
            enqueue(filteredLeft, filteredRight, receivedAt);
            if (observer != null) {
                observer.resampled(left, right);
                observer.dcFiltered(filteredLeft, filteredRight);
            }
        }
    }

    private void enqueue(int left, int right, long receivedAt) {
        if (count == CAPACITY) skip(1);
        int write = (read + count) % CAPACITY;
        ring[2 * write] = left;
        ring[2 * write + 1] = right;
        arrival[write] = receivedAt;
        count++;
    }

    private void skip(int pairs) {
        read = (read + pairs) % CAPACITY;
        count -= pairs;
        dropped += pairs;
    }

    private void expire(long maximumAgeNs) {
        long threshold = now.getAsLong() - maximumAgeNs;
        while (count > 0 && arrival[read] < threshold) skip(1);
    }

    private int filter(double input, int channel) {
        filtered[channel] = ALPHA * (filtered[channel] + input - previous[channel]);
        previous[channel] = input;
        return (int)filtered[channel];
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
        expire(MAX_AGE_NS);
        if (count > HIGH_WATER_PAIRS) skip(count - HIGH_WATER_PAIRS);
        if (count < PcmPlayback.PAIRS_PER_PACKET) needsPrime = true;
        if (count > 0 && (idle || count >= PRIME_PAIRS || now.getAsLong() - arrival[read] >= PRIME_WAIT_NS))
            needsPrime = false;
        readFrame(output, needsPrime ? 0 : count);
    }

    private void readFrame(short[] output, int readyPairs) {
        if (output == null || output.length != PcmPlayback.PAIRS_PER_PACKET * 2)
            throw new IllegalArgumentException("Expected one complete stereo USB frame.");
        int pairs = output.length / 2;
        int available = closed ? 0 : Math.min(readyPairs, pairs);
        for (int pair = 0; pair < available; pair++) {
            pending[2 * pair] = ring[2 * read];
            pending[2 * pair + 1] = ring[2 * read + 1];
            read = (read + 1) % CAPACITY;
        }
        count -= available;
        java.util.Arrays.fill(pending, available * 2, pending.length, 0);
        if (idle || closed) idlePairs += pairs - available;
        else underruns += pairs - available;

        // Calculate nominal safety gain independently for each grip across this packet.
        // The volume slider attenuates the result and cannot change the limiter's history.
        updateLevelEnvelope(available);
        calculateGains(available);
        double strengthGain = strength / 100.0;
        double leftGain = strengthGain * (leftStrength / 100.0);
        double rightGain = strengthGain * (rightStrength / 100.0);
        for (int i = 0; i < output.length; i += 2) {
            short left = (short)(pending[i] * sustainedGain[0]);
            short right = (short)(pending[i + 1] * sustainedGain[1]);
            output[i] = (short)(left * leftGain);
            output[i + 1] = (short)(right * rightGain);
            account(left, 0);
            account(right, 1);
            if (observer != null) observer.limited(pending[i] * leftGain, pending[i + 1] * rightGain,
                    pending[i] * peakGain[0] * leftGain, pending[i + 1] * peakGain[1] * rightGain,
                    output[i], output[i + 1]);
            energyPosition = (energyPosition + 1) % WINDOW;
        }
    }

    private void updateLevelEnvelope(int pairs) {
        if (pairs == 0) {
            levelEnvelope[0] *= LEVEL_RELEASE;
            levelEnvelope[1] *= LEVEL_RELEASE;
            return;
        }
        // Reserve energy for the rest of the effect before using the hard rolling cap.
        // Measure both grips through the next queued 10 ms and release the gain gradually.
        int ahead = Math.min(count, LEVEL_LOOKAHEAD_PAIRS - pairs);
        double left = 0, right = 0;
        for (int pair = 0; pair < pairs; pair++) {
            left += (double)pending[2 * pair] * pending[2 * pair];
            right += (double)pending[2 * pair + 1] * pending[2 * pair + 1];
        }
        for (int pair = 0; pair < ahead; pair++) {
            int index = 2 * ((read + pair) % CAPACITY);
            left += (double)ring[index] * ring[index];
            right += (double)ring[index + 1] * ring[index + 1];
        }
        levelEnvelope[0] = Math.max(Math.sqrt(left / (pairs + ahead)), levelEnvelope[0] * LEVEL_RELEASE);
        levelEnvelope[1] = Math.max(Math.sqrt(right / (pairs + ahead)), levelEnvelope[1] * LEVEL_RELEASE);
    }

    private void calculateGains(int pairs) {
        double budget = (double) PcmClip.RMS_LIMIT * PcmClip.RMS_LIMIT * WINDOW;
        for (int channel = 0; channel < 2; channel++) {
            int peak = 0;
            for (int pair = 0; pair < pairs; pair++)
                peak = Math.max(peak, Math.abs(pending[2 * pair + channel]));
            double gain = peak > peakLimit ? (double)peakLimit / peak : 1;
            peakGain[channel] = gain;
            // Distribute the budget across the effect before enforcing every exact RMS boundary.
            double used = sums[channel] / budget;
            double blend = Math.max(0, Math.min(1, (used - 0.25) / 0.40));
            if (levelEnvelope[channel] * gain > LEVEL_TARGET)
                gain = gain * (1 - blend) + (LEVEL_TARGET / levelEnvelope[channel]) * blend;
            double prior = sums[channel];
            double incoming = 0;
            for (int pair = 0; pair < pairs; pair++) {
                int sample = pending[2 * pair + channel];
                prior -= energy[channel][(energyPosition + pair) % WINDOW];
                incoming += (double)sample * sample;
                if (incoming != 0) gain = Math.min(gain, Math.sqrt(Math.max(0, budget - prior) / incoming));
            }
            sustainedGain[channel] = gain;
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
        phase = 0;
        historyPosition = 0;
        for (double[] channel : history) java.util.Arrays.fill(channel, 0);
        java.util.Arrays.fill(previous, 0);
        java.util.Arrays.fill(filtered, 0);
    }

    public synchronized void markIdle() {
        expire(MAX_AGE_NS);
        resetFilter();
        idle = true;
    }

    /** Keep valid queued PCM around brief gaps. Preserve the duration of missing network frames. */
    public synchronized void concealGap(long packets) {
        if (closed || packets <= 0) return;
        expire(MAX_AGE_NS);
        resetFilter();
        if (packets > MAX_CONCEALED_PACKETS) {
            discard();
            return;
        }
        long receivedAt = now.getAsLong();
        int pairs = (int)packets * NETWORK_PACKET_PAIRS;
        for (int i = 0; i < pairs; i++) enqueue(0, 0, receivedAt);
        concealedPairs += pairs;
    }

    synchronized void recoverTiming(short[] silence) {
        timingRecoveries++;
        expire(20_000_000);
        needsPrime = count < PRIME_PAIRS;
        readFrame(silence, 0);
    }

    public synchronized int bufferedPairs() { return count; }
    public synchronized long droppedPairs() { return dropped; }
    public synchronized long underrunPairs() { return underruns; }
    public synchronized long idlePairs() { return idlePairs; }
    public synchronized long timingRecoveries() { return timingRecoveries; }
    public synchronized long concealedPairs() { return concealedPairs; }

    private static double[] lowPass() {
        double[] coefficients = new double[TAPS];
        double sum = 0;
        double cutoff = 5000.0 / 48000;
        for (int i = 0; i < TAPS; i++) {
            int distance = i - (TAPS - 1) / 2;
            double sinc = distance == 0 ? 2 * cutoff :
                    Math.sin(2 * Math.PI * cutoff * distance) / (Math.PI * distance);
            coefficients[i] = sinc * (0.54 - 0.46 * Math.cos(2 * Math.PI * i / (TAPS - 1)));
            sum += coefficients[i];
        }
        for (int i = 0; i < TAPS; i++) coefficients[i] /= sum;
        return coefficients;
    }
}
