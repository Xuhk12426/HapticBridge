package dev.hapticbridge.mobile;

import dev.kishilab.diagnostics.LiveLatency;
import java.io.IOException;
import java.io.OutputStream;
import java.util.Arrays;

/** Host-only controller serialization benchmark. Excludes TLS, disk and Android scheduling. */
public final class DiagnosticReportBench {
    private static final int REPORTS = 100000;
    private static long run(boolean enabled, int count) throws Exception {
        SessionEvents.clear();
        ControllerReports reports = new ControllerReports();
        reports.eventProtocol = enabled;
        ControllerReports.State state = new ControllerReports.State(true, 0, 8, 128, 128, 128, 128, 0, 0);
        IOException complete = new IOException("complete");
        OutputStream sink = new OutputStream() {
            int written;
            @Override public void write(int value) { throw new AssertionError(); }
            @Override public void write(byte[] data, int offset, int length) throws IOException {
                if (++written == count) throw complete;
                reports.update(state);
                if (enabled && (written & 255) == 0) SessionEvents.add(SessionEvents.Event.LIVE_READY);
            }
        };
        long start = System.nanoTime();
        try { reports.write(sink, true, () -> {}, ignored -> {}, LiveLatency.INSTANCE); }
        catch (IOException error) { if (error != complete) throw error; }
        return (System.nanoTime() - start) / count;
    }
    public static void main(String[] args) throws Exception {
        run(false, 20000); run(true, 20000);
        long[] off = new long[5], on = new long[5];
        for (int i = 0; i < 5; i++) {
            if ((i & 1) == 0) { off[i] = run(false, REPORTS); on[i] = run(true, REPORTS); }
            else { on[i] = run(true, REPORTS); off[i] = run(false, REPORTS); }
        }
        Arrays.sort(off); Arrays.sort(on);
        System.out.println("Median ns/report: disabled=" + off[2] + " enabled=" + on[2]);
    }
}
