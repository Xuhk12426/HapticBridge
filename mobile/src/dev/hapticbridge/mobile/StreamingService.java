package dev.hapticbridge.mobile;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.hardware.input.InputManager;
import android.hardware.usb.UsbDevice;
import android.hardware.usb.UsbManager;
import android.os.IBinder;
import android.os.Handler;
import android.os.Looper;
import android.os.PowerManager;
import android.os.SystemClock;
import dev.kishilab.diagnostics.HyperSenseOutput;
import dev.kishilab.diagnostics.SensaHdOutput;
import dev.kishilab.diagnostics.SensaHdProtocol;
import dev.kishilab.diagnostics.CortexConfiguration;
import dev.kishilab.diagnostics.HapticSignalStats;
import dev.kishilab.diagnostics.LivePcmBuffer;
import dev.kishilab.diagnostics.PcmPlayback;

/** Owns the streaming session independently of the foreground Activity. */
public final class StreamingService extends Service {
    static volatile String status = "Disconnected";
    static volatile boolean authenticated;
    static volatile String connectedAddress, connectedName;
    static boolean canSwitchNetwork() {
        StreamingService service = owner;
        return service != null && !service.stopping;
    }
    static boolean acceptsController() {
        StreamingService service = owner;
        return authenticated && service != null && !service.stopping;
    }
    static boolean stoppingSession() {
        StreamingService service = owner;
        return service != null && service.stopping;
    }
    static void requestUserStop() {
        StreamingService service = owner;
        if (service != null) service.stopSession();
    }
    public static String activeAddress() { return authenticated ? connectedAddress : null; }
    private volatile String finalStatus;
    static volatile Runnable readinessObserver;

    private static void notifyReadiness() {
        StreamingService service = owner;
        if (service != null) service.requestMetadata();
        Runnable observer = readinessObserver;
        if (observer != null) observer.run();
    }
    static final ControllerReports controllerReports = new ControllerReports();
    static volatile boolean running;
    static volatile int strength = 100;
    static volatile boolean autoReconnect = true;
    static final String FIRMWARE_NATIVE = "HyperSense Native";
    static volatile String activeProfile = "";
    private static volatile int leftStrength = 100, rightStrength = 100;
    private DirectRoute direct;
    private volatile boolean stopping;
    private volatile WirelessReceiver receiver;
    private final StreamingUsbState<UsbDevice> usbState = new StreamingUsbState<>();
    private volatile String usbError;
    private volatile LivePcmBuffer buffer;
    private final Handler main = new Handler(Looper.getMainLooper());
    private final java.util.concurrent.CountDownLatch stopRequested = new java.util.concurrent.CountDownLatch(1);
    private int serviceStartId;
    private boolean destroyed;
    private final WirelessConnectionIntent.Settlement settlement = new WirelessConnectionIntent.Settlement();
    private final WirelessConnectionIntent.StopCleanup stopCleanup = new WirelessConnectionIntent.StopCleanup();
    private long sessionId;
    private InputManager inputDevices;
    private volatile int artemisStage;
    private final Runnable publishMetadata = () -> {
        WirelessReceiver network = receiver;
        if (network == null || stopping) return;
        UsbManager usb = getSystemService(UsbManager.class);
        UsbDevice device = UsbController.findCompatible(usb);
        byte[] snapshot = ControllerMetadata.snapshot(inputDevices, usb, device,
                controllerReports.physicalState().attached, usbState.ready(device),
                rendererLabel(device), strength, artemisStage);
        if (!java.util.Arrays.equals(snapshot, network.controllerMetadata)) {
            network.controllerMetadata = snapshot;
            if (device != null) {
                SessionEvents.metric(SessionEvents.Event.USB_VENDOR, device.getVendorId());
                SessionEvents.metric(SessionEvents.Event.USB_PRODUCT, device.getProductId());
                SessionEvents.metric(SessionEvents.Event.USB_REVISION, usbRevision(device));
                if (UsbController.approvedSensa(device)) {
                    android.content.SharedPreferences preferences = getSharedPreferences("appearance_and_features", MODE_PRIVATE);
                    dev.kishilab.diagnostics.SensaHdProtocol.Route route =
                            dev.kishilab.diagnostics.SensaHdProtocol.Route.identify(device.getVendorId(), device.getProductId());
                    String revision = route != null && route.title.equals(preferences.getString("lastController", null))
                            ? preferences.getString("lastFirmware", "") : "";
                    if (revision.matches("[0-9]{1,3}(\\.[0-9]{1,3}){3}")) {
                        long packed = 0;
                        boolean valid = true;
                        for (String part : revision.split("\\.")) {
                            int component = Integer.parseInt(part);
                            if (component > 255) valid = false;
                            packed = (packed << 8) | (component & 255);
                        }
                        if (valid) SessionEvents.metric(SessionEvents.Event.FIRMWARE_REPORTED, packed);
                    }
                }
            }
        }
    };

    private static int usbRevision(UsbDevice device) {
        // bcdDevice describes the USB device revision and is not a firmware version.
        try {
            String[] parts = device.getVersion().split("\\.");
            return parts.length == 2 ? (Integer.parseInt(parts[0], 16) << 8) | Integer.parseInt(parts[1], 16) : 0;
        } catch (RuntimeException unavailable) { return 0; }
    }

    private void requestMetadata() {
        if (!main.hasCallbacks(publishMetadata)) main.post(publishMetadata);
    }

    void setArtemisStage(int stage) {
        artemisStage = stage;
        requestMetadata();
    }

    private final InputManager.InputDeviceListener controllerTopology = new InputManager.InputDeviceListener() {
        @Override public void onInputDeviceAdded(int id) { requestMetadata(); }
        @Override public void onInputDeviceChanged(int id) { requestMetadata(); }
        @Override public void onInputDeviceRemoved(int id) { requestMetadata(); }
    };

    static final int DEFAULT_NATIVE_MASTER = 33;

    static CortexConfiguration.Sensitivity nativeSensitivity(Context context) {
        int value = context.getSharedPreferences("appearance_and_features", MODE_PRIVATE)
                .getInt("nativeSensitivity", CortexConfiguration.Sensitivity.MEDIUM.ordinal());
        CortexConfiguration.Sensitivity[] choices = CortexConfiguration.Sensitivity.values();
        return value >= 0 && value < choices.length ? choices[value] : CortexConfiguration.Sensitivity.MEDIUM;
    }

    static CortexConfiguration nativeConfiguration(Context context) {
        android.content.SharedPreferences settings = context.getSharedPreferences("appearance_and_features", MODE_PRIVATE);
        int master = DEFAULT_NATIVE_MASTER;
        if (settings.getBoolean("linkNativeMasterToMedia", false)) {
            android.media.AudioManager audio = context.getSystemService(android.media.AudioManager.class);
            if (audio != null) {
                int stream = android.media.AudioManager.STREAM_MUSIC;
                int minimum = audio.getStreamMinVolume(stream);
                int range = audio.getStreamMaxVolume(stream) - minimum;
                master = range > 0 ? 100 * (audio.getStreamVolume(stream) - minimum) / range : 0;
            }
        }
        return new CortexConfiguration(nativeSensitivity(context), Math.max(0, Math.min(100, master)));
    }

    private static final java.util.concurrent.ThreadPoolExecutor DIAGNOSTICS =
            new java.util.concurrent.ThreadPoolExecutor(1, 1, 15, java.util.concurrent.TimeUnit.SECONDS,
                    new java.util.concurrent.ArrayBlockingQueue<>(16), task -> {
                Thread thread = new Thread(task, "haptic-diagnostics");
                thread.setDaemon(true);
                return thread;
            }, new java.util.concurrent.ThreadPoolExecutor.DiscardOldestPolicy());

    private void diagnostic(String message) {
        String entry = "session=" + sessionId + " " + message;
        android.util.Log.i("HapticBridgeStream", entry);
        saveDiagnostic(this, entry);
    }

    static void recordMotion(Context context, String result) {
        StreamingService service = owner;
        String entry = "session=" + (service == null ? "none" : service.sessionId) + " Motion " +
                result.replace('\n', ' ');
        android.util.Log.i("HapticBridgeMotion", entry);
        saveDiagnostic(context.getApplicationContext(), entry);
    }

    private static void saveDiagnostic(Context context, String entry) {
        long timestamp = System.currentTimeMillis();
        DIAGNOSTICS.execute(() -> {
            try {
                java.io.File directory = context.getExternalFilesDir(null);
                if (directory == null) return;
                HapticDiagnosticLog.append(directory, timestamp, entry);
            } catch (java.io.IOException | SecurityException error) {
                android.util.Log.w("HapticBridgeStream", "Could not save streaming diagnostics", error);
            }
        });
    }

    private final BroadcastReceiver detach = new BroadcastReceiver() {
        @Override public void onReceive(Context context, Intent intent) {
            UsbDevice removed = intent.getParcelableExtra(UsbManager.EXTRA_DEVICE);
            if (UsbManager.ACTION_USB_DEVICE_ATTACHED.equals(intent.getAction())) {
                requestMetadata();
                return;
            }
            if (removed != null && usbState.ready(removed)) diagnostic("Kishi USB detached");
            UsbController.forgetSensa(removed);
            usbState.detach(removed, SystemClock.elapsedRealtimeNanos());
            notifyReadiness();
        }
    };

    @Override public void onCreate() {
        super.onCreate();
        SessionEvents.initialize(getFilesDir());
        NotificationManager manager = (NotificationManager)getSystemService(NOTIFICATION_SERVICE);
        manager.createNotificationChannel(new NotificationChannel("haptics", "Haptic streaming",
                NotificationManager.IMPORTANCE_LOW));
        Intent open = new Intent(this, MainActivity.class)
                .setAction(MainActivity.ACTION_SHOW_DASHBOARD)
                .addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        PendingIntent content = PendingIntent.getActivity(this, 0, open, PendingIntent.FLAG_IMMUTABLE);
        Intent stop = new Intent(this, StreamingService.class).setAction("stop");
        PendingIntent stopAction = PendingIntent.getService(this, 0, stop, PendingIntent.FLAG_IMMUTABLE);
        Notification notification = new Notification.Builder(this, "haptics")
                .setSmallIcon(android.R.drawable.stat_sys_data_bluetooth)
                .setContentTitle(getApplicationInfo().loadLabel(getPackageManager()))
                .setContentText("Wireless haptic streaming active")
                .setContentIntent(content)
                .addAction(new Notification.Action.Builder(null, "Stop", stopAction).build())
                .setOngoing(true).build();
        startForeground(1, notification);
        IntentFilter topology = new IntentFilter(UsbManager.ACTION_USB_DEVICE_DETACHED);
        topology.addAction(UsbManager.ACTION_USB_DEVICE_ATTACHED);
        if (android.os.Build.VERSION.SDK_INT >= 33)
            registerReceiver(detach, topology, 4); // RECEIVER_NOT_EXPORTED
        else registerReceiver(detach, topology);
        inputDevices = getSystemService(InputManager.class);
        if (inputDevices != null) inputDevices.registerInputDeviceListener(controllerTopology, main);
    }

    @Override public int onStartCommand(Intent intent, int flags, int startId) {
        serviceStartId = startId;
        if (intent == null) { stopSelfResult(startId); return START_NOT_STICKY; }
        if ("stop".equals(intent.getAction())) {
            stopSession();
            stopSelf();
            return START_NOT_STICKY;
        }
        if (owner != null) {
            if (owner != this || stopping && settlement.workerSettled()) stopSelfResult(startId);
            return START_NOT_STICKY;
        }
        String host = intent.getStringExtra("host");
        String fingerprint = intent.getStringExtra("fingerprint");
        String hostName = intent.getStringExtra("hostName");
        String token = intent.getStringExtra("token");
        boolean resolveSavedAddress = intent.getBooleanExtra("resolveSavedAddress", false);
        strength = Math.max(0, Math.min(100, intent.getIntExtra("strength", 100)));
        UsbManager usb = (UsbManager)getSystemService(USB_SERVICE);
        if (host == null || fingerprint == null || token == null) {
            status = "Pairing information unavailable";
            stopSelf();
            return START_NOT_STICKY;
        }
        direct = new DirectRoute(this, fingerprint, token);
        CortexConfiguration configuration = nativeConfiguration(this);
        String profile = rendererFor(UsbController.findCompatible(usb));
        // Keep the compact legacy renderer field unspecified. The session metadata
        // carries the current HyperSense or Sensa HD renderer name.
        dev.kishilab.diagnostics.LiveLatency.INSTANCE.profileId = 0;
        activeProfile = profileDescription(profile, configuration);
        dev.kishilab.diagnostics.LiveLatency.INSTANCE.profile = activeProfile +
                " · strength " + strength + " · grip trims " + leftStrength + "/" + rightStrength;
        long sessionStarted = SystemClock.elapsedRealtime();
        sessionId = sessionStarted;
        if (SensaHdProtocol.PROFILE.equals(profile) || profile.startsWith("Profile G ·")) {
            diagnostic("Wireless session start profile=" + profile + " inputPairsPerSec=4000");
        } else {
            diagnostic("Wireless session start profile=" + profile + " targetPairsPerSec=4000" +
                    " commandedMasterVolume=" + configuration.masterVolume +
                    " commandedSensitivity=" + configuration.sensitivity.value);
        }
        profilingWait.clear(); adapterWait.clear();
        owner = this;
        controllerReports.startTransport();
        controllerReports.physicalReadinessChanged = this::requestMetadata;
        status = "Connecting to Windows companion…";
        running = true;
        notifyReadiness();
        PowerManager power = (PowerManager)getSystemService(POWER_SERVICE);
        PowerManager.WakeLock wake = power.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "HapticBridge:stream");
        wake.acquire();
        Thread worker = new Thread(() -> {
            try {
                String[] address = { host };
                int[] attempts = { 0 };
                int[] failures = { 0 };
                WirelessReceiver.reconnect(() -> !stopping, () -> {
                    controllerReports.resetMotionCalibration();
                    SessionEvents.begin(fingerprint);
                    int attempt = ++attempts[0];
                    HapticSignalStats stats = new HapticSignalStats();
                    LivePcmBuffer current = LivePcmBuffer.firmwareNative(stats);
                    buffer = current;
                    current.setStrength(strength);
                    current.setGripStrength(leftStrength, rightStrength);
                    WirelessReceiver network = new WirelessReceiver();
                    network.requestGameControl = getSharedPreferences("appearance_and_features", MODE_PRIVATE)
                            .getBoolean("remoteGameHapticsOptIn", false);
                    String target = direct.target(network);
                    network.directOffer = data -> direct.offer(network, data);
                    network.remoteStop = () -> {
                        finalStatus = "Windows paused Wireless. Resume it on the PC, then connect again.";
                        stopSession();
                        notifyReadiness();
                    };
                    network.latency = dev.kishilab.diagnostics.LiveLatency.INSTANCE;
                    network.readinessChanged = StreamingService::notifyReadiness;
                    network.stageChanged = stage -> {
                        int code = "TCP connect".equals(stage) ? 1 : "TLS handshake".equals(stage) ? 2 :
                                "Windows authorization".equals(stage) ? 3 : "Streaming".equals(stage) ? 4 : 0;
                        if (code != 0) SessionEvents.metric(SessionEvents.Event.NETWORK_STAGE, code);
                        diagnostic("attempt=" + attempt + " " + stage);
                    };
                    receiver = network;
                    if (stopping) {
                        network.close();
                        current.close();
                        receiver = null;
                        buffer = null;
                        return false;
                    }
                    status = profilingWait.confirmed() ? WirelessReceiver.PROFILING_WAIT : adapterWait.confirmed()?WirelessReceiver.ADAPTER_WAIT:"Connecting to Windows companion · attempt " + attempt;
                    authenticated = false;
                    java.util.concurrent.atomic.AtomicBoolean networkEnded = new java.util.concurrent.atomic.AtomicBoolean();
                    java.util.concurrent.atomic.AtomicBoolean rejected = new java.util.concurrent.atomic.AtomicBoolean();
                    java.util.concurrent.atomic.AtomicBoolean paired = new java.util.concurrent.atomic.AtomicBoolean();
                    Thread receive = new Thread(() -> {
                        try (ListeningAudio listening = new ListeningAudio()) {
                            network.listening = listening::offer;
                            if (target == null && (attempt > 1 || resolveSavedAddress)) {
                                diagnostic("attempt=" + attempt + " Rediscovering Windows");
                                String relocated = HostDiscovery.locate(fingerprint, address[0]);
                                if (!relocated.equals(address[0])) diagnostic("attempt=" + attempt + " Saved address relocated");
                                address[0] = relocated;
                            }
                            if (stopping) return;
                            network.receive(target == null ? address[0] : target, fingerprint, token, current, () -> {
                                if (target != null && !direct.verified()) { network.close(); return; }
                                if (stopping) return;
                                diagnostic("attempt=" + attempt + " Authenticated Windows Wi-Fi session");
                                connectedAddress = target == null ? address[0] : target;
                                connectedName = hostName;
                                SessionEvents.add(SessionEvents.Event.AUTHENTICATED);
                                profilingWait.clear(); adapterWait.clear();
                                authenticated = true;
                                status = "Paired. Waiting for haptics";
                                failures[0] = 0;
                                paired.set(true);
                                notifyReadiness();
                            }, controllerReports);
                        }
                        catch (WirelessReceiver.ProfilingWaitException error) {
                            if (!stopping) {
                                adapterWait.clear();profilingWait.confirmedWait();
                                status = error.getMessage();
                                notifyReadiness();
                            }
                        }
                        catch (WirelessReceiver.MaintenanceWaitException error) {
                            if (!stopping) {
                                profilingWait.clear();adapterWait.confirmedWait();
                                status = error.getMessage();
                                notifyReadiness();
                            }
                        }
                        catch (WirelessReceiver.PairingException error) {
                            profilingWait.clear(); adapterWait.clear();
                            SessionEvents.add(SessionEvents.Event.REJECTED);
                            rejected.set(true);
                            if (!stopping) diagnostic("attempt=" + attempt + " Pairing rejected stage=" + network.stage);
                            if (!stopping) finalStatus = status = error.getMessage();
                        }
                        catch (java.io.EOFException error) {
                            profilingWait.unavailable(); adapterWait.unavailable();
                            if (!stopping) logLoss("Windows closed the stream. Reconnecting.",
                                    "attempt=" + attempt + " Peer closed stage=" + network.stage);
                        }
                        catch (java.net.SocketTimeoutException error) {
                            profilingWait.unavailable(); adapterWait.unavailable();
                            SessionEvents.metric(SessionEvents.Event.AUTH_TIMEOUT, 1);
                            if (!stopping) logLoss("Windows stopped responding. Reconnecting.",
                                    "attempt=" + attempt + " Timeout stage=" + network.stage);
                        }
                        catch (Exception error) {
                            profilingWait.unavailable(); adapterWait.unavailable();
                            if (!stopping) logLoss("PC connection interrupted. Checking the network…",
                                    "attempt=" + attempt + " Failure stage=" + network.stage +
                                            " error=" + error.getClass().getSimpleName() + " detail=" + error.getMessage());
                        }
                        finally {
                            authenticated = false;
                            if (!stopping && paired.get() && !direct.switching()) {
                                SessionEvents.add(SessionEvents.Event.LOST);
                            }
                            networkEnded.set(true);
                            current.close();
                            usbState.stop(SystemClock.elapsedRealtimeNanos());
                            notifyReadiness();
                        }
                    }, "haptic-network");
                    receive.start();
                    RouteQuality routeQuality = new RouteQuality();
                    long nextQualityCheck = SystemClock.elapsedRealtime() + 5000;
                    UsbDevice rejectedConfiguration = null;
                    try {
                        while (!stopping && !networkEnded.get()) {
                            if (!paired.get()) {
                                Thread.sleep(25);
                                continue;
                            }
                            long now = SystemClock.elapsedRealtime();
                            if (now >= nextQualityCheck) {
                                nextQualityCheck = now + 5000;
                                SessionEvents.metric(SessionEvents.Event.STREAM_PACKETS, network.receivedPackets);
                                SessionEvents.metric(SessionEvents.Event.STREAM_GAPS, network.missingPackets);
                                SessionEvents.metric(SessionEvents.Event.STREAM_LATE, network.latePackets);
                                SessionEvents.metric(SessionEvents.Event.NETWORK_JITTER_MS, Math.round(network.arrivalJitterMs));
                                SessionEvents.metric(SessionEvents.Event.AUDIO_UNDERRUN_PAIRS, current.underrunPairs());
                                SessionEvents.metric(SessionEvents.Event.AUDIO_RECOVERIES, current.timingRecoveries());
                                SessionEvents.metric(SessionEvents.Event.AUDIO_DISCARDED_PAIRS, current.droppedPairs());
                                if (target != null && routeQuality.sample(network.receivedPackets,
                                        network.missingPackets, network.latePackets, network.arrivalJitterMs)) {
                                    SessionEvents.add(SessionEvents.Event.HOTSPOT_FALLBACK);
                                    diagnostic("Direct route sustained packet degradation; restoring ordinary network");
                                    direct.fallback();
                                    network.close();
                                    break;
                                }
                            }
                            UsbDevice attached = UsbController.findCompatible(usb);
                            if (attached == null || !usb.hasPermission(attached)) {
                                rejectedConfiguration = null;
                                usbError = null;
                                if (!networkEnded.get())
                                    status = "Paired. Waiting for Kishi USB · " + network.receivedPackets + " PCM packets received";
                                Thread.sleep(50);
                                continue;
                            }
                            if (retryDevice != null) {
                                if (attached.equals(retryDevice)) {
                                    rejectedConfiguration = null;
                                    usbError = null;
                                }
                                retryDevice = null;
                            }
                            if (attached.equals(rejectedConfiguration)) {
                                Thread.sleep(50);
                                continue;
                            }
                            long usbStarted = SystemClock.elapsedRealtime();
                            PcmPlayback.Stop stop = new PcmPlayback.Stop();
                            if (!OutputGate.INSTANCE.beginLive(stop)) {
                                current.discard();
                                Thread.sleep(20);
                                continue;
                            }
                            try {
                            current.discard();
                            if (!attached.equals(UsbController.findCompatible(usb))) continue;
                            current.setCalibration(CalibrationStorage.forDevice(this,attached));
                            usbError = null;
                            usbState.begin(attached, stop);
                            try {
                                if (stopping || networkEnded.get()) break;
                                if (!attached.equals(usb.getDeviceList().get(attached.getDeviceName()))) continue;
                                SensaHdProtocol.Mode sensaMode = UsbController.sensaMode(attached);
                                boolean sensa = sensaMode != null;
                                String renderer = rendererFor(attached);
                                activeProfile = profileDescription(renderer, configuration);
                                dev.kishilab.diagnostics.LiveLatency.INSTANCE.profile = activeProfile +
                                        " · strength " + strength + " · grip trims " + leftStrength + "/" + rightStrength;
                                HyperSenseOutput.Events events = new HyperSenseOutput.Events() {
                                    private String usbGaps = "";
                                    private int lastReported;
                                    @Override public void initialized() {
                                        if (stopping || networkEnded.get() || !usbState.initialized(stop)) return;
                                        usbError = null;
                                        SessionEvents.add(SessionEvents.Event.LIVE_READY);
                                        SessionEvents.metric(SessionEvents.Event.RENDERER_ACTIVE,
                                                UsbController.sensaUniversal(attached) || UsbController.previewTarget(attached) != null ? 3 :
                                                UsbController.approvedSensa(attached) ? 2 : 1);
                                        status = "Streaming";
                                        notifyReadiness();
                                        diagnostic(sensa ? "Profile F USB stream ACK received" : "HyperSense USB initialized");
                                    }
                                    @Override public void progress(int packets, long first, long last) {
                                        if (!stopping && !networkEnded.get()) status = "Streaming · " + current.underrunPairs() +
                                                " underrun pairs · " + current.timingRecoveries() + " timing recoveries · " +
                                                network.latePackets + " late packets";
                                        if (sensa && packets - lastReported >= 32) {
                                            lastReported = packets;
                                        diagnostic(streamStats(current, network, packets) + " profile=" +
                                                (UsbController.sensaUniversal(attached) ? "G" : "F") + " mode=" + sensaMode.name() +
                                                    " targetFrameUs=" + sensaMode.pairs() * 250
                                                    + current.takeSignalStats());
                                        } else if (!sensa && packets > lastReported && packets % 960 == 0 && last > first) {
                                            lastReported = packets;
                                            long usbWriteHz = Math.round((packets - 1) * 1e9 / (last - first));
                                            diagnostic(streamStats(current, network, packets) + " usbHostWriteHz=" + usbWriteHz +
                                                    " usbEffectivePairsPerSec=" + Math.round((packets - 1) * 1e9 * PcmPlayback.PAIRS_PER_PACKET / (last - first)) + usbGaps + current.takeSignalStats());
                                        }
                                    }
                                    @Override public void intervals(int subHalf, int halfToOne, int oneToTwo, int twoPlus, long maxNs) {
                                        usbGaps = " usbTargetPairsPerSec=" + current.sampleRate() +
                                                " usbTargetPeriodUs=" + current.packetPeriodNs() / 1000 +
                                                " usbGapBuckets[<halfPeriod,<period,<2period,>=2period]=" +
                                                subHalf + "," + halfToOne + "," + oneToTwo + "," + twoPlus +
                                                " usbMaxGapUs=" + maxNs / 1000;
                                    }
                                    @Override public void finished(PcmPlayback.Result result) {
                                        long span = result.lastFrameNs - result.firstFrameNs;
                                        diagnostic("USB waveform completed packets=" + result.completed +
                                                " stopSilenceWrites=" + result.stopWrites +
                                                (UsbController.previewTarget(attached) != null ?
                                                        " previewPcmClippedSamples=" + result.previewClippedSamples : "") +
                                                " playbackFault=" + (result.error != null) +
                                                (result.completed > 1 && span > 0 ?
                                                        " usbHostWriteHz=" + Math.round((result.completed - 1) * 1e9 / span) : ""));
                                    }
                                    @Override public void configurationTransfer(String command, boolean complete) {
                                        diagnostic("Kishi configuration command=" + command +
                                                " usbTransfer=" + (complete ? "complete" : "failed") + " stateReadback=unavailable");
                                    }
                                    @Override public void transferFailed() {
                                        SessionEvents.add(SessionEvents.Event.USB_FAILED);
                                        SessionEvents.metric(SessionEvents.Event.USB_FAILURE_STAGE, 2);
                                        status = "USB transfer failed";
                                        diagnostic(status);
                                    }
                                };
                                if (UsbController.previewTarget(attached) != null)
                                    HyperSenseOutput.runPreview(usb, attached, null, current, configuration,
                                            UsbController.previewTarget(attached), stop, events);
                                else if (sensa && UsbController.sensaUniversal(attached))
                                    SensaHdOutput.runUniversal(usb, attached, null, current, stop, events);
                                else if (sensa) SensaHdOutput.run(usb, attached, null, current, sensaMode, stop, events);
                                else HyperSenseOutput.runLive(usb, attached, current, configuration, stop, events);
                            } catch (CortexConfiguration.TransferFailure error) {
                                rejectedConfiguration = attached;
                                usbError = error.getMessage();
                                status = "Configuration transfer failed. Reconnect the Kishi.";
                            } catch (java.io.IOException | SecurityException error) {
                                if (!stopping && !networkEnded.get()) {
                                    rejectedConfiguration = attached;
                                    usbError = error.getMessage() == null ? "USB transfer failed" : error.getMessage();
                                    usbState.stop(SystemClock.elapsedRealtimeNanos());
                                    logLoss("USB playback paused. " + usbError);
                                    Thread.sleep(250);
                                }
                            } finally {
                                diagnostic("USB playback end elapsedMs=" + (SystemClock.elapsedRealtime() - usbStarted) +
                                        current.takeSignalStats());
                                current.discard();
                                usbState.finish(stop);
                                notifyReadiness();
                            }
                            } finally { OutputGate.INSTANCE.endLive(stop); }
                        }
                    } catch (Exception error) {
                        if (!stopping) logLoss("Playback stopped: " + error.getMessage());
                    } finally {
                        if (paired.get() && !stopping) {
                            SessionEvents.metric(SessionEvents.Event.STREAM_PACKETS, network.receivedPackets);
                            SessionEvents.metric(SessionEvents.Event.STREAM_GAPS, network.missingPackets);
                            SessionEvents.metric(SessionEvents.Event.STREAM_LATE, network.latePackets);
                            SessionEvents.metric(SessionEvents.Event.USB_UNDERRUN, current.underrunPairs());
                            SessionEvents.metric(SessionEvents.Event.NETWORK_JITTER_MS, Math.round(network.arrivalJitterMs));
                            SessionEvents.metric(SessionEvents.Event.AUDIO_UNDERRUN_PAIRS, current.underrunPairs());
                            SessionEvents.metric(SessionEvents.Event.AUDIO_RECOVERIES, current.timingRecoveries());
                            SessionEvents.metric(SessionEvents.Event.AUDIO_DISCARDED_PAIRS, current.droppedPairs());
                            diagnostic("Wireless connection end " + streamStats(current, network, -1) + current.takeSignalStats());
                        }
                        if (stopping && paired.get()) SessionEvents.awaitStopDelivery();
                        network.close();
                        current.close();
                        try { receive.join(); } catch (InterruptedException ignored) { Thread.currentThread().interrupt(); }
                        if (!stopping && !direct.switching()) SessionEvents.failure();
                        receiver = null;
                        buffer = null;
                    }
                    if (!paired.get() && target == null) failures[0]++;
                    if (target != null) {
                        direct.fallback();
                        return !stopping;
                    }
                    if (direct.switching()) return !stopping;
                    // Continue a user-requested connection after a temporary
                    // setup wait; Stop/Disconnect remains available.
                    return !rejected.get() && (profilingWait.shouldRetry(autoReconnect)||adapterWait.shouldRetry(autoReconnect));
                }, () -> {
                    if (direct.awaitingRoute()) {
                        diagnostic("Waiting for Direct Wi-Fi result before reconnecting");
                        while (direct.awaitingRoute()) {
                            if (stopRequested.await(100, java.util.concurrent.TimeUnit.MILLISECONDS)) return false;
                        }
                    }
                    long delay = Math.min(15000, 1000L << Math.min(4, Math.max(0, failures[0] - 1)));
                    if (failures[0] >= 3 && !profilingWait.confirmed()&&!adapterWait.confirmed()) status = "Waiting for Windows · retrying automatically";
                    return !stopRequested.await(delay, java.util.concurrent.TimeUnit.MILLISECONDS);
                });
            } finally {
                wake.release();
                diagnostic("Wireless session end durationMs=" + (SystemClock.elapsedRealtime() - sessionStarted) +
                        " profile=" + profile);
                main.post(this::finishSession);
            }
        }, "haptic-stream");
        worker.start();
        return START_NOT_STICKY;
    }

    private void finishSession() {
        if (owner != this) return;
        if (finalStatus != null) status = finalStatus;
        if (direct != null) direct.stop();
        stopping = true;
        controllerReports.stopTransport();
        if (settlement.workerDone()) { releaseOwner(); return; }
        if (!destroyed) stopSelfResult(serviceStartId);
        notifyReadiness();
    }

    private void releaseOwner() {
        if (owner != this) return;
        authenticated = false;
        connectedAddress = null;
        connectedName = null;
        activeProfile = "";
        owner = null;
        controllerReports.physicalReadinessChanged = () -> { };
        running = false;
        notifyReadiness();
    }

    static String rendererLabel(UsbDevice device) {
        if (UsbController.previewTarget(device) != null)
            return "Profile G · " + UsbController.previewTarget(device).label + " · V2 Pro PCM preview";
        SensaHdProtocol.Mode selected = UsbController.sensaMode(device);
        return selected == null ? FIRMWARE_NATIVE : UsbController.sensaUniversal(device) ?
                "Sensa HD Universal · Custom provider · Experimental" : "Sensa HD Direct · Experimental";
    }

    static String rendererFor(UsbDevice device) {
        if (UsbController.previewTarget(device) != null) return rendererLabel(device);
        return UsbController.sensaUniversal(device) ? "Profile G · Custom Sensa HD provider" :
                UsbController.approvedSensa(device) ? SensaHdProtocol.PROFILE : FIRMWARE_NATIVE;
    }

    private static String profileDescription(String profile, CortexConfiguration configuration) {
        return SensaHdProtocol.PROFILE.equals(profile) || profile.startsWith("Profile G ·") ? profile :
                profile + " · requested " + configuration.sensitivity + " sensitivity · master " + configuration.masterVolume;
    }

    static boolean hapticsReady(UsbDevice controller) {
        StreamingService service = owner;
        return service != null && service.usbState.ready(controller);
    }

    private final ProfilingWaitState profilingWait = new ProfilingWaitState();
    private final ProfilingWaitState adapterWait = new ProfilingWaitState();
    static boolean hostMaintenance() {
        StreamingService service=owner;
        return service!=null&&!service.stopping&&service.adapterWait.confirmed();
    }
    static boolean hostProfiling() {
        StreamingService service = owner;
        return service != null && !service.stopping && service.profilingWait.confirmed();
    }

    private volatile UsbDevice retryDevice;

    static void retryUsb(UsbDevice device) {
        StreamingService service = owner;
        if (service != null && device != null && !service.usbState.ready(device)) service.retryDevice = device;
    }

    static String hapticsError() {
        StreamingService service = owner;
        return service == null ? null : service.usbError;
    }

    private void logLoss(String message) {
        logLoss(message, "USB playback interrupted");
    }

    private void logLoss(String message, String event) {
        status = message;
        diagnostic(event);
    }

    private static String streamStats(LivePcmBuffer output, WirelessReceiver network, int usbPackets) {
        return "usbPackets=" + usbPackets + " receivedPackets=" + network.receivedPackets +
                " latePackets=" + network.latePackets + " gapPackets=" + network.missingPackets +
                " queueDiscardedPairs=" + output.droppedPairs() + " underrunPairs=" + output.underrunPairs() +
                " idleSilencePairs=" + output.idlePairs() + " timingRecoveries=" + output.timingRecoveries() +
                " concealedGapPairs=" + output.concealedPairs();
    }

    private void stopSession() {
        stopping = true;
        stopCleanup.stop(owner == this, () -> {
            controllerReports.stopTransport();
            // Preserve the authenticated reader/writer until the bounded terminal marker flush.
            SessionEvents.intentional();
        }, () -> {
            try { if (direct != null) direct.stop(); }
            finally { stopRequested.countDown(); }
            WirelessReceiver network = receiver;
            if (!authenticated && network != null) network.close();
        }, buffer, usbState, SystemClock.elapsedRealtimeNanos());
    }

    static void updateStrength(int value) {
        strength = value;
        StreamingService service = owner;
        if (service != null) {
            service.requestMetadata();
            LivePcmBuffer current = service.buffer;
            if (current != null) current.setStrength(value);
        }
    }

    static void updateGrips(int left, int right) {
        leftStrength = left;
        rightStrength = right;
        StreamingService service = owner;
        LivePcmBuffer current = service == null ? null : service.buffer;
        if (current != null) current.setGripStrength(left, right);
    }

    private static volatile StreamingService owner;

    @Override public void onDestroy() {
        destroyed = true;
        stopSession();
        main.removeCallbacks(publishMetadata);
        if (inputDevices != null) inputDevices.unregisterInputDeviceListener(controllerTopology);
        unregisterReceiver(detach);
        if (owner == this && !status.equals("Controller detached")) status = "Disconnected";
        if (finalStatus != null) status = finalStatus;
        if (settlement.serviceDestroyed()) releaseOwner();
        super.onDestroy();
    }

    @Override public IBinder onBind(Intent intent) { return null; }
}
