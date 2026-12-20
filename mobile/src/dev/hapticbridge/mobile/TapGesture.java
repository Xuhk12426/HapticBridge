package dev.hapticbridge.mobile;

/** Recognizes a single short stationary tap while contact reporting continues independently. */
final class TapGesture {
    private boolean eligible;
    private float x, y, slop;
    private long down;

    void down(float x, float y, long time, float slop, boolean enabled) {
        this.x = x; this.y = y; this.down = time; this.slop = slop; eligible = enabled;
    }
    void move(float x, float y) {
        if (Math.hypot(x - this.x, y - this.y) > slop) eligible = false;
    }
    void cancel() { eligible = false; }
    boolean up(float x, float y, long time) {
        move(x, y);
        boolean click = eligible && time >= down && time - down <= 250;
        eligible = false;
        return click;
    }
}
