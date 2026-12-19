package dev.kishilab.diagnostics;

/** Software constraints for an effect rendered back through the V2 Pro PCM transport. */
public enum SensaPreviewTarget {
    V2("V2 Pro · reference effects", SensaHdProtocol.Route.PRO),
    ULTRA("Kishi Ultra · 1 band", SensaHdProtocol.Route.ULTRA),
    PRO("Kishi V3 Pro · 3 bands and events", SensaHdProtocol.Route.PRO),
    XL_HID("Kishi V3 Pro XL · HID", SensaHdProtocol.Route.XL_HID),
    XL_ANDROID("Kishi V3 Pro XL · Android dual", SensaHdProtocol.Route.XL_ANDROID);

    public final String label;
    final SensaHdProtocol.Route route;

    SensaPreviewTarget(String label, SensaHdProtocol.Route route) {
        this.label = label;
        this.route = route;
    }

    SensaHdCapabilities capabilities() { return SensaHdCapabilities.forApprovedRoute(route); }
}
