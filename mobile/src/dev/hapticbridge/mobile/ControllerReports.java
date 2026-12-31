package dev.hapticbridge.mobile;

import java.io.DataOutputStream;
import dev.kishilab.diagnostics.LiveLatency;
import java.io.IOException;
import java.io.OutputStream;
import java.util.ArrayDeque;

/** Complete state snapshots. Preserve digital transitions and coalesce pending analog movement. */
final class ControllerReports {
    static final class GameEntry {
        final String id, title, status;
        final boolean launchEnabled;
        final int currentStrength, currentMode; // -1 unknown/legacy catalog
        GameEntry(String id, String title, String status, boolean launchEnabled, int strength, int mode) {
            this.id=id; this.title=title; this.status=status; this.launchEnabled=launchEnabled;
            this.currentStrength=strength; this.currentMode=mode;
        }
    }
    static final class Contact {
        final int id, x, y;
        Contact(int id, int x, int y) { this.id = id; this.x = x; this.y = y; }
        void write(java.nio.ByteBuffer out) {
            out.putShort((short)x).putShort((short)y).put((byte)(128 | id));
        }
    }
    static final class State {
        final boolean attached;
        final int buttons, hat, lx, ly, rx, ry, lt, rt;
        final int special;
        final boolean physicalAttached;
        final Contact first, second;
        final short[] gyro, accel;

        State(boolean attached, int buttons, int hat, int lx, int ly, int rx, int ry, int lt, int rt) {
            this(attached, buttons, hat, lx, ly, rx, ry, lt, rt, 0, null, null, ZERO, ZERO, attached);
        }

        State(boolean attached, int buttons, int hat, int lx, int ly, int rx, int ry, int lt, int rt,
                int special, Contact first, Contact second, short[] gyro, short[] accel, boolean physicalAttached) {
            this.attached = attached;
            this.buttons = buttons;
            this.hat = hat;
            this.lx = lx;
            this.ly = ly;
            this.rx = rx;
            this.ry = ry;
            this.lt = lt;
            this.rt = rt;
            this.special = special;
            this.first = first;
            this.second = second;
            this.gyro = gyro;
            this.accel = accel;
            this.physicalAttached = physicalAttached;
        }

        boolean sameDigital(State other) {
            return attached == other.attached && buttons == other.buttons && hat == other.hat &&
                    physicalAttached == other.physicalAttached && special == other.special &&
                    id(first) == id(other.first) && id(second) == id(other.second);
        }

        private static int id(Contact contact) { return contact == null ? -1 : contact.id; }
    }

    private static final short[] ZERO = new short[3];
    static final State UNAVAILABLE = new State(false, 0, 8, 128, 128, 128, 128, 0, 0);
    private static final int CAPACITY = 16;
    private final ArrayDeque<Pending> queue = new ArrayDeque<>();
    private State current = UNAVAILABLE;
    private State physical = UNAVAILABLE;
    private boolean panel;
    private boolean transportStopped;
    private boolean gameplayMotion;
    private int calibrationEpoch;
    private final float[] gyroBias = new float[3];
    private int panelGeneration;
    private boolean tapClick;
    private int buttons, special;
    private Contact first, second;
    private short[] gyro = ZERO, accel = ZERO;
    volatile boolean companionReady;
    volatile boolean standalone;
    private boolean sending, overflow;
    private boolean associationProtocolSupported;
    private AssociationTransfer.Transfer associationTransfer;
    private final ArrayDeque<byte[]> gameControlRequests = new ArrayDeque<>();
    private volatile boolean gameCatalogTruncated;
    private long gameControlRevision;
    private boolean gameControlProtocolSupported,gameSettingsProtocolSupported;
    private volatile boolean gameCatalogReceived;
    private long gameControlEpoch;
    private volatile java.util.List<GameEntry> gameCatalog = java.util.Collections.emptyList();
    private final ArrayDeque<String> canceledAssociationIds = new ArrayDeque<>();
    volatile String status = "Input disconnected";
    private volatile long wireFrames, wirePhysicalFrames;
    private volatile MotionDelivery motionDelivery;
    volatile Runnable physicalReadinessChanged = () -> { };

    synchronized AssociationTransfer.Transfer requestAssociation(AssociationTransfer.Transfer transfer) throws IOException {
        if (transportStopped) throw new IOException("The HapticBridge connection is stopping.");
        if (!associationProtocolSupported) throw new IOException("Update Windows HapticBridge to enable automatic Apollo association.");
        if (associationTransfer != null && !associationTransfer.isDone()) {
            if (associationTransfer.sameTarget(transfer)) return associationTransfer;
            throw new IOException("Another Apollo association request is already active.");
        }
        associationTransfer = transfer;
        notifyAll();
        return transfer;
    }

    synchronized void setAssociationProtocolSupported(boolean supported) {
        associationProtocolSupported = supported;
    }

    synchronized void setGameControlProtocolSupported(boolean supported) { setGameControlProtocolSupported(supported,false); }
    synchronized void setGameControlProtocolSupported(boolean supported,boolean settings) {
        settings=supported&&settings;
        if (!supported || gameSettingsProtocolSupported!=settings || gameControlProtocolSupported!=supported) {
            gameControlEpoch++;
            gameControlRequests.clear(); gameCatalog = java.util.Collections.emptyList(); gameCatalogTruncated=false; gameCatalogReceived=false;
        }
        gameControlProtocolSupported = supported;
        gameSettingsProtocolSupported=settings;
        notifyAll();
    }

    synchronized boolean gameControlProtocolSupported() { return gameControlProtocolSupported; }
    synchronized long gameControlEpoch() { return gameControlEpoch; }

    java.util.List<GameEntry> gameCatalog() { return gameCatalog; }

    boolean gameCatalogTruncated() { return gameCatalogTruncated; }
    boolean gameCatalogReceived() { return gameCatalogReceived; }
    synchronized void acceptGameCatalog(byte[] payload) throws IOException { acceptGameCatalog(payload,false); }
    synchronized void acceptGameCatalog(byte[] payload, boolean truncated) throws IOException {
        if(payload==null || payload.length<3)throw new IOException("Truncated Windows game catalog.");
        int length = (payload[0] & 255) << 8 | payload[1] & 255;
        if (length < 1 || length > 958 || length>payload.length-2) throw new IOException("Windows game catalog is oversized.");
        try {
            java.nio.ByteBuffer input = java.nio.ByteBuffer.wrap(payload, 2, length);
            int count = input.get() & 255;
            if (count > 48) throw new IOException("Windows game catalog has too many entries.");
            java.util.ArrayList<GameEntry> next = new java.util.ArrayList<>(count);
            java.util.HashSet<String> seen = new java.util.HashSet<>();
            for (int i=0; i<count; i++) {
                int idLength=input.get()&255, titleLength=input.get()&255, statusLength=input.get()&255;
                int flags=input.get()&255, strength=-1, mode=-1;
                if(gameSettingsProtocolSupported){
                    strength=input.get()&255;mode=input.get()&255;
                    if(strength==255&&mode==255){strength=-1;mode=-1;}
                    else if(strength>100||mode>3)throw new IOException("Invalid Windows game settings.");
                }
                if (idLength<1 || idLength>80 || titleLength>96 || statusLength>96 || flags>1 ||
                        input.remaining()<idLength+titleLength+statusLength) throw new IOException("Invalid Windows game catalog entry length.");
                byte[] idBytes=new byte[idLength], titleBytes=new byte[titleLength], statusBytes=new byte[statusLength];
                input.get(idBytes).get(titleBytes).get(statusBytes);
                String id=new String(idBytes,java.nio.charset.StandardCharsets.UTF_8);
                String title=new String(titleBytes,java.nio.charset.StandardCharsets.UTF_8);
                String status=new String(statusBytes,java.nio.charset.StandardCharsets.UTF_8);
                if (!id.matches("[a-zA-Z0-9_-]{1,80}") || title.length()>96 || status.length()>96 || !seen.add(id))
                    throw new IOException("Invalid Windows game catalog entry.");
                next.add(new GameEntry(id,title,status,flags==1,strength,mode));
            }
            if (input.hasRemaining()) throw new IOException("Trailing bytes in Windows game catalog.");
            if (transportStopped) return; // validate negotiated frame but never revive stopped authority
            gameCatalog = java.util.Collections.unmodifiableList(next);
            gameCatalogTruncated=truncated;
            gameCatalogReceived=true;
            // Revoked or no-longer-visible entries cannot leave unsent commands.
            gameControlRequests.removeIf(request -> {
                int n=request[12]&255;
                String requested=new String(request,13,n,java.nio.charset.StandardCharsets.UTF_8);
                boolean launch=request[13+n]==1;
                for(GameEntry entry:next)
                    if(entry.id.equals(requested)&&!WirelessReceiver.hostGameControlBusy(entry.status)&&(!launch||entry.launchEnabled))return false;
                return true;
            });
        } catch (java.nio.BufferUnderflowException error) { throw new IOException("Truncated Windows game catalog.", error); }
    }

    synchronized boolean requestGameControl(String gameId, int strength, boolean spatial) {
        return requestGameControl(gameId, strength, spatial, false);
    }

    synchronized boolean requestGameControl(String gameId, int strength, boolean spatial, boolean launch) {
        if (transportStopped || !gameControlProtocolSupported || gameId == null ||
                !gameId.matches("[a-zA-Z0-9_-]{1,80}") || strength < 0 || strength > 100 || gameControlRequests.size()>=8) return false;
        boolean allowed=false;
        for(GameEntry entry:gameCatalog)if(entry.id.equals(gameId)&&!WirelessReceiver.hostGameControlBusy(entry.status)&&(!launch||entry.launchEnabled)){allowed=true;break;}
        if(!allowed)return false;
        byte[] id = gameId.getBytes(java.nio.charset.StandardCharsets.UTF_8);
        java.nio.ByteBuffer frame = java.nio.ByteBuffer.allocate(23 + id.length).order(java.nio.ByteOrder.BIG_ENDIAN);
        frame.put("HBG1".getBytes(java.nio.charset.StandardCharsets.US_ASCII)).putLong(++gameControlRevision)
                .put((byte)id.length).put(id).put((byte)(launch ? 1 : 0)).putDouble(strength / 100.0).put((byte)(spatial ? 1 : 0));
        gameControlRequests.addLast(frame.array());
        notifyAll();
        return true;
    }

    synchronized void acceptAssociationResponse(byte[] payload) throws IOException {
        AssociationTransfer.Transfer transfer = associationTransfer;
        if (transfer == null || !transfer.matchesResponseId(payload)) {
            String id = AssociationTransfer.responseId(payload);
            if (id != null && canceledAssociationIds.contains(id)) {
                AssociationTransfer.validateCanceledResponse(payload);
                return;
            }
            throw new IOException("Unexpected Windows association response.");
        }
        // Keep the existing reports->transfer lock order across the bounded frame parse:
        // a cancellation between selection and accept must not abort the terminal ACK reader.
        if (transfer.acceptResponse(payload)) associationTransfer = null;
    }

    synchronized void endAssociationConnection() {
        if (associationTransfer != null) associationTransfer.fail(new IOException("The HapticBridge connection ended during association."));
        associationTransfer = null;
        associationProtocolSupported = false;
        setGameControlProtocolSupported(false);
    }

    synchronized void cancelAssociation(AssociationTransfer.Transfer transfer) {
        if (associationTransfer != transfer) return;
        transfer.fail(new IOException("Apollo association was cancelled."));
        if (canceledAssociationIds.size() == 8) canceledAssociationIds.removeFirst();
        canceledAssociationIds.addLast(transfer.idHex());
        associationTransfer = null;
    }

    private synchronized byte[] associationRequestForReport() {
        return transportStopped || associationTransfer == null ? null : associationTransfer.requestForReport();
    }

    synchronized byte[] gameControlRequestForReport() { return transportStopped ? null : gameControlRequests.pollFirst(); }

    static final class MotionDelivery {
        private final long started = System.nanoTime();
        private short[] sentGyro, sentAccel;
        private int gyroEvents, accelEvents, publications, frames;

        void observed(boolean gyroscope) {
            if (gyroscope) gyroEvents++;
            else accelEvents++;
        }

        void published() { publications++; }

        synchronized void sent(State state) {
            if (state.gyro == sentGyro && state.accel == sentAccel) return;
            if (state.gyro == ZERO && state.accel == ZERO) return;
            sentGyro = state.gyro;
            sentAccel = state.accel;
            frames++;
        }

        synchronized String summary() {
            double seconds = Math.max(.001, (System.nanoTime() - started) / 1e9);
            return String.format(java.util.Locale.ROOT,
                    "%.2f s live motion. Android gyro %.1f Hz, accelerometer %.1f Hz, " +
                    "motion publications %.1f Hz, HB05 reports carrying new motion %.1f Hz.%s",
                    seconds, gyroEvents / seconds, accelEvents / seconds, publications / seconds, frames / seconds,
                    sentGyro == null ? " No motion transmitted." : " Last transmitted counts gyro " +
                            java.util.Arrays.toString(sentGyro) + ", acceleration with gravity " +
                            java.util.Arrays.toString(sentAccel) + ".");
        }
    }

    MotionDelivery beginMotionDelivery() { return motionDelivery = new MotionDelivery(); }

    void endMotionDelivery(MotionDelivery delivery) {
        if (motionDelivery == delivery) motionDelivery = null;
    }

    private static final class Pending {
        final State state;
        final long created = System.nanoTime();
        final long callback, eventAge;
        Pending(State state) { this(state, 0, -1); }
        Pending(State state, long callback, long eventAge) {
            this.state = state; this.callback = callback; this.eventAge = eventAge;
        }
    }

    synchronized State physicalState() { return physical; }
    synchronized String wireDiagnostics() {
        return "physical attached " + physical.attached + " | wire frames written " + wireFrames +
                ", carrying physical input " + wirePhysicalFrames;
    }

    void update(State next) { update(next, 0, -1); }

    synchronized void update(State next, long callback, long eventAge) {
        boolean changed = physical.attached != next.attached;
        if (physical.attached && !next.attached) clearPanelInput();
        physical = next;
        combine(callback, eventAge);
        if (changed) physicalReadinessChanged.run();
    }

    synchronized void setPanel(boolean active) {
        if (transportStopped) active = false;
        if (panel == active) return;
        panel = active;
        if (!panel) clearPanelInput();
        combine();
    }

    synchronized void startTransport() {
        transportStopped = false;
        associationProtocolSupported = false;
        setGameControlProtocolSupported(false);
        companionReady = false;
        combine();
    }

    synchronized void stopTransport() {
        if (transportStopped) return;
        transportStopped = true;
        gameControlEpoch++;
        gameControlRequests.clear(); gameCatalog = java.util.Collections.emptyList();
        gameCatalogTruncated = false; gameCatalogReceived = false;
        if (associationTransfer != null) cancelAssociation(associationTransfer);
        loseCompanion();
    }

    synchronized void controllerStatus(boolean ready) {
        if (!ready) loseCompanion();
        else if (!transportStopped) companionReady = true;
    }

    synchronized void loseCompanion() {
        companionReady = false;
        panel = false;
        gameplayMotion = false;
        clearPanelInput();
        combine();
    }

    private void clearPanelInput() {
        panelGeneration++;
        buttons = special = 0;
        tapClick = false;
        first = second = null;
        gyro = accel = ZERO;
        queue.clear();
    }

    synchronized int panelGeneration() { return panelGeneration; }

    synchronized void tapClick(boolean pressed, int generation) {
        if (!panel || generation != panelGeneration) return;
        tapClick = pressed;
        combine();
    }

    synchronized void panelButton(int mask, boolean isSpecial, boolean down) {
        panelButton(mask, isSpecial, down, 0, -1);
    }

    synchronized void panelButton(int mask, boolean isSpecial, boolean down, long callback, long eventAge) {
        if (!panel) return;
        if (isSpecial) special = down ? special | mask : special & ~mask;
        else buttons = down ? buttons | mask : buttons & ~mask;
        combine(callback, eventAge);
    }

    synchronized void contacts(Contact a, Contact b, int generation) { contacts(a, b, generation, 0, -1); }

    synchronized void contacts(Contact a, Contact b, int generation, long callback, long age) {
        if (!panel || generation != panelGeneration) return;
        first = a;
        second = b;
        combine(callback, age);
    }

    synchronized void contacts(Contact a, Contact b) {
        contacts(a, b, panelGeneration);
    }

    synchronized void motion(short[] gyro, short[] accel) { motion(gyro, accel, 0, -1); }

    synchronized void motion(short[] gyro, short[] accel, long callback, long age) {
        if (!panel && !gameplayMotion) return;
        this.gyro = gyro;
        this.accel = accel;
        combine(callback, age);
    }

    private void combine() { combine(0, -1); }

    private void combine(long callback, long eventAge) {
        if (transportStopped) { enqueue(UNAVAILABLE, 0, -1); return; }
        State p = physical;
        enqueue(panel ? new State(true, p.buttons | buttons, p.hat, p.lx, p.ly, p.rx, p.ry, p.lt, p.rt,
                special | (tapClick ? 2 : 0), first, second, gyro, accel, p.attached) :
                gameplayMotion && p.attached ? new State(true, p.buttons, p.hat, p.lx, p.ly, p.rx, p.ry, p.lt, p.rt,
                        p.special, null, null, gyro, accel, true) : p, callback, eventAge);
    }

    synchronized void setGameplayMotion(boolean active) {
        if (transportStopped) active = false;
        if (gameplayMotion == active) return;
        gameplayMotion = active;
        gyro = accel = ZERO;
        combine();
    }

    synchronized void resetMotionCalibration() {
        calibrationEpoch++;
        java.util.Arrays.fill(gyroBias, 0);
    }

    synchronized int readMotionCalibration(float[] target) {
        System.arraycopy(gyroBias, 0, target, 0, 3);
        return calibrationEpoch;
    }

    synchronized boolean saveMotionCalibration(int epoch, float[] source) {
        if (epoch != calibrationEpoch) return false;
        System.arraycopy(source, 0, gyroBias, 0, 3);
        return true;
    }

    private void enqueue(State next, long callback, long eventAge) {
        current = next;
        if (!sending || overflow) return;
        if (!next.attached) queue.clear();
        if (!queue.isEmpty() && queue.peekLast().state.sameDigital(next)) {
            queue.removeLast();
            if (LiveLatency.INSTANCE.enabled(LiveLatency.INPUT)) LiveLatency.INSTANCE.coalesced++;
        }
        if (queue.size() == CAPACITY) {
            overflow = true;
        } else {
            queue.addLast(new Pending(next, callback, eventAge));
        }
        notifyAll();
    }

    volatile boolean eventProtocol;
    void write(OutputStream stream) throws IOException, InterruptedException {
        write(stream, false);
    }

    void write(OutputStream stream, boolean companion) throws IOException, InterruptedException {
        write(stream, companion, () -> { }, ignored -> { });
    }

    void write(OutputStream stream, boolean companion, Runnable firstReport,
            java.util.function.IntConsumer finished) throws IOException, InterruptedException {
        write(stream, companion, firstReport, finished, null);
    }

    void write(OutputStream stream, boolean companion, Runnable firstReport,
            java.util.function.IntConsumer finished, LiveLatency timing) throws IOException, InterruptedException {
        write(stream, companion, firstReport, finished, timing, () -> null);
    }

    void write(OutputStream stream, boolean companion, Runnable firstReport,
            java.util.function.IntConsumer finished, LiveLatency timing,
            java.util.function.Supplier<byte[]> metadata) throws IOException, InterruptedException {
        synchronized (this) {
            sending = true;
            overflow = false;
            queue.clear();
        }
        DataOutputStream output = new DataOutputStream(stream);
        long start = System.nanoTime();
        int written = 0;
        try {
            int payload = companion ? 42 : 20;
            java.nio.ByteBuffer report = java.nio.ByteBuffer.allocate(payload + (timing == null ? 0 :
                    1 + LiveLatency.BYTES + 514 + 2 + AssociationTransfer.REQUEST_BYTES + 25 + 105));
            byte[] previousMetadata = null;
            for (int sequence = 0; !Thread.currentThread().isInterrupted(); sequence++) {
                Pending pending = next(sequence == 0);
                State state = pending.state;
                boolean trace = timing != null && timing.enabled(LiveLatency.INPUT) && pending.callback != 0;
                long dequeued = trace ? System.nanoTime() : 0;
                report.clear();
                report.putInt(sequence).putInt((int)((System.nanoTime() - start) / 1_000_000));
                report.put((byte)(state.attached ? 1 : 0)).put((byte)state.hat).putShort((short)state.buttons);
                report.put((byte)state.lx).put((byte)state.ly).put((byte)state.rx).put((byte)state.ry);
                report.put((byte)state.lt).put((byte)state.rt);
                report.put((byte)(companion ? state.special : 0)).put((byte)(companion && state.physicalAttached ? 1 : 0));
                if (companion) {
                    writeContact(report, state.first);
                    writeContact(report, state.second);
                    for (short axis : state.gyro) report.putShort(axis);
                    for (short axis : state.accel) report.putShort(axis);
                }
                long send = trace ? System.nanoTime() : 0;
                if (timing != null) {
                    timing.append(report, trace, pending.eventAge, pending.callback, pending.created, dequeued, send);
                    byte[] snapshot = metadata.get();
                    if (snapshot != null && snapshot != previousMetadata) {
                        appendMetadata(report, payload, snapshot);
                        previousMetadata = snapshot;
                    }
                    byte[] associationRequest = associationRequestForReport();
                    if (associationRequest != null) {
                        report.put(payload, (byte)(report.get(payload) | AssociationTransfer.REQUEST_FLAG));
                        report.putShort((short)associationRequest.length).put(associationRequest);
                    }
                    byte[] gameControl = associationRequest == null ? gameControlRequestForReport() : null;
                    if (gameControl != null) {
                        report.put(payload, (byte)(report.get(payload) | 64));
                        report.putShort((short)(0x8000 | gameControl.length)).put(gameControl);
                    }
                    if (eventProtocol && companion && (SessionEvents.finishing() || (written & 15) == 0)) {
                        byte[] event = SessionEvents.next(SessionEvents.structured);
                        if (event != null) {
                            report.put(payload, (byte)(report.get(payload) | 128));
                            report.put(event);
                        }
                    }
                }
                output.write(report.array(), 0, report.position());
                output.flush();
                wireFrames++;
                if (companion ? state.physicalAttached : state.attached) wirePhysicalFrames++;
                if (trace) {
                    long completed = System.nanoTime();
                    if (pending.eventAge >= 0) timing.add("Android event to callback", sequence, pending.eventAge,
                            LiveLatency.EVENT_TIMESTAMP_UNCERTAINTY,
                            pending.callback - pending.eventAge - LiveLatency.EVENT_TIMESTAMP_UNCERTAINTY);
                    timing.add("Android acquisition / queue-in", sequence, pending.created - pending.callback, 0, pending.callback);
                    timing.add("Android input queue", sequence, dequeued - pending.created, 0, pending.callback);
                    timing.add("Android report serialization", sequence, send - dequeued, 0, pending.callback);
                    timing.add("Android socket write", sequence, completed - send, 0, pending.callback);
                }
                if (written++ == 0) firstReport.run();
                MotionDelivery delivery = motionDelivery;
                if (companion && delivery != null) delivery.sent(state);
                status = state.attached ? "Sending controller input" : "Waiting for a focused Kishi gamepad";
            }
        } finally {
            synchronized (this) {
                sending = false;
                queue.clear();
                status = "Input disconnected";
            }
            finished.accept(written);
        }
    }

    static void appendMetadata(java.nio.ByteBuffer frame, int flagsAt, byte[] snapshot) {
        frame.put(flagsAt, (byte)(frame.get(flagsAt) | 32));
        frame.putShort((short)snapshot.length).put(snapshot);
    }

    private static void writeContact(java.nio.ByteBuffer report, Contact contact) {
        if (contact == null) report.putInt(0).put((byte)0);
        else contact.write(report);
    }

    private synchronized Pending next(boolean initial) throws InterruptedException, IOException {
        long deadline = System.nanoTime() + 50_000_000;
        while (!initial && !overflow && queue.isEmpty()) {
            long remaining = deadline - System.nanoTime();
            if (remaining <= 0) break;
            java.util.concurrent.TimeUnit.NANOSECONDS.timedWait(this, remaining);
        }
        if (overflow) throw new IOException("The controller input queue overflowed.");
        Pending pending = queue.pollFirst();
        if (pending == null) return new Pending(current);
        if (System.nanoTime() - pending.created > 150_000_000)
            throw new IOException("Pending controller input became stale.");
        return pending;
    }

    static int stick(float value) {
        if (!Float.isFinite(value)) return 128;
        return Math.min(255, Math.max(0, Math.round(128 + value * (value > 0 ? 127 : 128))));
    }

    static int trigger(float value) {
        if (!Float.isFinite(value)) return 0;
        return Math.min(255, Math.max(0, Math.round(value * 255)));
    }

    static int hat(int x, int y) {
        if (y < 0) return x < 0 ? 7 : x > 0 ? 1 : 0;
        if (y > 0) return x < 0 ? 5 : x > 0 ? 3 : 4;
        return x < 0 ? 6 : x > 0 ? 2 : 8;
    }
}
