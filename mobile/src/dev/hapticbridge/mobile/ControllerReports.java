package dev.hapticbridge.mobile;

import java.io.DataOutputStream;
import java.io.IOException;
import java.io.OutputStream;
import java.util.ArrayDeque;

/** Complete state snapshots. Preserve digital transitions and coalesce pending analog movement. */
final class ControllerReports {
    static final class Contact {
        final int id, x, y;
        Contact(int id, int x, int y) { this.id = id; this.x = x; this.y = y; }
        void write(java.nio.ByteBuffer out) {
            out.putShort((short)x).putShort((short)y).put((byte)(128 | id));
        }
    }
    static final class State {
        final boolean attached;
        final int buttons, hat, lx, ly, rx, ry, lt, rt;
        final int special;
        final boolean physicalAttached;
        final Contact first, second;
        final short[] gyro, accel;

        State(boolean attached, int buttons, int hat, int lx, int ly, int rx, int ry, int lt, int rt) {
            this(attached, buttons, hat, lx, ly, rx, ry, lt, rt, 0, null, null, ZERO, ZERO, attached);
        }

        State(boolean attached, int buttons, int hat, int lx, int ly, int rx, int ry, int lt, int rt,
                int special, Contact first, Contact second, short[] gyro, short[] accel, boolean physicalAttached) {
            this.attached = attached;
            this.buttons = buttons;
            this.hat = hat;
            this.lx = lx;
            this.ly = ly;
            this.rx = rx;
            this.ry = ry;
            this.lt = lt;
            this.rt = rt;
            this.special = special;
            this.first = first;
            this.second = second;
            this.gyro = gyro;
            this.accel = accel;
            this.physicalAttached = physicalAttached;
        }

        boolean sameDigital(State other) {
            return attached == other.attached && buttons == other.buttons && hat == other.hat &&
                    physicalAttached == other.physicalAttached && special == other.special &&
                    id(first) == id(other.first) && id(second) == id(other.second);
        }

        private static int id(Contact contact) { return contact == null ? -1 : contact.id; }
    }

    private static final short[] ZERO = new short[3];
    static final State UNAVAILABLE = new State(false, 0, 8, 128, 128, 128, 128, 0, 0);
    private static final int CAPACITY = 16;
    private final ArrayDeque<Pending> queue = new ArrayDeque<>();
    private State current = UNAVAILABLE;
    private State physical = UNAVAILABLE;
    private boolean panel;
    private int panelGeneration;
    private boolean tapClick;
    private int buttons, special;
    private Contact first, second;
    private short[] gyro = ZERO, accel = ZERO;
    volatile boolean companionReady;
    volatile boolean standalone;
    private boolean sending, overflow;
    volatile String status = "Input disconnected";

    private static final class Pending {
        final State state;
        final long created = System.nanoTime();
        Pending(State state) { this.state = state; }
    }

    synchronized void update(State next) {
        if (physical.attached && !next.attached) clearPanelInput();
        physical = next;
        combine();
    }

    synchronized void setPanel(boolean active) {
        if (panel == active) return;
        panel = active;
        if (!panel) clearPanelInput();
        combine();
    }

    synchronized void loseCompanion() {
        companionReady = false;
        panel = false;
        clearPanelInput();
        combine();
    }

    private void clearPanelInput() {
        panelGeneration++;
        buttons = special = 0;
        tapClick = false;
        first = second = null;
        gyro = accel = ZERO;
        queue.clear();
    }

    synchronized int panelGeneration() { return panelGeneration; }

    synchronized void tapClick(boolean pressed, int generation) {
        if (!panel || generation != panelGeneration) return;
        tapClick = pressed;
        combine();
    }

    synchronized void panelButton(int mask, boolean isSpecial, boolean down) {
        if (!panel) return;
        if (isSpecial) special = down ? special | mask : special & ~mask;
        else buttons = down ? buttons | mask : buttons & ~mask;
        combine();
    }

    synchronized void contacts(Contact a, Contact b, int generation) {
        if (!panel || generation != panelGeneration) return;
        first = a;
        second = b;
        combine();
    }

    synchronized void contacts(Contact a, Contact b) {
        contacts(a, b, panelGeneration);
    }

    synchronized void motion(short[] gyro, short[] accel) {
        if (!panel) return;
        this.gyro = gyro;
        this.accel = accel;
        combine();
    }

    private void combine() {
        State p = physical;
        enqueue(panel ? new State(true, p.buttons | buttons, p.hat, p.lx, p.ly, p.rx, p.ry, p.lt, p.rt,
                special | (tapClick ? 2 : 0), first, second, gyro, accel, p.attached) : p);
    }

    private void enqueue(State next) {
        current = next;
        if (!sending || overflow) return;
        if (!next.attached) queue.clear();
        if (!queue.isEmpty() && queue.peekLast().state.sameDigital(next)) queue.removeLast();
        if (queue.size() == CAPACITY) {
            overflow = true;
        } else {
            queue.addLast(new Pending(next));
        }
        notifyAll();
    }

    void write(OutputStream stream) throws IOException, InterruptedException {
        write(stream, false);
    }

    void write(OutputStream stream, boolean companion) throws IOException, InterruptedException {
        synchronized (this) {
            sending = true;
            overflow = false;
            queue.clear();
        }
        DataOutputStream output = new DataOutputStream(stream);
        long start = System.nanoTime();
        try {
            java.nio.ByteBuffer report = java.nio.ByteBuffer.allocate(companion ? 42 : 20);
            for (int sequence = 0; !Thread.currentThread().isInterrupted(); sequence++) {
                State state = next(sequence == 0);
                report.clear();
                report.putInt(sequence).putInt((int)((System.nanoTime() - start) / 1_000_000));
                report.put((byte)(state.attached ? 1 : 0)).put((byte)state.hat).putShort((short)state.buttons);
                report.put((byte)state.lx).put((byte)state.ly).put((byte)state.rx).put((byte)state.ry);
                report.put((byte)state.lt).put((byte)state.rt);
                report.put((byte)(companion ? state.special : 0)).put((byte)(companion && state.physicalAttached ? 1 : 0));
                if (companion) {
                    writeContact(report, state.first);
                    writeContact(report, state.second);
                    for (short axis : state.gyro) report.putShort(axis);
                    for (short axis : state.accel) report.putShort(axis);
                }
                output.write(report.array());
                output.flush();
                status = state.attached ? "Sending controller input" : "Waiting for a focused Kishi gamepad";
            }
        } finally {
            synchronized (this) {
                sending = false;
                queue.clear();
                status = "Input disconnected";
            }
        }
    }

    private static void writeContact(java.nio.ByteBuffer report, Contact contact) {
        if (contact == null) report.putInt(0).put((byte)0);
        else contact.write(report);
    }

    private synchronized State next(boolean initial) throws InterruptedException, IOException {
        long deadline = System.nanoTime() + 50_000_000;
        while (!initial && !overflow && queue.isEmpty()) {
            long remaining = deadline - System.nanoTime();
            if (remaining <= 0) break;
            java.util.concurrent.TimeUnit.NANOSECONDS.timedWait(this, remaining);
        }
        if (overflow) throw new IOException("The controller input queue overflowed.");
        Pending pending = queue.pollFirst();
        if (pending == null) return current;
        if (System.nanoTime() - pending.created > 150_000_000)
            throw new IOException("Pending controller input became stale.");
        return pending.state;
    }

    static int stick(float value) {
        if (!Float.isFinite(value)) return 128;
        return Math.min(255, Math.max(0, Math.round(128 + value * (value > 0 ? 127 : 128))));
    }

    static int trigger(float value) {
        if (!Float.isFinite(value)) return 0;
        return Math.min(255, Math.max(0, Math.round(value * 255)));
    }

    static int hat(int x, int y) {
        if (y < 0) return x < 0 ? 7 : x > 0 ? 1 : 0;
        if (y > 0) return x < 0 ? 5 : x > 0 ? 3 : 4;
        return x < 0 ? 6 : x > 0 ? 2 : 8;
    }
}
