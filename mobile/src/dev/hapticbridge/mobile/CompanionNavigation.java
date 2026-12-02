package dev.hapticbridge.mobile;

/** Keeps display preference separate from the lifetime of the network session. */
final class CompanionNavigation {
    enum Screen { DASHBOARD, LOADING, CONTROLLER }
    private boolean stayOnDashboard;
    private boolean prepared;

    Screen target(boolean sessionRunning, boolean ready) {
        if (!sessionRunning) {
            stayOnDashboard = false;
            prepared = false;
            return Screen.DASHBOARD;
        }
        if (!ready) prepared = false;
        if (!ready || stayOnDashboard) return Screen.DASHBOARD;
        return prepared ? Screen.CONTROLLER : Screen.LOADING;
    }

    void showDashboard() { stayOnDashboard = true; }
    void showController() { stayOnDashboard = false; }
    void prepareAgain() { prepared = false; stayOnDashboard = false; }
    void prepared() { prepared = true; }
}
