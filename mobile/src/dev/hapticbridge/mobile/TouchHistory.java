package dev.hapticbridge.mobile;

/** Bounded history for one contact slot. All timestamps are UI uptime in milliseconds. */
final class TouchHistory {
    static final long LIFETIME = 850;
    private static final int CAPACITY = 96;
    private final int[] xs = new int[CAPACITY], ys = new int[CAPACITY];
    private final long[] times = new long[CAPACITY];
    private int head, count, id = -1;
    private boolean active;
    private long down;
    private int downX, downY;

    void update(ControllerReports.Contact contact, long now) {
        expire(now);
        if (contact == null) {
            active = false;
            return;
        }
        if (!active || contact.id != id) {
            clear();
            active = true;
            id = contact.id;
            down = now;
            downX = contact.x;
            downY = contact.y;
        }
        if (count != 0 && x(count - 1) == contact.x && y(count - 1) == contact.y) return;
        if (count == CAPACITY) {
            head = (head + 1) % CAPACITY;
            count--;
        }
        int tail = index(count++);
        xs[tail] = contact.x;
        ys[tail] = contact.y;
        times[tail] = now;
    }

    void expire(long now) {
        // Keep the last coordinate for an active, stationary finger.
        while (count > (active ? 1 : 0) && now - times[head] >= LIFETIME) {
            head = (head + 1) % CAPACITY;
            count--;
        }
    }

    void clear() { head = count = 0; active = false; id = -1; }
    private int index(int i) { return (head + i) % CAPACITY; }
    int count() { return count; }
    boolean active() { return active; }
    long down() { return down; }
    int downX() { return downX; }
    int downY() { return downY; }
    int x(int i) { return xs[index(i)]; }
    int y(int i) { return ys[index(i)]; }
    long at(int i) { return times[index(i)]; }
}
