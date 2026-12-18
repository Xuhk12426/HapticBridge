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
import dev.kishilab.diagnostics.SensaHdOutput;
import dev.kishilab.diagnostics.SensaHdProtocol;
import dev.kishilab.diagnostics.FirmwareNativePreview;
import dev.kishilab.diagnostics.FixedGainHaptics;
import dev.kishilab.diagnostics.GameplayCue;
import dev.kishilab.diagnostics.CortexConfiguration;
import dev.kishilab.diagnostics.LocalHapticSource;
import dev.kishilab.diagnostics.PcmClip;
import dev.kishilab.diagnostics.PcmPlayback;
import dev.kishilab.diagnostics.TestSignals;
import java.io.File;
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
    private static final int EXPORT_LATENCY = 5;
    private static final int EXPORT_LOCAL = 6;
    private static final int OPEN_STOCK_WAV = 7;
    private static final int PROFILE_D = 3;
    private static final int PROFILE_E = 4, PROFILE_F = 5;
    private final Handler main = new Handler(Looper.getMainLooper());
    private final ExecutorService sourceWorker =
            Executors.newSingleThreadExecutor(task -> new Thread(task, "hapticbridge-source"));
    private UsbController usb;
    private PlaybackSession<UsbDevice> session;
    private TextView controller, diagnostics, selection, strengthLabel, input;
    private Button enableSensa;
    private Button permission, connect, disconnect, left, right, stereo, importWav, start, stop;
    private Button pulse, swing, scanCue, sweep, usbCapture, motionMeasure, motionDelivery;
    private boolean usbCaptureRunning;
    private SeekBar strength;
    private Uri pendingWav;
    private boolean pendingStockReference;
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
    private ScrollView diagnosticsPage;
    private LinearLayout diagnosticsRoot, inputTests, localTests;
    private LinearLayout[] diagnosticSections;
    private int diagnosticCategory;
    private TextView diagnosticHardware, diagnosticLatency, nativeStrengthLabel;
    private LocalControllerDrawing localDrawing;
    private TextView localMotion, inputSource, levels;
    private Button localLatency, replay, advancedPlay, advancedReplay;
    private android.widget.Spinner localProfile;
    private android.widget.CheckBox showLegacyProfiles;
    private boolean localUsbWasAttached;
    private TextView rendererLabel;
    private LinearLayout firmwarePreview;
    private Button compareFirmware, importStock;
    private TextView firmwareDetails, fixedGainLabel, boundedDetails, nativeDetails;
    private SeekBar fixedGain, nativeStrength;
    private android.widget.CheckBox gameplayWav;
    private boolean localWavImported;
    private android.widget.CheckBox matchedIntensity;
    private String lastDigitalGain = "";
    private LocalHapticSource stockReference;
    private String firmwareReport = "";
    private android.widget.ProgressBar[] outputMeters, sourceMeters;
    private LocalHapticSource retainedSource;
    private PcmClip lastPlayedClip;
    private String sourceDescription = "", sourceStats = "", processedStats = "", localError = "";
    private String lastProfile = "None", lastIntensity = "Unknown", exportSnapshot;
    private CortexConfiguration comparisonIntensity;
    private int processedStrength = 100;
    private long sourceWork;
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
    private TextView motionProbeStatus;
    private TextView motionDeliveryStatus;
    private boolean recordMotionOnReturn;
    private PinPairing pinPairing;
    private boolean startingService;
    private final ExecutorService updateWorker =
            Executors.newSingleThreadExecutor(task -> new Thread(task, "hapticbridge-updates"));
    private TextView updateStatus;
    private Button updateCheck;
    private android.widget.Spinner updateChannel;
    private android.app.AlertDialog updateDialog;
    private UpdateSettings.Store updateStore;
    private boolean updateBusy, downloadCancelled;
    private long updateLastCheck;
    private String updatePrompted;

    private final Runnable tick = new Runnable() {
        @Override public void run() {
            maybeAutoCheck();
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
        page.setPadding(dp(16), dp(12), dp(16), dp(20));
        scroll.addView(page);
        diagnosticsPage = scroll;
        diagnosticsRoot = new LinearLayout(this);
        diagnosticsRoot.setOrientation(LinearLayout.VERTICAL);
        LinearLayout top = row(diagnosticsRoot);
        button(top, "Back", this::leaveDiagnostics).setContentDescription("Dashboard");
        TextView diagnosticTitle = text(top, "Studio", 20);
        diagnosticTitle.setGravity(android.view.Gravity.CENTER);
        diagnosticTitle.setAccessibilityHeading(true);
        diagnosticTitle.setLayoutParams(new LinearLayout.LayoutParams(0, -2, 2));
        stop = button(top, "Stop", this::stopLocal);
        diagnosticNavigation = new LinearLayout(this);
        diagnosticNavigation.setOrientation(LinearLayout.VERTICAL);
        diagnosticNavigation.setPadding(dp(12), 0, dp(12), dp(4));
        LinearLayout staging = row(diagnosticNavigation);
        for (int index = 0; index < diagnosticButtons.length; index++) {
            final int category = index;
            Button tab = button(staging, DIAGNOSTIC_CATEGORIES[index], () -> selectDiagnosticCategory(category));
            tab.setTextSize(13);
            tab.setPadding(dp(4), 0, dp(4), 0);
            tab.setMinimumHeight(dp(48));
            diagnosticButtons[index] = tab;
        }
        diagnosticsRoot.addView(diagnosticNavigation);
        diagnosticsRoot.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1));
        diagnosticSections = new LinearLayout[5];
        for (int index = 0; index < diagnosticSections.length; index++) {
            LinearLayout section = new LinearLayout(this);
            section.setOrientation(LinearLayout.VERTICAL);
            page.addView(section);
            diagnosticSections[index] = section;
        }
        inputTests = diagnosticSections[0];
        localTests = diagnosticSections[1];
        LinearLayout motionTests = diagnosticSections[2];
        LinearLayout latencyTests = diagnosticSections[3];
        LinearLayout advanced = diagnosticSections[4];
        diagnosticCategory = saved == null ? 0 : saved.getInt("diagnosticCategory", 0);
        selectDiagnosticCategory(diagnosticCategory);
        text(inputTests, "Input monitor", 21);
        inputSource = text(inputTests, "", 14);
        localDrawing = new LocalControllerDrawing(this);
        inputTests.addView(localDrawing);
        localMotion = text(motionTests, "", 15);
        updateDiagnosticLayout();
        text(inputTests, "Touch the diagram pad to test two local contacts.", 13);
        controller = text(inputTests, "", 15);
        LinearLayout connectionActions = row(inputTests);
        permission = button(connectionActions, "Grant USB", () -> usb.requestPermission());
        connect = button(connectionActions, "Connect", () -> {
            usb.refresh();
            session.connect();
        });
        disconnect = button(connectionActions, "Disconnect", () -> { stopLocal(); session.disconnect(); render(); });

        enableSensa = button(inputTests, "Enable experimental Profile F", this::confirmSensa);
        enableSensa.setVisibility(View.GONE);

        LinearLayout association = diagnosticGroup(advanced, "Connection and host association");
        LinearLayout renderers = diagnosticGroup(advanced, "Renderer comparison");
        LinearLayout waveforms = diagnosticGroup(advanced, "WAV and waveform tools");
        LinearLayout transport = diagnosticGroup(advanced, "USB, PCM and transport monitoring");
        LinearLayout exports = diagnosticGroup(advanced, "Diagnostic export");
        LinearLayout updates = diagnosticGroup(advanced, "App updates");
        updateStore = new UpdateSettings.Store() {
            @Override public String get(String key) { return companion.prefs.getString(key, null); }
            @Override public void put(String key, String value) { companion.prefs.edit().putString(key, value).apply(); }
        };
        updateStatus = text(updates, "", 14);
        LinearLayout updateActions = row(updates);
        updateCheck = button(updateActions, "Check for updates", () -> checkForUpdates(true));
        updateChannel = new android.widget.Spinner(this);
        updateChannel.setAdapter(new android.widget.ArrayAdapter<String>(this,
                android.R.layout.simple_spinner_item, new String[] { "Stable releases", "Stable and prereleases" }));
        updateChannel.setSelection(UpdateSettings.channel(updateStore, installedVersion()) == UpdateSettings.CHANNEL_PRERELEASE ? 1 : 0);
        updateChannel.setOnItemSelectedListener(new android.widget.AdapterView.OnItemSelectedListener() {
            @Override public void onItemSelected(android.widget.AdapterView<?> parent, View view, int position, long id) {
                UpdateSettings.setChannel(updateStore, position);
                updatePrompted = null;
            }
            @Override public void onNothingSelected(android.widget.AdapterView<?> parent) { }
        });
        updates.addView(updateChannel);
        updateLastCheck = UpdateSettings.lastCheck(updateStore);
        String previousUpdate = UpdateSettings.lastResult(updateStore);
        if (previousUpdate != null) updateStatus.setText(previousUpdate);

        text(association, "Wireless haptics and input", 19);
        pairing = field(association, "Paste the Windows pairing code");
        pairing.setInputType(android.text.InputType.TYPE_CLASS_TEXT | android.text.InputType.TYPE_TEXT_VARIATION_PASSWORD);
        pairing.setSaveEnabled(false);
        button(association, "Import pairing file", () -> startActivityForResult(new Intent(Intent.ACTION_OPEN_DOCUMENT)
                .addCategory(Intent.CATEGORY_OPENABLE).setType("text/plain"), OPEN_PAIRING));
        wirelessStatus = text(association, "", 15);
        LinearLayout wirelessActions = row(renderers);
        wirelessConnect = button(wirelessActions, "Connect", () -> connectCode(pairing.getText().toString()));
        wirelessDisconnect = button(wirelessActions, "Disconnect", this::stopWireless);

        rendererLabel = text(localTests, StreamingService.FIRMWARE_NATIVE, 19);
        diagnosticHardware = text(localTests, "", 14);
        nativeStrengthLabel = text(localTests, "", 15);
        text(localTests, "Grip tests", 17);
        LinearLayout cues = row(localTests);
        left = gameplayButton(cues, GameplayCue.LEFT_GRIP);
        right = gameplayButton(cues, GameplayCue.RIGHT_GRIP);
        stereo = gameplayButton(cues, GameplayCue.STEREO);
        text(localTests, "Gameplay effects", 17);
        LinearLayout signals = row(localTests);
        swing = gameplayButton(signals, GameplayCue.SWING);
        scanCue = gameplayButton(signals, GameplayCue.SCAN);
        pulse = gameplayButton(signals, GameplayCue.PULSE);
        text(localTests, "Technical tests", 17);
        LinearLayout utilityCues = row(localTests);
        sweep = sweepCue = button(utilityCues, "Sweep", () -> {
            selectLocal("Sweep · 65–300 Hz frequency test", LocalHapticSource.test(TestSignals.calibration(true)));
            if (start.isEnabled()) playLocal();
        });
        frequencyCue = button(utilityCues, "Test frequency", this::chooseLocalFrequency);
        importWav = button(waveforms, "Import WAV", this::openWav);
        showLegacyProfiles = new android.widget.CheckBox(this);
        showLegacyProfiles.setText("Show legacy profiles");
        renderers.addView(showLegacyProfiles);
        localProfile = companion.picker("Local haptic profile", new String[]{"A — Deprecated: Weak Output",
                "B — Legacy: Amplitude Limited", "C — Legacy: Amplitude Limited", "D — Deprecated: Ineffective Output",
                StreamingService.FIRMWARE_NATIVE});
        localProfile.setSelection(PROFILE_E);
        localProfile.setVisibility(View.GONE);
        localProfile.setSaveEnabled(false);
        localProfile.setOnItemSelectedListener(new android.widget.AdapterView.OnItemSelectedListener() {
            @Override public void onItemSelected(android.widget.AdapterView<?> parent, View view, int index, long id) {
                firmwareReport = "";
                render();
            }
            @Override public void onNothingSelected(android.widget.AdapterView<?> parent) { }
        });
        renderers.addView(localProfile);
        showLegacyProfiles.setOnCheckedChangeListener((button, checked) -> {
            if (!checked) localProfile.setSelection(PROFILE_E);
            render();
        });
        matchedIntensity = new android.widget.CheckBox(this);
        matchedIntensity.setText("Match A–E firmware settings (66 / 33)");
        matchedIntensity.setChecked(companion.prefs.getBoolean("matchLocalIntensity", false));
        matchedIntensity.setOnCheckedChangeListener((button, checked) -> {
            companion.prefs.edit().putBoolean("matchLocalIntensity", checked).apply();
            render();
        });
        renderers.addView(matchedIntensity);
        firmwarePreview = new LinearLayout(this);
        firmwarePreview.setOrientation(LinearLayout.VERTICAL);
        firmwarePreview.setVisibility(View.GONE);
        renderers.addView(firmwarePreview);
        boundedDetails = text(firmwarePreview, "Experimental. Fixed gain within the clip limit. Firmware settings 66 / 33.", 14);
        fixedGainLabel = text(firmwarePreview, "Fixed gain 25% of clip limit", 14);
        fixedGain = new SeekBar(this);
        fixedGain.setContentDescription("Experimental fixed gain");
        fixedGain.setMax(100);
        fixedGain.setProgress(25);
        fixedGain.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            @Override public void onProgressChanged(SeekBar bar, int percent, boolean fromUser) {
                fixedGainLabel.setText("Fixed gain " + percent + "% of clip limit");
            }
            @Override public void onStartTrackingTouch(SeekBar bar) { }
            @Override public void onStopTrackingTouch(SeekBar bar) { }
        });
        firmwarePreview.addView(fixedGain);
        nativeDetails = text(firmwarePreview, "", 14);
        nativeStrength = new SeekBar(this);
        nativeStrength.setContentDescription("Haptic strength");
        nativeStrength.setMax(100);
        nativeStrength.setProgress(StreamingService.running ? StreamingService.strength : companion.prefs.getInt("strength", 100));
        nativeStrength.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            @Override public void onProgressChanged(SeekBar bar, int percent, boolean fromUser) {
                if (fromUser) {
                    companion.prefs.edit().putInt("strength", percent).apply();
                    setStrength(percent);
                }
                firmwareReport = "";
                render();
            }
            @Override public void onStartTrackingTouch(SeekBar bar) { }
            @Override public void onStopTrackingTouch(SeekBar bar) { }
        });
        localTests.addView(nativeStrength, 3);
        gameplayWav = new android.widget.CheckBox(this);
        gameplayWav.setText("Use this gameplay WAV for Profile E USB playback");
        gameplayWav.setOnCheckedChangeListener((button, checked) -> render());
        waveforms.addView(gameplayWav);
        LinearLayout comparisonActions = row(firmwarePreview);
        compareFirmware = button(comparisonActions, "Compare offline", this::compareFirmware);
        importStock = button(waveforms, "Import stock WAV", () -> openWav(OPEN_STOCK_WAV));
        selectedCue = text(localTests, "", 17);
        selectedCue.setTypeface(android.graphics.Typeface.DEFAULT, android.graphics.Typeface.BOLD);
        selection = text(localTests, "", 14);
        waveformDetails = text(waveforms, "", 14);

        sourceMeters = addMeters(transport, "Source PCM", 32768);
        outputMeters = addMeters(transport, "USB PCM", PcmClip.PEAK_LIMIT);
        levels = text(transport, "", 13);
        strengthLabel = text(localTests, "Output strength 100%", 15);
        strength = new SeekBar(this);
        strength.setMax(100);
        strength.setProgress(StreamingService.running ? StreamingService.strength : companion.prefs.getInt("strength", 100));
        strength.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            @Override public void onProgressChanged(SeekBar bar, int percent, boolean fromUser) {
                session.setStrength(percent);
                if (fromUser) firmwareReport = "";
                if (fromUser) {
                    companion.prefs.edit().putInt("strength", percent).apply();
                    nativeStrength.setProgress(percent);
                    if (StreamingService.running) StreamingService.updateStrength(percent);
                }
                strengthLabel.setText("Output strength " + percent + "%");
            }
            @Override public void onStartTrackingTouch(SeekBar bar) { }
            @Override public void onStopTrackingTouch(SeekBar bar) { }
        });
        localTests.addView(strength);
        strengthLabel.setText("Output strength " + strength.getProgress() + "%");
        LinearLayout playbackActions = row(localTests);
        start = button(playbackActions, "Play selected", this::playLocal);
        replay = button(playbackActions, "Replay", this::playLocal);
        LinearLayout advancedPlayback = row(renderers);
        advancedPlay = button(advancedPlayback, "Play selected", this::playLocal);
        advancedReplay = button(advancedPlayback, "Replay", () -> {
            if (!sensaSelected() && showLegacyProfiles.isChecked())
                localProfile.setSelection((localProfile.getSelectedItemPosition() + 1) % localProfile.getCount());
            playLocal();
        });
        firmwareDetails = text(renderers, "", 14);
        diagnostics = text(transport, "", 15);
        button(exports, "Export wireless haptic diagnostics", this::exportHapticTrace);
        text(motionTests, "Stationary calibration is optional. Set your phone on a stable surface to calibrate.", 14);
        motionMeasure = button(motionTests, "Measure stationary motion", this::measureMotion);
        motionProbeStatus = text(motionTests, motion.calibrationResult(), 13);
        motionDeliveryStatus = text(transport, "No live motion recorded.", 15);
        motionDelivery = button(transport, "Record motion on controller return", () -> {
            recordMotionOnReturn = true;
            motionDeliveryStatus.setText("Return to a ready controller to record three seconds of live motion.");
        });
        diagnosticLatency = text(latencyTests, "", 14);
        localLatency = button(latencyTests, "Measurement controls", () -> companion.latency());
        button(latencyTests, "Export latency results", this::exportLatency);
        button(exports, "Export local test report", this::saveLocalReport);
        input = text(transport, "", 15);
        addUsbProbe(transport);
        usb = new UsbController(this, this::render);
        session = usb.session;
        session.setStrength(strength.getProgress());
        setGripStrength();
        usb.refresh();
        if (saved != null && saved.getBoolean("diagnostics")) showDiagnostics();
        else if (saved != null && saved.getBoolean("controller") && companionReady()) navigation.restoreController();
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

    private void connectCode(String code) {
        connectCode(code, false);
    }

    private void connectCode(String code, boolean resolveSavedAddress) {
        connectCode(code, resolveSavedAddress, null);
    }

    private void connectCode(String code, boolean resolveSavedAddress, String hostName) {
            if (startingService || StreamingService.running || usbCaptureRunning) return;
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
            session.disconnect();
            Intent service = new Intent(this, StreamingService.class)
                    .putExtra("host", values[1])
                    .putExtra("hostName", hostName)
                    .putExtra("fingerprint", values[2]).putExtra("token", values[3])
                    .putExtra("resolveSavedAddress", resolveSavedAddress)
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

    void openLab(int index) {
        selectDiagnosticCategory(index);
        showDiagnostics();
    }

    boolean canReviewSensa() { return usb.sensaCandidate() != null; }

    boolean canChangeSensa() { return !StreamingService.running && !startingService && !preparing && !usb.session.status().busy; }

    void disableSensa() {
        if (!canChangeSensa()) return;
        usb.revokeSensa();
        refreshInput();
        render();
    }

    String deviceDetails() {
        UsbDevice active = usb.attached();
        UsbDevice device = active != null ? active : usb.sensaCandidate();
        if (device == null) return usb.unavailableReason();
        SensaHdProtocol.Route route = SensaHdProtocol.Route.identify(device.getVendorId(), device.getProductId());
        String selected = usb.approvalSummary();
        String profile = route == null ? "Profile E · HyperSense" : selected == null ?
                (StreamingService.running ? "Disconnect the PC before approval" : "Awaiting experimental approval") :
                "Profile F · " + selected;
        return (route == null ? usb.controllerName() : route.title) + "\n" +
                String.format(Locale.ROOT, "USB %04X:%04X", device.getVendorId(), device.getProductId()) + "\n" + profile;
    }

    void confirmSensa() {
        UsbDevice candidate = usb.sensaCandidate();
        if (candidate == null || StreamingService.running || startingService) return;
        SensaHdProtocol.Route route = SensaHdProtocol.Route.identify(candidate.getVendorId(), candidate.getProductId());
        if (route == null) return;
        EditText firmware = new EditText(this);
        firmware.setHint(route == SensaHdProtocol.Route.PRO ? "2.0.0.0" : "Firmware version from Nexus");
        firmware.setSingleLine();
        firmware.setFilters(new android.text.InputFilter[]{new android.text.InputFilter.LengthFilter(19)});
        String setup = route == SensaHdProtocol.Route.XL_HID ?
                "Checks the firmware layout, temporarily switches to design mode if needed, and attempts to restore it on exit." :
                "Sends stream reports only. The first silent report must receive a matching echo.";
        android.app.AlertDialog dialog = new android.app.AlertDialog.Builder(this)
                .setTitle(route.title + " · Experimental")
                .setMessage(String.format(Locale.ROOT, "USB 1532:%04X · Interface 4\n", route.pid) +
                        "Check the model and firmware in Razer Nexus, then close Nexus. " +
                        (route == SensaHdProtocol.Route.PRO ? "Requires HID firmware 2.0.0.0. " :
                        "No firmware revision has been physically verified by HapticBridge. ") +
                        setup + "\n\nPhysical output and sustained limits are unknown. Start with a short test. " +
                        "Approval lasts for this attachment only. Enter the installed firmware version.")
                .setView(firmware).setNegativeButton("Cancel", null)
                .setPositiveButton("Review transport", null).show();
        dialog.getButton(android.app.AlertDialog.BUTTON_POSITIVE).setOnClickListener(v -> {
            String revision = firmware.getText().toString().trim();
            if (!revision.matches("[0-9]{1,4}(\\.[0-9]{1,4}){1,3}") ||
                    (route == SensaHdProtocol.Route.PRO && !revision.equals("2.0.0.0"))) {
                firmware.setError("Check the numeric firmware version in Nexus.");
                return;
            }
            dialog.dismiss();
            SensaHdProtocol.Mode[] modes = route.modes();
            String[] labels = new String[modes.length];
            for (int i = 0; i < modes.length; i++) labels[i] = modes[i].label;
            new android.app.AlertDialog.Builder(this).setTitle("Enable Profile F · " + revision)
                    .setItems(labels, (choice, index) -> {
                        if (!canChangeSensa()) return;
                        usb.confirmSensa(candidate, modes[index], revision);
                        refreshInput();
                        render();
                    }).setNegativeButton("Cancel", null).show();
        });
    }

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

    boolean companionReady() {
        UsbDevice attached = usb.attached();
        return ControllerReadiness.canOpenCompanion(StreamingService.authenticated, reports().companionReady,
                attached != null, session.status().permission, StreamingService.hapticsReady(attached));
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
        if (!hasIntegratedLibrary()) return;
        showDashboard();
        startActivity(artemisLibraryIntent());
    }

    void showDiagnostics() {
        navigation.showDashboard();
        refreshMotion();
        showDiagnostics = true;
        companionVisible = false;
        setContentView(diagnosticsRoot);
        diagnosticsPage.scrollTo(0, 0);
        companion.styleDiagnostics(diagnosticsRoot);
        motionProbeStatus.setText(motion.calibrationResult());
        updateImmersion(false);
        refreshMotion();
        refreshInput();
        render();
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
        if (!StreamingService.authenticated || !reports().standalone) return;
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
        if (!navigation.complete(android.os.SystemClock.uptimeMillis(), ready)) return;
        stopLoadingMotion();
        loadingView = null;
        openController();
    }

    private void measureMotion() {
        if (motion.isCalibrating()) return;
        motion.calibrate(motion.hasGyroscope(), motion.hasAccelerometer(), valid -> {
            motionProbeStatus.setText(motion.calibrationResult());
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
                motionDeliveryStatus.setText(summary);
                StreamingService.recordMotion(this, summary);
            });
        }
        if (!active && panel) motion.stop();
        panel = active;
        if (showDiagnostics && resumed && hasWindowFocus() && !motion.isCalibrating() &&
                (!motion.isSampling() || motionRotation != rotation)) {
            motion.start(motion.hasGyroscope(), motion.hasAccelerometer(), rotation);
            motionRotation = rotation;
        }
    }

    void requestGyroZero() {
        showDiagnostics();
        measureMotion();
    }

    void setStrength(int percent) {
        strength.setProgress(percent);
        nativeStrength.setProgress(percent);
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
                    () -> connectSaved(known.id, host.address, false, host.name));
        }
        for (SavedHosts.Host host : saved) {
            if (visible.contains(host.id)) continue;
            labels.add("Saved PC · " + host.address);
            choices.add(() -> connectSaved(host.id, host.address, true));
        }
        android.app.AlertDialog.Builder dialog = new android.app.AlertDialog.Builder(companion.dialogContext()).setTitle("Connect to a PC")
                .setNeutralButton("Manage", (popup, choice) -> connectionSettings())
                .setPositiveButton(scanning ? "Close" : "Scan network", (popup, choice) -> {
                    if (!scanning) scanHosts();
                });
        if (labels.isEmpty()) dialog.setMessage(scanning ? "Searching the local network…" :
                "1   Open Wireless on Windows.\n\n2   Join the same network on this phone.\n\n3   Scan, choose the PC and approve the PIN.");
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
                        if (resumed) connectCode(code, false, name);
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
        connectSaved(id, address, false);
    }

    private void connectSaved(String id, String address, boolean resolveSavedAddress) {
        connectSaved(id, address, resolveSavedAddress, null);
    }

    private void connectSaved(String id, String address, boolean resolveSavedAddress, String hostName) {
        sourceWorker.execute(() -> {
            try {
                String code = savedHosts.read(id);
                if (code == null) return;
                String[] parts = code.split("/", -1);
                String relocated = "HB3/" + address + "/" + parts[2] + "/" + parts[3];
                main.post(() -> {
                    if (!destroyed && resumed && pinPairing == null) connectCode(relocated, resolveSavedAddress, hostName);
                });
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
                        "Connect to last PC on launch " + (companion.prefs.getBoolean("autoconnect", false) ? "on" : "off"),
                        "Enter pairing code"},
                        (dialog, choice) -> {
                    if (choice == 3) {
                        manualPair();
                        return;
                    }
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
            leaveDiagnostics();
        } else if (controllerVisible() || displayed == CompanionNavigation.Screen.LOADING) {
            showDashboard();
        } else super.onBackPressed();
    }

    @Override public void onConfigurationChanged(android.content.res.Configuration configuration) {
        super.onConfigurationChanged(configuration);
        if (companion == null) return;
        if (showDiagnostics) { updateDiagnosticLayout(); companion.styleDiagnostics(diagnosticsRoot); }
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
        usbCapture = button(page, "Capture USB input", () -> {
            if (!canCaptureUsb(session.status())) return;
            int number = routes.getSelectedItemPosition();
            boolean takeover = allowTakeover.isChecked();
            usbCaptureRunning = true;
            render();
            export.setEnabled(false);
            status.setText("Switch apps now to test capture without Mobile in focus.");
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
                        if (line.startsWith("error=") || line.startsWith("reports=")) status.setText(line);
                    }
                    usbCaptureRunning = false;
                    export.setEnabled(true);
                    render();
                });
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
        showLegacyProfiles.setChecked(false);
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
            navigation.showDashboard();
            stopLoadingMotion();
            loadingView = null;
            companionVisible = false;
        }
        if (showDiagnostics) {
            motion.stop();
            motionProbeStatus.setText(motion.calibrationResult());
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
                usb.attached() != null && StreamingService.hapticsReady(usb.attached()));
        kishiInput.refresh(resumed && hasWindowFocus() && (showDiagnostics || inputUsbReady));
        if (localDrawing != null) localDrawing.display(reports().physicalState());
    }

    private android.widget.ProgressBar[] addMeters(LinearLayout page, String name, int maximum) {
        LinearLayout meters = row(page);
        text(meters, name + "  ", 13);
        android.widget.ProgressBar[] result = new android.widget.ProgressBar[2];
        for (int i = 0; i < result.length; i++) {
            String grip = i == 0 ? "L" : "R";
            text(meters, grip, 13);
            android.widget.ProgressBar meter = new android.widget.ProgressBar(this, null,
                    android.R.attr.progressBarStyleHorizontal);
            meter.setMax(maximum);
            meter.setContentDescription(grip + " " + name + " activity");
            meters.addView(meter, new LinearLayout.LayoutParams(0, dp(24), 1));
            result[i] = meter;
        }
        return result;
    }

    private static final String[] DIAGNOSTIC_CATEGORIES = {"Input", "Cues", "Motion", "Latency", "Tools"};
    private LinearLayout diagnosticNavigation;
    private final Button[] diagnosticButtons = new Button[DIAGNOSTIC_CATEGORIES.length];
    private final java.util.EnumMap<GameplayCue, Button> cueButtons = new java.util.EnumMap<>(GameplayCue.class);
    private TextView selectedCue, waveformDetails;
    private Button sweepCue, frequencyCue;

    private void updateDiagnosticNavigation(boolean horizontal) {
        diagnosticNavigation.removeAllViews();
        LinearLayout line = row(diagnosticNavigation);
        for (int index = 0; index < diagnosticButtons.length; index++) {
            if (!horizontal && index == 3) line = row(diagnosticNavigation);
            Button tab = diagnosticButtons[index];
            if (tab.getParent() instanceof LinearLayout) ((LinearLayout)tab.getParent()).removeView(tab);
            line.addView(tab);
        }
    }

    private LinearLayout diagnosticGroup(LinearLayout parent, String title) {
        LinearLayout content = new LinearLayout(this);
        content.setOrientation(LinearLayout.VERTICAL);
        content.setVisibility(View.GONE);
        Button disclosure = button(parent, title + "  ▾", () -> {});
        disclosure.setLayoutParams(new LinearLayout.LayoutParams(-1, -2));
        disclosure.setContentDescription(title + ", collapsed");
        disclosure.setOnClickListener(view -> {
            boolean expanded = content.getVisibility() == View.GONE;
            content.setVisibility(expanded ? View.VISIBLE : View.GONE);
            disclosure.setText(title + (expanded ? "  ▴" : "  ▾"));
            disclosure.setContentDescription(title + (expanded ? ", expanded" : ", collapsed"));
        });
        parent.addView(content);
        return content;
    }

    private void selectDiagnosticCategory(int index) {
        diagnosticCategory = index;
        for (int tab = 0; tab < diagnosticButtons.length; tab++) {
            boolean selected = tab == index;
            diagnosticButtons[tab].setSelected(selected);
            diagnosticButtons[tab].setTypeface(android.graphics.Typeface.DEFAULT,
                    selected ? android.graphics.Typeface.BOLD : android.graphics.Typeface.NORMAL);
        }
        for (int section = 0; section < diagnosticSections.length; section++)
            diagnosticSections[section].setVisibility(section == index ? View.VISIBLE : View.GONE);
        diagnosticsPage.scrollTo(0, 0);
        if (session != null) render();
    }

    private void updateDiagnosticLayout() {
        boolean landscape = getResources().getConfiguration().orientation ==
                android.content.res.Configuration.ORIENTATION_LANDSCAPE;
        updateDiagnosticNavigation(getResources().getConfiguration().screenWidthDp >= 560 &&
                getResources().getConfiguration().fontScale <= 1.25f);
        localDrawing.setLayoutParams(new LinearLayout.LayoutParams(-1, dp(landscape ? 152 : 220)));
    }

    private void leaveDiagnostics() {
        stopLocal();
        localDrawing.clearTouches();
        motion.stop();
        showDiagnostics = false;
        refreshInput();
        showDashboard();
    }

    private void stopLocal() {
        sourceWork++;
        preparing = false;
        if (session != null) session.stop();
        render();
    }

    private Button gameplayButton(LinearLayout parent, GameplayCue cue) {
        Button control = button(parent, cue.label, () -> {
            selectLocal(cue.label + " · Original gameplay-style cue", cue.source());
            if (start.isEnabled()) playLocal();
        });
        cueButtons.put(cue, control);
        return control;
    }

    private void chooseLocalFrequency() {
        if (preparing || session.status().busy) return;
        String[] labels = {"65 Hz", "120 Hz", "170 Hz", "240 Hz", "300 Hz"};
        int[] frequencies = {65, 120, 170, 240, 300};
        new android.app.AlertDialog.Builder(this).setTitle("Left and right test pulse")
                .setItems(labels, (dialog, selected) -> {
                    selectLocal(labels[selected] + " pulse", LocalHapticSource.test(
                            TestSignals.calibration(false, frequencies[selected])));
                    if (start.isEnabled()) playLocal();
                }).setNegativeButton("Cancel", null).show();
    }

    private void openWav() { openWav(OPEN_WAV); }

    private void openWav(int request) {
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
        if ((request != OPEN_WAV && request != OPEN_STOCK_WAV) || result != RESULT_OK || data == null) return;
        pendingStockReference = request == OPEN_STOCK_WAV;
        pendingWav = data.getData();
        if (resumed) loadPendingWav();
    }

    private void loadPendingWav() {
        Uri uri = pendingWav;
        boolean stock = pendingStockReference;
        pendingWav = null;
        pendingStockReference = false;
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
                if (next != null && stock) {
                    stockReference = next;
                    firmwareReport = "Stock reference loaded. Run Compare B/C with E.";
                    render();
                } else if (next != null) selectLocal("Imported WAV", next, true);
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
        gameplayWav.setChecked(false);
        retainedSource = source;
        stockReference = null;
        firmwareReport = "";
        sourceLabel = name;
        sourceDescription = source.description();
        sourceStats = source.statistics();
        processedStats = "";
        localError = "";
        lastProfile = "None";
        lastIntensity = "Unknown";
        lastDigitalGain = "";
        lastPlayedClip = null;
        comparisonIntensity = new CortexConfiguration(StreamingService.nativeSensitivity(this), 33);
        render();
    }

    String currentRenderer() {
        return StreamingService.rendererLabel(usb == null ? null : usb.attached());
    }

    boolean sensaSelected() { return usb != null && UsbController.approvedSensa(usb.attached()); }

    private boolean firmwareSelected() { return !sensaSelected() && localProfile.getSelectedItemPosition() >= PROFILE_D; }

    private CortexConfiguration nativeIntensity() {
        return StreamingService.nativeConfiguration(this, true);
    }

    private boolean localPlaybackAllowed() {
        return (!sensaSelected() && localProfile.getSelectedItemPosition() != PROFILE_E)
                || !localWavImported || gameplayWav.isChecked();
    }

    private void compareFirmware() {
        if (!firmwareSelected() || retainedSource == null || preparing || session.status().busy) return;
        long job = ++sourceWork;
        LocalHapticSource source = retainedSource, reference = stockReference;
        boolean transparent = localProfile.getSelectedItemPosition() == PROFILE_D;
        int level = transparent ? 100 : nativeStrength.getProgress();
        preparing = true;
        localError = "";
        sourceWorker.execute(() -> {
            String report;
            try {
                report = FirmwareNativePreview.compare(source, level, reference, transparent);
            } catch (RuntimeException error) {
                report = "Could not compare the selected PCM.";
            }
            String result = report;
            main.post(() -> {
                if (destroyed || job != sourceWork) return;
                preparing = false;
                firmwareReport = result;
                render();
            });
        });
        render();
    }

    private void playLocal() {
        if (retainedSource == null || preparing || startingService || StreamingService.running || !localPlaybackAllowed()) return;
        long ticket = session.beginSubmission();
        if (ticket == 0) return;
        long job = ++sourceWork;
        int profile = sensaSelected() ? PROFILE_F : localProfile.getSelectedItemPosition();
        boolean matched = matchedIntensity.isChecked();
        int level = profile >= PROFILE_E ? nativeStrength.getProgress()
                : profile == PROFILE_D ? fixedGain.getProgress() : strength.getProgress();
        CortexConfiguration intensity = profile == PROFILE_E ? nativeIntensity()
                : profile == PROFILE_D || matched ? FixedGainHaptics.INTENSITY : comparisonIntensity;
        LocalHapticSource source = retainedSource;
        preparing = true;
        localError = "";
        sourceWorker.execute(() -> {
            PcmClip clip = null;
            String failure = "";
            try {
                switch (profile) {
                    case PROFILE_F: clip = SensaHdOutput.prepare(source, level); break;
                    case PROFILE_E: clip = FirmwareNativePreview.prepare(source, level, intensity); break;
                    case PROFILE_D: clip = FixedGainHaptics.prepare(source, level); break;
                    default: clip = source.prepare(profile == 0, intensity, matched).atStrength(level);
                }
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
                if (prepared != null && !StreamingService.running && !startingService && session.submit(ticket, prepared)) {
                    // The worker applied the captured level once. The session starts with unity.
                    session.setStrength(100);
                    if (session.start()) {
                        playbackInputEvents = 0;
                        lastPlayedClip = prepared;
                        processedStats = statistics;
                        processedStrength = level;
                        lastProfile = "ABCDEF".substring(profile, profile + 1);
                        lastDigitalGain = gainDescription(profile, level, prepared);
                        lastIntensity = profile == PROFILE_F ? "Existing device settings" : profile == 0 && !matched ? "Legacy initialization" :
                                "Shared " + intensity.sensitivity.value + "%, master setting " + intensity.masterVolume;
                    }
                    session.setStrength(strength.getProgress());
                }
                render();
            });
        });
        render();
    }

    private static String gainDescription(int profile, int level, PcmClip clip) {
        switch (profile) {
            case 0:
                return String.format(Locale.ROOT, "%.2f%% of filtered PCM (%d%% strength)",
                        clip.gainFraction() * 100, level);
            case PROFILE_D:
                return String.format(Locale.ROOT, "%.2f%% of resampled PCM (%d%% of clip limit)",
                        clip.gainFraction() * 100, level);
            case PROFILE_E:
            case PROFILE_F:
                return String.format(Locale.ROOT, "%.2f (%d%% strength)", clip.gainFraction(), level);
            default:
                return "Variable block gain × " + level + "% strength";
        }
    }

    private void saveLocalReport() {
        PlaybackSession.Status state = session.status();
        UsbDevice device = usb.attached();
        String version = "Unknown";
        try { version = getPackageManager().getPackageInfo(getPackageName(), 0).versionName; }
        catch (android.content.pm.PackageManager.NameNotFoundException ignored) { }
        String hardware = device == null ? "Detached" : String.format(Locale.ROOT, "%04X:%04X", device.getVendorId(), device.getProductId());
        String usbStatus = state.error == null ? "" : "USB status: " + state.error + "\n";
        exportSnapshot = "HapticBridge Mobile " + version + "\nController: " + usb.controllerName() + " " + hardware
                + (sensaSelected() ? "\nExperimental Profile F · " + usb.approvalSummary() : "\nInstalled firmware: Unverified")
                + "\nUSB permission: " + state.permission + "\nInitialization: " + state.connection
                + "\nLast playback profile: " + lastProfile + "\nFirmware intensity request: " + lastIntensity
                + "\nSource: " + sourceLabel + " " + sourceDescription + "\nSource PCM: " + sourceStats
                + "\nProcessed PCM at " + processedStrength + "%: " + processedStats
                + (lastDigitalGain.isEmpty() ? "" : "\nApplied digital gain: " + lastDigitalGain)
                + ("E".equals(lastProfile) ? "\nProfile E uses full-range PCM16 for built-in cues and confirmed gameplay WAVs."
                        + "\n" + encodedPeak(state) : "")
                + (firmwareReport.isEmpty() ? "" : "\nOffline D/E analysis\n" + firmwareReport + "\n")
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

    private void render() {
        if (session == null) return;
        if (StreamingService.running) startingService = false;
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
        if (ControllerReadiness.shouldRequestUsb(resumed && hasWindowFocus(), usb.attached() != null, state.permission)) {
            usb.requestPermission();
            state = session.status();
        }
        boolean usbReady = StreamingService.hapticsReady(usb.attached());
        if (inputUsbReady != (!reports().standalone || usbReady)) refreshInput();
        if (!showDiagnostics && (!companionVisible || targetScreen() != displayed)) rebuildCompanion();
        renderCompanion();
        if (!showDiagnostics) return;
        wirelessStatus.setText(pairingError == null ? StreamingService.status + "\n" +
                StreamingService.controllerReports.status : pairingError);
        wirelessConnect.setEnabled(!StreamingService.running && !usbCaptureRunning);
        wirelessDisconnect.setEnabled(StreamingService.running);
        boolean sensa = sensaSelected();
        enableSensa.setVisibility(usb.sensaCandidate() == null ? View.GONE : View.VISIBLE);
        enableSensa.setEnabled(!state.busy && !StreamingService.running && !startingService);
        controller.setText(usb.controllerName() + "\nUSB permission  " + label(state.permission)
                + "\nConnection  " + label(state.connection)
                + (sensa ? "\nSensa HD  " : "\nHyperSense  ") + (state.connection == PlaybackSession.Connection.READY
                ? "Verified for this attachment" : state.connection == PlaybackSession.Connection.INITIALIZING
                ? "Initializing" : "Awaiting initialization"));
        boolean ready = state.connection == PlaybackSession.Connection.READY;
        boolean attached = state.connection != PlaybackSession.Connection.DETACHED;
        boolean resetLegacy = localUsbWasAttached && !attached;
        localUsbWasAttached = attached;
        if (resetLegacy) showLegacyProfiles.setChecked(false);
        permission.setEnabled(state.permission == PlaybackSession.Permission.REQUIRED
                || state.permission == PlaybackSession.Permission.DENIED);
        connect.setEnabled(!usbCaptureRunning && !StreamingService.running &&
                state.permission == PlaybackSession.Permission.GRANTED && !ready && !state.busy);
        disconnect.setEnabled(!StreamingService.running && (ready || state.busy || state.connection == PlaybackSession.Connection.FAILED));
        boolean canSelect = !state.busy && !preparing && !StreamingService.running && !startingService;
        left.setEnabled(canSelect);
        right.setEnabled(canSelect);
        stereo.setEnabled(canSelect);
        importWav.setEnabled(canSelect);
        pulse.setEnabled(canSelect);
        swing.setEnabled(canSelect);
        scanCue.setEnabled(canSelect);
        sweep.setEnabled(canSelect);
        localProfile.setEnabled(canSelect);
        showLegacyProfiles.setEnabled(canSelect && !sensa);
        showLegacyProfiles.setVisibility(sensa ? View.GONE : View.VISIBLE);
        matchedIntensity.setVisibility(sensa ? View.GONE : View.VISIBLE);
        localProfile.setVisibility(!sensa && showLegacyProfiles.isChecked() ? View.VISIBLE : View.GONE);
        SensaHdProtocol.Mode mode = UsbController.sensaMode(usb.attached());
        rendererLabel.setText(mode == null ? localProfile.getSelectedItem().toString() :
                SensaHdProtocol.PROFILE + "\n" + mode.label);
        advancedReplay.setText(!sensa && showLegacyProfiles.isChecked() ? "Next profile and replay" : "Replay");
        diagnosticHardware.setText(StreamingService.running ? "USB reserved by the wireless session." :
                ready ? (sensa ? "Sensa HD acknowledged the test frame." : "HyperSense ready for playback.") :
                !attached ? "Connect a supported USB controller for physical playback." :
                state.permission != PlaybackSession.Permission.GRANTED ? "Grant USB access in Input." :
                "In Input, tap Connect to initialize USB.");
        if (diagnosticCategory == 3) diagnosticLatency.setText(StreamingService.authenticated ?
                dev.kishilab.diagnostics.LiveLatency.INSTANCE.summary(false) :
                "Connect to HapticBridge on Windows to measure wireless latency.");
        localLatency.setEnabled(StreamingService.authenticated);
        localDrawing.display(reports().physicalState());
        inputSource.setText(reports().physicalState().attached ? "Live Kishi input" : "Waiting for Kishi input");
        localMotion.setText(motion.localReading());
        boolean playing = lastPlayedClip != null && state.playback == PlaybackSession.Playback.PLAYING;
        boolean nativeProfile = sensa || localProfile.getSelectedItemPosition() == PROFILE_E;
        int framePairs = "F".equals(lastProfile) ? usb.pairsPerFrame(usb.attached()) : PcmPlayback.PAIRS_PER_PACKET;
        for (int i = 0; i < outputMeters.length; i++) {
            int max = (playing ? "EF".contains(lastProfile) : nativeProfile) ? 32768 : PcmClip.PEAK_LIMIT;
            if (outputMeters[i].getMax() != max) outputMeters[i].setMax(max);
            outputMeters[i].setProgress(playing ? lastPlayedClip.peakInPacket(state.completedPackets, i, framePairs) : 0);
            sourceMeters[i].setProgress(playing && retainedSource != null ? retainedSource.peakInPacket(
                    state.completedPackets, lastPlayedClip.sampleRate(), i, framePairs) : 0);
        }
        usbCapture.setEnabled(canCaptureUsb(state));
        motionMeasure.setEnabled(!motion.isCalibrating() && (motion.hasGyroscope() || motion.hasAccelerometer()));
        motionMeasure.setText(motion.isCalibrating() ? "Measuring stationary motion…" : "Measure stationary motion");
        motionProbeStatus.setText(motion.calibrationResult() + motion.lastValidCalibration());
        motionDelivery.setEnabled(companionReady() && (motion.hasGyroscope() || motion.hasAccelerometer()));
        boolean experimental = firmwareSelected();
        firmwarePreview.setVisibility(experimental || sensa ? View.VISIBLE : View.GONE);
        int boundedVisibility = experimental && !nativeProfile ? View.VISIBLE : View.GONE;
        boundedDetails.setVisibility(boundedVisibility);
        fixedGainLabel.setVisibility(boundedVisibility);
        fixedGain.setVisibility(boundedVisibility);
        nativeStrength.setVisibility(nativeProfile ? View.VISIBLE : View.GONE);
        nativeStrengthLabel.setVisibility(nativeProfile ? View.VISIBLE : View.GONE);
        nativeStrengthLabel.setText("Strength " + nativeStrength.getProgress() + "%");
        nativeDetails.setVisibility(nativeProfile ? View.VISIBLE : View.GONE);
        gameplayWav.setText(sensa ? "Use this gameplay WAV for Profile F USB playback"
                : "Use this gameplay WAV for Profile E USB playback");
        gameplayWav.setVisibility(nativeProfile && localWavImported ? View.VISIBLE : View.GONE);
        if (sensa) {
            nativeDetails.setText(usb.approvalSummary());
        } else if (nativeProfile) {
            CortexConfiguration requested = nativeIntensity();
            int level = nativeStrength.getProgress();
            nativeDetails.setText(String.format(Locale.ROOT,
                    StreamingService.FIRMWARE_NATIVE + " strength %d%% · digital gain %.2f\nFull-range USB PCM16 · use stress WAVs offline\nFirmware request: shared %d%%, master %d",
                    level, level / 100.0, requested.sensitivity.value, requested.masterVolume));
        }
        firmwareDetails.setVisibility(experimental && !firmwareReport.isEmpty() ? View.VISIBLE : View.GONE);
        if (!firmwareReport.contentEquals(firmwareDetails.getText())) firmwareDetails.setText(firmwareReport);
        compareFirmware.setEnabled(canSelect && retainedSource != null && experimental);
        importStock.setEnabled(canSelect && retainedSource != null && experimental);
        fixedGain.setEnabled(canSelect);
        nativeStrength.setEnabled(canSelect);
        gameplayWav.setEnabled(canSelect);
        matchedIntensity.setEnabled(canSelect);
        start.setEnabled(ready && canSelect && retainedSource != null && localPlaybackAllowed());
        replay.setEnabled(start.isEnabled());
        advancedPlay.setEnabled(start.isEnabled());
        advancedReplay.setEnabled(ready && canSelect && retainedSource != null);
        stop.setEnabled(state.busy || preparing || state.bufferedPairs > 0);
        strength.setVisibility(experimental || sensa ? View.GONE : View.VISIBLE);
        strengthLabel.setVisibility(experimental || sensa ? View.GONE : View.VISIBLE);
        strength.setEnabled(canSelect);
        int separator = sourceLabel.indexOf(" · ");
        String selectedName = separator < 0 ? sourceLabel : sourceLabel.substring(0, separator);
        cueButtons.forEach((cue, control) -> showCueSelection(control, cue.label.equals(selectedName)));
        showCueSelection(sweepCue, "Sweep".equals(selectedName));
        showCueSelection(frequencyCue, selectedName.endsWith(" Hz pulse"));
        selectedCue.setText(retainedSource == null ? "Choose a cue" : "Selected: " + selectedName);
        selection.setText(preparing ? "Preparing PCM…" : !localError.isEmpty() ? localError :
                retainedSource == null || ready ? "" : "Waveform selected. Physical playback unavailable.");
        selection.setVisibility(selection.length() == 0 ? View.GONE : View.VISIBLE);
        waveformDetails.setText(retainedSource == null ? "Select a cue or import a stereo PCM16 WAV." :
                sourceLabel + " · " + sourceDescription);
        String activity = (sensa ? "Sensa source PCM · " : "USB PCM activity · ") + label(state.playback);
        levels.setText(activity + (!sourceStats.isEmpty() ? "\nSource " + sourceStats : "")
                + (!processedStats.isEmpty() ? "\n" + lastProfile + " processed " + processedStats : "")
                + (lastDigitalGain.isEmpty() ? "" : "\nApplied digital gain " + lastDigitalGain)
                + (lastPlayedClip == null ? "" : "\nFirmware request: " + lastIntensity)
                + ("E".equals(lastProfile) ? "\n" + encodedPeak(state) : ""));
        String rateLabel = sensa ? "USB envelope delivery  %d reports/s  ·  %d source pairs/s\n" :
                "USB delivery  %d packets/s  ·  %d stereo pairs/s\n";
        diagnostics.setText(String.format(Locale.ROOT,
                "%s  ·  %d packets sent\n" + rateLabel
                        + "PCM buffer  %,d / 96,000 pairs  ·  %,d left in playback\nUSB transfer errors  %d%s",
                label(state.playback), state.completedPackets, state.packetsPerSecond, state.deliveredPairsPerSecond,
                state.bufferedPairs, state.playbackPairsRemaining, state.transferFailures,
                state.error == null ? "" : "\n" + state.error));
        input.setText(lastInput + "\nEvents during playback  " + playbackInputEvents);
    }

    private void showCueSelection(Button cue, boolean selected) {
        if (cue.isSelected() == selected) return;
        cue.setSelected(selected);
        cue.setTypeface(android.graphics.Typeface.DEFAULT,
                selected ? android.graphics.Typeface.BOLD : android.graphics.Typeface.NORMAL);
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
        String network = StreamingService.authenticated ?
                (address == null || address.equals(host) ? "Connected" : "Connected · " + address) :
                scanning ? "Searching the local network…" :
                pairingError != null ? pairingError : startingService ? "Starting connection…" :
                !StreamingService.running && "Disconnected".equals(StreamingService.status) ?
                        "Disconnected" : StreamingService.status;
        if (!StreamingService.running && !discovered.isEmpty()) network += "\n" + discovered.size() + " PC listeners found";
        PlaybackSession.Status state = session.status();
        boolean detected = usb.attached() != null;
        boolean hapticsReady = StreamingService.hapticsReady(usb.attached());
        String usbMessage;
        switch (state.permission) {
            case REQUIRED: usbMessage = "USB access required."; break;
            case REQUESTING: usbMessage = "USB approval pending."; break;
            case DENIED: usbMessage = "USB access denied."; break;
            default: usbMessage = ""; break;
        }
        String hapticsError = StreamingService.hapticsError();
        boolean inputReady = reports().physicalState().attached;
        String physical = detected ? usb.controllerName() : "No controller attached";
        String features = detected ? "USB · " + (!usbMessage.isEmpty() ? usbMessage :
                inputReady ? "Input ready" : "Waiting for input") : "";
        if (StreamingService.authenticated && detected && state.permission == PlaybackSession.Permission.GRANTED) {
            String preparation = hapticsReady ? "Haptics ready" : hapticsError == null ?
                    "Preparing haptics…" : hapticsError;
            if (reports().standalone && !reports().companionReady) preparation = "Preparing virtual DualSense…\n" + preparation;
            features += "\n" + preparation;
        }
        if (!StreamingService.running) interfaceError = null;
        if (interfaceError != null) network += "\n" + interfaceError;
        String controllerPrerequisite = !StreamingService.authenticated ? "Connect to your PC first." :
                !reports().standalone ? "Controller mode unavailable on this connection." :
                !detected ? "Connect a supported controller." :
                state.permission != PlaybackSession.Permission.GRANTED ? "USB permission required." :
                !reports().companionReady ? "Waiting for virtual DualSense." :
                !hapticsReady ? (hapticsError == null ? "Waiting for USB haptics." : hapticsError) :
                "Waiting for controller input.";
        if (controllerVisible()) features = (inputReady ? "Input ready" : "Waiting for input") + " · " +
                (hapticsReady ? "Haptics ready" : hapticsError != null ? "Haptic hardware unavailable" :
                        "Haptics initializing");
        String identity = StreamingService.authenticated && host != null ? host : "PC connection";
        companion.render(controllerVisible(), companionReady(), identity, network, physical, features, controllerPrerequisite,
                usb.otgReadiness(), state.permission);
    }

    private static String label(Enum<?> value) {
        String plain = value.name().toLowerCase(Locale.ROOT);
        return Character.toUpperCase(plain.charAt(0)) + plain.substring(1);
    }

    @Override public boolean dispatchKeyEvent(KeyEvent event) {
        if (isKishi(event.getDevice()) && (event.isFromSource(InputDevice.SOURCE_GAMEPAD) ||
                event.isFromSource(InputDevice.SOURCE_DPAD))) {
            kishiInput.key(event);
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
            kishiInput.motion(event);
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
        input.setText(lastInput + "\nEvents during playback  " + playbackInputEvents);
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

    private void checkForUpdates(final boolean manual) {
        if (updateBusy) return;
        updateBusy = true;
        updateCheck.setEnabled(false);
        updateStatus.setText("Checking for updates...");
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
                updateCheck.setEnabled(true);
                updateLastCheck = SystemClock.uptimeMillis();
                UpdateSettings.setLastCheck(updateStore, updateLastCheck);
                if (failure != null) {
                    updateStatus.setText(failure);
                    if (manual) android.widget.Toast.makeText(this, "Update check failed", android.widget.Toast.LENGTH_LONG).show();
                    return;
                }
                if (chosen == null) {
                    String summary = installed == null ? "The installed version could not be compared."
                            : "Up to date on " + installed + (prereleaseChannel ? " (prerelease channel)" : " (stable channel)") + ".";
                    updateStatus.setText(summary);
                    UpdateSettings.setLastResult(updateStore, summary);
                    if (manual) android.widget.Toast.makeText(this, "No newer release", android.widget.Toast.LENGTH_LONG).show();
                    return;
                }
                String summary = "Update available: " + chosen.tag;
                updateStatus.setText(summary);
                UpdateSettings.setLastResult(updateStore, summary);
                boolean dismissed = chosen.tag.equals(UpdateSettings.dismissed(updateStore));
                if (manual || (!dismissed && !chosen.tag.equals(updatePrompted))) showUpdateDialog(chosen);
            });
        });
    }

    private void showUpdateDialog(UpdateRelease release) {
        updatePrompted = release.tag;
        StringBuilder message = new StringBuilder();
        if (hasIntegratedLibrary())
            message.append("This build includes the integrated Artemis library. Published updates are standalone packages, so updating replaces the app without the Artemis integration.\n\n");
        message.append("Version ").append(release.tag).append("\n");
        if (release.title != null && !release.title.equals(release.tag)) message.append(release.title).append("\n");
        String notes = release.body == null ? "" : release.body.trim();
        if (!notes.isEmpty()) message.append("\nRelease notes\n").append(notes);
        ScrollView scroll = new ScrollView(this);
        TextView body = new TextView(this);
        body.setText(message.toString());
        body.setTextSize(14);
        body.setPadding(dp(16), dp(8), dp(16), dp(8));
        scroll.addView(body);
        updateDialog = new android.app.AlertDialog.Builder(this)
                .setTitle("Update available")
                .setView(scroll)
                .setPositiveButton("Download and install", (ignored, which) -> startDownload(release))
                .setNegativeButton("Release page", (ignored, which) -> openReleasePage(release))
                .setNeutralButton("Later", (ignored, which) -> UpdateSettings.dismiss(updateStore, release.tag))
                .show();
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
            android.app.AlertDialog.Builder builder = new android.app.AlertDialog.Builder(this)
                    .setTitle("Installation blocked")
                    .setMessage("Android blocks updates from outside the store until this app is allowed to install unknown apps.")
                    .setPositiveButton("Open settings", (ignored, which) -> startActivity(UpdateInstaller.unknownSourcesSettings(this)))
                    .setNegativeButton("Close", null);
            builder.show();
            return;
        }
        String abi = android.os.Build.SUPPORTED_ABIS.length > 0 ? android.os.Build.SUPPORTED_ABIS[0] : null;
        UpdateRelease.Asset asset = release.pickApk(abi);
        if (asset == null) {
            android.app.AlertDialog.Builder builder = new android.app.AlertDialog.Builder(this)
                    .setTitle("No package available")
                    .setMessage("No Android package for " + abi + " is published for " + release.tag + ".")
                    .setNegativeButton("Close", null);
            builder.show();
            return;
        }
        android.widget.ProgressBar bar = new android.widget.ProgressBar(this);
        bar.setMax(100);
        TextView progress = new TextView(this);
        progress.setPadding(0, dp(6), 0, 0);
        LinearLayout content = new LinearLayout(this);
        content.setOrientation(LinearLayout.VERTICAL);
        content.setPadding(dp(16), dp(8), dp(16), dp(4));
        content.addView(bar, new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));
        content.addView(progress);
        downloadCancelled = false;
        android.app.AlertDialog dialog = new android.app.AlertDialog.Builder(this)
                .setTitle("Downloading " + release.tag)
                .setView(content)
                .setCancelable(false)
                .setNeutralButton("Cancel", (ignored, which) -> downloadCancelled = true)
                .show();
        updateDialog = dialog;
        final File target = new File(getCacheDir(), "hapticbridge-update-" + release.tag + "-" + abi + ".apk");
        File[] stale = getCacheDir().listFiles();
        if (stale != null) for (File file : stale)
            if (file.isFile() && file.getName().startsWith("hapticbridge-update-") && !file.equals(target)) file.delete();
        updateWorker.execute(() -> {
            try {
                UpdateDownloader.download(asset, target, (done, total) -> main.post(() -> {
                    if (total < 0) bar.setIndeterminate(true);
                    else {
                        bar.setIndeterminate(false);
                        bar.setProgress(UpdateDownloader.percent(done, total));
                    }
                    progress.setText(UpdateDownloader.formatBytes(done) + " of " + UpdateDownloader.formatBytes(total));
                }), () -> downloadCancelled);
                main.post(() -> { dialog.dismiss(); finishDownload(release, target); });
            } catch (UpdateDownloader.Failure failure) {
                main.post(() -> {
                    dialog.dismiss();
                    updateStatus.setText(failure.userMessage);
                    android.app.AlertDialog.Builder builder = new android.app.AlertDialog.Builder(this)
                            .setTitle(failure instanceof UpdateDownloader.Cancelled ? "Download cancelled" : "Download failed")
                            .setMessage(failure.userMessage)
                            .setNegativeButton("Close", null);
                    if (!(failure instanceof UpdateDownloader.Cancelled))
                        builder.setPositiveButton("Retry", (ignored, which) -> startDownload(release));
                    builder.show();
                });
            }
        });
    }

    private void finishDownload(UpdateRelease release, File apk) {
        if (destroyed) return;
        updateWorker.execute(() -> UpdateInstaller.install(this, apk, (message, success) -> main.post(() -> {
            if (destroyed) return;
            updateStatus.setText(message);
            android.app.AlertDialog.Builder builder = new android.app.AlertDialog.Builder(this)
                    .setTitle(success ? "Update ready" : "Installation failed")
                    .setMessage(message)
                    .setPositiveButton("Close", null);
            builder.show();
        })));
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
        view.setMinimumHeight(dp(48));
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
