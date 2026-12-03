package dev.hapticbridge.mobile;

import android.app.AlertDialog;
import android.content.Context;
import android.content.SharedPreferences;
import android.content.res.Configuration;
import android.graphics.Typeface;

import android.graphics.drawable.GradientDrawable;
import android.os.BatteryManager;
import android.view.ContextThemeWrapper;
import android.view.Gravity;
import android.view.MotionEvent;
import dev.kishilab.diagnostics.LiveLatency;
import android.view.View;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.SeekBar;
import android.widget.TextView;
import java.io.IOException;

final class CompanionScreen {
    private static final String[] ACCENTS = {"Purple", "Blue", "Green", "Red", "Orange", "Graphite"};
    private static final int[] DARK_ACCENTS = {0xffcbb8ff, 0xff9dc7ff, 0xffa3d6bb, 0xffffb4b5, 0xffffc18c, 0xffc9cbd2};
    private static final int[] LIGHT_ACCENTS = {0xff543684, 0xff194d85, 0xff225b40, 0xff862d37, 0xff793d14, 0xff424655};
    private final MainActivity activity;
    final SharedPreferences prefs;
    private TextView connection, readiness, otgStatus, battery, controllerStatus;
    private Button start, scan, dashboardDisconnect, grantUsb, usbSetup;
    private android.graphics.Bitmap logoBitmap;
    private boolean dark;
    private int background, surface, border, ink, secondary, accent;

    private Button recalibrate, controllerMode, streamingMode;
    private TextView controllerRequirement, streamingRequirement;
    private TextView latencyOverlay;
    private boolean expandedLatency;
    private TouchFeedbackView padVisual;

    CompanionScreen(MainActivity activity) {
        this.activity = activity;
        prefs = activity.getSharedPreferences("appearance_and_features", Context.MODE_PRIVATE);
    }

    View dashboard() {
        palette(false);
        ScrollView scroll = new ScrollView(activity);
        scroll.setFillViewport(true);
        LinearLayout page = column();
        page.setBackgroundColor(background);
        page.setPadding(dp(20), dp(10), dp(20), dp(14));
        scroll.addView(page);
        LinearLayout header = row();
        header.setGravity(Gravity.CENTER_VERTICAL);
        ImageView logo = logo();
        header.addView(logo, new LinearLayout.LayoutParams(dp(36), dp(36)));
        LinearLayout brand = column();
        brand.setPadding(dp(10), 0, 0, 0);
        TextView title = text("HapticBridge", 24, true);
        title.setMaxLines(1);
        title.setGravity(Gravity.CENTER_VERTICAL);
        title.setAutoSizeTextTypeUniformWithConfiguration(18, 24, 1, android.util.TypedValue.COMPLEX_UNIT_SP);
        brand.addView(title, new LinearLayout.LayoutParams(-1, dp(40)));
        header.addView(brand, new LinearLayout.LayoutParams(0, -2, 1));
        battery = subtitle("");
        if (wide()) header.addView(battery);
        header.addView(button("Settings", this::settings, false));
        page.addView(header);

        boolean sideBySide = wide();
        LinearLayout panels = sideBySide ? row() : column();
        panels.setPadding(0, dp(12), 0, 0);
        LinearLayout network = card();
        network.addView(heading("PC connection"));
        connection = subtitle("");
        connection.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        network.addView(connection);
        start = button("Connect", () -> {
            if (!StreamingService.running) activity.chooseHost();
        }, true);
        LinearLayout actions = sideBySide ? row() : column();
        actions.addView(start);
        scan = button("Scan network", activity::scanHosts, false);
        actions.addView(scan);
        dashboardDisconnect = button("Disconnect", activity::disconnectCompanion, false);
        actions.addView(dashboardDisconnect);

        network.addView(actions);
        recalibrate = button("Recalibrate motion sensors", activity::requestGyroZero, false);
        network.addView(recalibrate);
        panels.addView(network, sideBySide ? new LinearLayout.LayoutParams(0, -1, 1) :
                new LinearLayout.LayoutParams(-1, -2));

        LinearLayout device = card();
        device.addView(heading("Controller readiness"));
        readiness = subtitle("");
        device.addView(readiness);
        otgStatus = subtitle("");
        device.addView(otgStatus);
        LinearLayout extras = sideBySide ? row() : column();
        grantUsb = button("Grant USB access", activity::grantController, false);
        usbSetup = button("USB setup", activity::openUsbSetup, false);
        extras.addView(grantUsb);
        extras.addView(usbSetup);

        if (sideBySide) {
            for (int i = 0; i < extras.getChildCount(); i++) {
                LinearLayout.LayoutParams action = (LinearLayout.LayoutParams)extras.getChildAt(i).getLayoutParams();
                action.width = 0;
                action.weight = 1;
            }
        }
        device.addView(extras);
        LinearLayout.LayoutParams deviceLayout = sideBySide ? new LinearLayout.LayoutParams(0, -1, 1) :
                new LinearLayout.LayoutParams(-1, -2);
        deviceLayout.setMarginStart(sideBySide ? dp(12) : 0);
        deviceLayout.topMargin = sideBySide ? 0 : dp(10);
        panels.addView(device, deviceLayout);
        page.addView(panels, new LinearLayout.LayoutParams(-1, -2));
        LinearLayout shortcuts = row();
        shortcuts.setPadding(0, dp(6), 0, 0);
        shortcuts.addView(button("Haptics", this::haptics, false));
        shortcuts.addView(button("Game audio", this::audio, false));
        page.addView(shortcuts);
        LinearLayout modes = card();
        controllerMode = button("Controller", activity::returnToController, false);
        streamingMode = button("Game Streaming", activity::openIntegratedLibrary, false);
        controllerRequirement = subtitle("");
        streamingRequirement = subtitle("");
        modes.addView(controllerMode);
        modes.addView(controllerRequirement);
        modes.addView(streamingMode);
        modes.addView(streamingRequirement);
        modes.addView(button("Diagnostics", activity::showDiagnostics, false));
        modes.addView(subtitle("Latency, USB, controller and stationary motion tests."));
        page.addView(modes);
        return scroll;
    }

    private ImageView logo() {
        if (logoBitmap == null) {
            try (java.io.InputStream stream = activity.getAssets().open("logo.png")) {
                android.graphics.BitmapFactory.Options opts = new android.graphics.BitmapFactory.Options();
                opts.inSampleSize = 4;
                logoBitmap = android.graphics.BitmapFactory.decodeStream(stream, null, opts);
            } catch (IOException ignored) { }
        }
        ImageView image = new ImageView(activity);
        image.setImageBitmap(logoBitmap);
        return image;
    }

    View loading() {
        palette(true);
        LinearLayout page = column();
        page.setBackgroundColor(background);
        page.setGravity(Gravity.CENTER);
        page.addView(logo(), new LinearLayout.LayoutParams(dp(64), dp(64)));
        page.setPadding(dp(24), dp(16), dp(24), dp(16));
        TextView message = text("Calibrating motion sensors", 22, true);
        message.setGravity(Gravity.CENTER);
        message.setPadding(0, dp(12), 0, 0);
        message.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        page.addView(message);
        TextView instruction = subtitle("Hold your controller still for a moment.");
        instruction.setGravity(Gravity.CENTER);
        page.addView(instruction);
        android.widget.ProgressBar progress = new android.widget.ProgressBar(activity);
        progress.setIndeterminateTintList(android.content.res.ColorStateList.valueOf(accent));
        page.addView(progress, new LinearLayout.LayoutParams(dp(25), dp(25)));
        return page;
    }

    View connected() {
        palette(true);
        LinearLayout page = column();
        page.setBackgroundColor(background);
        page.setPadding(dp(16), dp(8), dp(16), dp(10));
        boolean sideBySide = wide();
        LinearLayout header = sideBySide ? row() : column();
        header.setGravity(Gravity.CENTER_VERTICAL);
        controllerStatus = subtitle("");
        controllerStatus.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        header.addView(controllerStatus, sideBySide ? new LinearLayout.LayoutParams(0, -2, 1) :
                new LinearLayout.LayoutParams(-1, -2));
        battery = subtitle("");
        if (sideBySide) header.addView(battery);
        LinearLayout navigation = sideBySide ? header : row();
        navigation.addView(button("Settings", this::settings, false));
        navigation.addView(button("Dashboard", activity::showDashboard, false));
        navigation.addView(button("Disconnect", activity::disconnectCompanion, false));
        if (!sideBySide) header.addView(navigation);
        page.addView(header);
        latencyOverlay = subtitle("");
        latencyOverlay.setMaxLines(8);
        latencyOverlay.setVisibility(prefs.getBoolean("latencyOverlay", false) ? View.VISIBLE : View.GONE);
        LinearLayout latencyActions = row();
        Button latencyDetails = button(expandedLatency ? "Compact latency" : "Latency details", null, false);
        latencyDetails.setEnabled(latencyOverlay.getVisibility() == View.VISIBLE);
        latencyDetails.setOnClickListener(view -> {
            expandedLatency = !expandedLatency;
            setText(latencyDetails, expandedLatency ? "Compact latency" : "Latency details");
            nextOverlayUpdate = 0;
            updateOverlay();
        });
        latencyActions.addView(button("Latency overlay", () -> {
            boolean enabled = !prefs.getBoolean("latencyOverlay", false);
            prefs.edit().putBoolean("latencyOverlay", enabled).apply();
            latencyOverlay.setVisibility(enabled ? View.VISIBLE : View.GONE);
            latencyDetails.setEnabled(enabled);
            activity.refreshMotion();
            nextOverlayUpdate = 0;
            updateOverlay();
        }, false));
        latencyActions.addView(latencyDetails);
        page.addView(latencyActions);
        page.addView(latencyOverlay);
        updateOverlay();
        LinearLayout controls = sideBySide ? row() : column();
        controls.setGravity(Gravity.CENTER_VERTICAL);
        LinearLayout left = sideBySide ? column() : row();
        left.addView(padButton("Create", 0x1000, false));
        left.addView(padButton("PS", 1, true));
        if (sideBySide) controls.addView(left, new LinearLayout.LayoutParams(dp(100), -2));
        TouchFeedbackView touch = new TouchFeedbackView(activity, accent);
        padVisual = touch;
        touch.setContentDescription("DualSense touchpad");
        touch.setBackground(shape(dark ? 0xff1d1d26 : 0xfffaf9fc, border, 12));
        touch.setClipToOutline(true);
        touch.setOnTouchListener(new ControllerTouchpad(touch, activity.reports(), prefs.getBoolean("tapClick", false)));
        LinearLayout.LayoutParams pad = sideBySide ? new LinearLayout.LayoutParams(0, -1, 1) :
                new LinearLayout.LayoutParams(-1, 0, 1);
        pad.setMargins(sideBySide ? dp(12) : 0, dp(5), sideBySide ? dp(12) : 0, dp(5));
        FrameLayout padSurface = new FrameLayout(activity);
        padSurface.addView(touch, new FrameLayout.LayoutParams(-1, -1));
        TextView padLabel = text("Touchpad", 12, true);
        padLabel.setTextColor(secondary);
        padLabel.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        FrameLayout.LayoutParams labelLayout = new FrameLayout.LayoutParams(-2, -2, Gravity.TOP | Gravity.START);
        labelLayout.setMargins(dp(12), dp(9), dp(12), 0);
        padSurface.addView(padLabel, labelLayout);
        controls.addView(padSurface, pad);
        LinearLayout right = sideBySide ? column() : left;
        if (prefs.getBoolean("virtualOptions", false)) right.addView(padButton("Options", 0x2000, false));
        right.addView(padButton("Touchpad click", 2, true));
        controls.addView(right, sideBySide ? new LinearLayout.LayoutParams(dp(136), -2) :
                new LinearLayout.LayoutParams(-1, -2));
        page.addView(controls, new LinearLayout.LayoutParams(-1, 0, 1));
        return page;
    }

    void render(boolean connected, boolean ready, String network, String features, OtgReadiness otg,
            PlaybackSession.Permission permission) {
        BatteryManager power = (BatteryManager)activity.getSystemService(Context.BATTERY_SERVICE);
        int percent = power == null ? -1 : power.getIntProperty(BatteryManager.BATTERY_PROPERTY_CAPACITY);
        if (battery != null) setText(battery, percent >= 0 && percent <= 100 ? "Phone " + percent + "%" : "");
        if (connected && controllerStatus != null) {
            updateOverlay();
            String status = StreamingService.status;
            String haptics = status.startsWith("Streaming") ? "Haptics active" :
                    status.startsWith("Paired.") ? "Preparing haptics" : status;
            setText(controllerStatus, "DualSense connected · " + haptics);
        }
        if (!connected && connection != null) {
            setText(connection, network);
            recalibrate.setVisibility(ready ? View.VISIBLE : View.GONE);
            setText(readiness, features);
            grantUsb.setVisibility(permission == PlaybackSession.Permission.REQUIRED ||
                    permission == PlaybackSession.Permission.DENIED ? View.VISIBLE : View.GONE);
            setText(otgStatus, otg.label);
            otgStatus.setVisibility(permission == PlaybackSession.Permission.GRANTED ? View.GONE : View.VISIBLE);
            otgStatus.setTextColor(otg == OtgReadiness.ENABLED ? accent : secondary);
            usbSetup.setVisibility(otg.action == null ? View.GONE : View.VISIBLE);
            if (otg.action != null) setText(usbSetup, otg.action);
            boolean library = activity.hasIntegratedLibrary();
            controllerMode.setEnabled(ready);
            streamingMode.setEnabled(library);
            setText(controllerRequirement, ready ? "Open the touchscreen controls and touchpad." :
                    "Touchscreen controls and touchpad · " + features);
            setText(streamingRequirement, library ?
                    "Browse and pair with Apollo hosts. Game launch requires controller coordination." :
                    "Apollo game streaming requires the experimental Artemis integration.");
            setText(start, "Connect");
            start.setVisibility(!StreamingService.running ? View.VISIBLE : View.GONE);
            start.setEnabled(ready || !StreamingService.running);
            scan.setVisibility(StreamingService.running ? View.GONE : View.VISIBLE);
            dashboardDisconnect.setVisibility(StreamingService.running ? View.VISIBLE : View.GONE);

        }
    }

    private long nextOverlayUpdate;
    private void updateOverlay() {
        if (latencyOverlay == null || latencyOverlay.getVisibility() != View.VISIBLE) return;
        long now = android.os.SystemClock.uptimeMillis();
        if (now < nextOverlayUpdate) return;
        nextOverlayUpdate = now + 750;
        setText(latencyOverlay, LiveLatency.INSTANCE.headlines(expandedLatency));
    }

    private static void setText(TextView view, String value) {
        if (!android.text.TextUtils.equals(view.getText(), value)) view.setText(value);
    }

    private boolean wide() {
        Configuration configuration = activity.getResources().getConfiguration();
        return configuration.screenWidthDp >= (configuration.fontScale > 1.2f ? 720 : 660);
    }

    private TextView heading(String title) {
        TextView view = text(title, 19, true);
        view.setAccessibilityHeading(true);
        return view;
    }

    private void settings() {
        showDialog(new AlertDialog.Builder(dialogContext()).setTitle("Settings").setItems(
                new String[]{"Appearance", "Motion", "Haptics", "Game audio", "Connections", "Controller", "Wireless latency"}, (dialog, choice) -> {
                    switch (choice) {
                        case 0: appearance(); break;
                        case 1: motion(); break;
                        case 2: haptics(); break;
                        case 3: audio(); break;
                        case 4: activity.connectionSettings(); break;
                        case 5: controller(); break;
                        case 6: latency(); break;
                        default: break;
                    }
                }));
    }

    void latency() {
        LinearLayout content = settingsContent();
        LiveLatency timing = LiveLatency.INSTANCE;
        android.widget.CheckBox input = new android.widget.CheckBox(dialogContext());
        input.setText("Controller input");
        input.setChecked(timing.selected == 0 || (timing.selected & LiveLatency.INPUT) != 0);
        content.addView(input);
        android.widget.CheckBox haptic = new android.widget.CheckBox(dialogContext());
        haptic.setText("Haptic output");
        haptic.setChecked(timing.selected == 0 || (timing.selected & LiveLatency.HAPTIC) != 0);
        content.addView(haptic);
        TextView result = subtitle(timing.summary(false));
        content.addView(button("Start measurement", () -> {
            timing.selected = (input.isChecked() ? LiveLatency.INPUT : 0) | (haptic.isChecked() ? LiveLatency.HAPTIC : 0);
            result.setText(timing.summary(false));
        }, false));
        content.addView(button("Stop measurement", () -> { timing.selected = 0; result.setText(timing.summary(false)); }, false));
        content.addView(button("Reset", () -> { timing.reset(); result.setText(timing.summary(false)); }, false));
        content.addView(button("Export results", activity::exportLatency, false));
        content.addView(subtitle("Close this panel to measure touch or controller input. Play a controlled pulse from Windows Testing."));
        content.addView(result);
        ScrollView scroll = new ScrollView(dialogContext());
        scroll.addView(content);
        AlertDialog dialog = new AlertDialog.Builder(dialogContext()).setTitle("Wireless latency")
                .setView(scroll).setPositiveButton("Done", null).create();
        android.os.Handler handler = new android.os.Handler(android.os.Looper.getMainLooper());
        Runnable refresh = new Runnable() {
            @Override public void run() {
                if (!dialog.isShowing()) return;
                setText(result, timing.summary(false));
                handler.postDelayed(this, 1500);
            }
        };
        dialog.setOnDismissListener(ignored -> handler.removeCallbacks(refresh));
        dialog.show();
        styleDialog(dialog);
        handler.postDelayed(refresh, 1500);
    }

    private void controller() {
        LinearLayout content = settingsContent();
        content.addView(subtitle(activity.reports().companionReady ? "Standalone DualSense active" :
                "Connect to a Windows standalone listener to enable the touchpad"));
        toggle(content, "Tap touchpad to click", "tapClick", false, () -> { });
        toggle(content, "Show virtual Options button", "virtualOptions", false, () -> { });
        showDialog(new AlertDialog.Builder(dialogContext()).setTitle("Controller").setView(content)
                .setPositiveButton("Done", null).setOnDismissListener(dialog -> activity.rebuildCompanion()));
    }

    private void appearance() {
        showDialog(new AlertDialog.Builder(dialogContext()).setTitle("Appearance").setItems(
                new String[]{"System", "Light", "Dark", "Accent color", "Toggle black touchpad screen", "Touchpad brightness"}, (dialog, choice) -> {
                    if (choice < 3) prefs.edit().putInt("appearance", choice).apply();
                    if (choice == 4) prefs.edit().putBoolean("black", !prefs.getBoolean("black", false)).apply();
                    if (choice == 3) {
                        showDialog(new AlertDialog.Builder(dialogContext()).setTitle("Accent color")
                                .setSingleChoiceItems(ACCENTS, prefs.getInt("accent", 0), (colors, selected) -> {
                                    prefs.edit().putInt("accent", selected).apply();
                                    colors.dismiss();
                                    activity.rebuildCompanion();
                                }));
                    } else if (choice == 5) {
                        LinearLayout content = settingsContent();
                        slider(content, "Brightness", "brightness", 100, value -> activity.updateBrightness());
                        showDialog(new AlertDialog.Builder(dialogContext()).setTitle("Touchpad brightness").setView(content)
                                .setPositiveButton("Done", null));
                    } else activity.rebuildCompanion();
                }));
    }

    private void motion() {
        LinearLayout content = settingsContent();
        android.widget.Switch gyro = toggle(content, activity.motion.hasGyroscope() ? "Gyroscope" : "Gyroscope unavailable",
                "gyro", true, activity::refreshMotion);
        gyro.setEnabled(activity.motion.hasGyroscope());
        android.widget.Switch accel = toggle(content, activity.motion.hasAccelerometer() ? "Accelerometer" : "Accelerometer unavailable",
                "accel", true, activity::refreshMotion);
        accel.setEnabled(activity.motion.hasAccelerometer());

        showDialog(new AlertDialog.Builder(dialogContext()).setTitle("Motion").setView(content).setPositiveButton("Done", null));
    }

    private void haptics() {
        LinearLayout content = settingsContent();
        boolean connected = StreamingService.running;
        content.addView(heading(connected ? "Session profile" : "Playback profile"));
        if (connected) {
            content.addView(subtitle("Active profile · " + StreamingService.activeProfile));
            content.addView(subtitle("Disconnect to choose a profile for the next connection."));
        } else {
            content.addView(subtitle("Applies to the next connection. Future connections default to A."));
            addHapticProfileControls(content);
        }
        content.addView(heading("Strength and grip balance"));
        slider(content, "Strength", "strength", 100, value -> activity.setStrength(value));
        slider(content, "Left grip", "left", 100, value -> activity.setGripStrength());
        slider(content, "Right grip", "right", 100, value -> activity.setGripStrength());
        content.addView(button("Reset to defaults", () -> {
            prefs.edit().putInt("strength", 100).putInt("left", 100).putInt("right", 100).apply();
            for (int i = 0; i < content.getChildCount(); i++)
                if (content.getChildAt(i) instanceof SeekBar) ((SeekBar)content.getChildAt(i)).setProgress(100);
            activity.setStrength(100);
            activity.setGripStrength();
        }, false));
        content.addView(heading("Diagnostics"));
        content.addView(subtitle("Export the session log or open grip tests, experimental D/E playback, and offline comparisons."));
        content.addView(button("Export haptic diagnostics", activity::exportHapticTrace, false));
        content.addView(button("Grip tests and waveform replay", activity::showDiagnostics, false));
        ScrollView scroll = new ScrollView(dialogContext());
        scroll.setScrollbarFadingEnabled(false);
        scroll.addView(content);
        showDialog(new AlertDialog.Builder(dialogContext()).setTitle("Haptics").setView(scroll).setPositiveButton("Done", null));
    }

    private void addHapticProfileControls(LinearLayout content) {
        final StreamingService.HapticProfile[] profiles = StreamingService.HapticProfile.values();
        android.widget.Spinner profile = picker("Playback profile", new String[]{
                "A · Legacy", "B · Cortex rate", "C · Cortex configuration"});
        profile.setSelection(StreamingService.nextHapticProfile.ordinal());
        content.addView(profile);
        TextView profileDetail = subtitle("");
        content.addView(profileDetail);
        String[] details = {"Default HapticBridge playback.", "Experimental Cortex-rate playback with standard controller settings.",
                "Experimental Cortex-rate playback with adjustable hardware settings."};
        profileDetail.setText(details[StreamingService.nextHapticProfile.ordinal()]);
        boolean columns = wide();
        LinearLayout config = columns ? row() : column();
        content.addView(config);
        LinearLayout sensitivityColumn = column();
        LinearLayout volumeColumn = column();
        if (columns) {
            config.addView(sensitivityColumn, new LinearLayout.LayoutParams(0, -2, 1));
            LinearLayout.LayoutParams rightColumn = new LinearLayout.LayoutParams(0, -2, 1);
            rightColumn.setMarginStart(dp(14));
            config.addView(volumeColumn, rightColumn);
        } else {
            config.addView(sensitivityColumn);
            config.addView(volumeColumn);
        }
        sensitivityColumn.addView(subtitle("Controller sensitivity for both grips"));
        dev.kishilab.diagnostics.CortexConfiguration.Sensitivity[] levels =
                dev.kishilab.diagnostics.CortexConfiguration.Sensitivity.values();
        android.widget.Spinner sensitivity = picker("Controller sensitivity for both grips", new String[]{"Low", "Medium", "High"});
        sensitivity.setSelection(StreamingService.nextSensitivity.ordinal());
        sensitivity.setOnItemSelectedListener(new android.widget.AdapterView.OnItemSelectedListener() {
            @Override public void onItemSelected(android.widget.AdapterView<?> parent, View view, int position, long id) {
                StreamingService.nextSensitivity = levels[position];
            }
            @Override public void onNothingSelected(android.widget.AdapterView<?> parent) { }
        });
        sensitivityColumn.addView(sensitivity);
        TextView volume = subtitle("Controller master volume · " + StreamingService.nextMasterVolume + "%");
        volumeColumn.addView(volume);
        SeekBar master = seekBar("Controller master volume");
        master.setProgress(StreamingService.nextMasterVolume);
        master.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            @Override public void onProgressChanged(SeekBar bar, int value, boolean user) {
                if (user) StreamingService.nextMasterVolume = value;
                volume.setText("Controller master volume · " + value + "%");
            }
            @Override public void onStartTrackingTouch(SeekBar bar) { }
            @Override public void onStopTrackingTouch(SeekBar bar) { }
        });
        volumeColumn.addView(master);
        config.setVisibility(StreamingService.nextHapticProfile == StreamingService.HapticProfile.CORTEX_CONFIGURATION
                ? View.VISIBLE : View.GONE);
        profile.setOnItemSelectedListener(new android.widget.AdapterView.OnItemSelectedListener() {
            @Override public void onItemSelected(android.widget.AdapterView<?> parent, View view, int position, long id) {
                StreamingService.nextHapticProfile = profiles[position];
                profileDetail.setText(details[position]);
                config.setVisibility(profiles[position] == StreamingService.HapticProfile.CORTEX_CONFIGURATION
                        ? View.VISIBLE : View.GONE);
            }
            @Override public void onNothingSelected(android.widget.AdapterView<?> parent) { }
        });
    }

    android.widget.Spinner picker(String label, String[] values) {
        Context context = dialogContext();
        android.widget.Spinner spinner = new android.widget.Spinner(context, android.widget.Spinner.MODE_DROPDOWN);
        spinner.setContentDescription(label);
        spinner.setMinimumHeight(dp(48));
        spinner.setBackgroundTintList(android.content.res.ColorStateList.valueOf(accent));
        spinner.setPopupBackgroundDrawable(shape(surface, border, 8));
        android.widget.ArrayAdapter<String> adapter = new android.widget.ArrayAdapter<String>(
                context, android.R.layout.simple_spinner_item, values) {
            @Override public View getView(int position, View reuse, android.view.ViewGroup parent) {
                TextView row = (TextView)super.getView(position, reuse, parent);
                row.setTextColor(ink);
                return row;
            }
            @Override public View getDropDownView(int position, View reuse, android.view.ViewGroup parent) {
                TextView row = (TextView)super.getDropDownView(position, reuse, parent);
                row.setTextColor(ink);
                row.setMinimumHeight(dp(48));
                return row;
            }
        };
        adapter.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);
        spinner.setAdapter(adapter);
        return spinner;
    }

    private SeekBar seekBar(String label) {
        SeekBar bar = new SeekBar(dialogContext());
        bar.setContentDescription(label);
        bar.setMinimumHeight(dp(44));
        bar.setMax(100);
        android.content.res.ColorStateList tint = android.content.res.ColorStateList.valueOf(accent);
        bar.setProgressTintList(tint);
        bar.setThumbTintList(tint);
        return bar;
    }

    private void audio() {
        LinearLayout content = settingsContent();
        content.addView(subtitle(ListeningAudio.playbackStatus()));
        toggle(content, "Play PC audio on phone", "audio", false, () -> ListeningAudio.enabled = prefs.getBoolean("audio", false));
        slider(content, "Listening volume", "volume", 70, value -> ListeningAudio.volume = value);
        showDialog(new AlertDialog.Builder(dialogContext()).setTitle("Game audio").setView(content).setPositiveButton("Done", null));
    }

    private android.widget.Switch toggle(LinearLayout parent, String label, String key, boolean fallback, Runnable apply) {
        android.widget.Switch widget = new android.widget.Switch(dialogContext());
        widget.setText(label);
        widget.setTextColor(ink);
        widget.setMinHeight(dp(48));
        widget.setThumbTintList(new android.content.res.ColorStateList(
                new int[][]{new int[]{android.R.attr.state_checked}, new int[]{}}, new int[]{accent, secondary}));
        widget.setChecked(prefs.getBoolean(key, fallback));
        widget.setOnCheckedChangeListener((view, checked) -> {
            prefs.edit().putBoolean(key, checked).apply();
            apply.run();
        });
        parent.addView(widget);
        return widget;
    }

    private void slider(LinearLayout parent, String label, String key, int fallback, java.util.function.IntConsumer apply) {
        TextView caption = subtitle("");
        int initial = prefs.getInt(key, fallback);
        caption.setText(label + "  " + initial + "%");
        parent.addView(caption);
        SeekBar bar = seekBar(label);
        bar.setProgress(initial);
        parent.addView(bar);
        bar.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            public void onProgressChanged(SeekBar slider, int value, boolean user) {
                caption.setText(label + "  " + value + "%");
                if (user) { prefs.edit().putInt(key, value).apply(); apply.accept(value); }
            }
            public void onStartTrackingTouch(SeekBar slider) { }
            public void onStopTrackingTouch(SeekBar slider) { }
        });
    }

    private Button padButton(String label, int mask, boolean special) {
        Button button = button(label, () -> {
            long callback = LiveLatency.INSTANCE.enabled(LiveLatency.INPUT) ? System.nanoTime() : 0;
            activity.reports().panelButton(mask, special, true, callback, -1);
            if (special && mask == 2 && padVisual != null) padVisual.flashClick();
            activity.getWindow().getDecorView().postDelayed(() -> activity.reports().panelButton(mask, special, false), 60);
        }, false);
        button.setOnTouchListener((target, event) -> {
            int action = event.getActionMasked();
            if (action != MotionEvent.ACTION_DOWN && action != MotionEvent.ACTION_UP &&
                    action != MotionEvent.ACTION_CANCEL) return true;
            long callback = LiveLatency.INSTANCE.enabled(LiveLatency.INPUT) ? System.nanoTime() : 0;
            long age = callback == 0 ? -1 : (android.os.SystemClock.uptimeMillis() - event.getEventTime()) * 1_000_000L;
            if (action == MotionEvent.ACTION_DOWN) {
                target.setPressed(true);
                if (special && mask == 2 && padVisual != null) padVisual.setClickHeld(true);
                activity.reports().panelButton(mask, special, true, callback, age);
            }
            if (action == MotionEvent.ACTION_UP || action == MotionEvent.ACTION_CANCEL) {
                target.setPressed(false);
                if (special && mask == 2 && padVisual != null) padVisual.setClickHeld(false);
                activity.reports().panelButton(mask, special, false, callback, age);
            }
            return true;
        });
        return button;
    }

    Context dialogContext() {
        return new ContextThemeWrapper(activity, dark ? android.R.style.Theme_Material_Dialog_Alert :
                android.R.style.Theme_Material_Light_Dialog_Alert);
    }

    int systemBarColor() { return background; }
    int systemBarFlags() {
        return dark ? 0 : View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR | View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR;
    }

    AlertDialog showDialog(AlertDialog.Builder builder) {
        AlertDialog dialog = builder.show();
        styleDialog(dialog);
        return dialog;
    }

    void styleDialog(AlertDialog dialog) {
        dialog.getWindow().setBackgroundDrawable(shape(surface, border, 12));
        for (int action : new int[]{AlertDialog.BUTTON_POSITIVE, AlertDialog.BUTTON_NEGATIVE, AlertDialog.BUTTON_NEUTRAL}) {
            Button button = dialog.getButton(action);
            if (button != null) button.setTextColor(accent);
        }
        TextView message = dialog.findViewById(android.R.id.message);
        if (message != null) message.setTextColor(secondary);
    }

    void styleDiagnostics(View view) {
        palette(false);
        view.setBackgroundColor(background);
        paintDiagnostics(view);
    }

    private void paintDiagnostics(View view) {
        if (view instanceof LocalControllerDrawing) ((LocalControllerDrawing)view).accent(accent);
        if (view instanceof android.widget.CheckBox)
            ((android.widget.CheckBox)view).setButtonTintList(buttonColors(accent));
        if (view instanceof android.widget.Spinner) {
            android.widget.Spinner spinner = (android.widget.Spinner)view;
            spinner.setBackgroundTintList(android.content.res.ColorStateList.valueOf(accent));
            spinner.setPopupBackgroundDrawable(shape(surface, border, 8));
        }
        if (view instanceof Button && !(view instanceof android.widget.CompoundButton)) {
            Button button = (Button)view;
            button.setAllCaps(false);
            button.setTextColor(buttonColors(accent));
            button.setBackgroundTintList(new android.content.res.ColorStateList(
                    new int[][]{new int[]{-android.R.attr.state_enabled}, new int[]{}},
                    new int[]{background, surface}));
        } else if (view instanceof TextView) {
            TextView text = (TextView)view;
            text.setTextColor(ink);
            text.setHintTextColor(secondary);
        }
        if (view instanceof android.view.ViewGroup) {
            android.view.ViewGroup children = (android.view.ViewGroup)view;
            for (int i = 0; i < children.getChildCount(); i++) paintDiagnostics(children.getChildAt(i));
        }
    }

    private void palette(boolean connected) {
        int appearance = prefs.getInt("appearance", 0);
        dark = appearance == 2 || (appearance == 0 &&
                (activity.getResources().getConfiguration().uiMode & Configuration.UI_MODE_NIGHT_MASK) == Configuration.UI_MODE_NIGHT_YES);
        boolean black = connected && prefs.getBoolean("black", false);
        dark |= black;
        background = black ? 0xff000000 : dark ? 0xff15151b : 0xfff3f2f6;
        surface = dark ? 0xff22222b : 0xffffffff;
        border = dark ? 0xff3d3c48 : 0xffd9d6e0;
        ink = dark ? 0xfff3eff8 : 0xff23212c;
        secondary = dark ? 0xffc2bfcd : 0xff585565;
        accent = (dark ? DARK_ACCENTS : LIGHT_ACCENTS)[Math.max(0, Math.min(5, prefs.getInt("accent", 0)))];
    }

    private LinearLayout card() {
        LinearLayout card = settingsContent();
        card.setBackground(shape(surface, border, 10));
        return card;
    }

    private LinearLayout settingsContent() {
        LinearLayout block = column();
        block.setPadding(dp(16), dp(10), dp(16), dp(10));
        return block;
    }

    private LinearLayout column() {
        LinearLayout view = new LinearLayout(activity);
        view.setOrientation(LinearLayout.VERTICAL);
        return view;
    }

    private LinearLayout row() { return new LinearLayout(activity); }

    private TextView text(String value, int size, boolean medium) {
        TextView view = new TextView(activity);
        view.setText(value);
        view.setTextSize(size);
        view.setTextColor(ink);
        if (medium) view.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        return view;
    }

    private TextView subtitle(String value) {
        TextView view = text(value, 14, false);
        view.setTextColor(secondary);
        view.setPadding(0, dp(4), dp(9), dp(6));
        return view;
    }

    private Button button(String label, Runnable click, boolean primary) {
        Button button = new Button(activity);
        button.setText(label);
        button.setAllCaps(false);
        button.setTextColor(buttonColors(primary ? (dark ? 0xff1a1721 : 0xffffffff) : accent));
        button.setMinimumHeight(dp(48));
        button.setMinWidth(0);
        button.setPadding(dp(12), 0, dp(12), 0);
        button.setBackground(new android.graphics.drawable.RippleDrawable(
                android.content.res.ColorStateList.valueOf(dark ? 0x33ffffff : 0x22000000),
                shape(primary ? accent : surface, primary ? accent : border, 8), null));
        button.setStateListAnimator(null);
        LinearLayout.LayoutParams layout = new LinearLayout.LayoutParams(-2, -2);
        layout.setMargins(dp(3), dp(3), dp(3), dp(3));
        button.setLayoutParams(layout);
        if (click != null) button.setOnClickListener(view -> click.run());
        return button;
    }

    private android.content.res.ColorStateList buttonColors(int enabledColor) {
        return new android.content.res.ColorStateList(
                new int[][]{new int[]{-android.R.attr.state_enabled}, new int[]{}},
                new int[]{secondary, enabledColor});
    }

    private GradientDrawable shape(int fill, int stroke, int radius) {
        GradientDrawable shape = new GradientDrawable();
        shape.setColor(fill);
        shape.setStroke(dp(1), stroke);
        shape.setCornerRadius(dp(radius));
        return shape;
    }

    private int dp(int value) { return Math.round(activity.getResources().getDisplayMetrics().density * value); }
}
