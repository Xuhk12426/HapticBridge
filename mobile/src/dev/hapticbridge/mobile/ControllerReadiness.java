package dev.hapticbridge.mobile;

final class ControllerReadiness {
    /** A manual disconnect is not a transient readiness failure. Reset only on explicit
     * reconnect or a real change of physical attachment, never during periodic render. */
    static final class ManualUsbDisconnect<D> {
        private D held;
        void disconnect(D physical) { held = physical; }
        void reconnect() { held = null; }
        boolean allowsAutomatic(D physical) {
            if (held != null && !held.equals(physical)) held = null;
            return held == null;
        }
    }
    static boolean canOpenCompanion(boolean authenticated, boolean virtualReady, boolean detected,
            PlaybackSession.Permission permission, boolean hyperSenseReady) {
        return authenticated && virtualReady && detected &&
                permission == PlaybackSession.Permission.GRANTED && hyperSenseReady;
    }

    static boolean shouldRequestUsb(boolean foreground, boolean detected, PlaybackSession.Permission permission) {
        return foreground && detected && permission == PlaybackSession.Permission.REQUIRED;
    }
}
