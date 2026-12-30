package dev.hapticbridge.mobile;

/** Separate last confirmed host profiling status from retry intent. The
 * network worker owns transitions; UI and retry-loop readers observe one
 * volatile immutable state. A lost connection is not a live host status. */
final class ProfilingWaitState {
    private enum State { NONE, CONFIRMED, RECONNECTING }
    private volatile State state = State.NONE;

    void confirmedWait() { state = State.CONFIRMED; }
    void unavailable() {
        if (state == State.CONFIRMED) state = State.RECONNECTING;
    }
    void clear() { state = State.NONE; }
    boolean confirmed() { return state == State.CONFIRMED; }
    boolean shouldRetry(boolean automatic) {
        return automatic || state != State.NONE;
    }
}
