package dev.hapticbridge.mobile;

/** Keeps display preference separate from the lifetime of the network session. */
final class CompanionNavigation {
    enum Screen { DASHBOARD, LOADING, CONTROLLER }
    static final long MINIMUM_PREPARATION_MS = 2000;
    private Screen selected = Screen.DASHBOARD;
    private long selectedAt;

    Screen target(boolean sessionRunning, boolean ready) {
        if (selected == Screen.LOADING) {
            if (sessionRunning) return Screen.LOADING;
            showDashboard();
        }
        return sessionRunning && ready && selected == Screen.CONTROLLER ? Screen.CONTROLLER : Screen.DASHBOARD;
    }

    void showDashboard() { selected = Screen.DASHBOARD; }
    void showController(long now) { selected = Screen.LOADING; selectedAt = now; }
    void restoreController() { selected = Screen.CONTROLLER; }
    boolean timedOut(long now) { return selected == Screen.LOADING && now - selectedAt >= 10000; }
    long remaining(long now) { return Math.max(0, MINIMUM_PREPARATION_MS - (now - selectedAt)); }
    boolean complete(long now, boolean ready) {
        if (selected != Screen.LOADING || !ready || remaining(now) != 0) return false;
        selected = Screen.CONTROLLER;
        return true;
    }
}
