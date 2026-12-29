package dev.hapticbridge.mobile;

import java.io.File;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Comparator;

/** Separate JVMs exercise recovery after abrupt process termination. */
public final class SessionRecoveryTests {
    private static final String A = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa";
    private static final String B = "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb";
    public static void main(String[] args) throws Exception {
        if (args.length == 2) {
            File folder = new File(args[1]);
            SessionEvents.initialize(folder);
            if (args[0].equals("crash")) {
                SessionEvents.begin(A);
                SessionEvents.add(SessionEvents.Event.USB_FAILED);
                // CONNECT alone is already 107 bytes. Wait for USB_FAILED
                // in the committed snapshot before simulating a crash.
                SessionJournal journal = new SessionJournal(new File(folder, "session-diagnostics"));
                long deadline = System.nanoTime() + 5_000_000_000L;
                while (true) {
                    SessionJournal.Session active = journal.read("active");
                    if (active != null && A.equals(active.peer) && active.events.stream().anyMatch(
                            event -> (event[24] & 255) == SessionEvents.Event.USB_FAILED.ordinal())) break;
                    if (System.nanoTime() >= deadline) throw new AssertionError("Failure was not journaled");
                    Thread.sleep(10);
                }
                Runtime.getRuntime().halt(0);
            }
            SessionEvents.begin(B);
            SessionEvents.replay(true);
            if (contains(SessionEvents.Event.USB_FAILED)) throw new AssertionError("Cross-host replay");
            SessionEvents.begin(A);
            SessionEvents.replay(true);
            if (!contains(SessionEvents.Event.USB_FAILED)) throw new AssertionError("Missing recovered failure");
            Runtime.getRuntime().halt(0);
        }
        Path folder = Files.createTempDirectory("hb-recovery-test");
        try {
            for (String phase : new String[]{"crash", "recover"}) {
                Process child = new ProcessBuilder(new File(System.getProperty("java.home"), "bin/java").toString(),
                        "-cp", System.getProperty("java.class.path"), SessionRecoveryTests.class.getName(),
                        phase, folder.toString()).inheritIO().start();
                if (!child.waitFor(10, java.util.concurrent.TimeUnit.SECONDS) || child.exitValue() != 0)
                    throw new AssertionError("Recovery phase failed: " + phase);
            }
        } finally {
            try (java.util.stream.Stream<Path> paths = Files.walk(folder)) {
                for (Path path : (Iterable<Path>)paths.sorted(Comparator.reverseOrder())::iterator) Files.delete(path);
            }
        }
        System.out.println("Process recovery and host isolation passed.");
    }
    private static boolean contains(SessionEvents.Event kind) {
        byte[] entry;
        while ((entry = SessionEvents.next()) != null)
            if ((entry[24] & 255) == kind.ordinal()) return true;
        return false;
    }
}
