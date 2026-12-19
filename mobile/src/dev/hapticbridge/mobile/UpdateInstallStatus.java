package dev.hapticbridge.mobile;

/**
 * Maps installer status codes to the behavior the app must take. Kept free of platform
 * classes so JVM tests can cover the decision. The numeric values mirror
 * android.content.pm.PackageInstaller: STATUS_SUCCESS is 0 and STATUS_PENDING_USER_ACTION
 * is -1, per the published API reference.
 */
final class UpdateInstallStatus {
    static final int SUCCESS = 0;
    static final int PENDING_USER_ACTION = -1;

    /** What the app does once a status broadcast arrives. */
    enum Behavior { COMPLETE, CONFIRM, FAIL }

    private UpdateInstallStatus() { }

    static Behavior behavior(int status) {
        if (status == SUCCESS) return Behavior.COMPLETE;
        if (status == PENDING_USER_ACTION) return Behavior.CONFIRM;
        return Behavior.FAIL;
    }
}