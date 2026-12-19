package dev.kishilab.diagnostics;

/** Capability snapshot for a positively identified, explicitly approved USB route. */
public final class SensaHdCapabilities {
    public final SensaHdProtocol.Route route;
    public final SensaHdProtocol.Mode mode;
    public final int sampleRate, frameMillis, bands, transients;
    public final boolean independentGrips, acknowledgement, designNegotiation;

    private SensaHdCapabilities(SensaHdProtocol.Route route, SensaHdProtocol.Mode mode,
            int bands, int transients, boolean acknowledgement, boolean designNegotiation) {
        this.route = route;
        this.mode = mode;
        sampleRate = SensaHdRenderer.RATE;
        frameMillis = mode.periodMs;
        this.bands = bands;
        this.transients = transients;
        independentGrips = true;
        this.acknowledgement = acknowledgement;
        this.designNegotiation = designNegotiation;
    }

    /** Exact model/transport qualification; this does not infer support from Sensa branding. */
    public static SensaHdCapabilities forApprovedRoute(SensaHdProtocol.Route route) {
        if (route == null) throw new IllegalArgumentException("A qualified Sensa HD route is required.");
        switch (route) {
            case PRO: return new SensaHdCapabilities(route, SensaHdProtocol.Mode.SDK_10, 3, 2, true, false);
            case ULTRA: return new SensaHdCapabilities(route, SensaHdProtocol.Mode.ULTRA, 1, 0, true, false);
            case XL_HID: return new SensaHdCapabilities(route, SensaHdProtocol.Mode.XL_DESIGN, 3, 2, true, true);
            case XL_ANDROID: return new SensaHdCapabilities(route, SensaHdProtocol.Mode.XL_DUAL, 2, 0, true, false);
            default: throw new IllegalArgumentException("No Profile G transport is qualified for this route.");
        }
    }
}
