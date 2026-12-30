package dev.hapticbridge.mobile;

import dev.kishilab.diagnostics.LivePcmBuffer;
import dev.kishilab.diagnostics.LiveLatency;
import java.io.DataInputStream;
import java.io.IOException;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.security.GeneralSecurityException;
import java.security.MessageDigest;
import java.security.cert.CertificateException;
import java.security.cert.X509Certificate;
import javax.net.ssl.SSLContext;
import javax.net.ssl.SSLSocket;
import javax.net.ssl.TrustManager;
import javax.net.ssl.X509TrustManager;

/** TLS receiver. The certificate fingerprint and authorization token are paired out of band. */
public final class WirelessReceiver implements AutoCloseable {
    interface Attempt { boolean retry(); }
    interface RetryWait { boolean await() throws InterruptedException; }

    static void reconnect(java.util.function.BooleanSupplier enabled, Attempt attempt) {
        reconnect(enabled, attempt, () -> { Thread.sleep(1000); return true; });
    }

    static void reconnect(java.util.function.BooleanSupplier enabled, Attempt attempt, RetryWait delay) {
        while (enabled.getAsBoolean() && attempt.retry()) {
            if (!enabled.getAsBoolean()) return;
            try { if (!delay.await()) return; }
            catch (InterruptedException error) { Thread.currentThread().interrupt(); return; }
        }
    }
    static final String PROFILING_WAIT = "Adaptive profiling is running on the PC. Please wait for it to finish.";
    static final String ADAPTER_WAIT = "Game adapter maintenance is in progress on the PC. Please wait for it to finish.";
    static boolean hostGameControlBusy(String status) { return PROFILING_WAIT.equals(status) || ADAPTER_WAIT.equals(status); }
    static final class ProfilingWaitException extends IOException {
        ProfilingWaitException() { super(PROFILING_WAIT); }
    }
    static final class MaintenanceWaitException extends IOException {
        MaintenanceWaitException() { super(ADAPTER_WAIT); }
    }
    static final class PairingException extends IOException {
        PairingException(String message) { super(message); }
    }
    private static final String CONTROLLER_PROTOCOL = "hb-controller-1";
    private static final String CONTROLLER_METADATA_PROTOCOL = "hb-controller-2";
    private static final String CONTROLLER_ASSOCIATION_PROTOCOL = "hb-controller-3";
    private static final String GAME_CONTROL_PROTOCOL = "hb-controller-8";
    private static final String GAME_SETTINGS_PROTOCOL = "hb-controller-9";
    javax.net.SocketFactory socketFactory = javax.net.SocketFactory.getDefault();
    private boolean durableEvents;
    java.util.function.Consumer<byte[]> directOffer = ignored -> {};
    Runnable remoteStop = () -> {};
    boolean isClosed() { return closed; }
    boolean requestControllerDiagnostics;
    boolean requestGameControl;
    boolean requestGameSettings=true;
    volatile boolean controllerDiagnostics;
    private boolean controllerMetadataSupported;
    volatile boolean associationSupported, routeProbeSupported;
    private volatile ControllerReports companionReports;
    volatile byte[] controllerMetadata;
    volatile String controllerError;
    private Socket socket;
    private volatile boolean closed;
    java.util.function.Consumer<byte[]> listening;
    LiveLatency latency;
    Runnable readinessChanged = () -> { };
    java.util.function.Consumer<String> stageChanged = ignored -> { };
    String stage = "Local address";
    volatile long receivedPackets;
    volatile long latePackets;
    volatile long missingPackets;
    volatile double arrivalJitterMs;

    void receive(String host, String fingerprint, String token, LivePcmBuffer output) throws IOException {
        receive(host, fingerprint, token, output, () -> { });
    }

    void receive(String host, String fingerprint, String token, LivePcmBuffer output, Runnable paired)
            throws IOException {
        receive(host, fingerprint, token, output, paired, null);
    }

    void receive(String host, String fingerprint, String token, LivePcmBuffer output, Runnable paired,
            ControllerReports reports)
            throws IOException {
        receive(localAddress(host), 37843, fingerprint, token, output, paired, reports);
    }

    static InetAddress localAddress(String host) throws IOException {
        if (!host.matches("[0-9]{1,3}(\\.[0-9]{1,3}){3}"))
            throw new PairingException("Enter the Windows local IPv4 address.");
        InetAddress address;
        try { address = InetAddress.getByName(host); }
        catch (java.net.UnknownHostException error) { throw new PairingException("Invalid Windows IP address."); }
        if (!address.isSiteLocalAddress() && !address.isLinkLocalAddress())
            throw new PairingException("Enter the Windows local IPv4 address.");
        return address;
    }

    void receive(InetAddress address, int port, String fingerprint, String token, LivePcmBuffer output)
            throws IOException {
        receive(address, port, fingerprint, token, output, () -> { }, null);
    }

    private static SSLContext pinnedContext(byte[] expected) throws GeneralSecurityException {
        SSLContext context = SSLContext.getInstance("TLS");
        context.init(null, new TrustManager[]{new X509TrustManager() {
            @Override public void checkClientTrusted(X509Certificate[] chain, String authType)
                    throws CertificateException { throw new CertificateException("Client certificates unsupported."); }
            @Override public void checkServerTrusted(X509Certificate[] chain, String authType)
                    throws CertificateException {
                try {
                    if (chain == null || chain.length != 1 ||
                            !MessageDigest.isEqual(expected, MessageDigest.getInstance("SHA-256").digest(chain[0].getEncoded())))
                        throw new CertificateException("Host fingerprint mismatch.");
                    chain[0].checkValidity();
                } catch (GeneralSecurityException error) {
                    throw new CertificateException("Host certificate rejected.", error);
                }
            }
            @Override public X509Certificate[] getAcceptedIssuers() { return new X509Certificate[0]; }
        }}, null);
        return context;
    }

    /** Authenticate the candidate route without acquiring the controller or replacing the stream.
     * Returns false for an older host that does not negotiate route probing. */
    static boolean probe(javax.net.SocketFactory factory, String host, String fingerprint, String token)
            throws IOException {
        return probe(factory, localAddress(host), 37843, fingerprint, token);
    }

    static boolean probe(javax.net.SocketFactory factory, InetAddress address, int port, String fingerprint, String token)
            throws IOException {
        byte[] expected = decodeHex(fingerprint), secret = decodeHex(token);
        if (expected.length != 32 || secret.length != 32) throw new PairingException("Invalid pairing values.");
        try (Socket raw = factory.createSocket()) {
            SSLContext context = pinnedContext(expected);
            raw.connect(new InetSocketAddress(address, port), 5000);
            raw.setSoTimeout(5000);
            try (SSLSocket tls = (SSLSocket)context.getSocketFactory().createSocket(raw, address.getHostAddress(), port, true)) {
                tls.setEnabledProtocols(new String[]{"TLSv1.2"});
                javax.net.ssl.SSLParameters parameters = tls.getSSLParameters();
                parameters.setApplicationProtocols(new String[]{"hb-route-probe-1"});
                tls.setSSLParameters(parameters);
                tls.startHandshake();
                if (!"hb-route-probe-1".equals(tls.getApplicationProtocol())) return false;
                tls.getOutputStream().write(secret);
                tls.getOutputStream().flush();
                byte[] reply = new byte[4];
                new DataInputStream(tls.getInputStream()).readFully(reply);
                if (!java.util.Arrays.equals(reply, new byte[]{'H','B','P','R'}))
                    throw new PairingException("Candidate route authorization failed.");
                return true;
            }
        } catch (GeneralSecurityException error) {
            throw new IOException("Candidate route certificate rejected.", error);
        } finally {
            java.util.Arrays.fill(secret, (byte)0);
        }
    }

    void receive(InetAddress address, int port, String fingerprint, String token, LivePcmBuffer output,
            Runnable paired, ControllerReports reports) throws IOException {
        if (closed) throw new IOException("Receiver is closed.");
        byte[] expected = decodeHex(fingerprint);
        byte[] secret = decodeHex(token);
        if (expected.length != 32 || secret.length != 32) throw new PairingException("Pairing values must contain 64 hex digits.");
        try (Socket raw = socketFactory.createSocket()) {
            SSLContext context = pinnedContext(expected);
            synchronized (this) {
                if (closed) {
                    raw.close();
                    throw new IOException("Receiver is closed.");
                }
                socket = raw;
            }
            associationSupported = false;
            companionReports = null;
            stage("TCP connect");
            raw.connect(new InetSocketAddress(address, port), 5000);
            raw.setSoTimeout(5000);
            raw.setTcpNoDelay(true);
            try (SSLSocket tls = (SSLSocket) context.getSocketFactory().createSocket(raw, address.getHostAddress(), port, true)) {
                synchronized (this) {
                    if (closed) throw new IOException("Receiver is closed.");
                    socket = raw;
                }
                tls.setEnabledProtocols(new String[]{"TLSv1.2"});
                if (latency != null) {
                    javax.net.ssl.SSLParameters parameters = tls.getSSLParameters();
                    parameters.setApplicationProtocols(requestGameControl
                            ? (requestGameSettings
                            ? new String[]{GAME_SETTINGS_PROTOCOL,GAME_CONTROL_PROTOCOL,"hb-controller-7","hb-controller-6","hb-controller-5","hb-controller-4",CONTROLLER_ASSOCIATION_PROTOCOL,CONTROLLER_METADATA_PROTOCOL,CONTROLLER_PROTOCOL,LiveLatency.PROTOCOL}
                            : new String[]{GAME_CONTROL_PROTOCOL,"hb-controller-7","hb-controller-6","hb-controller-5","hb-controller-4",CONTROLLER_ASSOCIATION_PROTOCOL,CONTROLLER_METADATA_PROTOCOL,CONTROLLER_PROTOCOL,LiveLatency.PROTOCOL})
                            : requestControllerDiagnostics ? new String[]{"hb-controller-7", "hb-controller-6", "hb-controller-5", "hb-controller-4", CONTROLLER_ASSOCIATION_PROTOCOL, CONTROLLER_METADATA_PROTOCOL, CONTROLLER_PROTOCOL, LiveLatency.PROTOCOL}
                            : new String[]{CONTROLLER_METADATA_PROTOCOL, LiveLatency.PROTOCOL});
                    tls.setSSLParameters(parameters);
                }
                stage("TLS handshake");
                try { tls.startHandshake(); }
                catch (javax.net.ssl.SSLHandshakeException error) {
                    for (Throwable cause = error; cause != null; cause = cause.getCause()) {
                        if (cause instanceof CertificateException)
                            throw new PairingException("Host certificate rejected. Check the Windows fingerprint.");
                    }
                    throw error;
                }
                tls.getOutputStream().write(secret);
                tls.getOutputStream().flush();
                stage("Windows authorization");
                DataInputStream input = new DataInputStream(tls.getInputStream());
                boolean gameSettingsAlpn=GAME_SETTINGS_PROTOCOL.equals(tls.getApplicationProtocol());
                boolean gameControlAlpn = gameSettingsAlpn||GAME_CONTROL_PROTOCOL.equals(tls.getApplicationProtocol());
                routeProbeSupported = gameControlAlpn || "hb-controller-7".equals(tls.getApplicationProtocol());
                boolean structuredEvents = gameControlAlpn || routeProbeSupported || "hb-controller-6".equals(tls.getApplicationProtocol());
                boolean events = structuredEvents || "hb-controller-4".equals(tls.getApplicationProtocol()) ||
                        "hb-controller-5".equals(tls.getApplicationProtocol());
                durableEvents = structuredEvents || "hb-controller-5".equals(tls.getApplicationProtocol());
                boolean associationAlpn = gameControlAlpn || events || CONTROLLER_ASSOCIATION_PROTOCOL.equals(tls.getApplicationProtocol());
                boolean gameControlReady = gameControlAlpn;
                controllerMetadataSupported = associationAlpn || CONTROLLER_METADATA_PROTOCOL.equals(tls.getApplicationProtocol());
                controllerDiagnostics = controllerMetadataSupported || CONTROLLER_PROTOCOL.equals(tls.getApplicationProtocol());
                int version = readVersion(input, reports != null, controllerDiagnostics, associationAlpn);
                boolean associationReady = associationAlpn && version == 0x48423036 && reports != null;
                companionReports = reports;
                if (reports != null) reports.setAssociationProtocolSupported(associationReady);
                if (reports != null) reports.setGameControlProtocolSupported(gameControlReady && version == 0x48423036,gameSettingsAlpn);
                associationSupported = associationReady;
                LiveLatency timing = latency != null &&
                        (controllerDiagnostics || LiveLatency.PROTOCOL.equals(tls.getApplicationProtocol())) ? latency : null;
                if (latency != null) latency.begin(version != 0x48423033, timing != null);
                if (timing != null) {
                    timing.synchronize(input, new java.io.DataOutputStream(tls.getOutputStream()));
                    output.setLatency(timing);
                }
                if (reports != null) reports.standalone = version == 0x48423035 || version == 0x48423036;
                stage("Streaming");
                if (reports != null) reports.eventProtocol = events && associationReady;
                if (events) SessionEvents.replay(durableEvents);
                paired.run();
                tls.setSoTimeout(600);
                if (version == 0x48423033) {
                    if (reports != null) reports.status = "Windows is in haptics-only mode";
                    Thread telemetry = timing != null ? startHeartbeat(tls, timing) : null;
                    try { readFrames(input, output, () -> System.nanoTime() / 1_000_000, null, timing); }
                    finally {
                        if (reports != null) reports.status = "Input disconnected";
                        if (telemetry != null) {
                            telemetry.interrupt();
                            try { raw.close(); }
                            finally { join(telemetry); }
                        }
                    }
                } else {
                    boolean companion = version == 0x48423035 || version == 0x48423036;
                    Thread writer = new Thread(() -> {
                        try {
                            SessionEvents.structured = structuredEvents;
                            reports.write(tls.getOutputStream(), companion,
                                    () -> stageChanged.accept("First controller report flushed"),
                                    count -> stageChanged.accept("Controller writer ended reports=" + count), timing,
                                    () -> controllerMetadataSupported ? controllerMetadata : null);
                        }
                        catch (InterruptedException error) { Thread.currentThread().interrupt(); }
                        catch (IOException error) { try { raw.close(); } catch (IOException ignored) { } }
                    }, "haptic-controller-input");
                    writer.start();
                    try { readFrames(input, output, () -> System.nanoTime() / 1_000_000,
                            companion ? reports : null, timing, associationSupported); }
                    finally {
                        reports.loseCompanion();
                        reports.endAssociationConnection();
                        writer.interrupt();
                        try { raw.close(); }
                        finally {
                            try { writer.join(); }
                            catch (InterruptedException error) { Thread.currentThread().interrupt(); }
                        }
                    }
                }
            }
        } catch (GeneralSecurityException error) {
            throw new IOException("TLS setup failed.", error);
        } finally {
            if (latency != null) latency.end();
            if (reports != null) {
                reports.standalone = false;
                reports.endAssociationConnection();
            }
            companionReports = null;
            associationSupported = false;
            synchronized (this) { socket = null; }
            java.util.Arrays.fill(secret, (byte)0);
        }
    }

    private Thread startHeartbeat(javax.net.ssl.SSLSocket tls, LiveLatency timing) throws IOException {
        java.io.OutputStream stream = tls.getOutputStream();
        Thread thread = new Thread(() -> {
            java.nio.ByteBuffer buffer = java.nio.ByteBuffer.allocate(1 + LiveLatency.BYTES + 514);
            byte[] previousMetadata = null;
            try {
                while (!Thread.currentThread().isInterrupted()) {
                    buffer.clear();
                    timing.append(buffer, false, 0, 0, 0, 0, 0);
                    byte[] snapshot = controllerMetadataSupported ? controllerMetadata : null;
                    if (snapshot != null && snapshot != previousMetadata) {
                        ControllerReports.appendMetadata(buffer, 0, snapshot);
                        previousMetadata = snapshot;
                    }
                    stream.write(buffer.array(), 0, buffer.position());
                    stream.flush();
                    Thread.sleep(timing.enabled(LiveLatency.HAPTIC) ? 50 : 150);
                }
            } catch (InterruptedException stopped) {
                Thread.currentThread().interrupt();
            } catch (IOException error) {
                try { tls.close(); } catch (IOException ignored) { }
            }
        }, "haptic-latency-receipts");
        thread.start();
        return thread;
    }

    private static void join(Thread thread) {
        try { thread.join(); }
        catch (InterruptedException error) { Thread.currentThread().interrupt(); }
    }

    private void stage(String next) {
        stage = next;
        stageChanged.accept(next);
    }

    void readFrames(DataInputStream input, LivePcmBuffer output, java.util.function.LongSupplier clock) throws IOException {
        readFrames(input, output, clock, null, null);
    }

    private void readFrames(DataInputStream input, LivePcmBuffer output, java.util.function.LongSupplier clock,
            ControllerReports companion, LiveLatency timing) throws IOException {
        readFrames(input, output, clock, companion, timing, false);
    }

    private void readFrames(DataInputStream input, LivePcmBuffer output, java.util.function.LongSupplier clock,
            ControllerReports companion, LiveLatency timing, boolean associationProtocol) throws IOException {
        byte[] extension = timing == null ? null : new byte[LiveLatency.BYTES];
        java.nio.ByteBuffer metadata = extension == null ? null : java.nio.ByteBuffer.wrap(extension);
        byte[] payload = new byte[960];
        short[] samples = new short[480];
        long previous = -1;
        long lastAccepted = -1;
        long lateSince = Long.MIN_VALUE;
        long previousTime = -1;
        long previousArrival = -1;
        long offset = Long.MAX_VALUE;
        long windowStart = 0;
        long audioOffset = Long.MAX_VALUE, audioWindow = 0, previousAudioTime = -1;
        while (!closed) {
            long sequence = input.readLong();
            long sent = input.readLong();
            input.readFully(payload);
            LiveLatency.Mark mark = null;
            if (timing != null) {
                int flags = input.readUnsignedByte();
                if ((flags & ~7) != 0) throw new IOException("Invalid Windows latency flags.");
                timing.remote = flags & 3;
                if ((flags & LiveLatency.DATA) != 0) {
                    input.readFully(extension);
                    long received = System.nanoTime();
                    timing.updateClock(metadata, received);
                    timing.inputEcho(metadata);
                    if (sequence >= 0 && metadata.getLong(8) != 0 && timing.enabled(LiveLatency.HAPTIC))
                        mark = new LiveLatency.Mark(sequence, metadata.getLong(0), metadata.getLong(8),
                                metadata.getLong(16), metadata.getLong(24), received, metadata.getLong(32) != 0);
                }
            }
            long now = clock.getAsLong();
            if (sequence == -2 && companion != null) {
                if (payload[0] != 0 && payload[0] != 1) throw new IOException("Invalid controller status.");
                if (payload[0] == 1) companion.companionReady = true;
                else companion.loseCompanion();
                readinessChanged.run();
                continue;
            }
            if (sequence == -4 && companion != null && controllerDiagnostics) {
                int length = (payload[0] & 255) << 8 | (payload[1] & 255);
                if (length > payload.length - 2) throw new IOException("Invalid Windows controller diagnostic.");
                controllerError = length == 0 ? null :
                        new String(payload, 2, length, java.nio.charset.StandardCharsets.UTF_8);
                readinessChanged.run();
                continue;
            }
            if (sequence == -8 && companion != null && durableEvents) {
                java.nio.ByteBuffer ack = java.nio.ByteBuffer.wrap(payload);
                SessionEvents.acknowledge(ack.getLong(), ack.getLong());
                continue;
            }
            if (sequence == -9 && companion != null && companion.gameControlProtocolSupported()) {
                companion.acceptGameCatalog(payload,sent==1);
                continue;
            }
            if (sequence == -7 && companion != null && companion.eventProtocol) {
                remoteStop.run();
                // Keep the writer and acknowledgement reader alive for the bounded final flush.
                continue;
            }
            if (sequence == -6 && companion != null && companion.eventProtocol) {
                int size = (payload[0] & 255) << 8 | (payload[1] & 255);
                if (size > 0 && size <= 958) directOffer.accept(java.util.Arrays.copyOfRange(payload, 2, size + 2));
                java.util.Arrays.fill(payload, (byte)0);
                continue;
            }
            if (sequence == -5 && companion != null && associationProtocol) {
                companion.acceptAssociationResponse(payload);
                continue;
            }
            if (sequence == -3 && companion != null) {
                if (sent < previousAudioTime || sent < 0 || sent > 86_400_000)
                    throw new IOException("Invalid listening sound timestamp.");
                previousAudioTime = sent;
                long observed = now - sent;
                if (audioOffset == Long.MAX_VALUE) { audioOffset = observed; audioWindow = now; }
                long drift = (now - audioWindow) / 1000;
                if (observed - audioOffset <= 100 + drift) {
                    audioOffset = Math.min(audioOffset + drift, observed);
                    if (drift > 0) audioWindow = now;
                    if (listening != null) listening.accept(payload);
                }
                continue;
            }
            if (sequence < -1 || sent < 0 || sent > 86_400_000)
                throw new IOException("Invalid or stale PCM frame.");
            if (sequence == -1) {
                output.markIdle();
                lastAccepted = -1;
                lateSince = Long.MIN_VALUE;
                continue;
            }
            if (sequence <= previous || sent < previousTime)
                throw new IOException("Invalid or stale PCM frame.");
            if (previousArrival >= 0 && previousTime >= 0) {
                double variation = Math.abs((now - previousArrival) - (sent - previousTime));
                arrivalJitterMs += (variation - arrivalJitterMs) / 16;
            }
            previousArrival = now;
            previousTime = sent;
            if (previous >= 0) missingPackets += sequence - previous - 1;
            if (timing != null && timing.enabled(LiveLatency.HAPTIC)) timing.missing = missingPackets;
            previous = sequence;
            long observed = now - sent;
            if (offset == Long.MAX_VALUE) { offset = observed; windowStart = now; }
            long driftAllowance = (now - windowStart) / 1000;
            if (observed - offset > 60 + driftAllowance) {
                // Preserve already-queued PCM, but never play this delayed record.
                if (lateSince == Long.MIN_VALUE) lateSince = now;
                if (now - lateSince >= 500) throw new IOException("Windows PCM remained late for 500 ms.");
                latePackets++;
                if (timing != null && timing.enabled(LiveLatency.HAPTIC)) timing.late = latePackets;
                continue;
            }
            lateSince = Long.MIN_VALUE;
            offset = Math.min(offset + driftAllowance, observed);
            if (driftAllowance > 0) windowStart = now;
            if (lastAccepted >= 0) output.concealGap(sequence - lastAccepted - 1);
            decodePayload(payload, samples);
            if (mark == null) output.submit(samples);
            else output.submit(samples, mark);
            receivedPackets++;
            lastAccepted = sequence;
        }
    }

    static int readVersion(DataInputStream input, boolean controller) throws IOException {
        return readVersion(input, controller, false);
    }

    static int readVersion(DataInputStream input, boolean controller, boolean diagnostics) throws IOException {
        return readVersion(input, controller, diagnostics, false);
    }

    static int readVersion(DataInputStream input, boolean controller, boolean diagnostics,
            boolean associationProtocol) throws IOException {
        int version = input.readInt();
        if (version == 0x48424e4f) throw new PairingException("Pairing rejected. Check the Windows token.");
        if (version == 0x48424345 && diagnostics) {
            int length = input.readUnsignedShort();
            if (length == 0 || length > 958) throw new IOException("Invalid Windows controller diagnostic.");
            byte[] text = new byte[length];
            input.readFully(text);
            String reason = new String(text, java.nio.charset.StandardCharsets.UTF_8);
            if (PROFILING_WAIT.equals(reason)) throw new ProfilingWaitException();
            if (ADAPTER_WAIT.equals(reason)) throw new MaintenanceWaitException();
            throw new PairingException(reason);
        }
        if (version == 0x48423036 && (!controller || !diagnostics || !associationProtocol))
            throw new PairingException("Windows and Mobile need compatible HapticBridge versions.");
        if (version != 0x48423033 && version != 0x48423034 && version != 0x48423035 && version != 0x48423036)
            throw new PairingException("Windows and Mobile need compatible HapticBridge versions.");
        if ((version == 0x48423034 || version == 0x48423035 || version == 0x48423036) && !controller)
            throw new PairingException("Windows and Mobile need compatible HapticBridge versions.");
        return version;
    }

    AssociationTransfer.Transfer requestAssociation(AssociationTransfer.Transfer transfer) throws IOException {
        ControllerReports reports = companionReports;
        if (!associationSupported || reports == null)
            throw new IOException("Update Windows HapticBridge to enable automatic Apollo association.");
        return reports.requestAssociation(transfer);
    }

    void cancelAssociation(AssociationTransfer.Transfer transfer) {
        ControllerReports reports = companionReports;
        if (reports != null) reports.cancelAssociation(transfer);
    }

    public static void decodePayload(byte[] payload, short[] samples) {
        for (int i = 0; i < samples.length; i++)
            samples[i] = (short)((payload[i * 2] & 255) | (payload[i * 2 + 1] << 8));
    }

    private static byte[] decodeHex(String value) throws IOException {
        if (value == null || (value.length() & 1) != 0 || value.length() > 64)
            throw new PairingException("Invalid pairing value.");
        byte[] bytes = new byte[value.length() / 2];
        for (int i = 0; i < bytes.length; i++) {
            int high = Character.digit(value.charAt(i * 2), 16);
            int low = Character.digit(value.charAt(i * 2 + 1), 16);
            if (high < 0 || low < 0) throw new PairingException("Invalid pairing value.");
            bytes[i] = (byte)((high << 4) | low);
        }
        return bytes;
    }

    @Override public synchronized void close() {
        closed = true;
        Socket current = socket;
        if (current != null) try { current.close(); } catch (IOException ignored) { }
    }
}
