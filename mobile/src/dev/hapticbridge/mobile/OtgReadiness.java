package dev.hapticbridge.mobile;

public enum OtgReadiness {
    ENABLED("✓ OTG enabled", null),
    DISABLED("OTG disabled", "Enable OTG"),
    UNKNOWN("OTG status unknown", "USB setup");

    final String label;
    final String action;

    OtgReadiness(String label, String action) {
        this.label = label;
        this.action = action;
    }

    static OtgReadiness resolve(boolean hostPeripheralDetected, OtgReadiness reportedSwitch) {
        return hostPeripheralDetected ? ENABLED : reportedSwitch;
    }
}
