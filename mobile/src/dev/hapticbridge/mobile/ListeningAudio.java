package dev.hapticbridge.mobile;

import android.media.AudioAttributes;
import android.media.AudioFormat;
import android.media.AudioTrack;
import java.util.ArrayDeque;

/** Local listening queue with an independent AudioTrack worker. */
final class ListeningAudio implements AutoCloseable {
    static volatile boolean enabled;
    static volatile int volume = 70;
    static volatile String status = "Game audio off";
    private final ArrayDeque<byte[]> frames = new ArrayDeque<>();
    private Thread worker;
    private boolean closed;
    private long retryAfter;

    synchronized void offer(byte[] payload) {
        if (!enabled || closed) return;
        if (worker == null) {
            if (retryAfter != 0 && System.nanoTime() - retryAfter < 0) return;
            worker = new Thread(this::play, "hapticbridge-listening");
            worker.start();
        }
        if (frames.size() == 4) frames.removeFirst();
        frames.addLast(payload.clone());
        notifyAll();
    }

    private void play() {
        AudioTrack track = null;
        try {
            int min = AudioTrack.getMinBufferSize(48000, AudioFormat.CHANNEL_OUT_STEREO, AudioFormat.ENCODING_PCM_16BIT);
            if (min <= 0) throw new IllegalStateException("Android stereo output unavailable");
            track = new AudioTrack.Builder()
                    .setAudioAttributes(new AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_GAME)
                            .setContentType(AudioAttributes.CONTENT_TYPE_MUSIC).build())
                    .setAudioFormat(new AudioFormat.Builder().setSampleRate(48000)
                            .setChannelMask(AudioFormat.CHANNEL_OUT_STEREO).setEncoding(AudioFormat.ENCODING_PCM_16BIT).build())
                    .setBufferSizeInBytes(Math.max(3840, min)).setTransferMode(AudioTrack.MODE_STREAM).build();
            boolean playing = false;
            long lastWrite = 0;
            while (!Thread.currentThread().isInterrupted()) {
                byte[] frame;
                synchronized (this) {
                    if (closed) return;
                    if (!enabled) frames.clear();
                    frame = frames.pollFirst();
                    if (frame == null && enabled) {
                        wait(25);
                        if (closed) return;
                        frame = frames.pollFirst();
                    } else if (frame == null) wait(25);
                }
                if (frame == null || !enabled) {
                    if (playing && shouldFlush(enabled, System.nanoTime() - lastWrite)) {
                        track.pause();
                        track.flush();
                        playing = false;
                    }
                    if (!playing) status = enabled ? "Waiting for PC audio" : "Game audio off";
                    continue;
                }
                track.setVolume(volume / 100f);
                if (!playing) { track.play(); playing = true; }
                long deadline = System.nanoTime() + 25_000_000;
                int offset = 0;
                while (enabled && offset < frame.length && System.nanoTime() < deadline) {
                    int written = track.write(frame, offset, frame.length - offset, AudioTrack.WRITE_NON_BLOCKING);
                    if (written < 0) throw new IllegalStateException("Android audio output stopped");
                    if (written == 0) Thread.sleep(2);
                    else offset += written;
                }
                if (offset != frame.length) {
                    track.pause();
                    track.flush();
                    playing = false;
                    continue;
                }
                lastWrite = System.nanoTime();
                status = "PC audio playing";
            }
        } catch (InterruptedException interrupted) {
            Thread.currentThread().interrupt();
        } catch (RuntimeException error) {
            synchronized (this) {
                if (!closed) status = "PC audio output unavailable";
            }
        } finally {
            try { if (track != null) track.release(); }
            finally {
                synchronized (this) {
                    frames.clear();
                    retryAfter = System.nanoTime() + 1_000_000_000;
                    worker = null;
                }
            }
        }
    }

    static boolean shouldFlush(boolean enabled, long sinceWriteNs) {
        // The software queue normally empties between 5 ms packets. Let AudioTrack drain.
        return !enabled || sinceWriteNs >= 100_000_000;
    }

    static String playbackStatus() {
        if (!enabled) return "Game audio off";
        return status.equals("Game audio off") ? "Waiting for PC audio" : status;
    }

    @Override public void close() {
        Thread active;
        synchronized (this) {
            closed = true;
            frames.clear();
            active = worker;
            if (active != null) active.interrupt();
        }
        boolean interrupted = false;
        while (active != null && active.isAlive()) {
            try { active.join(); }
            catch (InterruptedException error) { interrupted = true; }
        }
        status = enabled ? "Waiting for PC audio" : "Game audio off";
        if (interrupted) Thread.currentThread().interrupt();
    }
}
