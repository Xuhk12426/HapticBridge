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
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.SeekBar;
import android.widget.TextView;
import android.widget.EditText;
import dev.kishilab.diagnostics.HyperSenseOutput;
import dev.kishilab.diagnostics.PcmClip;
import dev.kishilab.diagnostics.TestSignals;
import java.io.IOException;
import java.io.InputStream;
import java.util.Locale;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public final class MainActivity extends Activity {
    private static final int OPEN_WAV = 1;
    private static final int OPEN_PAIRING = 2;
    private static final int EXPORT_USB_PROBE = 3;
    private static final int EXPORT_HAPTIC_TRACE = 4;
    private final Handler main = new Handler(Looper.getMainLooper());
    private final ExecutorService sourceWorker =
            Executors.newSingleThreadExecutor(task -> new Thread(task, "hapticbridge-source"));
    private UsbController usb;
    private PlaybackSession<UsbDevice> session;
    private TextView controller, diagnostics, selection, strengthLabel, input;
    private Button permission, connect, disconnect, left, right, stereo, importWav, start, stop;
    private SeekBar strength;
    private Uri pendingWav;
    private boolean resumed;
    private boolean inputUsbReady;
    private final KishiInput kishiInput = new KishiInput(StreamingService.controllerReports);
    private InputManager inputManager;
    private final InputManager.InputDeviceListener inputTopology = new InputManager.InputDeviceListener() {
        @Override public void onInputDeviceAdded(int id) { controllerTopologyChanged(); }
        @Override public void onInputDeviceRemoved(int id) { controllerTopologyChanged(); }
        @Override public void onInputDeviceChanged(int id) { controllerTopologyChanged(); }
    };
    private boolean preparing;
    private boolean destroyed;
    private String sourceLabel = "";
    private long lastMotion;
    private int playbackInputEvents;
    private String lastInput = "Waiting for controller input";
    private EditText pairing;
    private String pairingError;
    private TextView wirelessStatus;
    private Button wirelessConnect, wirelessDisconnect;
    private String usbProbeResult;
    private CompanionScreen companion;
    private View diagnosticsPage;
    private boolean showDiagnostics, panel, companionVisible, scanning;
    private final CompanionNavigation navigation = new CompanionNavigation();
    private CompanionNavigation.Screen displayed;
    private View loadingView;
    private boolean needsBiasReset = true;
    private String interfaceError;
    private final Runnable refreshReadiness = () -> main.post(this::renderIfActive);
    PhoneMotion motion;
    private int motionRotation = -1;
    private SavedHosts savedHosts;
    private java.util.List<SavedHosts.Host> saved = java.util.Collections.emptyList();
    private java.util.List<HostDiscovery.Host> discovered = java.util.Collections.emptyList();
    private String pendingPairing, selectedHost;
    private PinPairing pinPairing;
    private boolean startingService;

    private final Runnable tick = new Runnable() {
        @Override public void run() {
            render();
            main.postDelayed(this, 200);
        }
    };

    @Override protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        companion = new CompanionScreen(this);
        savedHosts = new SavedHosts(this);
        motion = new PhoneMotion(this, reports());
        ListeningAudio.enabled = companion.prefs.getBoolean("audio", false);
        ListeningAudio.volume = companion.prefs.getInt("volume", 70);
        StreamingService.autoReconnect = companion.prefs.getBoolean("reconnect", true);
        inputManager = (InputManager)getSystemService(INPUT_SERVICE);
        inputManager.registerInputDeviceListener(inputTopology, main);
        ScrollView scroll = new ScrollView(this);
        LinearLayout page = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        page.setPadding(dp(18), dp(12), dp(18), dp(20));
        scroll.addView(page);
        diagnosticsPage = scroll;
        text(page, "HapticBridge Mobile", 24);
        text(page, "Controller", 19);
        controller = text(page, "", 15);
        LinearLayout connectionActions = row(page);
        permission = button(connectionActions, "Grant USB", () -> usb.requestPermission());
        connect = button(connectionActions, "Connect", () -> {
            usb.refresh();
            session.connect();
        });
        disconnect = button(connectionActions, "Disconnect", () -> session.disconnect());

        text(page, "Wireless haptics and input", 19);
        pairing = field(page, "Paste the Windows pairing code");
        pairing.setInputType(android.text.InputType.TYPE_CLASS_TEXT | android.text.InputType.TYPE_TEXT_VARIATION_PASSWORD);
        pairing.setSaveEnabled(false);
        button(page, "Import pairing file", () -> startActivityForResult(new Intent(Intent.ACTION_OPEN_DOCUMENT)
                .addCategory(Intent.CATEGORY_OPENABLE).setType("text/plain"), OPEN_PAIRING));
        wirelessStatus = text(page, "", 15);
        LinearLayout wirelessActions = row(page);
        wirelessConnect = button(wirelessActions, "Connect", () -> connectCode(pairing.getText().toString()));
        wirelessDisconnect = button(wirelessActions, "Disconnect", this::stopWireless);

        text(page, "Haptic testing", 19);
        LinearLayout cues = row(page);
        left = button(cues, "Left test", () -> cue("Left test", true, false));
        right = button(cues, "Right test", () -> cue("Right test", false, true));
        stereo = button(cues, "Stereo test", () -> cue("Stereo test", true, true));
        importWav = button(page, "Import stereo WAV", this::openWav);
        button(page, "Short stereo pulse", () -> prepareDiagnostic("Short stereo pulse", false));
        button(page, "Left/right sweep", () -> prepareDiagnostic("Left/right sweep", true));
        selection = text(page, "", 15);
        strengthLabel = text(page, "Output strength 100%", 15);
        strength = new SeekBar(this);
        strength.setMax(100);
        strength.setProgress(StreamingService.running ? StreamingService.strength : companion.prefs.getInt("strength", 100));
        strength.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            @Override public void onProgressChanged(SeekBar bar, int percent, boolean fromUser) {
                session.setStrength(percent);
                if (fromUser) {
                    companion.prefs.edit().putInt("strength", percent).apply();
                    if (StreamingService.running) StreamingService.updateStrength(percent);
                }
                strengthLabel.setText("Output strength " + percent + "%");
            }
            @Override public void onStartTrackingTouch(SeekBar bar) { }
            @Override public void onStopTrackingTouch(SeekBar bar) { }
        });
        page.addView(strength);
        strengthLabel.setText("Output strength " + strength.getProgress() + "%");
        LinearLayout playbackActions = row(page);
        start = button(playbackActions, "Start", () -> {
            if (session.start()) playbackInputEvents = 0;
        });
        stop = button(playbackActions, "Stop", () -> { session.stop(); stopWireless(); });

        text(page, "Diagnostics", 19);
        diagnostics = text(page, "", 15);
        button(page, "Export haptic diagnostics", this::exportHapticTrace);
        text(page, "Controller input", 19);
        input = text(page, "", 15);
        addUsbProbe(page);
        usb = new UsbController(this, this::render);
        session = usb.session;
        session.setStrength(strength.getProgress());
        setGripStrength();
        render();
        sourceWorker.execute(() -> {
            savedHosts.migrate();
            refreshSavedHosts();
        });
        startScan(false);
    }

    private void connectCode(String code) {
            if (startingService || StreamingService.running) return;
            usb.refresh();
            String[] values = code.trim().split("/", -1);
            if (values.length != 4 || !values[0].equals("HB3") ||
                    !values[1].matches("[0-9]{1,3}(\\.[0-9]{1,3}){3}") ||
                    !values[2].matches("[0-9a-fA-F]{64}") || !values[3].matches("[0-9a-fA-F]{64}")) {
                pairingError = "Select a PC or use a valid advanced pairing code.";
                render();
                return;
            }
            pairingError = null;
            pendingPairing = code.trim();
            selectedHost = values[1];
            session.disconnect();
            Intent service = new Intent(this, StreamingService.class)
                    .putExtra("host", values[1])
                    .putExtra("fingerprint", values[2]).putExtra("token", values[3])
                    .putExtra("strength", strength.getProgress());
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

    void grantController() {
        usb.requestPermission();
        render();
    }

    void openUsbSetup() {
        Intent otgSettings = new Intent("android.settings.OTG_SETTINGS").setPackage("com.android.settings");
        try {
            startActivity(otgSettings);
        } catch (android.content.ActivityNotFoundException | SecurityException unavailable) {
            startActivity(new Intent(android.provider.Settings.ACTION_SETTINGS));
        }
    }

    private boolean companionReady() {
        UsbDevice attached = usb.attached();
        return ControllerReadiness.canOpenCompanion(StreamingService.authenticated, reports().companionReady,
                attached != null, session.status().permission, StreamingService.hyperSenseReady(attached));
    }

    void showDiagnostics() {
        showDiagnostics = true;
        companionVisible = false;
        setContentView(diagnosticsPage);
        companion.styleDiagnostics(diagnosticsPage);
        updateImmersion(false);
        refreshMotion();
    }

    void disconnectCompanion() {
        pendingPairing = null;
        reports().loseCompanion();
        stopWireless();
        showDiagnostics = false;
        rebuildCompanion();
    }

    void showDashboard() {
        navigation.showDashboard();
        rebuildCompanion();
    }

    void returnToController() {
        interfaceError = null;
        navigation.showController();
        rebuildCompanion();
    }

    private CompanionNavigation.Screen targetScreen() {
        boolean ready = companionReady();
        if (!ready) needsBiasReset = true;
        return navigation.target(StreamingService.running || startingService, ready);
    }

    private boolean controllerVisible() { return displayed == CompanionNavigation.Screen.CONTROLLER; }

    private void renderIfActive() {
        if (resumed && !destroyed) render();
    }

    void rebuildCompanion() {
        if (showDiagnostics || destroyed) return;
        CompanionNavigation.Screen next = targetScreen();
        if (next == CompanionNavigation.Screen.LOADING && companionVisible && loadingView != null) return;
        if (loadingView != null) motion.stop();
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
            android.view.ViewTreeObserver observer = loading.getViewTreeObserver();
            observer.addOnDrawListener(new android.view.ViewTreeObserver.OnDrawListener() {
                private boolean posted;
                @Override public void onDraw() {
                    if (posted) return;
                    posted = true;
                    main.post(() -> {
                        if (observer.isAlive()) observer.removeOnDrawListener(this);
                        finishLoading(loading);
                    });
                }
            });
        } else if (next == CompanionNavigation.Screen.CONTROLLER) {
            openController();
        } else {
            showScreen(next, companion.dashboard());
        }
    }

    private void finishLoading(View loading) {
        if (destroyed || loadingView != loading || showDiagnostics) return;
        if (!resumed || targetScreen() != CompanionNavigation.Screen.LOADING) {
            loadingView = null;
            companionVisible = false;
            if (resumed) rebuildCompanion();
            return;
        }
        if (needsBiasReset) {
            motion.clearBias();
            needsBiasReset = false;
        }
        motion.calibrate(companion.prefs.getBoolean("gyro", true), companion.prefs.getBoolean("accel", true), valid -> {
            if (destroyed || loadingView != loading || showDiagnostics) return;
            loadingView = null;
            if (!valid) android.widget.Toast.makeText(this,
                    "Motion calibration timed out. Continuing with the available sensor calibration.",
                    android.widget.Toast.LENGTH_LONG).show();
            if (targetScreen() == CompanionNavigation.Screen.LOADING) openController();
            else rebuildCompanion();
        });
    }

    private void openController() {
        try {
            View controllerView = companion.connected();
            if (targetScreen() == CompanionNavigation.Screen.DASHBOARD) {
                showScreen(CompanionNavigation.Screen.DASHBOARD, companion.dashboard());
                return;
            }
            navigation.prepared();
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
        int rotation = getWindowManager().getDefaultDisplay().getRotation();
        if (active && (!panel || motionRotation != rotation)) {
            motion.start(companion.prefs.getBoolean("gyro", true), companion.prefs.getBoolean("accel", true), rotation);
            motionRotation = rotation;
        }
        if (!active && panel) motion.stop();
        panel = active;
    }

    void requestGyroZero() {
        if (!companionReady()) return;
        navigation.prepareAgain();
        rebuildCompanion();
    }

    void setStrength(int percent) {
        strength.setProgress(percent);
        StreamingService.updateStrength(percent);
    }

    void setGripStrength() {
        StreamingService.updateGrips(companion.prefs.getInt("left", 100), companion.prefs.getInt("right", 100));
    }

    void scanHosts() { startScan(true); }

    private void startScan(boolean manual) {
        if (scanning) return;
        scanning = true;
        if (manual) pairingError = null;
        sourceWorker.execute(() -> {
            try {
                java.util.List<HostDiscovery.Host> hosts = HostDiscovery.scan();
                main.post(() -> {
                    if (destroyed) return;
                    discovered = hosts;
                    scanning = false;
                    if (manual && hosts.isEmpty()) pairingError = "No PC found. Check HapticBridge is open and both devices are on the same network.";
                    else if (manual && resumed && hasWindowFocus() && !StreamingService.running) chooseHost();
                    else if (!manual && companion.prefs.getBoolean("autoconnect", false)) {
                        String last = companion.prefs.getString("recentHost", "");
                        for (HostDiscovery.Host host : hosts) {
                            SavedHosts.Host known = findSaved(host);
                            if (known != null && (known.id.equals(last) || known.address.equals(last))) {
                                connectSaved(known.id, host.address);
                                break;
                            }
                        }
                    }
                });
            } catch (IOException error) {
                main.post(() -> {
                    scanning = false;
                    if (manual) pairingError = "Network scan unavailable. Try advanced connection options.";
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
                    () -> connectSaved(known.id, host.address));
        }
        for (SavedHosts.Host host : saved) {
            if (visible.contains(host.id)) continue;
            labels.add("Saved PC · " + host.address);
            choices.add(() -> connectSaved(host.id, host.address));
        }
        android.app.AlertDialog.Builder dialog = new android.app.AlertDialog.Builder(companion.dialogContext()).setTitle("Select PC")
                .setNeutralButton("Advanced", (popup, choice) -> manualPair())
                .setPositiveButton(scanning ? "Close" : "Scan network", (popup, choice) -> {
                    if (!scanning) scanHosts();
                });
        if (labels.isEmpty()) dialog.setMessage(scanning ? "Searching the local network…" :
                "Open HapticBridge on your PC and connect both devices to the same network. Then scan for the PC.");
        else dialog.setItems(labels.toArray(new String[0]), (popup, index) -> choices.get(index).run());
        companion.showDialog(dialog);
    }

    private void startPinPairing(String address, String name) {
        if (pinPairing != null || startingService || StreamingService.running) return;
        PinPairing attempt = new PinPairing();
        pinPairing = attempt;
        android.content.Context context = companion.dialogContext();
        LinearLayout content = new LinearLayout(context);
        content.setOrientation(LinearLayout.VERTICAL);
        int padding = Math.round(24 * getResources().getDisplayMetrics().density);
        content.setPadding(padding, padding, padding, padding);
        TextView message = new TextView(context);
        message.setText("Contacting HapticBridge on " + address + "…");
        message.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        message.setTextSize(15);
        TextView digits = new TextView(context);
        digits.setTextSize(44);
        digits.setGravity(android.view.Gravity.CENTER);
        digits.setTypeface(android.graphics.Typeface.MONOSPACE);
        digits.setLetterSpacing(0.12f);
        digits.setVisibility(View.GONE);
        content.addView(message);
        content.addView(digits);
        android.app.AlertDialog dialog = new android.app.AlertDialog.Builder(context)
                .setTitle("Pair with " + name).setView(content)
                .setPositiveButton("Confirm match", null)
                .setNeutralButton("Retry", null)
                .setNegativeButton("Cancel", null).create();
        dialog.setOnDismissListener(closed -> {
            if (pinPairing == attempt) pinPairing = null;
            attempt.close();
        });
        dialog.show();
        companion.styleDialog(dialog);
        dialog.getButton(android.app.AlertDialog.BUTTON_POSITIVE).setVisibility(View.GONE);
        android.widget.Button retry = dialog.getButton(android.app.AlertDialog.BUTTON_NEUTRAL);
        retry.setVisibility(View.GONE);
        retry.setOnClickListener(view -> {
            if (pinPairing == attempt) pinPairing = null;
            attempt.close();
            dialog.dismiss();
            startPinPairing(address, name);
        });
        sourceWorker.execute(() -> {
            try (PinPairing pairing = attempt) {
                String code = pairing.pair(address, android.os.Build.MODEL, pin -> main.post(() -> {
                    if (pinPairing != attempt || destroyed) return;
                    message.setText("Enter these six digits in the HapticBridge pairing dialog on your PC.");
                    digits.setText(pin);
                    digits.setVisibility(View.VISIBLE);
                }));
                main.post(() -> {
                    if (pinPairing != attempt || destroyed) return;
                    digits.setVisibility(View.GONE);
                    message.setText("On your PC, check that HapticBridge says PIN matched. Then confirm here to connect.");
                    android.widget.Button approve = dialog.getButton(android.app.AlertDialog.BUTTON_POSITIVE);
                    approve.setVisibility(View.VISIBLE);
                    approve.setOnClickListener(view -> {
                        dialog.dismiss();
                        if (resumed) connectCode(code);
                    });
                });
            } catch (IOException error) {
                main.post(() -> {
                    if (pinPairing != attempt || destroyed) return;
                    digits.setVisibility(View.GONE);
                    message.setText(error instanceof java.io.EOFException
                            ? "Pairing ended. Check Windows for the result. Wait five seconds before retrying."
                            : error instanceof java.net.SocketTimeoutException
                            ? "The request timed out. Check Windows and retry."
                            : error.getMessage());
                    retry.setVisibility(View.VISIBLE);
                });
            }
        });
    }

    private void connectSaved(String id, String address) {
        sourceWorker.execute(() -> {
            try {
                String code = savedHosts.read(id);
                if (code == null) return;
                String[] parts = code.split("/", -1);
                String relocated = "HB3/" + address + "/" + parts[2] + "/" + parts[3];
                main.post(() -> { if (!destroyed && resumed && pinPairing == null) connectCode(relocated); });
            } catch (Exception error) {
                main.post(() -> pairingError = "Saved pairing is unavailable. Retry or forget this PC and pair again.");
            }
        });
    }

    void manualPair() {
        EditText entry = new EditText(companion.dialogContext());
        entry.setHint("Windows IPv4 address or pairing code");
        entry.setSingleLine(true);
        entry.setInputType(android.text.InputType.TYPE_CLASS_TEXT | android.text.InputType.TYPE_TEXT_VARIATION_PASSWORD);
        LinearLayout form = new LinearLayout(companion.dialogContext());
        int padding = Math.round(20 * getResources().getDisplayMetrics().density);
        form.setPadding(padding, 0, padding, 0);
        form.addView(entry, new LinearLayout.LayoutParams(-1, -2));
        companion.showDialog(new android.app.AlertDialog.Builder(companion.dialogContext()).setTitle("Advanced connection").setView(form)
                .setPositiveButton("Connect", (dialog, choice) -> {
                    String value = entry.getText().toString().trim();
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
                })
                .setNeutralButton("Import file", (dialog, choice) -> startActivityForResult(new Intent(Intent.ACTION_OPEN_DOCUMENT)
                        .addCategory(Intent.CATEGORY_OPENABLE).setType("text/plain"), OPEN_PAIRING))
                .setNegativeButton("Cancel", null));
    }

    void connectionSettings() {
        companion.showDialog(new android.app.AlertDialog.Builder(companion.dialogContext())
                .setTitle("Connections").setItems(new String[]{"Forget a saved PC",
                        "Automatic reconnect " + (StreamingService.autoReconnect ? "on" : "off"),
                        "Connect to last PC on launch " + (companion.prefs.getBoolean("autoconnect", false) ? "on" : "off")},
                        (dialog, choice) -> {
                    if (choice == 2) {
                        companion.prefs.edit().putBoolean("autoconnect", !companion.prefs.getBoolean("autoconnect", false)).apply();
                        return;
                    }
                    if (choice == 1) {
                        StreamingService.autoReconnect = !StreamingService.autoReconnect;
                        companion.prefs.edit().putBoolean("reconnect", StreamingService.autoReconnect).apply();
                    } else {
                        java.util.List<SavedHosts.Host> entries = saved;
                        String[] hosts = entries.stream().map(host -> host.address + " · " +
                                host.id.substring(0, Math.min(8, host.id.length()))).toArray(String[]::new);
                        if (hosts.length == 0) {
                            companion.showDialog(new android.app.AlertDialog.Builder(companion.dialogContext())
                                    .setTitle("Saved PCs").setMessage("Your paired PCs will appear here.")
                                    .setPositiveButton("Done", null));
                            return;
                        }
                        companion.showDialog(new android.app.AlertDialog.Builder(companion.dialogContext())
                                .setTitle("Forget saved pairing").setItems(hosts, (list, index) -> sourceWorker.execute(() -> {
                                    savedHosts.remove(entries.get(index).id);
                                    refreshSavedHosts();
                                })));
                    }
                }));
    }

    @Override public void onBackPressed() {
        if (showDiagnostics) {
            showDiagnostics = false;
            rebuildCompanion();
        } else if (controllerVisible() || displayed == CompanionNavigation.Screen.LOADING) {
            showDashboard();
        } else super.onBackPressed();
    }

    @Override public void onConfigurationChanged(android.content.res.Configuration configuration) {
        super.onConfigurationChanged(configuration);
        if (companion == null) return;
        if (showDiagnostics) companion.styleDiagnostics(diagnosticsPage);
        else rebuildCompanion();
    }

    void exportHapticTrace() {
        startActivityForResult(new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                .setType("text/plain").putExtra(Intent.EXTRA_TITLE, "hapticbridge-haptic-diagnostics.txt"), EXPORT_HAPTIC_TRACE);
    }

    private void addUsbProbe(LinearLayout page) {
        text(page, "USB input diagnostic", 19);
        android.widget.Spinner routes = new android.widget.Spinner(this);
        android.widget.ArrayAdapter<String> choices = new android.widget.ArrayAdapter<>(this,
                android.R.layout.simple_spinner_item, new String[]{"Interface 0 · 0x81", "Interface 1 · 0x82", "Interface 2 · 0x83"});
        choices.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);
        routes.setAdapter(choices);
        page.addView(routes);
        android.widget.CheckBox allowTakeover = new android.widget.CheckBox(this);
        allowTakeover.setText("Allow temporary Android driver detachment if the interface is busy");
        page.addView(allowTakeover);
        TextView status = text(page, "Capture starts after 5 seconds and lasts 10 seconds.", 15);
        Button export = button(page, "Export USB capture", () -> startActivityForResult(
                new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                        .setType("text/plain").putExtra(Intent.EXTRA_TITLE, "kishi-usb-input.txt"), EXPORT_USB_PROBE));
        export.setEnabled(false);
        Button capture = new Button(this);
        capture.setText("Capture USB input");
        page.addView(capture);
        capture.setOnClickListener(view -> {
            int number = routes.getSelectedItemPosition();
            boolean takeover = allowTakeover.isChecked();
            capture.setEnabled(false);
            export.setEnabled(false);
            status.setText("Switch apps now to test capture without Mobile in focus.");
            android.hardware.usb.UsbManager manager =
                    (android.hardware.usb.UsbManager)getSystemService(USB_SERVICE);
            sourceWorker.execute(() -> {
                try { Thread.sleep(5000); }
                catch (InterruptedException canceled) { Thread.currentThread().interrupt(); return; }
                String transcript = KishiUsbInputProbe.capture(manager, number, takeover);
                main.post(() -> {
                    if (destroyed) return;
                    usbProbeResult = transcript;
                    String[] lines = transcript.split("\n");
                    for (String line : lines) {
                        if (line.startsWith("error=") || line.startsWith("reports=")) status.setText(line);
                    }
                    capture.setEnabled(true);
                    export.setEnabled(true);
                });
            });
        });
    }

    @Override protected void onResume() {
        super.onResume();
        resumed = true;
        StreamingService.readinessObserver = refreshReadiness;
        usb.refresh();
        session.setForeground(true);
        refreshInput();
        refreshMotion();
        loadPendingWav();
        main.post(tick);
    }

    @Override protected void onPause() {
        resumed = false;
        if (loadingView != null) {
            motion.stop();
            loadingView = null;
            companionVisible = false;
        }
        if (StreamingService.readinessObserver == refreshReadiness) StreamingService.readinessObserver = null;
        refreshInput();
        refreshMotion();
        main.removeCallbacks(tick);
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
        super.onDestroy();
    }

    @Override public void onWindowFocusChanged(boolean focused) {
        super.onWindowFocusChanged(focused);
        if (focused && resumed && usb != null) {
            usb.refresh();
            render();
        }
        refreshInput();
        if (companion != null) refreshMotion();
    }

    private void controllerTopologyChanged() {
        if (usb != null) {
            usb.refresh();
            render();
        }
        refreshInput();
    }

    private void refreshInput() {
        inputUsbReady = !reports().standalone || (usb != null &&
                usb.attached() != null && StreamingService.hyperSenseReady(usb.attached()));
        kishiInput.refresh(resumed && hasWindowFocus() && inputUsbReady);
    }

    private void cue(String name, boolean left, boolean right) {
        usb.refresh();
        long ticket = session.beginSubmission();
        if (ticket == 0 || preparing) return;
        prepare(ticket, name, () -> PcmClip.fromStereo(TestSignals.sustained(left, right)));
    }

    private void prepareDiagnostic(String name, boolean sweep) {
        long ticket = session.beginSubmission();
        if (ticket == 0 || preparing) return;
        prepare(ticket, name, () -> PcmClip.fromStereo(TestSignals.calibration(sweep)));
    }

    private void openWav() {
        Intent picker = new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                .setType("*/*").putExtra(Intent.EXTRA_MIME_TYPES,
                        new String[] {"audio/wav", "audio/x-wav", "audio/vnd.wave", "audio/wave", "application/octet-stream"});
        try {
            startActivityForResult(picker, OPEN_WAV);
        } catch (android.content.ActivityNotFoundException exception) {
            session.reject(session.beginSubmission(), "Android has no document picker.");
        }
    }

    @Override protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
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
                        pairing.setText(code);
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
        long ticket = session.beginSubmission();
        if (ticket == 0) return;
        prepare(ticket, "Imported WAV", () -> {
            try (InputStream stream = getContentResolver().openInputStream(uri)) {
                if (stream == null) throw new IOException("Android could not open the selected WAV.");
                return PcmClip.readWave(stream);
            }
        });
    }

    private interface ClipLoader { PcmClip load() throws IOException; }

    private void prepare(long ticket, String name, ClipLoader loader) {
        preparing = true;
        sourceWorker.execute(() -> {
            String failure = null;
            boolean accepted = false;
            try {
                accepted = session.submit(ticket, loader.load());
            } catch (IOException | RuntimeException exception) {
                failure = exception.getMessage();
                if (failure == null) failure = "Could not prepare stereo PCM.";
            }
            final boolean queued = accepted;
            final String error = failure;
            main.post(() -> {
                if (destroyed) return;
                preparing = false;
                if (error != null) session.reject(ticket, error);
                if (queued) sourceLabel = name;
                render();
            });
        });
    }

    private void render() {
        if (session == null) return;
        if (StreamingService.authenticated && pendingPairing != null && selectedHost != null) {
            String code = pendingPairing;
            String address = selectedHost;
            pendingPairing = null;
            companion.prefs.edit().putString("recentHost", code.split("/", -1)[2].toLowerCase(Locale.ROOT)).apply();
            sourceWorker.execute(() -> {
                try {
                    savedHosts.save(address, code);
                    refreshSavedHosts();
                }
                catch (Exception error) { main.post(() -> pairingError = "Connected. Android could not save this pairing."); }
            });
        }
        PlaybackSession.Status state = session.status();
        if (ControllerReadiness.shouldRequestUsb(resumed && hasWindowFocus(), usb.attached() != null, state.permission)) {
            usb.requestPermission();
            state = session.status();
        }
        boolean usbReady = StreamingService.hyperSenseReady(usb.attached());
        if (inputUsbReady != (!reports().standalone || usbReady)) refreshInput();
        if (!showDiagnostics && (!companionVisible || targetScreen() != displayed)) rebuildCompanion();
        renderCompanion();
        wirelessStatus.setText(pairingError == null ? StreamingService.status + "\n" +
                StreamingService.controllerReports.status : pairingError);
        wirelessConnect.setEnabled(!StreamingService.running);
        wirelessDisconnect.setEnabled(StreamingService.running);
        controller.setText(usb.controllerName() + "\nUSB permission  " + label(state.permission)
                + "\nConnection  " + label(state.connection)
                + "\nHyperSense  " + (state.connection == PlaybackSession.Connection.READY
                ? "Verified for this attachment" : state.connection == PlaybackSession.Connection.INITIALIZING
                ? "Initializing" : "Awaiting initialization"));
        boolean ready = state.connection == PlaybackSession.Connection.READY;
        permission.setEnabled(state.permission == PlaybackSession.Permission.REQUIRED
                || state.permission == PlaybackSession.Permission.DENIED);
        connect.setEnabled(!StreamingService.running && state.permission == PlaybackSession.Permission.GRANTED && !ready && !state.busy);
        disconnect.setEnabled(!StreamingService.running && (ready || state.busy || state.connection == PlaybackSession.Connection.FAILED));
        boolean canSelect = ready && !state.busy && !preparing && !StreamingService.running;
        left.setEnabled(canSelect);
        right.setEnabled(canSelect);
        stereo.setEnabled(canSelect);
        importWav.setEnabled(canSelect);
        start.setEnabled(canSelect && state.bufferedPairs > 0);
        stop.setEnabled(state.busy || state.bufferedPairs > 0 || preparing || StreamingService.running);
        strength.setEnabled(!state.busy);
        selection.setText(preparing ? "Preparing PCM…" : state.bufferedPairs > 0
                ? sourceLabel + " · ready to start" : "Select a test or a 12 kHz, 16-bit stereo PCM WAV (up to 8 seconds).");
        diagnostics.setText(String.format(Locale.ROOT,
                "%s  ·  %d packets sent\nUSB delivery  %d packets/s  ·  %d stereo pairs/s\n"
                        + "PCM buffer  %,d / 96,000 pairs  ·  %,d left in playback\nUSB transfer errors  %d%s",
                label(state.playback), state.completedPackets, state.packetsPerSecond, state.deliveredPairsPerSecond,
                state.bufferedPairs, state.playbackPairsRemaining, state.transferFailures,
                state.error == null ? "" : "\n" + state.error));
        input.setText(lastInput + "\nEvents during playback  " + playbackInputEvents);
    }

    private void renderCompanion() {
        if (!companionVisible || displayed == CompanionNavigation.Screen.LOADING) return;
        String network = scanning ? "Searching the local network…" : StreamingService.authenticated ?
                (selectedHost == null ? "Connected to Windows" : "Connected to " + selectedHost) :
                pairingError != null ? pairingError : startingService ? "Starting connection…" :
                !StreamingService.running && "Disconnected".equals(StreamingService.status) ?
                        "Open HapticBridge on your PC, then connect both devices to the same network." : StreamingService.status;
        if (!StreamingService.running && !discovered.isEmpty()) network += "\n" + discovered.size() + " PC listeners found";
        PlaybackSession.Status state = session.status();
        boolean detected = usb.attached() != null;
        boolean hyperSenseReady = StreamingService.hyperSenseReady(usb.attached());
        String usbMessage;
        switch (state.permission) {
            case REQUIRED: usbMessage = "Grant USB access to use the controller."; break;
            case REQUESTING: usbMessage = "Approve USB access in the Android prompt."; break;
            case DENIED: usbMessage = "USB access denied. Tap Grant USB access to retry."; break;
            default: usbMessage = ""; break;
        }
        String hyperSenseError = StreamingService.hyperSenseError();
        String features = detected ? usb.controllerName() + " detected" : "Connect your Kishi to this phone.";
        if (!usbMessage.isEmpty()) features += "\n" + usbMessage;
        if (StreamingService.authenticated && detected && state.permission == PlaybackSession.Permission.GRANTED) {
            String preparation = hyperSenseReady ? "Haptics ready" : hyperSenseError == null ?
                    "Preparing haptics…" : hyperSenseError;
            if (reports().standalone && !reports().companionReady) preparation = "Preparing virtual DualSense…\n" + preparation;
            features += "\n" + preparation;
        }
        if (!StreamingService.running) interfaceError = null;
        if (interfaceError != null) network += "\n" + interfaceError;
        companion.render(controllerVisible(), companionReady(), network, features, usb.otgReadiness(), state.permission);
    }

    private static String label(Enum<?> value) {
        String plain = value.name().toLowerCase(Locale.ROOT);
        return Character.toUpperCase(plain.charAt(0)) + plain.substring(1);
    }

    @Override public boolean dispatchKeyEvent(KeyEvent event) {
        if (isKishi(event.getDevice()) && (event.isFromSource(InputDevice.SOURCE_GAMEPAD) ||
                event.isFromSource(InputDevice.SOURCE_DPAD))) {
            kishiInput.key(event);
            if (event.getRepeatCount() == 0) recordInput(KeyEvent.keyCodeToString(event.getKeyCode()) +
                    (event.getAction() == KeyEvent.ACTION_DOWN ? " down" : " up"));
            return true;
        }
        return super.dispatchKeyEvent(event);
    }

    @Override public boolean dispatchGenericMotionEvent(MotionEvent event) {
        if (isKishi(event.getDevice()) && event.isFromSource(InputDevice.SOURCE_JOYSTICK)) {
            kishiInput.motion(event);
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
        return session != null && device != null && device.getVendorId() == HyperSenseOutput.VENDOR_ID
                && device.getProductId() == HyperSenseOutput.PRODUCT_ID;
    }

    private void recordInput(String value) {
        lastInput = value;
        if (session.status().playback == PlaybackSession.Playback.PLAYING) playbackInputEvents++;
        input.setText(lastInput + "\nEvents during playback  " + playbackInputEvents);
    }

    private LinearLayout row(LinearLayout page) {
        LinearLayout row = new LinearLayout(this);
        page.addView(row);
        return row;
    }

    private EditText field(LinearLayout page, String hint) {
        EditText field = new EditText(this);
        field.setSingleLine(true);
        field.setHint(hint);
        page.addView(field);
        return field;
    }

    private void stopWireless() {
        stopService(new Intent(this, StreamingService.class));
    }

    private TextView text(LinearLayout parent, String value, int size) {
        TextView view = new TextView(this);
        view.setText(value);
        view.setTextSize(size);
        view.setPadding(0, dp(5), 0, dp(4));
        parent.addView(view);
        return view;
    }

    private Button button(LinearLayout parent, String title, Runnable action) {
        Button view = new Button(this);
        view.setText(title);
        if (parent.getOrientation() == LinearLayout.HORIZONTAL) {
            parent.addView(view, new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1));
        } else {
            parent.addView(view, new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT,
                    LinearLayout.LayoutParams.WRAP_CONTENT));
        }
        view.setOnClickListener(item -> {
            action.run();
            render();
        });
        return view;
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }
}
