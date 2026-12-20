package dev.hapticbridge.mobile;

public final class RenderingAndTapTests {
    private static void check(boolean value, String message) {
        if (!value) throw new AssertionError(message);
    }

    public static void main(String[] args) {
        check(RenderingMode.saved(null) == RenderingMode.V2, "Missing mode defaults to E");
        check(RenderingMode.saved("invalid") == RenderingMode.V2, "Unknown mode defaults safely");
        check(RenderingMode.warning(RenderingMode.SENSA, null) == null, "No speculative warning");
        check(RenderingMode.warning(RenderingMode.SENSA, "V2 Pro") != null, "V2 cannot use Sensa USB");
        check(RenderingMode.warning(RenderingMode.V2, "Kishi Ultra") != null, "Ultra cannot use V2 PCM");
        check(RenderingMode.warning(RenderingMode.UNIVERSAL, "Kishi Ultra").contains("no transient"), "Specific limit");
        check(!RenderingMode.accepts(RenderingMode.V2, "Kishi Ultra"), "Unsupported output must be rejected");
        check(RenderingMode.accepts(RenderingMode.UNIVERSAL, "V2 Pro"), "V2 preview supported");
        TapGesture tap = new TapGesture();
        tap.down(10, 10, 100, 8, true);
        check(tap.up(12, 11, 180), "Stationary tap clicks");
        tap.down(10, 10, 100, 8, true);
        tap.move(30, 10);
        check(!tap.up(10, 10, 180), "A swipe returning to its origin cannot click");
        tap.down(0, 0, 100, 8, true);
        check(!tap.up(0, 0, 500), "Long press cannot click");
        tap.down(0, 0, 100, 8, false);
        check(!tap.up(0, 0, 120), "Disabled tap cannot click");
        tap.down(0, 0, 100, 8, true);
        tap.cancel();
        check(!tap.up(0, 0, 120), "Multi-touch or cancellation cannot click");
        System.out.println("Rendering compatibility and tap gesture tests passed.");
    }
}
