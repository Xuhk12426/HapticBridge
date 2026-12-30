package dev.hapticbridge.mobile;

/** Production retry-state transitions without a substitute Android UI. */
public final class ProfilingWaitTests {
    public static void main(String[] args) {
        ProfilingWaitState state = new ProfilingWaitState();
        if (state.confirmed() || state.shouldRetry(false) || !state.shouldRetry(true))
            throw new AssertionError("Fresh session retry policy incorrect");
        state.confirmedWait();
        if (!state.confirmed() || !state.shouldRetry(false))
            throw new AssertionError("Confirmed host wait must retain connection intent");
        state.unavailable(); // TCP/EOF/timeout after a real host wait.
        if (state.confirmed() || !state.shouldRetry(false))
            throw new AssertionError("Lost host must not advertise live profiling, but preserve connection intent");
        state.unavailable();
        if (state.confirmed() || !state.shouldRetry(false))
            throw new AssertionError("Repeated disconnect resurrected stale status");
        state.confirmedWait(); // Host reappears and really is still profiling.
        if (!state.confirmed()) throw new AssertionError("Renewed explicit host wait ignored");
        state.clear(); // Auth success, pairing rejection or new session.
        if (state.confirmed() || state.shouldRetry(false))
            throw new AssertionError("Resolved/rejected session retained profiling status or retry override");
        state.unavailable(); // Ordinary connection loss with no prior wait.
        if (state.confirmed() || state.shouldRetry(false))
            throw new AssertionError("Ordinary loss changed user retry preference");
        System.out.println("Confirmed profiling status, lost-host reconnect intent and session reset passed.");
    }
}
