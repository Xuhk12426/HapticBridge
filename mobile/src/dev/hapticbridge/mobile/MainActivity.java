package dev.hapticbridge.mobile;

import android.app.Activity;
import android.content.Intent;
import android.hardware.usb.UsbDevice;
import android.hardware.input.InputManager;
import android.net.Uri;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.view.InputDevice;
import android.view.KeyEvent;
import android.view.MotionEvent;
import android.view.View;
import android.widget.TextView;
import android.widget.ScrollView;
import dev.kishilab.diagnostics.SensaHdOutput;
import dev.kishilab.diagnostics.SensaHdProtocol;
import dev.kishilab.diagnostics.SensaPreviewTarget;
import dev.kishilab.diagnostics.FirmwareNativePreview;
import dev.kishilab.diagnostics.GameplayCue;
import dev.kishilab.diagnostics.CortexConfiguration;
import dev.kishilab.diagnostics.LocalHapticSource;
import dev.kishilab.diagnostics.PcmClip;
import dev.kishilab.diagnostics.PcmPlayback;
import dev.kishilab.diagnostics.TestSignals;
import dev.kishilab.diagnostics.PerceptualCalibration;
import dev.kishilab.diagnostics.CalibrationCurve;
import java.io.File;
import java.io.IOException;
import java.io.InputStream;
import java.util.Locale;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public final class MainActivity extends androidx.activity.ComponentActivity implements DirectRoute.Explanation {
    private static final int OPEN_WAV = 1;
    private static final int OPEN_PAIRING = 2;
    private static final int EXPORT_USB_PROBE = 3;
    private static final int EXPORT_HAPTIC_TRACE = 4;
    private static final int EXPORT_LATENCY = 5;
    private static final int EXPORT_LOCAL = 6;
    private final Handler main = new Handler(Looper.getMainLooper());
    private final ExecutorService sourceWorker =
            Executors.newSingleThreadExecutor(task -> new Thread(task, "hapticbridge-source"));
    private UsbController usb;
    private PlaybackSession<UsbDevice> session;
    private boolean usbCaptureRunning;
    private Uri pendingWav;
    private boolean resumed;

    private final KishiInput kishiInput = new KishiInput(StreamingService.controllerReports);
    private InputManager inputManager;
    private long nextInputReconcile, nextEventReconcile;
    private static final long INPUT_RECONCILE_MS = 1000;
    private final InputManager.InputDeviceListener inputTopology = new InputManager.InputDeviceListener() {
        @Override public void onInputDeviceAdded(int id) { kishiInput.inputAdded(id); controllerTopologyChanged(); }
        @Override public void onInputDeviceRemoved(int id) { kishiInput.inputRemoved(id, SystemClock.uptimeMillis()); controllerTopologyChanged(); }
        @Override public void onInputDeviceChanged(int id) { controllerTopologyChanged(); }
    };
    private boolean preparing;
    private boolean destroyed;
    private String sourceLabel = "";
    private long lastMotion;
    private int playbackInputEvents;
    private String lastInput = "Waiting for controller input";
    private String pairingError;
    private String usbProbeResult;
    private CompanionScreen companion;
    int diagnosticCategory;
    LocalControllerDrawing localDrawing;
    // Compose reads only fields used by the visible workspace. USB and PCM stay on their workers.
    final StudioState studio = new StudioState();
    private boolean localWavImported;
    private String lastDigitalGain = "";
    private LocalHapticSource retainedSource;
    private PcmClip lastPlayedClip;
    private String sourceDescription = "", sourceStats = "", processedStats = "", localError = "";
    private String lastProfile = "None", lastIntensity = "Unknown", exportSnapshot;
    private int processedStrength = 100;
    private long sourceWork;
    private PerceptualCalibration.Session calibration;
    private PerceptualCalibration.Trial calibrationTrial;
    private PerceptualCalibration.Result calibrationResult;
    private final java.util.Set<String> deferredCalibrations=new java.util.HashSet<>();
    private String calibrationKey;
    private Runnable connectAfterCalibration;
    // 0 introduction, 1 next pulse, 2 playing, 3 feedback, 4 review, 5 retry, 6 preview.
    private boolean showDiagnostics, panel, companionVisible, scanning;
    private final CompanionNavigation navigation = new CompanionNavigation();
    private CompanionNavigation.Screen displayed;
    private View loadingView;
    private String interfaceError;
    private final Runnable refreshReadiness = () -> main.post(this::renderIfActive);
    PhoneMotion motion;
    private int motionRotation = -1;
    private SavedHosts savedHosts;
    private java.util.List<SavedHosts.Host> saved = java.util.Collections.emptyList();
    private java.util.List<HostDiscovery.Host> discovered = java.util.Collections.emptyList();
    private String pendingPairing;
    private boolean recordMotionOnReturn;
    private PinPairing pinPairing;
    private boolean startingService;
    private final WirelessConnectionIntent connectionIntent = new WirelessConnectionIntent();
    private final ControllerReadiness.ManualUsbDisconnect<UsbDevice> usbDisconnect = new ControllerReadiness.ManualUsbDisconnect<>();
    private final ExecutorService updateWorker =
            Executors.newSingleThreadExecutor(task -> new Thread(task, "hapticbridge-updates"));
    private UpdatePrompt updateDialog;
    private UpdateSettings.Store updateStore;
    private boolean updateBusy;
    private volatile boolean downloadCancelled;
    private long updateLastCheck;
    private String updatePrompted;

    private final Runnable tick = new Runnable() {
        @Override public void run() {
            if (session.status().permission == PlaybackSession.Permission.REQUESTING) usb.checkRequest();
            long now = SystemClock.uptimeMillis();
            // Recover missed USB/InputDevice callbacks while relevant to the foreground UI.
            // Stable snapshots do not publish or clear held controls; no busy-loop scanning.
            if (resumed && hasWindowFocus() && now >= nextInputReconcile) {
                reconcileInput();
                nextInputReconcile = now + INPUT_RECONCILE_MS;
            }
            maybeAutoCheck();
            render();
            main.postDelayed(this, 200);
        }
    };

    @Override protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        SessionEvents.initialize(getFilesDir());
        companion = new CompanionScreen(this);
        savedHosts = new SavedHosts(this);
        motion = new PhoneMotion(this, reports());
        RenderingMode.selected = RenderingMode.saved(companion.prefs.getString("renderingMode", "V2"));
        try { RenderingMode.preview = SensaPreviewTarget.valueOf(companion.prefs.getString("previewTarget", "V2")); }
        catch (IllegalArgumentException ignored) { RenderingMode.preview = SensaPreviewTarget.V2; }
        ListeningAudio.enabled = companion.prefs.getBoolean("standaloneAudio",
                companion.prefs.getBoolean("audio", false));
        ArtemisAudio.enabled = companion.prefs.getBoolean("artemisAudio", true);
        ListeningAudio.volume = companion.prefs.getInt("volume", 70);
        StreamingService.autoReconnect = companion.prefs.getBoolean("reconnect", true);
        inputManager = (InputManager)getSystemService(INPUT_SERVICE);
        inputManager.registerInputDeviceListener(inputTopology, main);
        diagnosticCategory = saved == null ? 0 : saved.getInt("diagnosticCategory", 0);
        updateStore = new UpdateSettings.Store() {
            @Override public String get(String key) { return companion.prefs.getString(key, null); }
            @Override public void put(String key, String value) { companion.prefs.edit().putString(key, value).apply(); }
        };
        updateLastCheck = UpdateSettings.lastCheck(updateStore);
        String previousUpdate = UpdateSettings.lastResult(updateStore);
        if (previousUpdate != null) studio.updateStatus.setText(previousUpdate);

        studio.strength.setValue(StreamingService.running ? StreamingService.strength : companion.prefs.getInt("strength", 100));
        studio.channel.setValue(UpdateSettings.channel(updateStore, installedVersion()));
        studio.motionDeliveryStatus.setText("No live motion recorded.");
        studio.probeStatus.setText("Capture starts after 5 seconds and lasts 10 seconds.");
        studio.exportProbe.setEnabled(false);
        usb = new UsbController(this, this::usbTopologyChanged);
        session = usb.session;
        setGripStrength();
        usb.refresh();
        if (saved != null && saved.getBoolean("controller") && companionReady()) navigation.restoreController();
        render();
        sourceWorker.execute(() -> {
            savedHosts.migrate();
            refreshSavedHosts();
        });
        startScan(false);
    }

    @Override protected void onSaveInstanceState(Bundle state) {
        super.onSaveInstanceState(state);
        state.putBoolean("diagnostics", showDiagnostics);
        state.putInt("diagnosticCategory", diagnosticCategory);
        state.putBoolean("controller", controllerVisible());
    }

    static final String ACTION_SHOW_DASHBOARD = "dev.hapticbridge.mobile.SHOW_DASHBOARD";

    @Override protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        if (ACTION_SHOW_DASHBOARD.equals(intent.getAction())) {
            showDiagnostics = false;
            showDashboard();
        }
    }

    void connectCode(String code) {
        connectCode(code, false);
    }

    void connectCode(String code, boolean resolveSavedAddress) {
        connectCode(code, resolveSavedAddress, null);
    }

    void connectCode(String code, boolean resolveSavedAddress, String hostName) {
        connectCode(code, resolveSavedAddress, hostName, true);
    }

    private void connectCode(String code, boolean resolveSavedAddress, String hostName, boolean explicit) {
            usb.refresh();
            String[] values = code.trim().split("/", -1);
            if (values.length != 4 || !values[0].equals("HB3") ||
                    !values[1].matches("[0-9]{1,3}(\\.[0-9]{1,3}){3}") ||
                    !values[2].matches("[0-9a-fA-F]{64}") || !values[3].matches("[0-9a-fA-F]{64}")) {
                pairingError = "Select a PC or use a valid advanced pairing code.";
                render();
                return;
            }
            if (startingService || StreamingService.running || usbCaptureRunning) {
                if (explicit && StreamingService.stoppingSession() && !usbCaptureRunning) {
                    connectionIntent.invalidate();
                    connectionIntent.queue(() -> connectCode(code, resolveSavedAddress, hostName, true),
                            android.os.SystemClock.elapsedRealtime());
                    pairingError = null;
                } else if (explicit) pairingError = "An existing connection is active or starting. Disconnect it first.";
                return;
            }
            if (explicit) connectionIntent.invalidate();
            // A newly selected/attached profile offers its own calibration
            // before the wireless path starts. No controller or USB approval
            // means no forced fake calibration.
            if(!studio.calibrationOpen.getChecked()&&shouldOfferCalibration()){
                final long calibrationIntent = connectionIntent.generation();
                connectAfterCalibration=()->{ if(connectionIntent.current(calibrationIntent)) connectCode(code,resolveSavedAddress,hostName,explicit); };
                openCalibration();
                if(studio.calibrationOpen.getChecked())return;
                connectAfterCalibration=null;
            }
            if(studio.calibrationOpen.getChecked())return;
            pairingError = null;
            pendingPairing = code.trim();
            session.disconnect();
            Intent service = new Intent(this, StreamingService.class)
                    .putExtra("host", values[1])
                    .putExtra("hostName", hostName)
                    .putExtra("fingerprint", values[2]).putExtra("token", values[3])
                    .putExtra("resolveSavedAddress", resolveSavedAddress)
                    .putExtra("strength", studio.strength.getValue());
            try {
                startingService = true;
                startForegroundService(service);
                main.postDelayed(() -> startingService = false, 1000);
            } catch (IllegalStateException | SecurityException error) {
                startingService = false;
                pendingPairing = null;
                pairingError = "Android could not start the wireless connection.";
                render();
            }
    }

    ControllerReports reports() { return StreamingService.controllerReports; }

    boolean gameHapticsChannelReady() {
        return StreamingService.acceptsController() && reports().gameControlProtocolSupported();
    }

    boolean setRemoteGameHaptics(String gameId, int strength, boolean spatial) {
        return gameHapticsChannelReady() && reports().requestGameControl(gameId, strength, spatial);
    }


    boolean canChangeSensa() {
        return !studio.calibrationOpen.getChecked() && !switchingMode && !startingService && !preparing && !usb.session.status().busy && (!StreamingService.running || usb.attached() == null);
    }

    private boolean switchingMode;

    boolean canChangeRenderingMode() {
        return !studio.calibrationOpen.getChecked() && !switchingMode && !startingService && !preparing && !usb.session.status().busy;
    }

    String identifiedController() {
        if (usb == null) return null;
        UsbDevice device = usb.physicalDevice();
        if (device == null) return null;
        SensaHdProtocol.Route route = SensaHdProtocol.Route.identify(device.getVendorId(), device.getProductId());
        return route == null ? "V2 Pro" : route.title;
    }

    void rememberController() {
        String name = identifiedController();
        if (name != null && !name.equals(companion.prefs.getString("lastController", null)))
            companion.prefs.edit().putString("lastController", name).remove("lastFirmware").apply();
    }

    void selectRenderingMode(int index) {
        RenderingMode[] modes = RenderingMode.values();
        if (index < 0 || index >= modes.length || !canChangeRenderingMode() || RenderingMode.selected == modes[index]) return;
        switchingMode = true;
        render();
        sourceWorker.execute(() -> {
            try {
                OutputGate.INSTANCE.acquire(android.os.SystemClock.elapsedRealtimeNanos());
            } catch (java.io.IOException error) {
                main.post(() -> { switchingMode = false; localError = error.getMessage(); render(); });
                return;
            }
            main.post(() -> {
                try {
                    if (destroyed) return;
                    session.disconnect();
                    usb.revokeSensa();
                    RenderingMode.selected = modes[index];
                    SessionEvents.add(modes[index] == RenderingMode.V2 ? SessionEvents.Event.MODE_E :
                            modes[index] == RenderingMode.SENSA ? SessionEvents.Event.MODE_F : SessionEvents.Event.MODE_G);
                    companion.prefs.edit().putString("renderingMode", modes[index].name()).apply();
                    usb.refresh();
                    refreshInput();
                } finally {
                    OutputGate.INSTANCE.release();
                    switchingMode = false;
                    if (!destroyed) render();
                }
            });
        });
    }

    boolean needsSensaApproval() {
        return RenderingMode.selected != RenderingMode.V2 && usb.sensaCandidate() != null &&
                !UsbController.approvedSensa(usb.attached());
    }

    void confirmSensa() {
        UsbDevice candidate = usb.sensaCandidate();
        if (candidate == null || !canChangeSensa() || RenderingMode.selected == RenderingMode.V2) return;
        SensaHdProtocol.Route route = SensaHdProtocol.Route.identify(candidate.getVendorId(), candidate.getProductId());
        if (route == null) return;
        companion.approveFirmware(route.title, route == SensaHdProtocol.Route.PRO, revision -> {
            if (!canChangeSensa() || !candidate.equals(usb.sensaCandidate())) return;
            companion.prefs.edit().putString("lastController", route.title).putString("lastFirmware", revision).apply();
            if (RenderingMode.selected == RenderingMode.UNIVERSAL) usb.confirmSensaUniversal(candidate, revision);
            else if (RenderingMode.selected == RenderingMode.SENSA)
                usb.confirmSensa(candidate, dev.kishilab.diagnostics.SensaHdCapabilities.forApprovedRoute(route).mode, revision);
            refreshInput();
            render();
        });
    }

    boolean usbReady() { return StreamingService.hapticsReady(usb.attached()); }

    void retryInitialization() {
        usb.refresh();
        if (session.status().permission == PlaybackSession.Permission.GRANTED)
            StreamingService.retryUsb(usb.attached());
        render();
    }

    void grantController() {
        usb.requestPermission();
        render();
    }

    @Override public void explainRoute(Runnable ready) { companion.explainRoute(ready); }

    void openUsbSetup() {
        Intent otgSettings = new Intent("android.settings.OTG_SETTINGS").setPackage("com.android.settings");
        try {
            startActivity(otgSettings);
        } catch (android.content.ActivityNotFoundException | SecurityException unavailable) {
            startActivity(new Intent(android.provider.Settings.ACTION_SETTINGS));
        }
    }

    boolean companionReady() {
        UsbDevice attached = usb.attached();
        return ControllerReadiness.canOpenCompanion(StreamingService.acceptsController(), reports().companionReady,
                attached != null && reports().physicalState().attached && reports().standalone, session.status().permission, StreamingService.hapticsReady(attached));
    }

    private android.content.Intent artemisLibraryIntent() {
        return new android.content.Intent().setClassName(getPackageName(), "com.limelight.PcView");
    }

    boolean hasIntegratedLibrary() {
        try {
            return getPackageManager().getActivityInfo(artemisLibraryIntent().getComponent(), 0).enabled;
        } catch (android.content.pm.PackageManager.NameNotFoundException unavailable) {
            return false;
        }
    }

    void openIntegratedLibrary() {
        if (RemoteGameHaptics.profiling() || RemoteGameHaptics.maintenance()) {
            android.widget.Toast.makeText(this, RemoteGameHaptics.profiling()?WirelessReceiver.PROFILING_WAIT:RemoteGameHaptics.ADAPTER_WAIT, android.widget.Toast.LENGTH_LONG).show();
            return;
        }
        if (!hasIntegratedLibrary()) return;
        showDashboard();
        startActivity(artemisLibraryIntent());
    }

    /** Pass a selected approved PC game to the existing integrated transport.
     * The pinned Artemis integration independently checks host association,
     * app mapping, approval and live app identity before any streaming launch. */
    boolean openGameStream(String gameId) { return openGameStream(gameId,false); }
    boolean changeGameStream(String gameId) { return openGameStream(gameId,true); }
    private boolean openGameStream(String gameId,boolean remap) {
        if (!hasIntegratedLibrary()) return false;
        String token = RemoteGameHaptics.beginStream(gameId,remap);
        if (token == null) return false;
        startActivity(artemisLibraryIntent().putExtra(RemoteGameHaptics.STREAM_GAME_EXTRA, token));
        return true;
    }

    void showDiagnostics() {
        if (localDrawing == null) localDrawing = new LocalControllerDrawing(this);
        navigation.showDashboard();
        refreshMotion();
        showDiagnostics = true;
        if (!companionVisible || displayed != CompanionNavigation.Screen.DASHBOARD)
            showScreen(CompanionNavigation.Screen.DASHBOARD, companion.dashboard());
        studio.motionProbeStatus.setText(motion.calibrationResult());
        updateImmersion(false);
        refreshMotion();
        refreshInput();
        render();
    }

    void disconnectCompanion() {
        connectionIntent.invalidate();
        connectAfterCalibration = null;
        pendingPairing = null;
        startingService = false;
        navigation.showDashboard();
        if (pinPairing != null) { pinPairing.close(); pinPairing = null; }
        reports().stopTransport();
        stopWireless();
        showDiagnostics = false;
        companion.showPlayPage();
        rebuildCompanion();
    }

    void showDashboard() {
        companion.showPlayPage();
        navigation.showDashboard();
        rebuildCompanion();
    }

    void returnToController() {
        usb.refresh();
        if (!companionReady()) { render(); return; }
        interfaceError = null;
        navigation.showController(android.os.SystemClock.uptimeMillis());
        rebuildCompanion();
    }

    private CompanionNavigation.Screen targetScreen() {
        boolean ready = companionReady();
        return navigation.target(StreamingService.running || startingService, ready);
    }

    private boolean controllerVisible() { return displayed == CompanionNavigation.Screen.CONTROLLER; }

    private void renderIfActive() {
        if (resumed && !destroyed) render();
    }

    void rebuildCompanion() {
        if (showDiagnostics || destroyed) return;
        CompanionNavigation.Screen next = targetScreen();
        if (next == CompanionNavigation.Screen.LOADING && companionVisible && loadingView != null) {
            updatePreparation();
            return;
        }
        if (loadingView != null) stopLoadingMotion();
        loadingView = null;
        if (panel) {
            panel = false;
            reports().setPanel(false);
            motion.stop();
        }
        if (next == CompanionNavigation.Screen.LOADING) {
            View loading = companion.loading();
            loadingView = loading;
            showScreen(next, loading);
            startOptionalCalibration(loading);
            main.postDelayed(preparationUpdate, navigation.remaining(android.os.SystemClock.uptimeMillis()));
        } else if (next == CompanionNavigation.Screen.CONTROLLER) {
            openController();
        } else {
            showScreen(next, companion.dashboard());
        }
    }

    private void stopLoadingMotion() {
        main.removeCallbacks(preparationUpdate);
        motion.stop();
    }

    private final Runnable preparationUpdate = this::updatePreparation;

    private boolean preparationMotionRequested;

    private void startOptionalCalibration(View loading) {
        if (destroyed || loadingView != loading || showDiagnostics) return;
        motion.clearBias();
        preparationMotionRequested = companion.prefs.getBoolean("gyro", true) && motion.hasGyroscope();
        if (preparationMotionRequested) {
            motion.calibrate(true, motion.hasAccelerometer(), valid -> {
                if (loadingView != loading || destroyed) return;
                if (valid) StreamingService.recordMotion(this, motion.calibrationResult());
                updatePreparation();
            });
        }
        updatePreparation();
    }

    private void updatePreparation() {
        if (loadingView == null || !resumed || destroyed) return;
        boolean ready = companionReady();
        boolean attached = usb.attached() != null;
        companion.preparationStatus(StreamingService.authenticated, attached,
                attached && reports().physicalState().attached, reports().companionReady,
                StreamingService.hapticsReady(usb.attached()), StreamingService.hapticsError(),
                preparationMotionRequested && motion.isCalibrating(),
                preparationMotionRequested ? motion.calibrationResult() : "", ready);
        long now = android.os.SystemClock.uptimeMillis();
        if (navigation.timedOut(now) && !ready) {
            interfaceError = "Controller setup interrupted. Check input and USB access, then select DualSense again.";
            showDashboard();
            return;
        }
        if (!navigation.complete(now, ready)) return;
        stopLoadingMotion();
        loadingView = null;
        openController();
    }

    void measureMotion() {
        if (motion.isCalibrating()) return;
        motion.calibrate(motion.hasGyroscope(), motion.hasAccelerometer(), valid -> {
            studio.motionProbeStatus.setText(motion.calibrationResult());
            StreamingService.recordMotion(this, motion.calibrationResult());
            refreshMotion();
        });
        render();
    }

    private void openController() {
        try {
            View controllerView = companion.connected();
            if (targetScreen() == CompanionNavigation.Screen.DASHBOARD) {
                showScreen(CompanionNavigation.Screen.DASHBOARD, companion.dashboard());
                return;
            }
            showScreen(CompanionNavigation.Screen.CONTROLLER, controllerView);
        } catch (RuntimeException error) {
            android.util.Log.e("HapticBridge", "Controller interface failed to open", error);
            interfaceError = "Could not open the controller interface. Tap Return to controller to retry.";
            showDashboard();
        }
    }

    private void showScreen(CompanionNavigation.Screen screen, View view) {
        displayed = screen;
        companionVisible = true;
        setContentView(view);
        updateImmersion(controllerVisible());
        refreshMotion();
        renderCompanion();
    }

    void refreshBars() { updateImmersion(controllerVisible() && !showDiagnostics); }

    private void updateImmersion(boolean connected) {
        int systemUi = companion.systemBarFlags();
        if (connected) systemUi |= View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY |
                View.SYSTEM_UI_FLAG_FULLSCREEN | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION;
        getWindow().getDecorView().setSystemUiVisibility(systemUi);
        getWindow().setStatusBarColor(companion.systemBarColor());
        getWindow().setNavigationBarColor(companion.systemBarColor());
        if (connected) getWindow().addFlags(android.view.WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        else getWindow().clearFlags(android.view.WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        updateBrightness();
    }

    void updateBrightness() {
        android.view.WindowManager.LayoutParams attributes = getWindow().getAttributes();
        int brightness = companion.prefs.getInt("brightness", 100);
        attributes.screenBrightness = controllerVisible() && !showDiagnostics && brightness < 100
                ? Math.max(0.03f, brightness / 100f) : -1;
        getWindow().setAttributes(attributes);
    }

    void refreshMotion() {
        boolean active = !showDiagnostics && controllerVisible() && companionReady() && resumed && hasWindowFocus();
        reports().setPanel(active);
        dev.kishilab.diagnostics.LiveLatency.INSTANCE.overlaySelected =
                active && companion.latencyMode("latencyDisplay") != 0 ? 3 : 0;
        int rotation = getWindowManager().getDefaultDisplay().getRotation();
        if (active && (!panel || motionRotation != rotation)) {
            motion.start(companion.prefs.getBoolean("gyro", true), companion.prefs.getBoolean("accel", true), rotation);
            motionRotation = rotation;
        }
        if (active && recordMotionOnReturn) {
            recordMotionOnReturn = false;
            motion.recordMotionDelivery(summary -> {
                studio.motionDeliveryStatus.setText(summary);
                StreamingService.recordMotion(this, summary);
            });
        }
        if (!active && panel) motion.stop();
        panel = active;
        if (showDiagnostics && diagnosticCategory != 2 && motion.isSampling() && !motion.isCalibrating())
            motion.stop();
        if (showDiagnostics && diagnosticCategory == 2 && resumed && hasWindowFocus() && !motion.isCalibrating() &&
                (!motion.isSampling() || motionRotation != rotation)) {
            motion.start(motion.hasGyroscope(), motion.hasAccelerometer(), rotation);
            motionRotation = rotation;
        }
    }


    void setStrength(int percent) {
        studio.strength.setValue(percent);
        StreamingService.updateStrength(percent);
    }

    void setGripStrength() {
        StreamingService.updateGrips(companion.prefs.getInt("left", 100), companion.prefs.getInt("right", 100));
    }

    void scanHosts() {
        startScan(true);
        if (companion.isChoosingPc()) chooseHost();
    }

    private void startScan(boolean manual) {
        if (manual) pairingError = null;
        if (!connectionIntent.beginScan(manual)) return;
        scanning = true;
        sourceWorker.execute(() -> {
            try {
                java.util.List<HostDiscovery.Host> hosts = HostDiscovery.scan();
                main.post(() -> {
                    if (destroyed) return;
                    scanning = false;
                    int result = connectionIntent.finishScan();
                    if (result == 0) return;
                    discovered = hosts;
                    if (result == 2 && hosts.isEmpty()) pairingError = "No PC found. Check HapticBridge is open and both devices are on the same network.";
                    if (companion.isChoosingPc()) chooseHost();
                    else if (result == 1 && automaticConnectionAllowed() && companion.prefs.getBoolean("autoconnect", false)) {
                        String last = companion.prefs.getString("recentHost", "");
                        for (HostDiscovery.Host host : hosts) {
                            SavedHosts.Host known = findSaved(host);
                            if (known != null && (known.id.equals(last) || known.address.equals(last))) {
                                connectSaved(known.id, host.address, false, null, false);
                                break;
                            }
                        }
                    }
                });
            } catch (IOException error) {
                main.post(() -> {
                    scanning = false;
                    if (destroyed) return;
                    int result = connectionIntent.finishScan();
                    if (result == 0) return;
                    if (result == 2) pairingError = "Network scan unavailable. Try advanced connection options.";
                    if (companion.isChoosingPc()) chooseHost();
                });
            }
        });
    }

    private void refreshSavedHosts() {
        java.util.List<SavedHosts.Host> hosts = savedHosts.hosts();
        main.post(() -> { if (!destroyed) saved = hosts; });
    }

    private SavedHosts.Host findSaved(HostDiscovery.Host host) {
        for (SavedHosts.Host entry : saved)
            if (host.fingerprint == null ? entry.address.equals(host.address) : entry.id.equals(host.fingerprint))
                return entry;
        return null;
    }

    void chooseHost() {
        java.util.List<String> labels = new java.util.ArrayList<>();
        java.util.List<Runnable> choices = new java.util.ArrayList<>();
        java.util.Set<String> visible = new java.util.HashSet<>();
        for (HostDiscovery.Host host : discovered) {
            SavedHosts.Host known = findSaved(host);
            if (known != null) visible.add(known.id);
            labels.add(host + (known != null ? " · Saved" : " · Pair"));
            choices.add(known == null ? () -> startPinPairing(host.address, host.name) :
                    () -> connectSaved(known.id, host.address, false, host.name));
        }
        for (SavedHosts.Host host : saved) {
            if (visible.contains(host.id)) continue;
            labels.add("Saved PC · " + host.address);
            choices.add(() -> connectSaved(host.id, host.address, true));
        }
        companion.choosePc(labels, choices, scanning, pairingError);
    }

    private void startPinPairing(String address, String name) {
        if (pinPairing != null || startingService || StreamingService.running) return;
        PinPairing attempt = new PinPairing();
        pinPairing = attempt;
        companion.beginPin(name, () -> {
            if (pinPairing == attempt) pinPairing = null;
            attempt.close();
        }, () -> startPinPairing(address, name));
        sourceWorker.execute(() -> {
            try (PinPairing pairing = attempt) {
                String code = pairing.pair(address, android.os.Build.MODEL, pin -> main.post(() -> {
                    if (pinPairing != attempt || destroyed) return;
                    companion.showPin(pin);
                }));
                main.post(() -> {
                    if (pinPairing != attempt || destroyed) return;
                    companion.pinMatched(() -> {
                        if (resumed) connectCode(code, false, name);
                    });
                });
            } catch (IOException error) {
                main.post(() -> {
                    if (pinPairing != attempt || destroyed) return;
                    companion.pinFailed(error instanceof java.net.SocketTimeoutException
                            ? "Request timed out. Check Windows and retry."
                            : "Pairing ended. Check the PIN and Windows approval, then retry.");
                });
            }
        });
    }

    private boolean automaticConnectionAllowed() {
        return resumed && hasWindowFocus() && !startingService && !StreamingService.running &&
                !StreamingService.stoppingSession() && !connectionIntent.queued() && pinPairing == null;
    }

    private void connectSaved(String id, String address) {
        connectSaved(id, address, false);
    }

    void connectSaved(String id, String address, boolean resolveSavedAddress) {
        connectSaved(id, address, resolveSavedAddress, null);
    }

    private void connectSaved(String id, String address, boolean resolveSavedAddress, String hostName) {
        connectSaved(id, address, resolveSavedAddress, hostName, true);
    }

    private void connectSaved(String id, String address, boolean resolveSavedAddress, String hostName, boolean explicit) {
        final long intent = connectionIntent.generation();
        sourceWorker.execute(() -> {
            try {
                String code = savedHosts.read(id);
                if (code == null) throw new IOException("Saved pairing unavailable");
                String[] parts = code.split("/", -1);
                String relocated = "HB3/" + address + "/" + parts[2] + "/" + parts[3];
                main.post(() -> {
                    if (!destroyed && resumed && connectionIntent.current(intent) && pinPairing == null &&
                            (explicit || automaticConnectionAllowed()))
                        connectCode(relocated, resolveSavedAddress, hostName, explicit);
                });
            } catch (Exception error) {
                main.post(() -> {
                    if (!destroyed && connectionIntent.current(intent))
                        pairingError = "Saved pairing is unavailable. Retry or forget this PC and pair again.";
                });
            }
        });
    }

    void manualPair() { companion.show("Enter pairing code"); }

    void submitAddress(String value) {
        if (!value.matches("[0-9]{1,3}(\\.[0-9]{1,3}){3}")) {
            connectCode(value);
            return;
        }
        for (SavedHosts.Host host : saved) {
            if (!host.address.equals(value)) continue;
            connectSaved(host.id, value);
            return;
        }
        startPinPairing(value, value);
    }

    void importPairing() {
        try {
            startActivityForResult(new Intent(Intent.ACTION_OPEN_DOCUMENT)
                    .addCategory(Intent.CATEGORY_OPENABLE).setType("text/plain"), OPEN_PAIRING);
        } catch (android.content.ActivityNotFoundException error) {
            pairingError = "No file picker available. Enter the code manually.";
        }
    }

    void connectionSettings() { companion.manage(saved); }

    void forgetPc(String id) {
        sourceWorker.execute(() -> {
            savedHosts.remove(id);
            refreshSavedHosts();
        });
    }

    @Override public void onBackPressed() {
        if (companion != null && companion.back()) return;
        if (showDiagnostics) {
            leaveDiagnostics();
        } else if (controllerVisible() || displayed == CompanionNavigation.Screen.LOADING) {
            showDashboard();
        } else super.onBackPressed();
    }

    @Override public void onConfigurationChanged(android.content.res.Configuration configuration) {
        super.onConfigurationChanged(configuration);
        if (companion == null) return;
        if (showDiagnostics) updateImmersion(false);
        else rebuildCompanion();
    }

    void exportLatency() {
        startActivityForResult(new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                .setType("text/plain").putExtra(Intent.EXTRA_TITLE, "hapticbridge-latency-" +
                        System.currentTimeMillis() + ".txt"), EXPORT_LATENCY);
    }

    void exportHapticTrace() {
        startActivityForResult(new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                .setType("text/plain").putExtra(Intent.EXTRA_TITLE, "hapticbridge-haptic-diagnostics.txt"), EXPORT_HAPTIC_TRACE);
    }

    void captureUsb(int number, boolean takeover) {
        if (!canCaptureUsb(session.status())) return;
        usbCaptureRunning = true;
        render();
        studio.exportProbe.setEnabled(false);
        studio.probeStatus.setText("Switch apps now to test capture without Mobile in focus.");
        android.hardware.usb.UsbManager manager =
                (android.hardware.usb.UsbManager)getSystemService(USB_SERVICE);
        sourceWorker.execute(() -> {
            try { Thread.sleep(5000); }
            catch (InterruptedException canceled) { Thread.currentThread().interrupt(); return; }
            String transcript = StreamingService.running ? "error=Disconnect wireless before capturing USB input."
                    : KishiUsbInputProbe.capture(manager, number, takeover);
            main.post(() -> {
                if (destroyed) return;
                usbProbeResult = transcript;
                String[] lines = transcript.split("\n");
                for (String line : lines) {
                    if (line.startsWith("error=") || line.startsWith("reports=")) studio.probeStatus.setText(line);
                }
                usbCaptureRunning = false;
                studio.exportProbe.setEnabled(true);
                render();
            });
        });
    }

    private boolean canCaptureUsb(PlaybackSession.Status state) {
        return !sensaSelected() && !usbCaptureRunning && !StreamingService.running && !startingService && !state.busy &&
                state.permission == PlaybackSession.Permission.GRANTED &&
                state.connection != PlaybackSession.Connection.READY;
    }

    @Override protected void onResume() {
        super.onResume();
        DirectRoute.resume(this);
        resumed = true;
        StreamingService.readinessObserver = refreshReadiness;
        usb.refresh();
        session.setForeground(true);
        refreshInput();
        refreshMotion();
        loadPendingWav();
        main.post(tick);
    }

    @Override public void onRequestPermissionsResult(int code, String[] names, int[] grants) {
        super.onRequestPermissionsResult(code, names, grants);
        DirectRoute.permission(code, grants);
    }

    @Override protected void onPause() {
        DirectRoute.pause(this);
        resumed = false;
        if(studio.calibrationOpen.getChecked())closeCalibration(false,false);
        if (loadingView != null) {
            navigation.showDashboard();
            stopLoadingMotion();
            loadingView = null;
            companionVisible = false;
        }
        if (showDiagnostics) {
            motion.stop();
            studio.motionProbeStatus.setText(motion.calibrationResult());
        }
        if (StreamingService.readinessObserver == refreshReadiness) StreamingService.readinessObserver = null;
        refreshInput();
        refreshMotion();
        main.removeCallbacks(tick);
        if (localDrawing != null) { localDrawing.clearTouches(); localDrawing.systemButton(false); }
        sourceWork++;
        preparing = false;
        session.setForeground(false);
        super.onPause();
    }

    @Override protected void onDestroy() {
        destroyed = true;
        motion.stop();
        if (pinPairing != null) pinPairing.close();
        inputManager.unregisterInputDeviceListener(inputTopology);
        usb.close();
        sourceWorker.shutdownNow();
        updateWorker.shutdownNow();
        if (updateDialog != null) try { updateDialog.dismiss(); } catch (RuntimeException ignored) { }
        UpdateInstaller.detach(this);
        super.onDestroy();
    }

    @Override public void onWindowFocusChanged(boolean focused) {
        super.onWindowFocusChanged(focused);
        if (focused && resumed && usb != null) controllerTopologyChanged();
        else refreshInput();
        if (companion != null) refreshMotion();
    }

    private void controllerTopologyChanged() {
        if (destroyed || usb == null) return;
        reconcileInput();
        if (resumed) render();
    }

    private void usbTopologyChanged() {
        if (destroyed || usb == null) return;
        // UsbController has already reconciled the explicit USB event and cached inventory.
        // Refresh logical input before publishing readiness or switching screens.
        refreshInput();
        if (resumed) render();
    }

    private void reconcileInput() {
        if (usb != null) usb.refresh();
        refreshInput();
    }

    private void reconcileInputForEvent(InputDevice device) {
        if (kishiInput.matchesDevice(device)) return;
        long now = SystemClock.uptimeMillis();
        if (now < nextEventReconcile) return;
        nextEventReconcile = now + 100;
        reconcileInput();
    }

    private void refreshInput() {
        kishiInput.refresh(resumed && hasWindowFocus(), usb == null ? null : usb.inputAttachment());
        SessionEvents.inputDiagnostics = kishiInput.diagnostics() + " | " + reports().wireDiagnostics();
        if (localDrawing != null) localDrawing.display(reports().physicalState());
    }

    void leaveDiagnostics() {
        stopLocal();
        localDrawing.clearTouches();
        motion.stop();
        showDiagnostics = false;
        refreshInput();
        navigation.showDashboard();
        if (!companionVisible || displayed != CompanionNavigation.Screen.DASHBOARD) showDashboard();
        else {
            updateImmersion(false);
            refreshMotion();
            render();
        }
    }

    void stopLocal() {
        sourceWork++;
        preparing = false;
        if (session != null) session.stop();
        render();
    }

    void selectCue(GameplayCue cue) {
        if (!studio.cues.getEnabled()) return;
        selectLocal(cue.label + " · Original gameplay-style cue", cue.source());
        if (studio.start.getEnabled()) playLocal();
    }

    void sweepCue() {
        if (!studio.cues.getEnabled()) return;
        selectLocal("Sweep · 65–300 Hz frequency test", LocalHapticSource.test(TestSignals.calibration(true)));
        if (studio.start.getEnabled()) playLocal();
    }

    void changeChannel(int position) {
        UpdateSettings.setChannel(updateStore, position);
        studio.channel.setValue(position);
        updatePrompted = null;
    }

    void importPairing(boolean apollo) {
        startActivityForResult(new Intent(Intent.ACTION_OPEN_DOCUMENT)
                .addCategory(Intent.CATEGORY_OPENABLE).setType("text/plain"), apollo ? 701 : OPEN_PAIRING);
    }

    void exportUsb() {
        startActivityForResult(new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                .setType("text/plain").putExtra(Intent.EXTRA_TITLE, "kishi-usb-input.txt"), EXPORT_USB_PROBE);
    }

    void connectUsb() { usbDisconnect.reconnect(); usb.refresh(); session.connect(); render(); }
    void disconnectUsb() { usbDisconnect.disconnect(usb.physicalDevice()); stopLocal(); session.disconnect(); render(); }
    void measureOnReturn() {
        recordMotionOnReturn = true;
        studio.motionDeliveryStatus.setText("Return to a ready controller to record three seconds of live motion.");
    }

    void chooseLocalFrequency() {
        if (preparing || session.status().busy) return;
        companion.show("Test pulse");
    }

    void testPulse(int frequency) {
        selectLocal(frequency + " Hz pulse", LocalHapticSource.test(TestSignals.calibration(false, frequency)));
        if (studio.start.getEnabled()) playLocal();
    }

    void openWav() { openWav(OPEN_WAV); }

    void openWav(int request) {
        Intent picker = new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                .setType("*/*").putExtra(Intent.EXTRA_MIME_TYPES,
                        new String[] {"audio/wav", "audio/x-wav", "audio/vnd.wave", "audio/wave", "application/octet-stream"});
        try {
            startActivityForResult(picker, request);
        } catch (android.content.ActivityNotFoundException exception) {
            localError = "Android has no document picker.";
            render();
        }
    }

    @Override protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        if (request == EXPORT_LOCAL) {
            if (result == RESULT_OK && data != null && data.getData() != null && exportSnapshot != null) {
                try (java.io.OutputStream output = getContentResolver().openOutputStream(data.getData())) {
                    if (output == null) throw new IOException("Export is unavailable.");
                    output.write(exportSnapshot.getBytes(java.nio.charset.StandardCharsets.UTF_8));
                } catch (IOException | SecurityException error) {
                    android.widget.Toast.makeText(this, "Local export failed", android.widget.Toast.LENGTH_LONG).show();
                }
            }
            exportSnapshot = null;
            return;
        }
        if (request == EXPORT_LATENCY) {
            if (result == RESULT_OK && data != null && data.getData() != null) {
                try (java.io.OutputStream output = getContentResolver().openOutputStream(data.getData())) {
                    if (output == null) throw new java.io.IOException("No export destination");
                    output.write(dev.kishilab.diagnostics.LiveLatency.INSTANCE.summary(true)
                            .getBytes(java.nio.charset.StandardCharsets.UTF_8));
                } catch (java.io.IOException | SecurityException error) {
                    android.widget.Toast.makeText(this, "Latency export failed", android.widget.Toast.LENGTH_LONG).show();
                }
            }
            return;
        }
        if (request == EXPORT_HAPTIC_TRACE) {
            if (result == RESULT_OK && data != null && data.getData() != null) {
                Uri destination = data.getData();
                sourceWorker.execute(() -> {
                    String message;
                    try {
                        java.io.File directory = getExternalFilesDir(null);
                        if (directory == null) throw new IOException("Local diagnostics are unavailable");
                        byte[] snapshot = HapticDiagnosticLog.snapshot(directory);
                        try (java.io.OutputStream stream = getContentResolver().openOutputStream(destination)) {
                            if (stream == null) throw new IOException("Export is unavailable");
                            stream.write(snapshot);
                        }
                        message = snapshot.length == 0 ? "There are no haptic diagnostics yet." : "Haptic diagnostics exported.";
                    } catch (IOException | SecurityException error) {
                        message = "Haptic diagnostics export failed.";
                    }
                    String status = message;
                    main.post(() -> {
                        if (!destroyed) android.widget.Toast.makeText(this, status, android.widget.Toast.LENGTH_LONG).show();
                    });
                });
            }
            return;
        }
        if (request == EXPORT_USB_PROBE) {
            if (result == RESULT_OK && data != null && data.getData() != null && usbProbeResult != null) {
                try (java.io.OutputStream stream = getContentResolver().openOutputStream(data.getData())) {
                    if (stream == null) throw new IOException("Android could not open the export file.");
                    stream.write(usbProbeResult.getBytes(java.nio.charset.StandardCharsets.UTF_8));
                } catch (IOException | SecurityException error) {
                    android.widget.Toast.makeText(this, "USB capture export failed", android.widget.Toast.LENGTH_LONG).show();
                }
            }
            return;
        }
        if (request == OPEN_PAIRING && result == RESULT_OK && data != null && data.getData() != null) {
            Uri uri = data.getData();
            sourceWorker.execute(() -> {
                try (InputStream stream = getContentResolver().openInputStream(uri)) {
                    if (stream == null) throw new IOException("Pairing file is unavailable.");
                    java.io.ByteArrayOutputStream bytes = new java.io.ByteArrayOutputStream();
                    for (int value; (value = stream.read()) != -1;) {
                        if (bytes.size() == 256) throw new IOException("Pairing file is too large.");
                        bytes.write(value);
                    }
                    String code = bytes.toString("UTF-8").trim();
                    main.post(() -> {
                        if (destroyed) return;
                        connectCode(code);
                    });
                } catch (IOException | SecurityException error) {
                    main.post(() -> {
                        if (destroyed) return;
                        pairingError = error.getMessage();
                        render();
                    });
                }
            });
            return;
        }
        if (request != OPEN_WAV || result != RESULT_OK || data == null) return;
        pendingWav = data.getData();
        if (resumed) loadPendingWav();
    }

    private void loadPendingWav() {
        Uri uri = pendingWav;
        pendingWav = null;
        if (uri == null || preparing) return;
        long job = ++sourceWork;
        preparing = true;
        localError = "";
        sourceWorker.execute(() -> {
            LocalHapticSource loaded = null;
            String failure = "";
            try (InputStream stream = getContentResolver().openInputStream(uri)) {
                if (stream == null) throw new IOException("Android could not open the selected WAV.");
                loaded = LocalHapticSource.read(stream);
            } catch (IOException | SecurityException error) {
                failure = error.getMessage() == null ? "WAV import failed." : error.getMessage();
            }
            LocalHapticSource next = loaded;
            String reason = failure;
            main.post(() -> {
                if (destroyed || job != sourceWork) return;
                preparing = false;
                if (next != null) selectLocal("Imported WAV", next, true);
                else { localError = reason; render(); }
            });
        });
    }

    private void selectLocal(String name, LocalHapticSource source) {
        selectLocal(name, source, false);
    }

    private void selectLocal(String name, LocalHapticSource source, boolean imported) {
        if (session.status().busy || preparing) return;
        localWavImported = imported;
        studio.gameplayWav.setChecked(false);
        retainedSource = source;
        sourceLabel = name;
        sourceDescription = source.description();
        sourceStats = source.statistics();
        processedStats = "";
        localError = "";
        lastProfile = "None";
        lastIntensity = "Unknown";
        lastDigitalGain = "";
        lastPlayedClip = null;
        render();
    }

    String outputSummary() {
        if (switchingMode) return "Switching renderer…";
        if (usb == null || session == null) return "";
        if (session.status().busy) return "Local USB playback or setup in progress";
        if (!StreamingService.authenticated) return "";
        if (StreamingService.hapticsReady(usb.attached())) return "Wireless output · " + StreamingService.activeProfile;
        String fault = StreamingService.hapticsError();
        return fault != null ? "Output paused · " + fault : "Wireless output waiting for compatible USB access";
    }

    String currentRenderer() {
        return StreamingService.rendererLabel(usb == null ? null : usb.attached());
    }

    boolean previewSelected() { return usb != null && UsbController.previewTarget(usb.attached()) != null; }

    boolean sensaSelected() { return usb != null && UsbController.approvedSensa(usb.attached()); }


    private CortexConfiguration nativeIntensity() {
        return StreamingService.nativeConfiguration(this);
    }

    private String currentCalibrationKey(){
        if(usb==null||session==null||session.status().permission!=PlaybackSession.Permission.GRANTED)return null;
        return CalibrationStorage.key(this,usb.attached());
    }

    private boolean shouldOfferCalibration(){
        if(!resumed||switchingMode||startingService||preparing||usbCaptureRunning||StreamingService.running||
                session.status().busy)return false;
        String key=currentCalibrationKey();
        return key!=null&&!deferredCalibrations.contains(key)&&CalibrationStorage.load(this,key)==null;
    }

    void openCalibration(){
        if(studio.calibrationOpen.getChecked())return;
        String key=currentCalibrationKey();
        if(key==null||session.status().busy||preparing||switchingMode||startingService||StreamingService.running){
            studio.calibrationStatus.setText("Initialize a supported controller and disconnect wireless play first.");
            return;
        }
        calibrationKey=key;calibration=null;calibrationTrial=null;calibrationResult=null;
        studio.calibrationProfile.setText(currentRenderer());
        studio.calibrationPhase.setValue(0);
        studio.calibrationStatus.setText("Each trial plays one brief pulse or silence. Rate what you actually feel.");
        studio.calibrationProgress.setText("");
        studio.calibrationProgress.setValue(0);
        studio.calibrationTotal.setValue(0);
        studio.calibrationTotal.setChecked(false);
        studio.calibrationSummary.setText(CalibrationStorage.savedSummary(this,key));
        studio.calibrationOpen.setChecked(true);
        studio.calibrationSaved.setChecked(CalibrationStorage.load(this,key)!=null);
    }

    void initializeCalibrationUsb(){
        if(studio.calibrationOpen.getChecked()&&!session.status().busy&&!StreamingService.running)connectUsb();
    }

    void startCalibration(){
        if(!studio.calibrationOpen.getChecked()||StreamingService.running||
            session.status().connection!=PlaybackSession.Connection.READY||session.status().busy||
            !java.util.Objects.equals(calibrationKey,currentCalibrationKey()))return;
        calibration=new PerceptualCalibration.Session(new java.security.SecureRandom().nextLong());
        calibrationResult=null;
        studio.calibrationSummary.setText("");
        nextCalibrationTrial();
    }

    private void nextCalibrationTrial(){
        if(calibration==null)return;
        calibrationTrial=calibration.next();
        studio.calibrationProgress.setText(calibration.answered()+" answered · "+calibration.total()+" scheduled");
        studio.calibrationProgress.setValue(calibration.answered());
        studio.calibrationTotal.setValue(calibration.plannedUpperBound());
        studio.calibrationTotal.setChecked(calibration.finalSchedule());
        if(calibrationTrial!=null){
            studio.calibrationPhase.setValue(1);
            studio.calibrationStatus.setText("Hold the controller normally and tap Play pulse when ready.");
        }else{
            calibrationResult=calibration.result();
            studio.calibrationPhase.setValue(calibrationResult.usable?4:5);
            studio.calibrationStatus.setText(calibrationResult.message);
            studio.calibrationSummary.setText(calibrationSummary(calibrationResult));
        }
    }

    private String calibrationSummary(PerceptualCalibration.Result result){
        StringBuilder b=new StringBuilder();
        int[] frequencies={70,140,220};
        for(int side=0;side<2;side++){
            b.append(side==0?"Left grip":"Right grip").append(": ");
            for(int i=0;i<3;i++){
                if(i>0)b.append(" · ");
                int threshold=result.threshold(side,i);
                b.append(frequencies[i]).append(" Hz ").append(result.curve.gain(side,i)).append("% output");
                b.append(threshold<0?" (unresolved)":" (felt at "+threshold+"% test)");
                PerceptualCalibration.Location where=result.perceivedLocation(side,i);
                if(where!=PerceptualCalibration.Location.UNSURE)b.append(" · ").append(where.label);
            }
            b.append("\n");
        }
        b.append("Location checks: ").append(result.locationMatches).append("/").append(result.locationConfirmed)
            .append(" matched · ").append(result.locationUncertain).append(" uncertain\n");
        return b.toString();
    }

    void playCalibrationPulse(){
        if(studio.calibrationPhase.getValue()!=1||calibrationTrial==null)return;
        submitCalibrationPulse(calibrationTrial.source(),null,false);
    }

    void replayCalibrationPulse(){
        if(studio.calibrationPhase.getValue()!=3||calibrationTrial==null)return;
        studio.calibrationPhase.setValue(1);
        playCalibrationPulse();
    }

    void previewCalibration(boolean adjusted){
        if(studio.calibrationPhase.getValue()!=4||calibrationResult==null||!calibrationResult.usable)return;
        // Use the same bounded 140 Hz reference pulse for each comparison.
        short[] pcm=new short[PcmClip.RATE*300/1000*2];
        int pulse=PcmClip.RATE*120/1000,ramp=PcmClip.RATE*8/1000;
        for(int i=0;i<pulse;i++){
            double a=Math.min(1,Math.min(i/(double)ramp,(pulse-1-i)/(double)ramp));
            short v=(short)Math.round(32767*.4*(.5-.5*Math.cos(Math.PI*a))*Math.sin(2*Math.PI*140*i/PcmClip.RATE));
            pcm[2*i]=pcm[2*i+1]=v;
        }
        submitCalibrationPulse(LocalHapticSource.test(pcm),adjusted?calibrationResult.curve:null,true);
    }

    private void submitCalibrationPulse(LocalHapticSource source,CalibrationCurve preview,boolean reviewing){
        if(!studio.calibrationOpen.getChecked()||preparing||StreamingService.running||
            !java.util.Objects.equals(calibrationKey,currentCalibrationKey()))return;
        long ticket=session.beginSubmission();
        if(ticket==0){studio.calibrationStatus.setText("Controller is not ready. Reconnect or retry.");return;}
        long job=++sourceWork;
        boolean direct=sensaSelected();
        CortexConfiguration configuration=direct?null:nativeIntensity();
        preparing=true;
        studio.calibrationPhase.setValue(reviewing?6:2);
        studio.calibrationStatus.setText("Playing…");
        sourceWorker.execute(()->{
            PcmClip clip=null;
            try{
                clip=(direct?SensaHdOutput.prepare(source,100):FirmwareNativePreview.prepare(source,100,configuration))
                    .atCalibration(preview);
            }catch(RuntimeException ignored){}
            PcmClip prepared=clip;
            main.post(()->{
                if(destroyed||job!=sourceWork||!studio.calibrationOpen.getChecked())return;
                preparing=false;
                if(prepared==null||StreamingService.running||
                   !java.util.Objects.equals(calibrationKey,currentCalibrationKey())||!session.submit(ticket,prepared)){
                    session.reject(ticket,"Calibration preparation failed.");
                    studio.calibrationPhase.setValue(reviewing?4:1);
                    studio.calibrationStatus.setText("Pulse couldn't be prepared. Retry.");
                }else{
                    session.setStrength(100);
                    if(!session.start()){
                        studio.calibrationPhase.setValue(reviewing?4:1);
                        studio.calibrationStatus.setText("Playback couldn't start. Retry.");
                    }
                }
                render();
            });
        });
    }

    private void observeCalibration(PlaybackSession.Status state){
        if(!studio.calibrationOpen.getChecked()&&!companion.hapticsVisible())return;
        String key=currentCalibrationKey();
        studio.calibrationAvailable.setEnabled(key!=null&&!StreamingService.running&&!state.busy&&!preparing&&!switchingMode);
        studio.calibrationSaved.setChecked(key!=null&&CalibrationStorage.load(this,key)!=null);
        studio.calibrationAvailable.setChecked(state.connection==PlaybackSession.Connection.READY);
        if(!studio.calibrationOpen.getChecked())return;
        if(calibrationKey==null&&studio.calibrationPhase.getValue()==5)return;
        if(!java.util.Objects.equals(calibrationKey,key)||StreamingService.running){
            sourceWork++;preparing=false;session.stop();
            calibration=null;calibrationTrial=null;calibrationResult=null;calibrationKey=null;
            studio.calibrationSummary.setText("");
            studio.calibrationPhase.setValue(5);
            studio.calibrationStatus.setText("Controller or playback mode changed. Close and start a new calibration.");
            return;
        }
        int phase=studio.calibrationPhase.getValue();
        if((phase==2||phase==6)&&!preparing&&!state.busy){
            if(state.completedSuccessfully){
                studio.calibrationPhase.setValue(phase==6?4:3);
                studio.calibrationStatus.setText(phase==6?"Compare the two reference pulses before saving.":
                    "Did you feel the pulse? Report its strength and direction.");
            }else{
                studio.calibrationPhase.setValue(phase==6?4:1);
                studio.calibrationStatus.setText("Playback was interrupted or failed; no response recorded. Retry.");
            }
        }
    }

    void answerCalibration(int strength,PerceptualCalibration.Grip felt,PerceptualCalibration.Location location,
            PerceptualCalibration.Confidence confidence,PerceptualCalibration.Confidence gripConfidence,
            PerceptualCalibration.Confidence locationConfidence){
        if(studio.calibrationPhase.getValue()!=3||calibration==null||calibrationTrial==null)return;
        try{calibration.answer(calibrationTrial.id,strength,felt,location,confidence,gripConfidence,locationConfidence);}
        catch(RuntimeException invalid){studio.calibrationStatus.setText("Choose a consistent answer before continuing.");return;}
        nextCalibrationTrial();render();
    }

    void retryCalibration(){
        if(calibrationKey==null){closeCalibration(false,false);return;}
        calibration=null;calibrationTrial=null;calibrationResult=null;
        studio.calibrationSummary.setText("");
        studio.calibrationPhase.setValue(0);
        studio.calibrationStatus.setText("Retry when the controller is ready and your surroundings are quiet.");
    }

    void saveCalibration(){
        if(studio.calibrationPhase.getValue()!=4||calibrationResult==null||!calibrationResult.usable||
            !java.util.Objects.equals(calibrationKey,currentCalibrationKey()))return;
        if(!CalibrationStorage.save(this,calibrationKey,calibrationResult)){
            studio.calibrationStatus.setText("Calibration couldn't be saved. Defaults retained.");return;
        }
        closeCalibration(true,true);
    }

    void resetCalibration(){
        String key=currentCalibrationKey();
        if(key==null||StreamingService.running||session.status().busy)return;
        CalibrationStorage.clear(this,key);
        deferredCalibrations.remove(key);
        studio.calibrationSaved.setChecked(false);
        retryCalibration();
    }

    void deferCalibration(){closeCalibration(true,false);}
    void cancelCalibration(){closeCalibration(false,false);}

    private void closeCalibration(boolean continueConnection,boolean saved){
        String key=calibrationKey;
        if(key!=null)deferredCalibrations.add(key);
        sourceWork++;preparing=false;
        if(session!=null&&session.status().busy)session.stop();
        calibration=null;calibrationTrial=null;calibrationResult=null;calibrationKey=null;
        studio.calibrationOpen.setChecked(false);
        Runnable next=connectAfterCalibration;connectAfterCalibration=null;
        if(continueConnection&&next!=null&&resumed&&session!=null&&!session.status().busy)next.run();
        else if(saved||resumed)render();
    }

    private boolean localPlaybackAllowed() {
        return !localWavImported || studio.gameplayWav.getChecked();
    }

    void playLocal() {
        if(studio.calibrationOpen.getChecked())return;
        if (switchingMode || retainedSource == null || preparing || startingService || !localPlaybackAllowed()) return;
        long ticket = session.beginSubmission();
        if (ticket == 0) return;
        long job = ++sourceWork;
        boolean direct = sensaSelected();
        int level = studio.strength.getValue();
        CortexConfiguration intensity = direct ? null : nativeIntensity();
        LocalHapticSource source = retainedSource;
        CalibrationCurve calibrated=CalibrationStorage.forDevice(this,usb.attached());
        preparing = true;
        localError = "";
        sourceWorker.execute(() -> {
            PcmClip clip = null;
            String failure = "";
            try {
                clip = direct ? SensaHdOutput.prepare(source, level)
                        : FirmwareNativePreview.prepare(source, level, intensity);
                clip = clip.atGrips(companion.prefs.getInt("left", 100), companion.prefs.getInt("right", 100))
                        .atCalibration(calibrated);
            } catch (RuntimeException error) {
                failure = "Could not prepare stereo PCM.";
            }
            PcmClip prepared = clip;
            String reason = failure;
            String statistics = clip == null ? "" : clip.statistics();
            main.post(() -> {
                if (destroyed || job != sourceWork) return;
                preparing = false;
                localError = reason;
                if (prepared != null && !startingService && session.submit(ticket, prepared)) {
                    // The worker applied the captured level once. The session starts with unity.
                    session.setStrength(100);
                    if (session.start()) {
                        playbackInputEvents = 0;
                        lastPlayedClip = prepared;
                        processedStats = statistics;
                        processedStrength = level;
                        lastProfile = previewSelected() ? "G preview" :
                                direct ? (UsbController.sensaUniversal(usb.attached()) ? "G" : "F") : "E";
                        lastDigitalGain = level + "%";
                        lastIntensity = direct ? "Existing device settings" :
                                "Shared " + intensity.sensitivity.value + "%, master setting " + intensity.masterVolume;
                    }
                }
                render();
            });
        });
        render();
    }


    void saveLocalReport() {
        PlaybackSession.Status state = session.status();
        UsbDevice device = usb.attached();
        String version = "Unknown";
        try { version = getPackageManager().getPackageInfo(getPackageName(), 0).versionName; }
        catch (android.content.pm.PackageManager.NameNotFoundException ignored) { }
        String hardware = device == null ? "Detached" : String.format(Locale.ROOT, "%04X:%04X", device.getVendorId(), device.getProductId());
        String usbStatus = state.error == null ? "" : "USB status: " + state.error + "\n";
        exportSnapshot = "HapticBridge Mobile " + version + "\nController: " + usb.controllerName() + " " + hardware
                + (sensaSelected() ? "\nExperimental Sensa HD · " + usb.approvalSummary() : "\nInstalled firmware: Unverified")
                + "\nUSB permission: " + state.permission + "\nInitialization: " + state.connection
                + "\nLast playback profile: " + lastProfile + "\nFirmware intensity request: " + lastIntensity
                + "\nSource: " + sourceLabel + " " + sourceDescription + "\nSource PCM: " + sourceStats
                + "\nProcessed PCM at " + processedStrength + "%: " + processedStats
                + (lastDigitalGain.isEmpty() ? "" : "\nApplied digital gain: " + lastDigitalGain)
                + ("E".equals(lastProfile) ? "\nProfile E uses full-range PCM16 for built-in cues and confirmed gameplay WAVs."
                        + "\n" + encodedPeak(state) : "")
                + "\nCompleted packets: " + state.completedPackets + "\nAverage packets/s: " + state.packetsPerSecond
                + "\nUSB transfer errors: " + state.transferFailures + "\n" + usbStatus + motion.calibrationResult()
                + "\n" + motion.localReading() + "\nDigital PCM and USB timing only. Windows latency and physical actuator response are unavailable offline.\n";
        startActivityForResult(new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                .setType("text/plain").putExtra(Intent.EXTRA_TITLE, "hapticbridge-local-test.txt"), EXPORT_LOCAL);
    }

    private String encodedPeak(PlaybackSession.Status state) {
        if (state.busy || state.completedPackets == 0) return "Encoded USB peak L/R: Awaiting completed playback data";
        return "Encoded USB peak L/R: " + state.encodedPeakLeft + "/" + state.encodedPeakRight + " PCM";
    }

    void render() {
        if (session == null) return;
        rememberController();
        if (StreamingService.running) startingService = false;
        if (connectionIntent.expire(android.os.SystemClock.elapsedRealtime()))
            pairingError = "Previous connection has not finished closing. Retry after it disconnects.";
        Runnable queuedReconnect = connectionIntent.take(!StreamingService.running && !startingService, resumed && hasWindowFocus());
        if (queuedReconnect != null) queuedReconnect.run();
        String connectedAddress = StreamingService.connectedAddress;
        if (StreamingService.authenticated && connectedAddress != null && pendingPairing != null) {
            String[] parts = pendingPairing.split("/", -1);
            String code = "HB3/" + connectedAddress + "/" + parts[2] + "/" + parts[3];
            pendingPairing = null;
            companion.prefs.edit().putString("recentHost", parts[2].toLowerCase(Locale.ROOT)).apply();
            sourceWorker.execute(() -> {
                try {
                    savedHosts.save(connectedAddress, code);
                    refreshSavedHosts();
                }
                catch (Exception error) { main.post(() -> pairingError = "Connected. Android could not save this pairing."); }
            });
        }
        PlaybackSession.Status state = session.status();
        observeCalibration(state);
        if (ControllerReadiness.shouldRequestUsb(resumed && hasWindowFocus(), usb.attached() != null, state.permission)) {
            usb.requestPermission();
            state = session.status();
        }
        if (usbDisconnect.allowsAutomatic(usb.physicalDevice()) && resumed && companion.hapticsVisible() && !switchingMode && !preparing && !startingService && !usbCaptureRunning &&
                state.connection == PlaybackSession.Connection.DISCONNECTED &&
                state.permission == PlaybackSession.Permission.GRANTED &&
                StreamingService.hapticsReady(usb.attached())) session.connect();
        if (!showDiagnostics && (!companionVisible || targetScreen() != displayed)) rebuildCompanion();
        if(resumed&&hasWindowFocus()&&companion.hapticsVisible()&&state.connection==PlaybackSession.Connection.READY&&
            !studio.calibrationOpen.getChecked()&&shouldOfferCalibration())openCalibration();
        renderCompanion();
        if (showDiagnostics || (companionVisible && companion.hapticsVisible())) renderHaptics(state);
        if (!showDiagnostics) return;
        studio.wirelessStatus.setText(pairingError == null ? StreamingService.status + "\n" +
                StreamingService.controllerReports.status : pairingError);
        studio.wirelessConnect.setEnabled(!StreamingService.running && !usbCaptureRunning);
        studio.wirelessDisconnect.setEnabled(StreamingService.running);
        boolean sensa = UsbController.approvedSensa(usb.attached());
        studio.enableSensa.setVisible(needsSensaApproval());
        studio.enableSensa.setText("Enable hardware output");
        studio.enableSensa.setEnabled(canChangeSensa());
        studio.controller.setText((StreamingService.hapticsError() == null ? "" : StreamingService.hapticsError() + "\n") + usb.controllerName() + "\nUSB permission  " + label(state.permission)
                + "\nConnection  " + label(state.connection)
                + (sensa ? "\nSensa HD  " : "\nHyperSense  ") + (state.connection == PlaybackSession.Connection.READY
                ? "Verified for this attachment" : state.connection == PlaybackSession.Connection.INITIALIZING
                ? "Initializing" : "Awaiting initialization"));
        boolean ready = state.connection == PlaybackSession.Connection.READY;
        boolean attached = state.connection != PlaybackSession.Connection.DETACHED;
        studio.permission.setEnabled(state.permission == PlaybackSession.Permission.REQUIRED
                || state.permission == PlaybackSession.Permission.DENIED);
        boolean canSelect = !switchingMode && !state.busy && !preparing && !startingService;
        studio.cues.setEnabled(canSelect);
        studio.rendererLabel.setText(currentRenderer());
        if (diagnosticCategory == 3) studio.diagnosticLatency.setText(StreamingService.authenticated ?
                dev.kishilab.diagnostics.LiveLatency.INSTANCE.summary(false) :
                "Connect to HapticBridge on Windows to measure wireless latency.");
        studio.localLatency.setEnabled(StreamingService.authenticated);
        localDrawing.display(reports().physicalState());
        studio.inputSource.setText(kishiInput.readiness());
        studio.localMotion.setText(motion.localReading());
        boolean playing = lastPlayedClip != null && state.playback == PlaybackSession.Playback.PLAYING;
        int framePairs = "F".equals(lastProfile) ? usb.pairsPerFrame(usb.attached()) : PcmPlayback.PAIRS_PER_PACKET;
        for (int i = 0; i < 2; i++) {
            studio.output[i].setValue(playing ? lastPlayedClip.peakInPacket(state.completedPackets, i, framePairs) : 0);
            studio.source[i].setValue(playing && retainedSource != null ? retainedSource.peakInPacket(
                    state.completedPackets, lastPlayedClip.sampleRate(), i, framePairs) : 0);
        }
        studio.usbCapture.setEnabled(canCaptureUsb(state));
        studio.motionMeasure.setEnabled(!motion.isCalibrating() && (motion.hasGyroscope() || motion.hasAccelerometer()));
        studio.motionMeasure.setText(motion.isCalibrating() ? "Measuring stationary motion…" : "Measure stationary motion");
        studio.motionProbeStatus.setText(motion.calibrationResult() + motion.lastValidCalibration());
        studio.motionDelivery.setEnabled(companionReady() && (motion.hasGyroscope() || motion.hasAccelerometer()));
        studio.gameplayWav.setText(sensa ? "Use this gameplay WAV for Sensa HD Direct playback"
                : "Use this gameplay WAV for HyperSense playback");
        studio.gameplayWav.setVisible(localWavImported);
        if (previewSelected()) {
            studio.nativeDetails.setText(usb.approvalSummary() + "\nV2 Pro PCM output · strength " + studio.strength.getValue() + "%");
        } else if (sensa) {
            studio.nativeDetails.setText(usb.approvalSummary());
        } else {
            CortexConfiguration requested = nativeIntensity();
            int level = studio.strength.getValue();
            studio.nativeDetails.setText(String.format(Locale.ROOT,
                    StreamingService.FIRMWARE_NATIVE + " strength %d%% · digital gain %.2f\nFull-range USB PCM16 · use stress WAVs offline\nFirmware request: shared %d%%, master %d",
                    level, level / 100.0, requested.sensitivity.value, requested.masterVolume));
        }
        studio.strength.setEnabled(canSelect);
        studio.gameplayWav.setEnabled(canSelect);
        studio.start.setEnabled(ready && canSelect && retainedSource != null && localPlaybackAllowed());
        studio.stop.setEnabled(state.busy || preparing || state.bufferedPairs > 0);
        int separator = sourceLabel.indexOf(" · ");
        String selectedName = separator < 0 ? sourceLabel : sourceLabel.substring(0, separator);
        studio.selectedCue.setText(retainedSource == null ? "Choose a cue" : "Selected: " + selectedName);
        studio.selection.setText(preparing ? "Preparing PCM…" : !localError.isEmpty() ? localError :
                retainedSource == null || ready ? "" : "Waveform selected. Physical playback unavailable.");
        studio.selection.setVisible(!studio.selection.getText().isEmpty());
        studio.waveformDetails.setText(retainedSource == null ? "Select a cue or import a stereo PCM16 WAV." :
                sourceLabel + " · " + sourceDescription);
        String activity = (sensa ? "Sensa source PCM · " : "USB PCM activity · ") + label(state.playback);
        studio.levels.setText(activity + (!sourceStats.isEmpty() ? "\nSource " + sourceStats : "")
                + (!processedStats.isEmpty() ? "\n" + lastProfile + " processed " + processedStats : "")
                + (lastDigitalGain.isEmpty() ? "" : "\nApplied digital gain " + lastDigitalGain)
                + (lastPlayedClip == null ? "" : "\nFirmware request: " + lastIntensity)
                + ("E".equals(lastProfile) ? "\n" + encodedPeak(state) : ""));
        String rateLabel = sensa ? "USB envelope delivery  %d reports/s  ·  %d source pairs/s\n" :
                "USB delivery  %d packets/s  ·  %d stereo pairs/s\n";
        studio.diagnostics.setText(String.format(Locale.ROOT,
                "%s  ·  %d packets sent\n" + rateLabel
                        + "PCM buffer  %,d / 96,000 pairs  ·  %,d left in playback\nUSB transfer errors  %d%s",
                label(state.playback), state.completedPackets, state.packetsPerSecond, state.deliveredPairsPerSecond,
                state.bufferedPairs, state.playbackPairsRemaining, state.transferFailures,
                state.error == null ? "" : "\n" + state.error));
        studio.input.setText(lastInput + "\nEvents during playback  " + playbackInputEvents);
    }

    private void renderHaptics(PlaybackSession.Status state) {
        boolean canSelect = !studio.calibrationOpen.getChecked() && !switchingMode && !state.busy && !preparing && !startingService;
        boolean ready = state.connection == PlaybackSession.Connection.READY;
        boolean attached = state.connection != PlaybackSession.Connection.DETACHED;
        studio.connect.setEnabled(!usbCaptureRunning && canSelect &&
                state.permission == PlaybackSession.Permission.GRANTED && !ready);
        studio.disconnect.setEnabled(!StreamingService.running &&
                (ready || state.busy || state.connection == PlaybackSession.Connection.FAILED));
        studio.cues.setEnabled(canSelect);
        studio.strength.setEnabled(canSelect);
        studio.gameplayWav.setEnabled(canSelect);
        studio.gameplayWav.setVisible(localWavImported);
        studio.start.setEnabled(ready && canSelect && retainedSource != null && localPlaybackAllowed());
        studio.stop.setEnabled(state.busy || preparing || state.bufferedPairs > 0);
        studio.diagnosticHardware.setText(StreamingService.running && ready ? "Local playback pauses wireless haptics automatically." :
                ready ? "Ready for playback." : !attached ? "Connect a supported USB controller for physical playback." :
                state.permission != PlaybackSession.Permission.GRANTED ? "Grant USB access in Play." :
                "Initialize USB for local playback.");
        int separator = sourceLabel.indexOf(" · ");
        String selectedName = separator < 0 ? sourceLabel : sourceLabel.substring(0, separator);
        studio.selectedCue.setText(retainedSource == null ? "Choose a cue" : "Selected: " + selectedName);
        studio.selection.setText(preparing ? "Preparing PCM…" : !localError.isEmpty() ? localError :
                retainedSource == null || ready ? "" : "Waveform selected. Physical playback unavailable.");
        studio.waveformDetails.setText(retainedSource == null ? "Select a cue or import a stereo PCM16 WAV." :
                sourceLabel + " · " + sourceDescription);
    }

    private void renderCompanion() {
        if (!companionVisible) return;
        if (displayed == CompanionNavigation.Screen.LOADING) {
            updatePreparation();
            return;
        }
        String host = StreamingService.connectedName;
        if (host == null || host.isEmpty()) host = StreamingService.connectedAddress;
        String address = StreamingService.connectedAddress;
        String network = connectionIntent.queued() ? "Waiting for previous connection to close before reconnecting." :
                StreamingService.stoppingSession() ? (pairingError == null ? "Disconnecting from Windows." : pairingError) : StreamingService.authenticated ?
                (address == null || address.equals(host) ? "Connected" : "Connected · " + address) :
                scanning ? "Searching the local network…" :
                pairingError != null ? pairingError : startingService ? "Starting connection…" :
                !StreamingService.running && "Disconnected".equals(StreamingService.status) ?
                        "Disconnected" : StreamingService.status;
        if (!StreamingService.running && !discovered.isEmpty()) network += "\n" + discovered.size() + " PC listeners found";
        PlaybackSession.Status state = session.status();
        boolean detected = usb.attached() != null;
        String identified = identifiedController();
        boolean hapticsReady = StreamingService.hapticsReady(usb.attached());
        String usbMessage;
        switch (state.permission) {
            case REQUIRED: usbMessage = "USB access required."; break;
            case REQUESTING: usbMessage = "USB approval pending."; break;
            case DENIED: usbMessage = "USB access not approved."; break;
            case GRANTED: usbMessage = "USB access granted."; break;
            default: usbMessage = ""; break;
        }
        String hapticsError = StreamingService.hapticsError();
        boolean inputReady = reports().physicalState().attached;
        String physical = detected ? usb.controllerName() : identified != null ? identified : inputReady ? "Controller input detected" : "No controller detected. Already attached? Tap USB setup.";
        String features = detected ? usbMessage + (inputReady ? " · Input ready" : " · Waiting for input") : identified != null ? "Check rendering mode and USB approval in Haptics." : inputReady ? "Input ready · USB haptics unavailable" : "";
        if (StreamingService.authenticated && detected && state.permission == PlaybackSession.Permission.GRANTED) {
            String preparation = hapticsReady ? "Haptics ready" : hapticsError == null ?
                    "Preparing haptics…" : "USB initialization failed. Retry or reconnect the controller.";
            if (reports().standalone && !reports().companionReady) preparation = "Preparing virtual DualSense…\n" + preparation;
            features += "\n" + preparation;
        }
        if (!StreamingService.running) interfaceError = null;
        if (StreamingService.running && DirectRoute.status() != null) network += "\n" + DirectRoute.status();
        if (interfaceError != null) network += "\n" + interfaceError;
        String controllerPrerequisite = !StreamingService.authenticated ? "Connect to your PC first." :
                !reports().standalone ? "Controller mode unavailable on this connection." :
                !detected ? "Connect a supported controller." :
                state.permission != PlaybackSession.Permission.GRANTED ? "USB permission required." :
                !reports().companionReady ? "Waiting for virtual DualSense." :
                !hapticsReady ? (hapticsError == null ? "Waiting for USB haptics." : "Retry USB initialization.") :
                "Waiting for controller input.";
        if (controllerVisible()) features = (inputReady ? "Input ready" : "Waiting for input") + " · " +
                (hapticsReady ? "Haptics ready" : hapticsError != null ? "Haptic hardware unavailable" :
                        "Haptics initializing");
        String identity = StreamingService.authenticated && host != null ? host : "PC connection";
        companion.render(companionReady(), identity, network, physical, features, controllerPrerequisite,
                usb.otgReadiness(), state.permission);
    }

    private static String label(Enum<?> value) {
        String plain = value.name().toLowerCase(Locale.ROOT);
        return Character.toUpperCase(plain.charAt(0)) + plain.substring(1);
    }

    @Override public boolean dispatchKeyEvent(KeyEvent event) {
        if (isKishi(event.getDevice()) && (event.isFromSource(InputDevice.SOURCE_GAMEPAD) ||
                event.isFromSource(InputDevice.SOURCE_DPAD) || KeyEvent.isGamepadButton(event.getKeyCode()))) {
            reconcileInputForEvent(event.getDevice());
            if (!kishiInput.matchesDevice(event.getDevice())) { kishiInput.rejectedKey(); return super.dispatchKeyEvent(event); }
            if (!kishiInput.key(event)) return super.dispatchKeyEvent(event);
            if (showDiagnostics) {
                localDrawing.display(reports().physicalState());
                if (event.getKeyCode() == KeyEvent.KEYCODE_BUTTON_MODE)
                    localDrawing.systemButton(event.getAction() == KeyEvent.ACTION_DOWN);
            }
            if (event.getRepeatCount() == 0) recordInput(KeyEvent.keyCodeToString(event.getKeyCode()) +
                    (event.getAction() == KeyEvent.ACTION_DOWN ? " down" : " up"));
            return true;
        }
        return super.dispatchKeyEvent(event);
    }

    @Override public boolean dispatchGenericMotionEvent(MotionEvent event) {
        if (isKishi(event.getDevice()) && event.isFromSource(InputDevice.SOURCE_JOYSTICK)) {
            reconcileInputForEvent(event.getDevice());
            if (!kishiInput.matchesDevice(event.getDevice())) { kishiInput.rejectedMotion(); return super.dispatchGenericMotionEvent(event); }
            if (!kishiInput.motion(event)) return super.dispatchGenericMotionEvent(event);
            if (showDiagnostics) localDrawing.display(reports().physicalState());
            long now = SystemClock.elapsedRealtime();
            if (now - lastMotion >= 40) {
                lastMotion = now;
                recordInput(String.format(Locale.ROOT,
                        "Sticks %.2f %.2f / %.2f %.2f\nTriggers %.2f %.2f  ·  D-pad %.0f %.0f",
                        event.getAxisValue(MotionEvent.AXIS_X), event.getAxisValue(MotionEvent.AXIS_Y),
                        event.getAxisValue(MotionEvent.AXIS_Z), event.getAxisValue(MotionEvent.AXIS_RZ),
                        event.getAxisValue(MotionEvent.AXIS_LTRIGGER), event.getAxisValue(MotionEvent.AXIS_RTRIGGER),
                        event.getAxisValue(MotionEvent.AXIS_HAT_X), event.getAxisValue(MotionEvent.AXIS_HAT_Y)));
            }
            return true;
        }
        return super.dispatchGenericMotionEvent(event);
    }

    private boolean isKishi(InputDevice device) {
        return session != null && KishiInput.isSupported(device);
    }

    private void recordInput(String value) {
        lastInput = value;
        if (session.status().playback == PlaybackSession.Playback.PLAYING) playbackInputEvents++;
        studio.input.setText(lastInput + "\nEvents during playback  " + playbackInputEvents);
    }

    String versionName() {
        UpdateVersion version = installedVersion();
        return version == null ? "" : version.toString();
    }

    private UpdateVersion installedVersion() {
        try {
            return UpdateVersion.parse(getPackageManager().getPackageInfo(getPackageName(), 0).versionName);
        } catch (android.content.pm.PackageManager.NameNotFoundException ignored) {
            return null;
        }
    }

    private void maybeAutoCheck() {
        if (updateBusy || !resumed) return;
        if (!UpdateSettings.checkDue(updateStore, SystemClock.uptimeMillis())) return;
        checkForUpdates(false);
    }

    void checkForUpdates(final boolean manual) {
        if (updateBusy) return;
        updateBusy = true;
        studio.updateCheck.setEnabled(false);
        studio.updateStatus.setText("Checking for updates...");
        final UpdateVersion installed = installedVersion();
        final boolean prereleaseChannel = UpdateSettings.channel(updateStore, installed) == UpdateSettings.CHANNEL_PRERELEASE;
        final String userAgent = "HapticBridge-Mobile/" + (installed == null ? "unknown" : installed.toString())
                + " (+https://github.com/Xuhk12426/HapticBridge)";
        updateWorker.execute(() -> {
            java.util.List<UpdateRelease> fetched;
            String error;
            try {
                fetched = UpdateChecker.check(userAgent);
                error = null;
            } catch (UpdateChecker.UpdateException failure) {
                fetched = java.util.Collections.emptyList();
                error = failure.userMessage;
            }
            final java.util.List<UpdateRelease> releases = fetched;
            final String failure = error;
            final UpdateRelease chosen = failure == null ? UpdatePolicy.pick(releases, installed, prereleaseChannel) : null;
            main.post(() -> {
                updateBusy = false;
                studio.updateCheck.setEnabled(true);
                updateLastCheck = SystemClock.uptimeMillis();
                UpdateSettings.setLastCheck(updateStore, updateLastCheck);
                if (failure != null) {
                    studio.updateStatus.setText(failure);
                    if (manual) android.widget.Toast.makeText(this, "Update check failed", android.widget.Toast.LENGTH_LONG).show();
                    return;
                }
                if (chosen == null) {
                    String summary = installed == null ? "The installed version could not be compared."
                            : "Up to date on " + installed + (prereleaseChannel ? " (prerelease channel)" : " (stable channel)") + ".";
                    studio.updateStatus.setText(summary);
                    UpdateSettings.setLastResult(updateStore, summary);
                    if (manual) android.widget.Toast.makeText(this, "No newer release", android.widget.Toast.LENGTH_LONG).show();
                    return;
                }
                String summary = "Update available: " + chosen.tag;
                studio.updateStatus.setText(summary);
                UpdateSettings.setLastResult(updateStore, summary);
                boolean dismissed = chosen.tag.equals(UpdateSettings.dismissed(updateStore));
                if (manual || (!dismissed && !chosen.tag.equals(updatePrompted))) showUpdateDialog(chosen);
            });
        });
    }

    private void showUpdateDialog(UpdateRelease release) {
        updatePrompted = release.tag;
        StringBuilder message = new StringBuilder("Version " + release.tag);
        if (hasIntegratedLibrary()) message.append("\nThis update includes Artemis.");
        if (release.title != null && !release.title.equals(release.tag)) message.append("\n").append(release.title);
        if (release.body != null && !release.body.trim().isEmpty())
            message.append("\n\nRelease notes\n").append(release.body.trim());
        updateDialog = new UpdatePrompt(this, "Update available", message.toString(),
                "Download and install", () -> startDownload(release),
                "Release page", () -> openReleasePage(release),
                "Later", () -> UpdateSettings.dismiss(updateStore, release.tag), true).show();
    }

    private void updateNotice(String title, String message, String action, Runnable callback) {
        updateDialog = new UpdatePrompt(this, title, message, action, callback,
                "Close", null, null, null, true).show();
    }

    private void openReleasePage(UpdateRelease release) {
        if (release.htmlUrl == null) return;
        try {
            startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(release.htmlUrl)));
        } catch (android.content.ActivityNotFoundException missing) {
            android.widget.Toast.makeText(this, "No browser is available for the release page.", android.widget.Toast.LENGTH_LONG).show();
        }
    }

    private void startDownload(UpdateRelease release) {
        if (!UpdateInstaller.installAllowed(this)) {
            updateNotice("Installation permission", "Allow HapticBridge to install updates in Android settings, then try again.",
                    "Open settings", () -> startActivity(UpdateInstaller.unknownSourcesSettings(this)));
            return;
        }
        String abi = null;
        UpdateRelease.Asset asset = null;
        for (String supported : android.os.Build.SUPPORTED_ABIS) {
            asset = release.pickApk(supported);
            if (asset != null) { abi = supported; break; }
        }
        if (asset == null) {
            updateNotice("No package available", "No Android package is available for this device.", "Close", null);
            return;
        }
        downloadCancelled = false;
        UpdatePrompt dialog = new UpdatePrompt(this, "Downloading " + release.tag, "The package will be verified before installation.",
                null, null, "Cancel", () -> downloadCancelled = true, null, null, false).show();
        dialog.progress("Starting download", -1);
        updateDialog = dialog;
        final UpdateRelease.Asset selected = asset;
        final File target = new File(getCacheDir(), "hapticbridge-update-" + release.tag + "-" + abi + ".apk");
        File[] stale = getCacheDir().listFiles();
        if (stale != null) for (File file : stale)
            if (file.isFile() && file.getName().startsWith("hapticbridge-update-") && !file.equals(target)) file.delete();
        updateWorker.execute(() -> {
            try {
                UpdateDownloader.download(selected, target, new UpdateDownloader.Progress() {
                    private long lastUpdate;
                    @Override public void update(long done, long total) {
                        long now = SystemClock.uptimeMillis();
                        if (now - lastUpdate < 100 && done != total) return;
                        lastUpdate = now;
                        main.post(() -> dialog.progress(UpdateDownloader.formatBytes(done) + " / " +
                                UpdateDownloader.formatBytes(total), total > 0 ? (float)done / total : -1));
                    }
                    @Override public void verifying() {
                        main.post(() -> dialog.progress("Verifying checksum", -1));
                    }
                }, () -> downloadCancelled);
                main.post(() -> { dialog.dismiss(); finishDownload(release, target); });
            } catch (UpdateDownloader.Failure failure) {
                main.post(() -> {
                    dialog.dismiss();
                    studio.updateStatus.setText(failure.userMessage);
                    if (failure instanceof UpdateDownloader.Cancelled)
                        updateNotice("Download cancelled", failure.userMessage, "Done", null);
                    else updateNotice("Download failed", failure.userMessage, "Retry", () -> startDownload(release));
                });
            }
        });
    }

    private void finishDownload(UpdateRelease release, File apk) {
        if (destroyed) return;
        UpdatePrompt preparing = new UpdatePrompt(this, "Preparing installation",
                "Checking the package identity, version and signing certificate.",
                null, null, null, null, null, null, false).show();
        preparing.progress("Verifying package", -1);
        updateDialog = preparing;
        updateWorker.execute(() -> UpdateInstaller.install(this, apk, release, (message, success) -> main.post(() -> {
            if (destroyed) return;
            preparing.dismiss();
            studio.updateStatus.setText(message);
            if (success) updateNotice("Update ready", message, "Done", null);
            else updateNotice("Installation failed", message, "Retry", () -> startDownload(release));
        })));
    }

    void stopWireless() {
        StreamingService.requestUserStop();
        stopService(new Intent(this, StreamingService.class));
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }
}
