package dev.hapticbridge.mobile;

import dev.kishilab.diagnostics.PcmClip;
import dev.kishilab.diagnostics.FirmwareNativePreview;
import dev.kishilab.diagnostics.LocalHapticSource;
import dev.kishilab.diagnostics.TestSignals;
import dev.kishilab.diagnostics.PcmPlayback;
import java.io.IOException;
import java.util.ArrayDeque;
import java.util.Queue;

public final class SessionTests {
    private final Queue<Runnable> work = new ArrayDeque<>();
    private final PcmClip clip = nativeClip(new short[72]);

    private static PcmClip nativeClip(short[] pcm) {
        return FirmwareNativePreview.prepare(LocalHapticSource.test(pcm), 100, null);
    }
    private final PlaybackSession<String> session =
            new PlaybackSession<>(work::add, this::run, () -> 7, PcmPlayback.PACKETS_PER_SECOND);
    private Runnable duringPlayback = () -> { };
    private boolean fail;
    private int handles;
    private int runs;
    private PcmPlayback.Stop lastStop;

    public static void main(String[] args) throws IOException {
        new SessionTests().testLifecycle();
        new SessionTests().testNativeDetach();
        testCalibrationCompletion();
        testCalibrationIdentity();
        testControllerReadiness();
        testWriterHandoff();
        testEventRecovery();
        testDiagnosticLifecycle();
        testSessionJournal();
        testRouteQuality();
        testCompanionNavigation();
        testOtgReadiness();
        testHapticDiagnosticRotation();
        System.out.println("Mobile session tests passed.");
    }

    private static void testCalibrationIdentity() {
        String e=CalibrationStorage.identityKey(0x1532,7,"1","E",":1:100","id");
        equal(e,CalibrationStorage.identityKey(0x1532,7,"1","E",":1:100","id"));
        java.util.Set<String> keys=new java.util.HashSet<>();
        keys.add(e);
        keys.add(CalibrationStorage.identityKey(0x1532,7,"1","F:BASELINE","","id"));
        keys.add(CalibrationStorage.identityKey(0x1532,7,"1","G:BASELINE","","id"));
        keys.add(CalibrationStorage.identityKey(0x1532,7,"1","G:preview:V2",":1:100","id"));
        keys.add(CalibrationStorage.identityKey(0x1532,7,"1","E",":1:90","id"));
        keys.add(CalibrationStorage.identityKey(0x1532,7,"2","E",":1:100","id"));
        keys.add(CalibrationStorage.identityKey(0x1532,7,"1","E",":1:100","other"));
        keys.add(CalibrationStorage.identityKey(0x1532,7,"1","E",":1:100",null));
        keys.add(CalibrationStorage.identityKey(0x1532,7,"1","E",":1:100","model"));
        equal(9,keys.size());
        equal(true,e.matches("[0-9a-f]{64}"));
    }

    private static void testCalibrationCompletion() {
        Queue<Runnable> pending = new ArrayDeque<>();
        int[] behavior = {0};
        PlaybackSession<String> unit = new PlaybackSession<>(pending::add, (target, pcm, rate, stop, events) -> {
            events.initialized();
            if (pcm == null) return;
            if (behavior[0] == 1) return; // Missing result.
            PcmPlayback.Result result = new PcmPlayback.Result();
            result.startBytes = behavior[0] == 2 ? -1 : 64;
            if (behavior[0] == 3) result.error = "USB error";
            if (behavior[0] == 4) stop.request(10);
            // A silent trial may have no nonzero reports, but must be initialized and finished.
            events.finished(result);
        }, () -> 7, PcmPlayback.PACKETS_PER_SECOND);
        unit.setForeground(true);
        unit.observeDevice("Kishi", true);
        equal(true, unit.connect());
        pending.remove().run();
        equal(false, unit.status().completedSuccessfully);
        for (int i=0;i<5;i++) {
            behavior[0]=i;
            equal(true, unit.submit(unit.beginSubmission(), nativeClip(new short[72])));
            equal(false, unit.status().completedSuccessfully);
            equal(true, unit.start());
            pending.remove().run();
            equal(i==0, unit.status().completedSuccessfully);
        }
        unit.stop();
        equal(false, unit.status().completedSuccessfully);
        unit.close();
    }

    private static void testWriterHandoff() throws IOException {
        OutputGate gate = new OutputGate();
        PcmPlayback.Stop wireless = new PcmPlayback.Stop();
        equal(true, gate.beginLive(wireless));
        java.util.concurrent.CompletableFuture<Boolean> acquired = new java.util.concurrent.CompletableFuture<>();
        Thread local = new Thread(() -> {
            try { gate.acquire(42); acquired.complete(true); }
            catch (IOException error) { acquired.completeExceptionally(error); }
        });
        local.start();
        long limit = System.nanoTime() + 1_000_000_000L;
        while (wireless.requestedAt() < 0 && System.nanoTime() < limit) Thread.yield();
        equal(42L, wireless.requestedAt());
        equal(false, acquired.isDone());
        gate.endLive(wireless);
        equal(true, acquired.join());
        equal(false, gate.beginLive(new PcmPlayback.Stop()));
        gate.release();
        equal(true, gate.beginLive(new PcmPlayback.Stop()));
    }

    private static void testEventRecovery() {
        SessionEvents.clear();
        SessionEvents.begin("aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa");
        for (int i = 0; i < 160; i++) SessionEvents.add(SessionEvents.Event.USB_FAILED);
        byte[] first = SessionEvents.next();
        equal(25, first.length);
        SessionEvents.replay();
        equal(true, java.util.Arrays.equals(first, SessionEvents.next()));
        int count = 1;
        while (SessionEvents.next() != null) count++;
        equal(128, count);
        SessionEvents.begin("bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb");
        equal(false, SessionEvents.report().contains("USB_FAILED"));
        SessionEvents.clear();
        equal(true, SessionEvents.next() == null);
    }

    private static void testDiagnosticLifecycle() {
        String a = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa";
        String b = "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb";
        SessionEvents.clear();
        SessionEvents.begin(a);
        SessionEvents.metric(SessionEvents.Event.USB_VENDOR, 0x1532);
        SessionEvents.metric(SessionEvents.Event.USB_FAILURE_STAGE, 2);
        SessionEvents.failure();
        SessionEvents.begin(b);
        SessionEvents.replay(true);
        boolean leaked = false;
        byte[] event;
        while ((event = SessionEvents.next(true)) != null)
            leaked |= (event[24] & 255) == SessionEvents.Event.USB_FAILURE_STAGE.ordinal();
        equal(false, leaked);
        SessionEvents.intentional();
        SessionEvents.begin(a);
        SessionEvents.replay(true);
        boolean recovered = false, correlation = false;
        long id = 0, sequence = 0;
        while ((event = SessionEvents.next(true)) != null) {
            int kind = event[24] & 255;
            recovered |= kind == SessionEvents.Event.USB_FAILURE_STAGE.ordinal();
            correlation |= kind == SessionEvents.Event.RECOVERY_ID_HIGH.ordinal();
            if (kind == SessionEvents.Event.USB_FAILURE_STAGE.ordinal()) {
                java.nio.ByteBuffer fields = java.nio.ByteBuffer.wrap(event);
                id = fields.getLong(); sequence = fields.getLong();
                equal(2L, fields.getLong() & 0xffffffffL);
            }
        }
        equal(true, recovered); equal(true, correlation);
        SessionEvents.acknowledge(id, sequence);
        SessionEvents.intentional();
        SessionEvents.begin(a);
        SessionEvents.replay(true);
        long stoppedId = 0, stoppedSequence = 0;
        while ((event = SessionEvents.next(true)) != null) {
            if ((event[24] & 255) == SessionEvents.Event.INTENTIONAL_STOP.ordinal()) {
                java.nio.ByteBuffer fields = java.nio.ByteBuffer.wrap(event);
                stoppedId = fields.getLong(); stoppedSequence = fields.getLong();
            }
        }
        equal(true, stoppedSequence > 0);
        SessionEvents.acknowledge(stoppedId, stoppedSequence);
        SessionEvents.replay(false);
        while ((event = SessionEvents.next(false)) != null)
            equal(true, (event[24] & 255) < 32);
        SessionEvents.clear();
    }

    private static void testSessionJournal() throws IOException {
        java.nio.file.Path folder = java.nio.file.Files.createTempDirectory("hb-session-journal");
        try {
            SessionJournal journal = new SessionJournal(folder.toFile());
            String peer = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa";
            SessionJournal.Session session = new SessionJournal.Session(peer, 42);
            byte[] event = java.nio.ByteBuffer.allocate(25).putLong(42).putLong(7)
                    .putLong(1234).put((byte)SessionEvents.Event.LOST.ordinal()).array();
            session.events.add(event);
            journal.write("active", session);
            SessionJournal.Session restored = new SessionJournal(folder.toFile()).read("active");
            equal(peer, restored.peer);
            equal(42L, restored.id);
            equal(true, java.util.Arrays.equals(event, restored.events.peek()));
            journal.write("failed", restored);
            journal.write("active", null);
            equal(true, journal.read("active") == null);
            equal(true, journal.read("failed") != null);
            java.nio.file.Files.write(folder.resolve("active"), new byte[]{1, 2});
            try { journal.read("active"); throw new AssertionError("Corrupt journal accepted"); }
            catch (java.io.IOException expected) { }
        } finally {
            try (java.nio.file.DirectoryStream<java.nio.file.Path> files = java.nio.file.Files.newDirectoryStream(folder)) {
                for (java.nio.file.Path file : files) java.nio.file.Files.delete(file);
            }
            java.nio.file.Files.delete(folder);
        }
    }

    private static void testRouteQuality() {
        RouteQuality quality = new RouteQuality();
        equal(false, quality.sample(200, 20, 0, 1));
        equal(false, quality.sample(400, 40, 0, 1));
        equal(false, quality.sample(600, 40, 0, 1));
        equal(false, quality.sample(800, 60, 0, 1));
        equal(false, quality.sample(1000, 80, 0, 1));
        equal(true, quality.sample(1200, 100, 0, 1));
        equal(false, quality.sample(1200, 100, 0, 80));
    }

    private static void testHapticDiagnosticRotation() throws IOException {
        java.nio.file.Path folder = java.nio.file.Files.createTempDirectory("haptic-diagnostics-test");
        try {
            char[] data = new char[3500];
            java.util.Arrays.fill(data, 'x');
            for (int i = 0; i < 90; i++)
                HapticDiagnosticLog.append(folder.toFile(), i, new String(data));
            byte[] saved = HapticDiagnosticLog.snapshot(folder.toFile());
            String content = new String(saved, java.nio.charset.StandardCharsets.UTF_8);
            if (saved.length > 2 * HapticDiagnosticLog.LIMIT || content.startsWith("0 ")
                    || !content.contains("\n89 ") || !content.endsWith("\n"))
                throw new AssertionError("Diagnostic rollover lost recent data or exceeded its bound");
        } finally {
            try (java.nio.file.DirectoryStream<java.nio.file.Path> files = java.nio.file.Files.newDirectoryStream(folder)) {
                for (java.nio.file.Path file : files) java.nio.file.Files.delete(file);
            }
            java.nio.file.Files.delete(folder);
        }
    }

    private static void testOtgReadiness() {
        equal(OtgReadiness.UNKNOWN, OtgReadiness.resolve(false, OtgReadiness.UNKNOWN));
        equal(OtgReadiness.ENABLED, OtgReadiness.resolve(false, OtgReadiness.ENABLED));
        equal(OtgReadiness.DISABLED, OtgReadiness.resolve(false, OtgReadiness.DISABLED));
        for (OtgReadiness switchState : OtgReadiness.values())
            equal(OtgReadiness.ENABLED, OtgReadiness.resolve(true, switchState));
        equal("USB setup", OtgReadiness.UNKNOWN.action);
        equal("Enable OTG", OtgReadiness.DISABLED.action);
        equal(true, OtgReadiness.ENABLED.action == null);
    }

    private static void testCompanionNavigation() {
        CompanionNavigation navigation = new CompanionNavigation();
        equal(CompanionNavigation.Screen.DASHBOARD, navigation.target(false, false));
        equal(CompanionNavigation.Screen.DASHBOARD, navigation.target(true, true));
        navigation.showController(100);
        equal(CompanionNavigation.Screen.LOADING, navigation.target(true, true));
        equal(CompanionNavigation.Screen.LOADING, navigation.target(true, false));
        equal(false, navigation.complete(2099, true));
        equal(false, navigation.complete(2100, false));
        equal(true, navigation.complete(2100, true));
        equal(CompanionNavigation.Screen.CONTROLLER, navigation.target(true, true));
        equal(CompanionNavigation.Screen.DASHBOARD, navigation.target(true, false));
        equal(CompanionNavigation.Screen.CONTROLLER, navigation.target(true, true));
        navigation.showController(3000);
        equal(CompanionNavigation.Screen.LOADING, navigation.target(true, true));
        navigation.showDashboard();
        equal(false, navigation.complete(6000, true));
        equal(CompanionNavigation.Screen.DASHBOARD, navigation.target(true, true));
        navigation.restoreController();
        equal(CompanionNavigation.Screen.CONTROLLER, navigation.target(true, true));
        navigation.showController(7000);
        equal(CompanionNavigation.Screen.LOADING, navigation.target(true, false));
        equal(CompanionNavigation.Screen.DASHBOARD, navigation.target(false, false));
        equal(CompanionNavigation.Screen.DASHBOARD, navigation.target(true, true));
        equal(false, navigation.complete(10000, true));
    }

    private static void testControllerReadiness() {
        testPermissionAndCompanionGate();
        StreamingUsbState<String> live = new StreamingUsbState<>();
        PcmPlayback.Stop first = new PcmPlayback.Stop();
        live.begin("Kishi", first);
        equal(false, live.ready("Kishi"));
        live.initialized(first);
        equal(true, live.ready("Kishi"));
        equal(false, live.ready("other"));
        live.detach("other", 12);
        equal(true, live.ready("Kishi"));
        live.detach("Kishi", 13);
        equal(13L, first.requestedAt());
        live.initialized(first);
        equal(false, live.ready("Kishi"));
        PcmPlayback.Stop second = new PcmPlayback.Stop();
        live.begin("Kishi", second); // USB addresses may be reused after reconnect.
        live.finish(first);
        live.initialized(first);
        equal(false, live.ready("Kishi"));
        live.initialized(second);
        equal(true, live.ready("Kishi"));
        live.finish(second);
        equal(false, live.ready("Kishi"));
    }

    private static void testPermissionAndCompanionGate() {
        PlaybackSession.Permission granted = PlaybackSession.Permission.GRANTED;
        equal(false, ControllerReadiness.canOpenCompanion(false, true, true, granted, true));
        equal(false, ControllerReadiness.canOpenCompanion(true, false, true, granted, true));
        equal(false, ControllerReadiness.canOpenCompanion(true, true, false, granted, true));
        equal(false, ControllerReadiness.canOpenCompanion(true, true, true, granted, false));
        for (PlaybackSession.Permission permission : PlaybackSession.Permission.values()) {
            equal(permission == granted,
                    ControllerReadiness.canOpenCompanion(true, true, true, permission, true));
            equal(permission == PlaybackSession.Permission.REQUIRED,
                    ControllerReadiness.shouldRequestUsb(true, true, permission));
            equal(false, ControllerReadiness.shouldRequestUsb(false, true, permission));
            equal(false, ControllerReadiness.shouldRequestUsb(true, false, permission));
        }
    }

    private void run(String target, PcmClip pcm, int rate, PcmPlayback.Stop stop,
            PlaybackSession.Events events) throws IOException {
        equal(PcmPlayback.PACKETS_PER_SECOND, rate);
        equal(0, handles);
        handles++;
        runs++;
        lastStop = stop;
        try {
            if (fail) {
                events.transferFailed();
                throw new IOException("Simulated USB loss");
            }
            events.initialized();
            if (pcm != null) {
                equal(PlaybackSession.Playback.PLAYING, session.status().playback);
                events.progress(49, 1, 48_000_001);
                equal(1_000L, session.status().packetsPerSecond);
                equal(12_000L, session.status().deliveredPairsPerSecond);
                duringPlayback.run();
            }
        } finally {
            handles--;
        }
    }

    private void testNativeDetach() {
        LocalHapticSource source = LocalHapticSource.test(TestSignals.calibration(false));
        session.setForeground(true);
        session.observeDevice("Kishi", true);
        checkConnect();
        PcmClip nativeCue = FirmwareNativePreview.prepare(source, 75, null);
        if (nativeCue.peakInPacket(10, 0) == 0.0 && nativeCue.gainFraction() == 0.0)
            throw new AssertionError("Native calibration cue was muted");
        equal(true, session.submit(session.beginSubmission(), nativeCue));
        duringPlayback = () -> {
            equal(false, session.start());
            session.observeDevice(null, false);
            equal(PlaybackSession.Connection.DETACHED, session.status().connection);
        };
        startAndDrain();
        equal(7L, lastStop.requestedAt());
        equal(0, handles);
        session.observeDevice("Kishi", true);
        checkConnect();
        equal(false, session.start());
    }

    private void testLifecycle() {
        equal(PlaybackSession.Connection.DETACHED, session.status().connection);
        equal(false, session.connect());
        session.setForeground(true);
        session.observeDevice("first", false);
        equal(PlaybackSession.Permission.REQUIRED, session.status().permission);
        equal(true, session.requestPermission());
        equal(false, session.requestPermission());
        session.permissionResult("wrong", true, null);
        equal(PlaybackSession.Permission.REQUESTING, session.status().permission);
        session.permissionResult("first", false, "Denied");
        equal(PlaybackSession.Permission.DENIED, session.status().permission);
        equal("Denied", session.status().error);
        equal(false, session.connect());
        equal(true, session.requestPermission());
        session.permissionResult("first", true, null);
        checkConnect();

        equal(false, session.start());
        long canceled = session.beginSubmission();
        session.stop();
        equal(false, session.submit(canceled, clip));
        long old = session.beginSubmission();
        long current = session.beginSubmission();
        equal(false, session.submit(old, clip));
        invalid(() -> session.submit(current, nativeClip(null)));
        invalid(() -> session.submit(current, nativeClip(new short[3])));
        invalid(() -> session.submit(current, nativeClip(new short[192_002])));
        invalid(() -> session.setStrength(101));
        equal(true, session.submit(current, nativeClip(new short[192_000])));
        equal(false, session.submit(current, clip));
        equal(32_000, session.status().bufferedPairs);
        equal(PlaybackSession.Playback.BUFFERED, session.status().playback);
        session.setStrength(50);

        duringPlayback = () -> {
            session.stop();
            session.stop();
            equal(PlaybackSession.Playback.STOPPING, session.status().playback);
            equal(false, session.start());
            equal(false, session.connect());
        };
        startAndDrain();
        equal(7L, lastStop.requestedAt());
        equal(PlaybackSession.Playback.IDLE, session.status().playback);
        equal(PlaybackSession.Connection.READY, session.status().connection);
        equal(false, session.start());

        queue();
        int before = runs;
        equal(true, session.start());
        session.stop();
        drain();
        equal(before, runs);
        queue();

        duringPlayback = () -> {
            session.observeDevice(null, false);
            equal(PlaybackSession.Connection.DETACHED, session.status().connection);
            session.observeDevice("first", true); // The USB address may be reused.
            equal(PlaybackSession.Connection.DISCONNECTED, session.status().connection);
            equal(false, session.connect());
        };
        startAndDrain();
        equal(7L, lastStop.requestedAt());
        checkConnect();
        equal(0, session.status().bufferedPairs);
        equal(false, session.start());

        long foregroundTicket = session.beginSubmission();
        session.setForeground(false);
        session.setForeground(true);
        equal(false, session.submit(foregroundTicket, clip));
        queue();
        duringPlayback = () -> session.setForeground(false);
        startAndDrain();
        equal(7L, lastStop.requestedAt());
        equal(PlaybackSession.Connection.DISCONNECTED, session.status().connection);
        equal(false, session.connect());
        session.setForeground(true);
        checkConnect();

        queue();
        fail = true;
        startAndDrain();
        equal(PlaybackSession.Connection.FAILED, session.status().connection);
        equal("Simulated USB loss", session.status().error);
        equal(1, session.status().transferFailures);
        fail = false;
        checkConnect();
        equal(false, session.start());
        queue();
        duringPlayback = () -> {
            session.disconnect();
            session.disconnect();
            equal(false, session.connect());
        };
        startAndDrain();
        equal(PlaybackSession.Connection.DISCONNECTED, session.status().connection);
        checkConnect();
        queue();
        duringPlayback = session::close;
        startAndDrain();
        equal(7L, lastStop.requestedAt());
        session.close();
        equal(false, session.connect());
        equal(0L, session.beginSubmission());
        equal(false, session.status().busy);
        equal(0, handles);
    }

    private void checkConnect() {
        equal(true, session.connect());
        equal(false, session.connect());
        equal(PlaybackSession.Connection.INITIALIZING, session.status().connection);
        drain();
        equal(PlaybackSession.Connection.READY, session.status().connection);
        equal(true, session.connect());
        equal(0, work.size());
    }

    private void queue() {
        equal(true, session.submit(session.beginSubmission(), clip));
    }

    private void startAndDrain() {
        equal(true, session.start());
        equal(false, session.start());
        equal(PlaybackSession.Playback.STARTING, session.status().playback);
        drain();
        equal(false, session.status().busy);
        equal(0, handles);
    }

    private void drain() {
        equal(1, work.size());
        work.remove().run();
    }

    private static void invalid(Runnable action) {
        try {
            action.run();
        } catch (IllegalArgumentException expected) {
            return;
        }
        throw new AssertionError("Expected malformed data to be rejected.");
    }

    private static void equal(Object expected, Object actual) {
        if (!expected.equals(actual)) throw new AssertionError("Expected " + expected + ", got " + actual);
    }
}
