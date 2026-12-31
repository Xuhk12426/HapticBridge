package dev.hapticbridge.mobile;

import dev.kishilab.diagnostics.SensaHdProtocol;
import dev.kishilab.diagnostics.SensaPreviewTarget;

/** Saved rendering intent. USB authorization remains attachment-scoped in UsbController. */
enum RenderingMode {
    UNIVERSAL("Universal", "Profile G"),
    SENSA("Sensa HD Hardware-Specific", "Profile F"),
    V2("V2 Pro Specific", "Profile E");

    final String label, profile;
    RenderingMode(String label, String profile) { this.label = label; this.profile = profile; }
    static volatile RenderingMode selected = V2;
    static volatile SensaPreviewTarget preview = SensaPreviewTarget.V2;

    static RenderingMode saved(String value) {
        try { return valueOf(value); } catch (RuntimeException invalid) { return V2; }
    }

    /** Null means no positively identified controller. */
    static String warning(RenderingMode mode, String controller) {
        if (controller == null || controller.isEmpty()) return null;
        if ("V2 Pro".equals(controller)) {
            if (mode == SENSA) return "V2 Pro has no Sensa HD USB interface. Select V2 Pro Specific or Universal for this controller.";
            if (mode == UNIVERSAL) return "Universal uses a reconstruction preview on V2 Pro PCM. Sensa HD actuators are not present.";
            return null;
        }
        if (mode == V2) return controller + " does not support the V2 Pro PCM transport. Select a Sensa HD mode for output.";
        if (controller.contains("Ultra")) return "Kishi Ultra has one frequency band per grip and no transient events. Some effects are simplified.";
        if (controller.contains("Android")) return "The XL Android route supports two bands per grip and no transient events.";
        if (controller.contains("XL")) return "The XL HID route requires design-mode negotiation and restoration. Physical output remains unverified.";
        return "Sensa HD output requires a supported USB interface and attachment approval. Physical output remains unverified.";
    }

    static boolean accepts(RenderingMode mode, String controller) {
        if (controller == null) return false;
        return "V2 Pro".equals(controller) ? mode != SENSA : mode != V2;
    }

    static boolean previewChoiceEnabled(int option, int selected, boolean canChange) {
        return option >= 0 && option < SensaPreviewTarget.values().length && (option == selected || canChange);
    }

    /** Do not mistake configured intent for the actual, initialized wireless provider. */
    static String wirelessProfileLabel(boolean ready, String actual, RenderingMode selected) {
        String profile = providerProfile(actual);
        if (ready && profile != null) return "Active " + profile;
        return "Selected " + selected.profile + " (output not active)";
    }

    static String localProfileLabel(boolean playing, String actual) {
        String profile = providerProfile(actual);
        return profile == null ? "" : (playing ? "Active " : "Ready ") + profile;
    }

    private static String providerProfile(String actual) {
        if (actual == null) return null;
        if (actual.startsWith("Profile G")) return "Profile G";
        if (actual.equals(SensaHdProtocol.PROFILE)) return "Profile F";
        if (actual.startsWith(StreamingService.FIRMWARE_NATIVE)) return "Profile E";
        return null;
    }

    static String routeName(SensaHdProtocol.Route route) {
        return route == null ? null : route.title;
    }
}
