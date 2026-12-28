package dev.hapticbridge.mobile;

import dev.kishilab.diagnostics.PcmClip;
import dev.kishilab.diagnostics.PcmPlayback;
import java.io.IOException;
import java.util.Objects;
import java.util.concurrent.Executor;
import java.util.concurrent.RejectedExecutionException;
import java.util.function.LongSupplier;
import java.util.function.ToIntFunction;

/** Owns one USB operation and one finite, single-use PCM buffer. */
public final class PlaybackSession<D> implements AutoCloseable {
    public enum Permission { NONE, REQUIRED, REQUESTING, DENIED, GRANTED }
    public enum Connection { DETACHED, DISCONNECTED, INITIALIZING, READY, FAILED }
    public enum Playback { IDLE, BUFFERED, STARTING, PLAYING, STOPPING }

    interface Backend<D> {
        void run(D device, PcmClip clip, int packetRate, PcmPlayback.Stop stop, Events events) throws IOException;
    }

    interface Events {
        void initialized();
        void progress(int packets, long firstNs, long lastNs);
        void transferFailed();
        void finished(PcmPlayback.Result result);
    }

    public static final class Status {
        public final Permission permission;
        public final Connection connection;
        public final Playback playback;
        public final int bufferedPairs;
        public final int playbackPairsRemaining;
        public final int completedPackets;
        public final int encodedPeakLeft, encodedPeakRight;
        public final long packetsPerSecond;
        public final long deliveredPairsPerSecond;
        public final int transferFailures;
        public final int strength;
        public final boolean busy, completedSuccessfully;
        public final String error;

        private Status(Permission permission, Connection connection, Playback playback, int bufferedPairs,
                int remainingPairs, int completedPackets, int encodedPeakLeft, int encodedPeakRight,
                long packetsPerSecond, int pairsPerPacket, int transferFailures,
                int strength, boolean busy, boolean completedSuccessfully, String error) {
            this.permission = permission;
            this.connection = connection;
            this.playback = playback;
            this.bufferedPairs = bufferedPairs;
            this.playbackPairsRemaining = remainingPairs;
            this.completedPackets = completedPackets;
            this.encodedPeakLeft = encodedPeakLeft;
            this.encodedPeakRight = encodedPeakRight;
            this.packetsPerSecond = packetsPerSecond;
            this.deliveredPairsPerSecond = packetsPerSecond * pairsPerPacket;
            this.transferFailures = transferFailures;
            this.strength = strength;
            this.busy = busy;
            this.completedSuccessfully=completedSuccessfully;
            this.error = error;
        }
    }

    private final Executor worker;
    private final Backend<D> backend;
    private final LongSupplier clock;
    private final int packetRate;
    private final ToIntFunction<D> pairsPerPacket;
    private D device;
    private Permission permission = Permission.NONE;
    private Connection connection = Connection.DETACHED;
    private boolean foreground;
    private boolean closed;
    private long sourceRevision;
    private PcmClip queued;
    private Run active;
    private int strength = 100;
    private int completedPackets;
    private int encodedPeakLeft, encodedPeakRight;
    private long packetsPerSecond;
    private int transferFailures;
    private String error;
    private boolean completedSuccessfully;

    PlaybackSession(Executor worker, Backend<D> backend, LongSupplier clock, int packetRate) {
        this(worker, backend, clock, packetRate, device -> PcmPlayback.PAIRS_PER_PACKET);
    }

    PlaybackSession(Executor worker, Backend<D> backend, LongSupplier clock, int packetRate,
            ToIntFunction<D> pairsPerPacket) {
        this.worker = worker;
        this.pairsPerPacket = pairsPerPacket;
        this.backend = backend;
        this.clock = clock;
        this.packetRate = packetRate;
    }

    synchronized void observeDevice(D current, boolean permitted) {
        if (closed) return;
        if (!Objects.equals(device, current)) {
            invalidate();
            device = current;
            permission = current == null ? Permission.NONE : Permission.REQUIRED;
            connection = current == null ? Connection.DETACHED : Connection.DISCONNECTED;
            error = null;
        }
        if (current == null) return;
        if (permitted) {
            permission = Permission.GRANTED;
        } else if (permission == Permission.GRANTED) {
            invalidate();
            permission = Permission.REQUIRED;
            connection = Connection.DISCONNECTED;
            error = "USB permission was lost.";
        }
    }

    synchronized boolean requestPermission() {
        if (closed || !foreground || device == null || permission == Permission.GRANTED ||
                permission == Permission.REQUESTING) return false;
        permission = Permission.REQUESTING;
        error = null;
        return true;
    }

    synchronized void permissionResult(D requested, boolean granted, String failure) {
        if (closed || requested == null || !requested.equals(device) || permission != Permission.REQUESTING) return;
        permission = granted ? Permission.GRANTED : Permission.DENIED;
        error = granted ? null : failure;
    }

    synchronized void setForeground(boolean visible) {
        if (closed || foreground == visible) return;
        foreground = visible;
        if (!visible) {
            if (active != null && device != null) connection = Connection.DISCONNECTED;
            invalidate();
        }
    }

    public synchronized boolean connect() {
        if (closed || !foreground || permission != Permission.GRANTED || active != null) return false;
        if (connection == Connection.READY) return true;
        return launch(null);
    }

    public synchronized void disconnect() {
        invalidate();
        connection = device == null ? Connection.DETACHED : Connection.DISCONNECTED;
        error = null;
    }

    /** Acquire a single-use ticket before preparing a clip, including on a different thread. */
    public synchronized long beginSubmission() {
        if (closed || !foreground || connection != Connection.READY || active != null) return 0;
        queued = null;
        error = null;
        completedSuccessfully=false;
        return ++sourceRevision;
    }

    public synchronized boolean submit(long ticket, PcmClip clip) {
        Objects.requireNonNull(clip, "clip");
        if (!accepts(ticket)) return false;
        queued = clip;
        sourceRevision++;
        return true;
    }

    public synchronized void reject(long ticket, String message) {
        if (!accepts(ticket)) return;
        ++sourceRevision;
        error = message;
    }

    private boolean accepts(long ticket) {
        return ticket != 0 && ticket == sourceRevision && foreground && connection == Connection.READY;
    }

    public synchronized boolean start() {
        if (closed || !foreground || active != null || connection != Connection.READY) return false;
        if (queued == null) {
            error = "No PCM is buffered. Select a test or import a WAV.";
            return false;
        }
        PcmClip clip = queued;
        queued = null;
        sourceRevision++;
        return launch(clip);
    }

    public synchronized void stop() {
        invalidate();
        error = null;
    }

    public synchronized void setStrength(int percent) {
        if (percent < 0 || percent > 100) throw new IllegalArgumentException("Strength must be 0–100%.");
        strength = percent;
    }

    public synchronized Status status() {
        Playback playback = queued == null ? Playback.IDLE : Playback.BUFFERED;
        int remainingPairs = 0;
        if (active != null && active.clip != null) {
            if (active.stop.requestedAt() >= 0) {
                playback = Playback.STOPPING;
            } else {
                playback = active.initialized ? Playback.PLAYING : Playback.STARTING;
                remainingPairs = Math.max(0, active.clip.pairCount() -
                        completedPackets * pairsPerPacket.applyAsInt(active.target));
            }
        }
        return new Status(permission, connection, playback, queued == null ? 0 : queued.pairCount(),
                remainingPairs, completedPackets, encodedPeakLeft, encodedPeakRight, packetsPerSecond, pairsPerPacket.applyAsInt(device),
                transferFailures, strength, active != null, completedSuccessfully, error);
    }

    @Override public synchronized void close() {
        if (closed) return;
        disconnect();
        closed = true;
        device = null;
        permission = Permission.NONE;
        connection = Connection.DETACHED;
    }

    private void invalidate() {
        ++sourceRevision;
        queued = null;
        completedSuccessfully=false;
        if (active != null) active.stop.request(clock.getAsLong());
    }

    private boolean launch(PcmClip clip) {
        Run run = new Run(device, clip, strength);
        active = run;
        error = null;
        if (clip == null) {
            connection = Connection.INITIALIZING;
        } else {
            completedPackets = 0;
            encodedPeakLeft = encodedPeakRight = 0;
            packetsPerSecond = 0;
        }
        try {
            worker.execute(run);
            return true;
        } catch (RejectedExecutionException exception) {
            active = null;
            connection = Connection.FAILED;
            error = "Playback worker is unavailable.";
            return false;
        }
    }

    private final class Run implements Runnable, Events {
        final D target;
        final PcmClip clip;
        final int level;
        final PcmPlayback.Stop stop = new PcmPlayback.Stop();
        boolean initialized, finishedSuccessfully;

        Run(D target, PcmClip clip, int level) {
            this.target = target;
            this.clip = clip;
            this.level = level;
        }

        @Override public void run() {
            String failure = null;
            try {
                if (stop.requestedAt() < 0) {
                    backend.run(target, clip == null ? null : clip.atStrength(level), packetRate, stop, this);
                }
            } catch (IOException | RuntimeException exception) {
                failure = exception.getMessage();
                if (failure == null) failure = exception.getClass().getSimpleName();
            } finally {
                synchronized (PlaybackSession.this) {
                    if (stop.requestedAt() < 0) {
                        if (failure != null || !initialized) {
                            connection = Connection.FAILED;
                            error = failure != null ? failure : "The haptic renderer did not confirm initialization.";
                        } else {
                            connection = Connection.READY;
                        }
                    } else if (connection == Connection.INITIALIZING) {
                        connection = Connection.DISCONNECTED;
                    }
                    completedSuccessfully=clip!=null&&initialized&&finishedSuccessfully&&failure==null&&stop.requestedAt()<0;
                    active = null;
                }
            }
        }

        @Override public void initialized() {
            synchronized (PlaybackSession.this) {
                if (stop.requestedAt() < 0) initialized = true;
            }
        }

        @Override public void progress(int packets, long firstNs, long lastNs) {
            synchronized (PlaybackSession.this) {
                if (clip == null) return;
                completedPackets = packets;
                packetsPerSecond = packets > 1 && lastNs > firstNs
                        ? Math.round((packets - 1) * 1e9 / (lastNs - firstNs)) : 0;
            }
        }

        @Override public void transferFailed() {
            synchronized (PlaybackSession.this) {
                transferFailures++;
            }
        }

        @Override public void finished(PcmPlayback.Result result) {
            synchronized (PlaybackSession.this) {
                finishedSuccessfully=result!=null&&result.error==null&&result.startBytes>=0;
                encodedPeakLeft = result.encodedPeakLeft;
                encodedPeakRight = result.encodedPeakRight;
            }
        }
    }
}
