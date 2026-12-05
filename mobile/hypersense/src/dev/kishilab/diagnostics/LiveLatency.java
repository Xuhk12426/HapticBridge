package dev.kishilab.diagnostics;

import java.io.DataInputStream;
import java.io.DataOutputStream;
import java.io.IOException;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.Locale;
import java.util.concurrent.locks.ReentrantLock;

/** Session-scoped latency samples; time is monotonic nanoseconds. */
public final class LiveLatency {
    public static final String PROTOCOL = "hb-latency-1";
    public static final int INPUT = 1, HAPTIC = 2, DATA = 4, FIELDS = 26, BYTES = FIELDS * 8;
    public static final LiveLatency INSTANCE = new LiveLatency();
    public volatile int selected, remote, overlaySelected, gameplayOverlaySelected;
    public volatile long session;
    public volatile boolean connected, inputAvailable, peerSupported;
    public volatile String profile = "";
    public volatile int profileId;
    public volatile long coalesced, missing, late, underruns, discarded, buffered;
    private volatile Clock clock;
    private volatile Receipt receipt;
    private long lastSampled;
    private volatile Probe probe;
    private static final class Probe {
        final long windows, android;
        Probe(long windows, long android) { this.windows = windows; this.android = android; }
    }
    private final ReentrantLock lock = new ReentrantLock();
    private static final int PER_STAGE = 128;
    private final LinkedHashMap<String, StageWindow> rows = new LinkedHashMap<>();
    private volatile long resetAt = Long.MIN_VALUE;
    private long collected;
    public static final long EVENT_TIMESTAMP_UNCERTAINTY = 1_000_000L;
    private boolean resetPending;
    private long windowsResetCutoff = Long.MAX_VALUE;

    private static final class Row {
        final String stage;
        final long id, duration, error, loggedAt;
        Row(String stage, long id, long duration, long error) {
            this.stage = stage; this.id = id; this.duration = duration; this.error = error; loggedAt = System.nanoTime();
        }
    }

    // Keep raw export rows separate from the statistics of all accepted samples.
    private static final class StageWindow {
        final ArrayDeque<Row> retained = new ArrayDeque<>(PER_STAGE);
        private final int[] bins = new int[1490];
        long count, min = Long.MAX_VALUE, max, uncertainty, latest;
        double sum;

        void add(Row row) {
            if (retained.size() == PER_STAGE) retained.removeFirst();
            retained.addLast(row);
            long ns = row.duration;
            int bin = ns < 128_000_000 ? (int)(ns / 250_000) :
                    ns < 512_000_000 ? 512 + (int)((ns - 128_000_000) / 1_000_000) :
                    896 + (int)((ns - 512_000_000) / 16_000_000);
            bins[bin]++;
            count++;
            sum += ns;
            latest = ns;
            min = Math.min(min, ns);
            max = Math.max(max, ns);
            uncertainty = Math.max(uncertainty, row.error);
        }

        long percentile(double quantile) {
            long rank = (long)Math.ceil(quantile * count);
            for (int i = 0; i < bins.length; i++) {
                rank -= bins[i];
                if (rank > 0) continue;
                long center = i < 512 ? i * 250_000L + 125_000 :
                        i < 896 ? 128_000_000 + (i - 512) * 1_000_000L + 500_000 :
                        512_000_000 + (i - 896) * 16_000_000L + 8_000_000;
                return Math.max(min, Math.min(max, center));
            }
            return max;
        }
    }

    public void begin(boolean input, boolean supported) {
        lock.lock();
        try {
            remote = 0;
            session = 0;
            clock = null;
            receipt = null;
            lastSampled = 0;
            probe = null;
            coalesced = missing = late = underruns = discarded = buffered = 0;
            rows.clear();
            resetAt = System.nanoTime();
            collected = 0;
            resetPending = false;
            inputAvailable = input;
            peerSupported = supported;
            connected = true;
        } finally { lock.unlock(); }
    }

    public void end() {
        connected = false;
        remote = 0;
    }

    public boolean enabled(int path) {
        return connected && peerSupported && ((selected | overlaySelected | gameplayOverlaySelected | remote) & path) != 0;
    }

    public void reset() {
        lock.lock();
        try {
            resetAt = System.nanoTime();
            resetPending = true;
            windowsResetCutoff = Long.MAX_VALUE;
            rows.clear();
            collected = 0;
            receipt = null;
        }
        finally { lock.unlock(); }
    }

    public void add(String stage, long id, long nanos, long error) {
        add(stage, id, nanos, error, System.nanoTime());
    }

    public void add(String stage, long id, long nanos, long error, long origin) {
        add(stage, id, nanos, error, origin, 0, false);
    }

    private void add(String stage, long id, long nanos, long error, long origin, long windowsOrigin, boolean fromWindows) {
        if (nanos < 0 || nanos > 10_000_000_000L || error < 0 || error > 10_000_000_000L || !lock.tryLock()) return;
        try {
            if (origin < resetAt) return;
            Clock barrier = clock;
            if (fromWindows && resetPending) {
                if (windowsResetCutoff == Long.MAX_VALUE && barrier != null && barrier.androidAt >= resetAt)
                    windowsResetCutoff = barrier.windowsAt;
                if (windowsOrigin < windowsResetCutoff) return;
            }
            rows.computeIfAbsent(stage, key -> new StageWindow()).add(new Row(stage, id, nanos, error));
            collected++;
        } finally { lock.unlock(); }
    }

    public void synchronize(DataInputStream input, DataOutputStream output) throws IOException {
        Clock best = null;
        for (int i = 0; i < 4; i++) {
            session = input.readLong();
            long wSend = input.readLong(), aReceive = System.nanoTime();
            long aSend = System.nanoTime();
            output.writeLong(aReceive);
            output.writeLong(aSend);
            output.flush();
            long wReceive = input.readLong();
            Clock sample = Clock.sample(wSend, aReceive, aSend, wReceive);
            if (sample != null && (best == null || sample.half < best.half)) best = sample;
        }
        clock = best;
    }

    public static final class Clock {
        public final long offset, half, windowsAt, androidAt;
        private Clock(long offset, long half, long windowsAt, long androidAt) {
            this.offset = offset; this.half = half; this.windowsAt = windowsAt; this.androidAt = androidAt;
        }
        public static Clock sample(long wSend, long aReceive, long aSend, long wReceive) {
            long width = (wReceive - wSend) - (aSend - aReceive);
            if (wReceive < wSend || aSend < aReceive || width < 0 || wReceive - wSend > 2_000_000_000L)
                return null;
            return new Clock(aSend - wReceive + width / 2, (width + 1) / 2, wReceive, aReceive);
        }
        public long error(long windowsTime) {
            long age = Math.abs(windowsTime - windowsAt);
            return age > 60_000_000_000L ? -1 : half + age / 2000 + 100;
        }
    }

    public static final class Mark {
        public final long sequence, source, capture, queued, sent, received;
        public final boolean controlled;
        public long decoded;
        public Mark(long sequence, long source, long capture, long queued, long sent, long received, boolean controlled) {
            this.sequence = sequence; this.source = source; this.capture = capture; this.queued = queued;
            this.sent = sent; this.received = received; this.controlled = controlled;
        }
    }

    public static final class Receipt {
        public final long schedulingLate, firstSequence, lastSequence, receive, decoded, dequeue, processed, submit, complete, source, send, capture, queued;
        public final boolean controlled;
        public Receipt(Mark first, Mark last, int firstIndex, long dequeue, long processed, long submit, long complete, long schedulingLate) {
            this.schedulingLate = schedulingLate;
            firstSequence = first.sequence; lastSequence = last.sequence; receive = first.received; decoded = first.decoded;
            this.dequeue = dequeue; this.processed = processed; this.submit = submit; this.complete = complete;
            source = first.source == 0 ? 0 : first.source + firstIndex * 1_000_000_000L / 48000;
            send = first.sent; capture = first.capture; queued = first.queued; controlled = first.controlled;
        }
    }

    public void completed(Receipt sample) {
        if (!enabled(HAPTIC) || sample.receive < resetAt || sample.complete - lastSampled < 10_000_000L) return;
        lastSampled = sample.complete;
        receipt = sample;
        String prefix = sample.controlled ? "Cue " : "Haptic ";
        long id = sample.firstSequence;
        long windowsOrigin = sample.source == 0 ? sample.capture : Math.min(sample.source, sample.capture);
        // The selected output pair can come from a later part of the input frame.
        // Capture timing is anchored to the first input pair, while the total uses its sample index.
        if (sample.source != 0) add(prefix + "sample age at frame assembly", id, sample.queued - sample.source, 0, sample.receive, windowsOrigin, true);
        add(prefix + "capture/PCM assembly", id, sample.queued - sample.capture, 0, sample.receive, windowsOrigin, true);
        add(prefix + "Windows queue", id, sample.send - sample.queued, 0, sample.receive, windowsOrigin, true);
        add(prefix + "Android decode/resample", id, sample.decoded - sample.receive, 0, sample.receive, windowsOrigin, true);
        add(prefix + "Android PCM residence", id, sample.dequeue - sample.decoded, 0, sample.receive, windowsOrigin, true);
        add(prefix + "Android limiter and dequeue", id, sample.processed - sample.dequeue, 0, sample.receive, windowsOrigin, true);
        add(prefix + "USB scheduler wake lateness", id, sample.schedulingLate, 0, sample.receive, windowsOrigin, true);
        add(prefix + "USB packet encoding", id, sample.submit - sample.processed, 0, sample.receive, windowsOrigin, true);
        add(prefix + "USB transfer", id, sample.complete - sample.submit, 0, sample.receive, windowsOrigin, true);
        Clock sync = clock;
        if (sync != null) {
            estimate(prefix + "TCP/TLS delivery", id, sample.receive, sample.send, sync, sample.receive, windowsOrigin);
            estimate(prefix + (sample.source == 0 ? "callback to USB completion" : "sample to USB completion"),
                    id, sample.complete, sample.source != 0 ? sample.source : sample.capture, sync, sample.receive, windowsOrigin);
        }
    }

    private void estimate(String stage, long id, long androidTime, long windowsTime, Clock sync, long origin, long windowsOrigin) {
        long error = sync.error(windowsTime);
        long value = androidTime - windowsTime - sync.offset;
        if (error < 0 || value < -error) return;
        long high = value + error;
        add(stage, id, value >= error ? value : high / 2,
                value >= error ? error : (high + 1) / 2, origin, windowsOrigin, true);
    }

    private void addEstimate(String stage, long id, long value, long error, long origin) {
        if (error < 0 || value < -error) return;
        long high = value + error;
        add(stage, id, value >= error ? value : high / 2, value >= error ? error : (high + 1) / 2, origin);
    }

    public void updateClock(java.nio.ByteBuffer data, long received) {
        long key = data.getLong(13 * 8);
        if (key != 0) probe = new Probe(key, received);
        long send = data.getLong(14 * 8);
        if (send != 0) {
            Clock next = Clock.sample(send, data.getLong(15 * 8), data.getLong(16 * 8), data.getLong(17 * 8));
            if (next != null) clock = next;
            Probe pending = probe;
            if (pending != null && pending.windows == send) probe = null;
        }
    }

    public void inputEcho(java.nio.ByteBuffer data) {
        long key = data.getLong(5 * 8);
        if (key <= 0 || !enabled(INPUT)) return;
        long id = key - 1;
        long receive = data.getLong(6 * 8), decoded = data.getLong(7 * 8);
        long queued = data.getLong(8 * 8), dequeued = data.getLong(9 * 8);
        long submit = data.getLong(10 * 8), complete = data.getLong(11 * 8);
        long callback = data.getLong(12 * 8);
        if (callback == 0) return;
        long eventAge = data.getLong(19 * 8) - 1;
        boolean hasEvent = eventAge >= 0 && eventAge <= 10_000_000_000L;
        long origin = hasEvent ? callback - eventAge - EVENT_TIMESTAMP_UNCERTAINTY : callback;
        add("Windows validation/decode", id, decoded - receive, 0, origin);
        add("Windows publish / queue-in", id, queued - decoded, 0, origin);
        add("Windows VIIPER queue", id, dequeued - queued, 0, origin);
        add("VIIPER report encoding", id, submit - dequeued, 0, origin);
        add("VIIPER stream submission", id, complete - submit, 0, origin);
        Clock sync = clock;
        if (sync != null) {
            long error = sync.error(complete);
            long wSent = data.getLong(18 * 8);
            if (wSent != 0) {
                long delivery = receive + sync.offset - wSent;
                long deliveryError = sync.error(receive);
                addEstimate("Input TCP/TLS delivery", id, delivery, deliveryError, origin);
            }
            long value = complete + sync.offset - callback;
            addEstimate("Android callback to VIIPER completion", id, value, error, origin);
            if (hasEvent)
                addEstimate("Android event to VIIPER completion", id, value + eventAge, error < 0 ? error : error + EVENT_TIMESTAMP_UNCERTAINTY, origin);
        }
    }

    public void append(java.nio.ByteBuffer frame, boolean withInput,
            long eventAge, long callback, long enqueue, long dequeue, long send) {
        Receipt sample = enabled(HAPTIC) ? receipt : null;
        int flags = selected | overlaySelected | gameplayOverlaySelected | (profileId << 3);
        Probe ping = probe;
        boolean hasData = withInput || sample != null || ping != null;
        frame.put((byte)(flags | (hasData ? DATA : 0)));
        if (!hasData) return;
        frame.putLong(eventAge).putLong(callback).putLong(enqueue).putLong(dequeue).putLong(send);
        if (sample != null) {
            frame.putLong(sample.firstSequence + 1).putLong(sample.lastSequence)
                .putLong(sample.source).putLong(sample.capture).putLong(sample.queued).putLong(sample.send)
                .putLong(sample.receive).putLong(sample.decoded).putLong(sample.dequeue).putLong(sample.processed)
                .putLong(sample.submit).putLong(sample.complete).putLong(sample.controlled ? 1 : 0);
        } else for (int i = 5; i < 18; i++) frame.putLong(0);
        frame.putLong(missing + late).putLong(underruns);
        frame.putLong(ping == null ? 0 : ping.windows).putLong(ping == null ? 0 : ping.android)
            .putLong(ping == null ? 0 : System.nanoTime()).putLong(coalesced);
        frame.putLong(sample == null ? 0 : sample.schedulingLate).putLong(buffered);
    }

    public Receipt latest() { return receipt; }

    private ArrayList<Row> snapshotLocked() {
        ArrayList<Row> snapshot = new ArrayList<>();
        for (StageWindow stage : rows.values()) snapshot.addAll(stage.retained);
        return snapshot;
    }

    public String headlines(boolean expanded) { return headlines(expanded, 0); }

    public String headlines(boolean expanded, long since) {
        if (!connected) return "Input — inactive · Haptics — inactive";
        if (!peerSupported) return "Input — unavailable · Haptics — unavailable";
        ArrayList<Row> samples;
        lock.lock();
        try { samples = snapshotLocked(); }
        finally { lock.unlock(); }
        if (since != 0) samples.removeIf(row -> row.loggedAt < since);
        String input = inputAvailable ? headline(samples, "Input", "Android event to VIIPER completion", expanded) :
                "Input — inactive";
        if (inputAvailable && lacksRecentSamples(input)) {
            String callback = headline(samples, "Input (callback)", "Android callback to VIIPER completion", expanded);
            if (!callback.endsWith("waiting for samples")) input = callback;
        }
        String output = headline(samples, "Haptics", "Haptic sample to USB completion", expanded);
        if (lacksRecentSamples(output)) {
            String callback = headline(samples, "Haptics (callback)", "Haptic callback to USB completion", expanded);
            if (!callback.endsWith("waiting for samples")) output = callback;
        }
        if (lacksRecentSamples(output)) {
            String cue = headline(samples, "Haptics (cue)", "Cue callback to USB completion", expanded);
            if (!cue.endsWith("waiting for samples")) output = cue;
        }
        String result = input + "\n" + output;
        if (expanded) {
            result += "\n" + headline(samples, "Android event delivery", "Android event to callback", false)
                    + " · " + headline(samples, "Input delivery", "Input TCP/TLS delivery", false)
                    + "\n" + headline(samples, "PCM residence", "Haptic Android PCM residence", false)
                    + " · " + headline(samples, "USB transfer", "Haptic USB transfer", false);
        }
        return result;
    }

    private static boolean lacksRecentSamples(String headline) {
        return headline.endsWith("waiting for samples") || headline.endsWith("stale");
    }

    private static String headline(ArrayList<Row> rows, String title, String stage, boolean expanded) {
        ArrayList<Long> times = new ArrayList<>();
        long now = System.nanoTime(), newest = 0, latest = 0, margin = 0;
        for (Row row : rows) if (row.stage.equals(stage)) {
            newest = row.loggedAt;
            if (now - newest > 5_000_000_000L) continue;
            latest = row.duration;
            margin = Math.max(margin, row.error);
            times.add(row.duration);
        }
        int n = times.size();
        if (n == 0) return title + (newest == 0 ? " — waiting for samples" : " — stale");
        if (n < 3) return title + " — insufficient samples";
        Collections.sort(times);
        String bound = margin == 0 ? "" : String.format(Locale.ROOT, " ±%.1f", margin / 1e6);
        String value = String.format(Locale.ROOT, "%s %.1f%s ms", title, times.get((n - 1) / 2) / 1e6, bound);
        return expanded ? value + String.format(Locale.ROOT, " · P95 %.1f · latest %.1f ms",
                times.get((int)Math.ceil(n * .95) - 1) / 1e6, latest / 1e6) : value;
    }

    public String summary(boolean export) {
        ArrayList<Row> snapshot;
        long totalCollected;
        int retained = 0;
        boolean waitingForReset;
        LinkedHashMap<String, double[]> statistics = new LinkedHashMap<>();
        lock.lock();
        try {
            snapshot = export ? snapshotLocked() : null;
            totalCollected = collected;
            Clock barrier = clock;
            waitingForReset = resetPending && windowsResetCutoff == Long.MAX_VALUE &&
                    (barrier == null || barrier.androidAt < resetAt);
            for (java.util.Map.Entry<String, StageWindow> entry : rows.entrySet()) {
                StageWindow stage = entry.getValue();
                retained += stage.retained.size();
                statistics.put(entry.getKey(), new double[]{
                        stage.latest, stage.sum / stage.count, stage.min, stage.max,
                        stage.percentile(.50), stage.percentile(.95), stage.percentile(.99),
                        stage.uncertainty, stage.count});
            }
        } finally { lock.unlock(); }
        StringBuilder out = new StringBuilder(!connected ? "No active wireless session." : !peerSupported ?
                "Windows does not support latency telemetry." : inputAvailable ?
                "Standalone input and haptics." : "Haptics only. No input path.");
        out.append("\nSession ").append(session).append(" · ").append(profile)
                .append("\n± indicates timing uncertainty. USB completion does not measure actuator movement.");
        out.append("\nCoalesced input ").append(coalesced).append(" · missing/late PCM ").append(missing)
                .append('/').append(late).append(" · queued PCM pairs ").append(buffered)
                .append(" · discarded ").append(discarded).append(" · underruns ").append(underruns);
        out.append(selected != 0 ? "\nLocal measurement requested." :
                (overlaySelected | gameplayOverlaySelected) != 0 ? "\nThe controller overlay is requesting measurements." :
                remote != 0 && connected ? "\nPeer measurement requested." : "\nMeasurement stopped.");
        Clock sync = clock;
        if (connected && peerSupported && (sync == null || sync.error(System.nanoTime() - sync.offset) < 0))
            out.append("\nOne-way estimates need a fresh clock exchange.");
        if (waitingForReset && enabled(HAPTIC))
            out.append("\nWaiting for a post-reset clock exchange before accepting Windows haptic samples.");
        if (export) {
            out.append("\nExport UTC epoch ms ").append(System.currentTimeMillis());
            Receipt latest = receipt;
            if (latest != null) out.append("\nLast acknowledged USB source frames ")
                    .append(latest.firstSequence).append("–").append(latest.lastSequence);
        }
        out.append("\nStage rows collected ").append(totalCollected).append(" \u00b7 retained ").append(retained)
                .append(" \u00b7 evicted ").append(totalCollected - retained);
        out.append("\nStatistics use all accepted observations per stage since reset. Raw rows retain the newest 128 per stage.")
                .append(" Percentile bins are 0.25 ms below 128 ms, 1 ms below 512 ms, and 16 ms above.")
                .append(" Sampling and contention can omit observations.");
        if (retained == 0) out.append("\nWaiting for measured input or haptic data.");
        statistics.forEach((stage, stats) -> {
            out.append(String.format(Locale.ROOT,
                    "\n%s \u00b7 n=%d\nLatest %.2f \u00b7 avg %.2f \u00b7 min/max %.2f/%.2f\nP50/P95/P99 %.2f/%.2f/%.2f ms",
                    stage, (long)stats[8], stats[0] / 1e6, stats[1] / 1e6, stats[2] / 1e6, stats[3] / 1e6,
                    stats[4] / 1e6, stats[5] / 1e6, stats[6] / 1e6));
            if (stats[7] > 0) out.append(String.format(Locale.ROOT, " \u00b7 max timing uncertainty %.2f ms", stats[7] / 1e6));
            if (stats[8] < 1000) out.append(" \u00b7 limited samples for P99");
        });
        if (export) {
            out.append("\nstage,correlation_id,duration_ns,uncertainty_ns,logged_at_monotonic_ns");
            for (Row row : snapshot) out.append('\n').append(row.stage).append(',').append(row.id).append(',')
                    .append(row.duration).append(',').append(row.error).append(',').append(row.loggedAt);
        }
        return out.toString();
    }
}
