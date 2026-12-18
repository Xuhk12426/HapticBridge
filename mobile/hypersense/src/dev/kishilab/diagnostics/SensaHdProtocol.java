package dev.kishilab.diagnostics;

/** Experimental HID reports. Each model exposes only the modes in its own route. */
public final class SensaHdProtocol {
    public static final String PROFILE = "Profile F — Sensa HD Native (experimental)";
    public static final int VENDOR = 0x1532, V3_PRO = 0x0724;
    static final int INTERFACE = 4, OUT = 0x04, IN = 0x84, ENDPOINT_BYTES = 64;
    static final int REPORT_BYTES = 20, DURATION_FIELD = 30, POINTS = 4;
    static final int MAX_AMPLITUDE = 63, MAX_FREQUENCY = 127;

    public enum Mode {
        BASELINE("30 ms single-band comparison", "Pro · 30 ms", 30, 30),
        SDK_10("10 ms three-band + transients (SDK duration 10)", "Pro · SDK 10 ms", 10, 10),
        OPENNOW_10("10 ms three-band + transients (OpenNOW duration 40)", "Pro · OpenNOW 10 ms", 10, 40),
        ULTRA("Ultra · 10 ms stereo envelopes", "Ultra · 10 ms", 10, 10),
        XL_DESIGN("XL HID · 10 ms negotiated three-band", "XL HID · 10 ms", 10, 40),
        XL_STREAM("XL · 30 ms single-band stream", "XL · 30 ms, 1 band", 30, 30),
        XL_DUAL("XL · 30 ms two-band stream (experimental)", "XL · 30 ms, 2 bands", 30, 30);

        public final String label, display;
        final int periodMs, duration;

        Mode(String label, String display, int periodMs, int duration) {
            this.label = label;
            this.display = display;
            this.periodMs = periodMs;
            this.duration = duration;
        }

        public int pairs() { return SensaHdRenderer.RATE * periodMs / 1000; }
    }

    /** Routes are attachment identities, never fallback choices for failed transfers. */
    public enum Route {
        PRO(0x0724, "Kishi V3 Pro", 4, Mode.BASELINE, Mode.SDK_10, Mode.OPENNOW_10),
        ULTRA(0x071a, "Kishi Ultra", 5, Mode.ULTRA),
        XL_HID(0x0727, "Kishi V3 Pro XL · HID", 4, Mode.XL_DESIGN),
        XL_ANDROID(0x0729, "Kishi V3 Pro XL · Android", 0, Mode.XL_STREAM, Mode.XL_DUAL);

        public final int pid;
        public final String title;
        private final int endpoint;
        private final Mode[] choices;

        Route(int pid, String title, int endpoint, Mode... choices) {
            this.pid = pid;
            this.title = title;
            this.endpoint = endpoint;
            this.choices = choices;
        }

        public Mode[] modes() { return choices.clone(); }

        public boolean accepts(Mode mode) {
            for (Mode choice : choices) if (choice == mode) return true;
            return false;
        }

        public static Route identify(int vendor, int pid) {
            if (vendor == VENDOR) for (Route route : values()) if (route.pid == pid) return route;
            return null;
        }

        boolean matches(String name, int id, int alt, int cls, int count,
                int out, int outType, int outSize, int in, int inType, int inSize) {
            if (this == XL_ANDROID && !"Razer HD Haptics Specifications".equals(name)) return false;
            return id == INTERFACE && alt == 0 && cls == 3 && count == 2 &&
                    out >= 1 && out <= 15 && (endpoint == 0 || out == endpoint) && in == (out | 128) &&
                    outType == 3 && inType == 3 && outSize == ENDPOINT_BYTES && inSize == ENDPOINT_BYTES;
        }
    }

    private SensaHdProtocol() { }

    public static boolean isV3Pro(int vendor, int product) {
        return vendor == VENDOR && product == V3_PRO;
    }

    static boolean matchesInterface(int id, int alt, int classId, int count,
            int outAddress, int outType, int outSize, int inAddress, int inType, int inSize) {
        return Route.PRO.matches(null, id, alt, classId, count, outAddress, outType, outSize,
                inAddress, inType, inSize);
    }

    static void encode(byte[] packet, int[] amplitudes, int[] frequencies) {
        encode(packet, amplitudes, frequencies, DURATION_FIELD);
    }

    static void encode(byte[] packet, int[] amplitudes, int[] frequencies, int duration) {
        java.util.Arrays.fill(packet, (byte)0);
        packet[0] = 2;
        packet[1] = REPORT_BYTES - 1;
        packet[3] = 1;
        packet[4] = 0x0e;
        int bit = write(packet, 40, duration, 7);
        for (int channel = 0; channel < 2; channel++) {
            bit = write(packet, bit, 1, 1); // One band per grip.
            for (int point = 0; point < POINTS; point++) {
                bit = write(packet, bit, amplitudes[channel * POINTS + point], 6);
                bit = write(packet, bit, frequencies[channel], 7);
            }
            bit += 2; // No additional bands or transients.
        }
    }

    private static int write(byte[] packet, int at, int value, int width) {
        if (value < 0 || value >= 1 << width) throw new IllegalArgumentException("Sensa field outside its wire range.");
        for (int shift = width - 1; shift >= 0; shift--, at++) {
            packet[at / 8] |= ((value >>> shift) & 1) << (7 - at % 8);
        }
        return at;
    }

    static boolean acknowledges(byte[] sent, byte[] received, int count) {
        if (sent.length != REPORT_BYTES || count < REPORT_BYTES || count > received.length ||
                count > ENDPOINT_BYTES || sent[0] != 2 || received[0] != 1) return false;
        // OpenNOW observed a report-1 echo of the stream body. USB write completion alone is insufficient.
        for (int i = 1; i < REPORT_BYTES; i++) {
            if (sent[i] != received[i]) return false;
        }
        return true;
    }
}
