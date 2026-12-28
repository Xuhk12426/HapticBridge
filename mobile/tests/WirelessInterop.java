package dev.hapticbridge.mobile;

import dev.kishilab.diagnostics.LivePcmBuffer;
import dev.kishilab.diagnostics.PcmPlayback;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.io.IOException;
import java.net.InetAddress;

public final class WirelessInterop {
    private static void latency(String[] args, boolean input) throws Exception {
        dev.kishilab.diagnostics.LiveLatency trace = new dev.kishilab.diagnostics.LiveLatency();
        trace.selected = input ? 3 : 2;
        LivePcmBuffer buffer = LivePcmBuffer.firmwareNative(null);
        ControllerReports reports = input ? new ControllerReports() : null;
        PcmPlayback.Stop playbackStop = new PcmPlayback.Stop();
        java.util.concurrent.atomic.AtomicReference<Throwable> failure = new java.util.concurrent.atomic.AtomicReference<>();
        try (WirelessReceiver receiver = new WirelessReceiver()) {
            receiver.latency = trace;
            Thread worker = new Thread(() -> {
                try {
                    while (!trace.connected) Thread.sleep(1);
                    PcmPlayback.playLive(buffer, new PcmPlayback.Clock() {
                        public long now() { return System.nanoTime(); }
                        public void waitUntil(long deadline, PcmPlayback.Stop stop) {
                            long left;
                            while ((left = deadline - now()) > 0 && stop.requestedAt() < 0)
                                java.util.concurrent.locks.LockSupport.parkNanos(left);
                        }
                    }, frame -> {
                        // Known additional transfer duration in this fixture.
                        java.util.concurrent.locks.LockSupport.parkNanos(1_000_000);
                        return frame.length;
                    }, playbackStop, (count, first, last) -> { });
                } catch (Throwable error) { failure.set(error); receiver.close(); }
            });
            worker.start();
            Thread publisher = new Thread(() -> {
                try {
                    for (int i = 0; i < (input ? 90 : 50); i++) {
                        if (input && i == 20) {
                            trace.reset();
                            System.out.println("MOBILE RESET");
                        }
                        if (input) reports.update(new ControllerReports.State(true, (i & 1) * 0x20, 8,
                                128, 128, 128, 128, 0, 0), System.nanoTime(), 2_000_000);
                        Thread.sleep(18);
                    }
                    playbackStop.request(System.nanoTime());
                    receiver.close();
                } catch (Throwable error) { failure.set(error); receiver.close(); }
            });
            try {
                receiver.receive(InetAddress.getLoopbackAddress(), Integer.parseInt(args[1]),
                        args[2], args[3], buffer, publisher::start, reports);
            } catch (IOException closed) {
                if (playbackStop.requestedAt() < 0) throw closed;
            } finally {
                playbackStop.request(System.nanoTime());
                worker.interrupt();
                worker.join(2000);
                if (publisher.isAlive()) publisher.join(2000);
            }
            if (failure.get() != null) throw new AssertionError(failure.get());
            String export = trace.summary(true);
            if (!export.contains("USB transfer,") || !export.contains("TCP/TLS delivery,") ||
                    (input && (!export.contains("Android event to callback,") || !export.contains("VIIPER stream submission,"))))
                throw new AssertionError(export);
            System.out.println("LATENCY OK");
        }
    }

    private static void association(String[] args) throws Exception {
        SessionEvents.add(SessionEvents.Event.LIVE_READY);
        String uuid = args[4], apolloPin = args[5];
        ControllerReports reports = new ControllerReports();
        LivePcmBuffer buffer = new LivePcmBuffer();
        java.util.concurrent.atomic.AtomicReference<Throwable> failure = new java.util.concurrent.atomic.AtomicReference<>();
        java.util.concurrent.atomic.AtomicReference<String> proof = new java.util.concurrent.atomic.AtomicReference<>();
        try (WirelessReceiver receiver = new WirelessReceiver()) {
            receiver.latency = new dev.kishilab.diagnostics.LiveLatency();
            receiver.requestControllerDiagnostics = true;
            receiver.requestGameControl = args.length > 6 && args[6].startsWith("catalog");
            receiver.requestGameSettings = args.length <= 6 || !args[6].equals("catalog-v8");
            Thread request = new Thread(() -> {
                try {
                    long deadline = System.nanoTime() + 8_000_000_000L;
                    while (!receiver.associationSupported && System.nanoTime() < deadline) Thread.sleep(5);
                    if (!receiver.associationSupported) throw new AssertionError("Windows did not negotiate association support.");
                    if (receiver.requestGameControl) {
                        while (reports.gameCatalog().isEmpty() && System.nanoTime() < deadline) Thread.sleep(5);
                        if (reports.gameCatalog().size()!=1 || !reports.gameCatalog().get(0).id.equals("steam-42"))
                            throw new AssertionError("Catalog negotiation failed.");
                        ControllerReports.GameEntry initial=reports.gameCatalog().get(0);
                        if(receiver.requestGameSettings?(initial.currentStrength!=73||initial.currentMode!=2):
                                (initial.currentStrength!=-1||initial.currentMode!=-1))
                            throw new AssertionError("Incorrect negotiated current settings.");
                        if(!reports.requestGameControl("steam-42",45,true))
                            throw new AssertionError("Game control negotiation failed.");
                        if(receiver.requestGameSettings)
                        {
                            long changed=System.nanoTime()+4_000_000_000L;
                            while(reports.gameCatalog().get(0).currentStrength!=45&&System.nanoTime()<changed)Thread.sleep(10);
                            if(reports.gameCatalog().get(0).currentStrength!=45||reports.gameCatalog().get(0).currentMode!=1)
                                throw new AssertionError("Authoritative host settings did not refresh.");
                            if(!reports.requestGameControl("steam-42",45,true))throw new AssertionError("Second allowed command failed.");
                        }
                        long revokeDeadline = System.nanoTime()+4_000_000_000L;
                        while(!reports.gameCatalog().isEmpty() && System.nanoTime()<revokeDeadline)Thread.sleep(10);
                        if(!reports.gameCatalog().isEmpty() || reports.requestGameControl("steam-42",45,true))
                            throw new AssertionError("Windows revocation did not refresh the live catalog.");
                    }
                    AssociationTransfer.Transfer transfer = new AssociationTransfer.Transfer(uuid, apolloPin, args[2]);
                    receiver.requestAssociation(transfer);
                    AssociationTransfer.Result result = transfer.await(8, java.util.concurrent.TimeUnit.SECONDS);
                    if (result.status != 0 || result.proof == null)
                        throw new AssertionError("Windows association request failed with status " + result.status);
                    String[] lines = result.proof.split("\\n", -1);
                    if (lines.length != 6 || !lines[0].equals("HBAP1") ||
                            !lines[1].equals(uuid) || !lines[2].equals(apolloPin))
                        throw new AssertionError("Windows association response did not bind the selected host.");
                    proof.set(result.proof);
                } catch (Throwable error) { failure.set(error); }
                finally { receiver.close(); }
            }, "association-request-fixture");
            request.start();
            try {
                receiver.receive(InetAddress.getLoopbackAddress(), Integer.parseInt(args[1]),
                        args[2], args[3], buffer, () -> { }, reports);
            } catch (IOException closed) {
                if (proof.get() == null && failure.get() == null) throw closed;
            } finally {
                receiver.close();
                request.join(10_000);
                buffer.close();
            }
            if (request.isAlive()) throw new AssertionError("Association fixture did not stop.");
            if (failure.get() != null) throw new AssertionError("Association fixture failed.", failure.get());
            if (proof.get() == null) throw new AssertionError("Association proof was not returned.");
            validateProof(proof.get(), args[2], uuid, apolloPin);
            System.out.println("ASSOCIATION " + java.util.Base64.getEncoder().encodeToString(
                    proof.get().getBytes(java.nio.charset.StandardCharsets.US_ASCII)));
        }
    }

    private static void validateProof(String document, String hapticPin, String uuid, String apolloPin)
            throws Exception {
        String[] binding = AssociationProof.verify(document, hapticPin);
        if (!uuid.equals(binding[0]) || !apolloPin.equals(binding[1]))
            throw new AssertionError("The signed association did not bind the selected Apollo identity.");

        String[] lines = document.split("\\n", -1);
        byte[] signature = java.util.Base64.getDecoder().decode(lines[4]);
        signature[0] ^= 1;
        lines[4] = java.util.Base64.getEncoder().encodeToString(signature);
        expectRejected("tampered signature", () -> AssociationProof.verify(String.join("\n", lines), hapticPin));

        char[] wrongPin = hapticPin.toCharArray();
        wrongPin[0] = wrongPin[0] == '0' ? '1' : '0';
        expectRejected("wrong Windows fingerprint", () -> AssociationProof.verify(document, new String(wrongPin)));
        expectRejected("truncated association", () -> AssociationProof.verify(
                document.substring(0, document.length() - 1), hapticPin));
        System.out.println("Association proof signature, Windows pin, and Apollo identity checks passed.");
    }

    private static void legacyAssociation(String[] args) throws Exception {
        final String uuid = "e44d8eab-3192-47d4-bfca-68c150f4f457";
        final String apolloPin = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef";
        ControllerReports reports = new ControllerReports();
        LivePcmBuffer buffer = new LivePcmBuffer();
        java.util.concurrent.atomic.AtomicReference<Throwable> failure = new java.util.concurrent.atomic.AtomicReference<>();
        java.util.concurrent.atomic.AtomicBoolean rejected = new java.util.concurrent.atomic.AtomicBoolean();
        try (WirelessReceiver receiver = new WirelessReceiver()) {
            receiver.latency = new dev.kishilab.diagnostics.LiveLatency();
            receiver.requestControllerDiagnostics = false;
            try {
                receiver.receive(InetAddress.getLoopbackAddress(), Integer.parseInt(args[1]),
                        args[2], args[3], buffer, () -> {
                            try {
                                if (receiver.associationSupported)
                                    throw new AssertionError("The v2 companion advertised association support.");
                                receiver.requestAssociation(new AssociationTransfer.Transfer(uuid, apolloPin, args[2]));
                                throw new AssertionError("The v2 companion accepted an association request.");
                            } catch (IOException expected) { rejected.set(true); }
                            catch (Throwable error) { failure.set(error); }
                            finally { receiver.close(); }
                        }, reports);
            } catch (IOException closed) {
                if (!rejected.get() && failure.get() == null) throw closed;
            } finally { receiver.close(); buffer.close(); }
            if (failure.get() != null) throw new AssertionError("Legacy association fallback failed.", failure.get());
            if (!rejected.get()) throw new AssertionError("The old companion did not reject automatic association gracefully.");
            System.out.println("LEGACY_ASSOCIATION_UNSUPPORTED");
        }
    }

    private interface ProofCheck { void run() throws Exception; }

    private static void expectRejected(String label, ProofCheck check) throws Exception {
        try { check.run(); }
        catch (Exception expected) { return; }
        throw new AssertionError("The association verifier accepted a " + label + ".");
    }

    private static void routeProbe(String[] args) throws Exception {
        int port = Integer.parseInt(args[1]);
        InetAddress address = InetAddress.getLoopbackAddress();
        ControllerReports reports = new ControllerReports();
        LivePcmBuffer buffer = new LivePcmBuffer();
        java.util.concurrent.atomic.AtomicReference<Throwable> failure = new java.util.concurrent.atomic.AtomicReference<>();
        java.util.concurrent.atomic.AtomicBoolean complete = new java.util.concurrent.atomic.AtomicBoolean();
        try (WirelessReceiver receiver = new WirelessReceiver()) {
            receiver.latency = new dev.kishilab.diagnostics.LiveLatency();
            receiver.requestControllerDiagnostics = true;
            Thread check = new Thread(() -> {
                try {
                    if (!receiver.routeProbeSupported) throw new AssertionError("Route probe not negotiated.");
                    if (!WirelessReceiver.probe(javax.net.SocketFactory.getDefault(), address, port, args[2], args[3]))
                        throw new AssertionError("Candidate route not verified.");
                    char[] bad = args[3].toCharArray();
                    bad[0] = bad[0] == '0' ? '1' : '0';
                    try {
                        WirelessReceiver.probe(javax.net.SocketFactory.getDefault(), address, port, args[2], new String(bad));
                        throw new AssertionError("Invalid token accepted.");
                    } catch (WirelessReceiver.PairingException expected) { }
                    char[] wrongPin = args[2].toCharArray();
                    wrongPin[0] = wrongPin[0] == '0' ? '1' : '0';
                    try {
                        WirelessReceiver.probe(javax.net.SocketFactory.getDefault(), address, port, new String(wrongPin), args[3]);
                        throw new AssertionError("Invalid certificate accepted.");
                    } catch (IOException expected) { }
                    complete.set(true);
                } catch (Throwable error) { failure.set(error); }
                finally { receiver.close(); }
            }, "route-probe-fixture");
            try {
                receiver.receive(address, port, args[2], args[3], buffer, check::start, reports);
            } catch (IOException closed) {
                if (!complete.get() && failure.get() == null) throw closed;
            } finally { receiver.close(); check.join(10000); buffer.close(); }
            if (failure.get() != null) throw new AssertionError(failure.get());
            if (!complete.get()) throw new AssertionError("Route check did not complete.");
            System.out.println("ROUTE_PROBE_OK");
        }
    }

    public static void main(String[] args) throws Exception {
        String mode = args[0];
        if ("route-probe".equals(mode)) { routeProbe(args); return; }
        if ("spatial-live".equals(mode)) { spatialLive(args); return; }
        if ("pin".equals(mode) || "pin-abandon".equals(mode)) {
            try (PinPairing pairing = new PinPairing()) {
                InetAddress host = InetAddress.getLoopbackAddress();
                int port = Integer.parseInt(args[1]);
                String[] pair = pairing.pair(host, port, "Test phone", pin -> {
                    System.out.println("PIN " + pin);
                    if ("pin-abandon".equals(mode)) pairing.close();
                }).split("/");
                try (WirelessReceiver receiver = new WirelessReceiver()) {
                    try {
                        receiver.receive(host, port, pair[2], pair[3], new LivePcmBuffer(), () -> {
                            System.out.println("CONNECTED");
                            receiver.close();
                        }, null);
                    } catch (IOException error) {
                        if (error instanceof WirelessReceiver.PairingException) throw error;
                    }
                }
            } catch (IOException error) { System.out.println("REJECTED"); }
            return;
        }
        if ("latency".equals(mode) || "latency-input".equals(mode)) {
            latency(args, "latency-input".equals(mode));
            return;
        }
        if ("association".equals(mode)) {
            association(args);
            return;
        }
        if ("legacy-association".equals(mode)) {
            legacyAssociation(args);
            return;
        }
        if ("duplex".equals(mode) || "companion".equals(mode) || "exclusive".equals(mode)) {
            duplex(args, "companion".equals(mode), "exclusive".equals(mode));
            return;
        }
        if ("cycles".equals(mode)) {
            int cycles = Integer.parseInt(args[4]);
            ControllerReports reports = new ControllerReports();
            for (int i = 0; i < cycles; i++) {
                LivePcmBuffer pcm = new LivePcmBuffer();
                boolean[] ready = {false};
                try (WirelessReceiver receiver = new WirelessReceiver()) {
                    receiver.latency = new dev.kishilab.diagnostics.LiveLatency();
                    receiver.requestControllerDiagnostics = true;
                    receiver.readinessChanged = () -> {
                        if (!reports.companionReady || !receiver.controllerDiagnostics) return;
                        ready[0] = true;
                        receiver.close();
                    };
                    try {
                        receiver.receive(InetAddress.getLoopbackAddress(), Integer.parseInt(args[1]),
                                args[2], args[3], pcm, () -> { }, reports);
                    } catch (IOException error) {
                        if (!ready[0]) throw error;
                    } finally {
                        pcm.close();
                    }
                }
                if (!ready[0] || reports.companionReady || reports.standalone)
                    throw new AssertionError("Readiness was not published and cleared on cycle " + i);
            }
            System.out.println("CYCLES " + cycles);
            return;
        }
        if ("retry".equals(mode)) {
            int[] attempts = {0};
            WirelessReceiver.reconnect(() -> attempts[0] < 2, () -> {
                if (++attempts[0] == 2) {
                    args[0] = "pcm";
                    try { main(args); }
                    catch (Exception error) { throw new AssertionError("Retry could not receive PCM.", error); }
                    return false;
                }
                try (WirelessReceiver receiver = new WirelessReceiver()) {
                    receiver.receive(InetAddress.getLoopbackAddress(), Integer.parseInt(args[1]), args[2], args[3], new LivePcmBuffer());
                    throw new AssertionError("First connection did not fail.");
                } catch (WirelessReceiver.PairingException error) {
                    throw new AssertionError("Pairing failed instead of a transient disconnect.", error);
                } catch (IOException expected) {
                    return true;
                }
            });
            if (attempts[0] != 2) throw new AssertionError("Automatic retry did not run.");
            return;
        }
        LivePcmBuffer buffer = LivePcmBuffer.firmwareNative(null);
        boolean pcm = "pcm".equals(mode) || "right".equals(mode);
        int expectedChannel = "right".equals(mode) ? 1 : 0;
        try (WirelessReceiver receiver = new WirelessReceiver()) {
            Thread consumer = new Thread(() -> {
                try {
                    if ("shutdown".equals(mode)) {
                        Thread.sleep(700);
                        System.out.println("READY");
                        return;
                    }
                    short[] stereo = new short[24];
                    int active = 0;
                    for (int i = 0; i < 1500; i++) {
                        buffer.read(stereo);
                        for (int j = 0; j < stereo.length; j += 2) {
                            if (stereo[j + 1 - expectedChannel] != 0)
                                throw new AssertionError("The other channel was not silent.");
                            if (Math.abs((int)stereo[j + expectedChannel]) > 100) active++;
                        }
                        if (active >= 60) {
                            System.out.println("PCM");
                            receiver.close();
                            return;
                        }
                        Thread.sleep(2);
                    }
                    throw new AssertionError("No PCM on the expected channel.");
                } catch (Throwable failure) {
                    failure.printStackTrace();
                    System.exit(2);
                }
            });
            if (pcm || "shutdown".equals(mode)) consumer.start();
            try {
                receiver.receive(InetAddress.getLoopbackAddress(), Integer.parseInt(args[1]), args[2], args[3], buffer);
                if (!pcm) throw new AssertionError("Unexpected successful return.");
            } catch (WirelessReceiver.PairingException failure) {
                if (!mode.equals("reject")) throw failure;
                System.out.println("REJECTED");
            } catch (IOException failure) {
                if ("shutdown".equals(mode)) System.out.println("CLOSED");
                else if (!pcm) throw failure;
            }
            if (consumer.isAlive()) consumer.join();
        }
    }

    private static void spatialLive(String[] args) throws Exception {
        LivePcmBuffer buffer=LivePcmBuffer.firmwareNative(null);
        ControllerReports reports=new ControllerReports();
        dev.kishilab.diagnostics.SpatialLiveProbe probe=new dev.kishilab.diagnostics.SpatialLiveProbe(args[4],args.length>5?args[5]:"right");
        java.util.concurrent.atomic.AtomicBoolean complete=new java.util.concurrent.atomic.AtomicBoolean();
        java.util.concurrent.atomic.AtomicReference<Throwable> failure=new java.util.concurrent.atomic.AtomicReference<>();
        try(WirelessReceiver receiver=new WirelessReceiver()){
            Thread worker=new Thread(()->{
                try{
                    long until=System.nanoTime()+5_000_000_000L;
                    while(!reports.companionReady){
                        if(System.nanoTime()>until)throw new AssertionError("Companion not ready");
                        Thread.sleep(2);
                    }
                    reports.update(new ControllerReports.State(true,0,8,128,128,128,128,0,0));
                    probe.run(buffer);complete.set(true);
                }catch(Throwable e){failure.set(e);}
                finally{receiver.close();}
            },"spatial-live-fixture");
            worker.start();
            try{receiver.receive(InetAddress.getLoopbackAddress(),Integer.parseInt(args[1]),args[2],args[3],buffer,()->{},reports);}
            catch(IOException e){if(failure.get()==null&&!complete.get())throw e;}
            finally{receiver.close();probe.stop();worker.join(7000);buffer.close();}
            if(worker.isAlive())throw new AssertionError("Playback did not stop");
            if(failure.get()!=null)throw new AssertionError("Live spatial path failed",failure.get());
            if(receiver.receivedPackets<20)throw new AssertionError("Too few actual accepted PCM records: "+receiver.receivedPackets);
        }
    }

    private static void duplex(String[] args, boolean companion, boolean exclusive) throws Exception {
        LivePcmBuffer buffer = LivePcmBuffer.firmwareNative(null);
        ControllerReports reports = new ControllerReports();
        PcmPlayback.Stop stop = new PcmPlayback.Stop();
        java.util.concurrent.atomic.AtomicInteger listening = new java.util.concurrent.atomic.AtomicInteger();
        try (WirelessReceiver receiver = new WirelessReceiver()) {
            if (exclusive) {
                receiver.latency = new dev.kishilab.diagnostics.LiveLatency();
                receiver.requestControllerDiagnostics = true;
                receiver.controllerMetadata = new byte[]{1, 1, 1, 0, 2, 1, 100, 3, 1, 0};
            }
            receiver.listening = pcm -> {
                ByteBuffer samples = ByteBuffer.wrap(pcm).order(ByteOrder.LITTLE_ENDIAN);
                while (samples.hasRemaining()) {
                    if (samples.getShort() != 1111 || samples.getShort() != -2222)
                        throw new AssertionError("Listening PCM changed in transit.");
                }
                listening.incrementAndGet();
            };
            Thread playback = new Thread(() -> {
                try {
                    long expires = System.nanoTime() + 4_000_000_000L;
                    while (!"Waiting for a focused Kishi gamepad".equals(reports.status) ||
                            ((companion || exclusive) && !reports.companionReady)) {
                        if (System.nanoTime() > expires) throw new AssertionError("Controller writer did not start.");
                        Thread.sleep(2);
                    }
                    if (exclusive && !receiver.controllerDiagnostics)
                        throw new AssertionError("Integrated ownership acknowledgement unavailable.");
                    if (exclusive) receiver.controllerMetadata = new byte[]{
                        1, 1, 1, 15, 2, 1, 75, 3, 1, 2, 4, 4, 0x15, 0x32, 7, 23,
                        10, 4, 'T', 'e', 's', 't', 11, 3, 'P', 'a', 'd', 12, 3, 'U', 'S', 'B'};
                    reports.update(new ControllerReports.State(true, 0x8120, 1, 0, 255, 128, 255, 0, 255));
                    if (companion) {
                        reports.setPanel(true);
                        reports.panelButton(1, true, true);
                        reports.motion(new short[]{-100, 200, -300}, new short[]{400, -500, 8192});
                        reports.contacts(new ControllerReports.Contact(7, 1919, 1079), new ControllerReports.Contact(12, 2, 5));
                    }
                    reports.update(new ControllerReports.State(true, 0, 8, 128, 128, 128, 128, 0, 0));
                    PcmPlayback.Clock clock = new PcmPlayback.Clock() {
                        public long now() { return System.nanoTime(); }
                        public void waitUntil(long deadline, PcmPlayback.Stop token) {
                            long delay;
                            while ((delay = deadline - now()) > 0 && token.requestedAt() < 0)
                                java.util.concurrent.locks.LockSupport.parkNanos(delay);
                            if (now() > expires) token.request(now());
                        }
                    };
                    int[] active = {0};
                    PcmPlayback.Result result = PcmPlayback.playLive(buffer, clock, packet -> {
                        ByteBuffer bytes = ByteBuffer.wrap(packet).order(ByteOrder.LITTLE_ENDIAN);
                        for (int i = 10; i < 58; i += 4) {
                            if (bytes.getShort(i + 2) != 0) throw new AssertionError("Unexpected right grip PCM.");
                            if (Math.abs(bytes.getShort(i)) > 100) active[0]++;
                        }
                        if (active[0] > 200 && (!companion || listening.get() > 5)) stop.request(clock.now());
                        return packet.length;
                    }, stop, (count, first, last) -> { });
                    if (active[0] <= 200 || result.stopWrites != 3 || result.error != null ||
                            (companion && listening.get() <= 5))
                        throw new AssertionError("Production HyperSense replay did not complete.");
                    if (exclusive) {
                        Thread.sleep(200);
                        reports.update(ControllerReports.UNAVAILABLE);
                        receiver.controllerMetadata = new byte[]{1, 1, 1, 0, 2, 1, 75, 3, 1, 2};
                        Thread.sleep(200);
                    }
                    System.out.println("DUPLEX PCM");
                    receiver.close();
                } catch (Throwable error) {
                    error.printStackTrace();
                    System.exit(2);
                }
            });
            playback.start();
            try { receiver.receive(InetAddress.getLoopbackAddress(), Integer.parseInt(args[1]),
                    args[2], args[3], buffer, () -> { }, reports); }
            catch (IOException error) {
                if (stop.requestedAt() < 0) throw error;
            }
            playback.join();
        }
    }
}
