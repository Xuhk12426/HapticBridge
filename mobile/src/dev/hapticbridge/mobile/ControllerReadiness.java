package dev.hapticbridge.mobile;

final class ControllerReadiness {
    static boolean canOpenCompanion(boolean authenticated, boolean virtualReady, boolean detected,
            PlaybackSession.Permission permission, boolean hyperSenseReady) {
        return authenticated && virtualReady && detected &&
                permission == PlaybackSession.Permission.GRANTED && hyperSenseReady;
    }

    static boolean shouldRequestUsb(boolean foreground, boolean detected, PlaybackSession.Permission permission) {
        return foreground && detected && permission == PlaybackSession.Permission.REQUIRED;
    }
}
