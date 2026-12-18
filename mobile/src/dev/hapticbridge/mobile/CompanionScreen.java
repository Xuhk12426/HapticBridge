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
    private final android.app.Activity ui;
    final SharedPreferences prefs;
    private TextView pcIdentity, connection, physicalIdentity, readiness, otgStatus, battery, controllerStatus;
    private ImageView controllerIcon, controllerArrow, streamingArrow;
    private Button start, dashboardDisconnect, grantUsb, usbSetup;
    private android.graphics.Bitmap logoBitmap;
    private boolean dark;
    private int background, surface, border, ink, secondary, accent;

    private LinearLayout controllerMode, streamingMode;
    private TextView controllerRequirement, streamingRequirement;
    private TextView latencyOverlay, latencyStages;
    private LinearLayout latencyBar;
    private TouchFeedbackView padVisual;

    CompanionScreen(android.app.Activity ui) {
        this.ui = ui;
        activity = ui instanceof MainActivity ? (MainActivity)ui : null;
        prefs = ui.getSharedPreferences("appearance_and_features", Context.MODE_PRIVATE);
        palette(false);
    }

    private boolean signalSelected;
    private TextView guidance;
    private long nextBatteryRead;

    private void selectWorkspace(boolean signal, Button playTab, Button signalTab, View play, View tools) {
        signalSelected = signal;
        play.setVisibility(signal ? View.GONE : View.VISIBLE);
        tools.setVisibility(signal ? View.VISIBLE : View.GONE);
        for (Button tab : new Button[]{playTab, signalTab}) {
            boolean selected = (tab == signalTab) == signal;
            tab.setSelected(selected);
            tab.setTextColor(selected ? accent : secondary);
            tab.setBackground(new android.graphics.drawable.RippleDrawable(
                    android.content.res.ColorStateList.valueOf(dark ? 0x33ffffff : 0x22000000),
                    shape(selected ? surface : background, selected ? accent : background, 6), null));
        }
    }

    View dashboard() {
        palette(false);
        ScrollView scroll = new ScrollView(activity);
        scroll.setFillViewport(true);
        LinearLayout page = column();
        page.setBackgroundColor(background);
        page.setPadding(dp(16), dp(8), dp(16), dp(16));
        scroll.addView(page);

        LinearLayout header = row();
        header.setGravity(Gravity.CENTER_VERTICAL);
        header.addView(logo(), new LinearLayout.LayoutParams(dp(36), dp(36)));
        TextView title = text("HapticBridge", 24, true);
        title.setPadding(dp(8), 0, dp(4), 0);
        title.setAccessibilityHeading(true);
        header.addView(title, new LinearLayout.LayoutParams(0, -2, 1));
        page.addView(header);

        LinearLayout tabs = row();
        Button play = button("Play", null, false);
        Button signal = button("Signal", null, false);
        tabs.addView(play, new LinearLayout.LayoutParams(0, -2, 1));
        tabs.addView(signal, new LinearLayout.LayoutParams(0, -2, 1));
        Configuration config = ui.getResources().getConfiguration();
        boolean landscape = wide() && config.orientation == Configuration.ORIENTATION_LANDSCAPE;
        if (landscape && config.fontScale <= 1.2f) {
            LinearLayout.LayoutParams tabLayout = new LinearLayout.LayoutParams(dp(204), -2);
            tabLayout.setMarginEnd(dp(8));
            header.addView(tabs, tabLayout);
        } else addSection(page, tabs, 8);
        header.addView(button("Settings", this::settings, false));
        LinearLayout session = column();
        LinearLayout tools = column();
        addSection(page, session, 12);
        addSection(page, tools, 12);
        play.setOnClickListener(v -> selectWorkspace(false, play, signal, session, tools));
        signal.setOnClickListener(v -> selectWorkspace(true, play, signal, session, tools));
        selectWorkspace(signalSelected, play, signal, session, tools);
        guidance = text("", 17, true);
        guidance.setAccessibilityHeading(true);
        guidance.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        session.addView(guidance);

        LinearLayout panels = landscape ? row() : column();
        addSection(session, panels, 10);
        LinearLayout overview = card();
        LinearLayout pc = statusRow(overview, UiIcon.Kind.PC);
        LinearLayout pcCopy = column();
        pcIdentity = heading("");
        pcCopy.addView(pcIdentity);
        connection = statusText();
        connection.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        pcCopy.addView(connection);
        pc.addView(pcCopy, new LinearLayout.LayoutParams(0, -2, 1));
        start = button("Connect", activity::chooseHost, true);
        dashboardDisconnect = button("Disconnect", activity::disconnectCompanion, false);
        connectionActions(overview, pc, start, dashboardDisconnect);
        View divider = new View(activity);
        divider.setBackgroundColor(border);
        LinearLayout.LayoutParams dividerLayout = new LinearLayout.LayoutParams(-1, dp(1));
        dividerLayout.setMargins(0, dp(8), 0, dp(8));
        overview.addView(divider, dividerLayout);
        LinearLayout physical = statusRow(overview, UiIcon.Kind.USB);
        LinearLayout physicalCopy = column();
        physicalIdentity = heading("");
        physicalCopy.addView(physicalIdentity);
        readiness = statusText();
        physicalCopy.addView(readiness);
        otgStatus = statusText();
        physicalCopy.addView(otgStatus);
        physical.addView(physicalCopy, new LinearLayout.LayoutParams(0, -2, 1));
        grantUsb = button("Grant USB", activity::grantController, false);
        usbSetup = button("USB setup", activity::openUsbSetup, false);
        connectionActions(overview, physical, grantUsb, usbSetup);
        LinearLayout modes = column();
        addPair(panels, overview, modes, landscape);
        controllerRequirement = subtitle("");
        controllerMode = modeCard(modes, UiIcon.Kind.CONTROLLER, "Controller",
                "Play on your PC display.", controllerRequirement, activity::returnToController);
        streamingRequirement = subtitle("");
        streamingMode = modeCard(modes, UiIcon.Kind.STREAMING, "Game Streaming",
                "Stream games with native haptics.", streamingRequirement, activity::openIntegratedLibrary);
        LinearLayout playback = column(), testing = column();
        if (landscape) tools.setOrientation(LinearLayout.HORIZONTAL);
        addPair(tools, playback, testing, landscape);
        playback.addView(heading("Playback"));
        modeCard(playback, UiIcon.Kind.WAVE, "Haptics", "Adjust strength and save grip balance.", null, this::haptics);
        modeCard(playback, UiIcon.Kind.AUDIO, "Game audio", "Choose where to listen during play.", null, this::audio);
        testing.addView(heading("Testing"));
        modeCard(testing, UiIcon.Kind.CONTROLLER, "Diagnostics", "Test input, local cues and USB.", null,
                activity::showDiagnostics);
        modeCard(testing, UiIcon.Kind.PC, "Wireless latency", "Measure input and haptic delay.", null,
                this::latency);
        return scroll;
    }

    private void addPair(LinearLayout parent, View first, View second, boolean horizontal) {
        if (horizontal) {
            parent.addView(first, new LinearLayout.LayoutParams(0, -2, 1));
            LinearLayout.LayoutParams layout = new LinearLayout.LayoutParams(0, -2, 1);
            layout.setMarginStart(dp(12));
            parent.addView(second, layout);
        } else {
            addSection(parent, first, 0);
            addSection(parent, second, 12);
        }
    }

    private void addSection(LinearLayout parent, View child, int gap) {
        LinearLayout.LayoutParams layout = new LinearLayout.LayoutParams(-1, -2);
        layout.topMargin = dp(gap);
        parent.addView(child, layout);
    }

    private LinearLayout statusRow(LinearLayout parent, UiIcon.Kind kind) {
        LinearLayout line = row();
        line.setGravity(Gravity.CENTER_VERTICAL);
        addIcon(line, kind, accent, 24);
        parent.addView(line);
        return line;
    }

    private void connectionActions(LinearLayout overview, LinearLayout status, Button first, Button second) {
        Configuration config = ui.getResources().getConfiguration();
        if (config.fontScale >= 1.3f || config.screenWidthDp < 350) {
            LinearLayout actions = row();
            actions.setGravity(Gravity.END);
            actions.addView(first);
            actions.addView(second);
            overview.addView(actions);
        } else {
            status.addView(first);
            status.addView(second);
        }
    }

    private TextView statusText() {
        TextView status = text("", 13, false);
        status.setTextColor(secondary);
        return status;
    }

    private ImageView addIcon(LinearLayout row, UiIcon.Kind kind, int color, int size) {
        ImageView icon = new ImageView(ui);
        icon.setImageDrawable(new UiIcon(kind, color, dp(size)));
        icon.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        LinearLayout.LayoutParams layout = new LinearLayout.LayoutParams(dp(size), dp(size));
        layout.setMarginEnd(dp(8));
        row.addView(icon, layout);
        return icon;
    }

    private LinearLayout modeCard(LinearLayout parent, UiIcon.Kind icon, String title, String description,
            TextView status, Runnable action) {
        LinearLayout card = row();
        card.setGravity(Gravity.CENTER_VERTICAL);
        card.setPadding(dp(12), dp(10), dp(12), dp(10));
        card.setMinimumHeight(dp(48));
        card.setBackground(new android.graphics.drawable.RippleDrawable(
                android.content.res.ColorStateList.valueOf(dark ? 0x33ffffff : 0x22000000),
                shape(surface, surface, 6), null));
        ImageView symbol = addIcon(card, icon, accent, 24);
        LinearLayout copy = column();
        TextView name = text(title, 16, true);
        copy.addView(name);
        TextView details = statusText();
        details.setText(description);
        copy.addView(details);
        if (status != null) {
            status.setPadding(0, dp(2), 0, 0);
            copy.addView(status);
        }
        card.addView(copy, new LinearLayout.LayoutParams(0, -2, 1));
        ImageView arrow = addIcon(card, UiIcon.Kind.CHEVRON, secondary, 18);
        if (status != null && status == controllerRequirement) {
            controllerIcon = symbol;
            controllerArrow = arrow;
        }
        if (status != null && status == streamingRequirement) streamingArrow = arrow;
        card.setFocusable(true);
        card.setScreenReaderFocusable(true);
        card.setOnClickListener(view -> action.run());
        addSection(parent, card, parent.getChildCount() == 0 ? 0 : 2);
        return card;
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

    private final TextView[] preparationSteps = new TextView[5];
    private android.widget.ProgressBar preparationProgress, calibrationProgress;
    private final ImageView[] preparationIcons = new ImageView[5];

    View loading() {
        palette(false);
        ScrollView scroll = new ScrollView(activity);
        scroll.setFillViewport(true);
        LinearLayout page = column();
        page.setBackgroundColor(background);
        page.setGravity(Gravity.CENTER);
        page.setPadding(dp(24), dp(16), dp(24), dp(16));
        scroll.addView(page);
        page.addView(logo(), new LinearLayout.LayoutParams(dp(56), dp(56)));
        TextView message = text("Preparing Controller", 22, true);
        message.setGravity(Gravity.CENTER);
        message.setAccessibilityHeading(true);
        LinearLayout.LayoutParams titleLayout = new LinearLayout.LayoutParams(-2, -2);
        titleLayout.topMargin = dp(12);
        page.addView(message, titleLayout);
        LinearLayout checklist = card();
        checklist.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        for (int index = 0; index < preparationSteps.length; index++) {
            LinearLayout stage = row();
            stage.setGravity(Gravity.CENTER_VERTICAL);
            if (index == 4) {
                calibrationProgress = new android.widget.ProgressBar(activity);
                calibrationProgress.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
                calibrationProgress.setIndeterminateTintList(android.content.res.ColorStateList.valueOf(accent));
                LinearLayout.LayoutParams indicator = new LinearLayout.LayoutParams(dp(16), dp(16));
                indicator.setMarginEnd(dp(8));
                stage.addView(calibrationProgress, indicator);
                calibrationProgress.setVisibility(View.GONE);
            }
            preparationIcons[index] = addIcon(stage, UiIcon.Kind.WAIT, secondary, 16);
            preparationSteps[index] = text("", 14, false);
            stage.addView(preparationSteps[index]);
            addSection(checklist, stage, index == 0 ? 0 : 8);
        }
        LinearLayout.LayoutParams listLayout = new LinearLayout.LayoutParams(-2, -2);
        listLayout.setMargins(0, dp(16), 0, dp(12));
        page.addView(checklist, listLayout);
        preparationProgress = new android.widget.ProgressBar(activity);
        preparationProgress.setContentDescription("Preparing the controller connection");
        preparationProgress.setIndeterminateTintList(android.content.res.ColorStateList.valueOf(accent));
        page.addView(preparationProgress, new LinearLayout.LayoutParams(dp(24), dp(24)));
        page.addView(button("Cancel", activity::showDashboard, false));
        return scroll;
    }

    void preparationStatus(boolean windows, boolean attached, boolean input, boolean virtual, boolean haptics,
            String failure, boolean calibrating, String calibrationResult, boolean ready) {
        preparationStage(0, "Windows connection", windows ? "Connected" : "Waiting", windows, false);
        preparationStage(1, "Physical controller", input ? "Input ready" :
                attached ? "Waiting for input" : "Waiting for USB", input, false);
        preparationStage(2, "Virtual DualSense", virtual ? "Acquired" : "Waiting", virtual, false);
        preparationStage(3, "USB haptics", haptics ? "Initialized" : failure != null ? failure :
                attached ? "Waiting for initialization" : "Pending USB", haptics, failure != null && !haptics);
        boolean calibrated = calibrationResult.startsWith("Calibration accepted");
        preparationStage(4, "Motion calibration (optional)", calibrating ? "Measuring" :
                calibrated ? "Complete" : "Skipped or unavailable", calibrated, false);
        calibrationProgress.setVisibility(calibrating ? View.VISIBLE : View.GONE);
        preparationIcons[4].setVisibility(calibrating ? View.GONE : View.VISIBLE);
        preparationProgress.setVisibility(ready || failure != null ? View.INVISIBLE : View.VISIBLE);
    }

    private void preparationStage(int index, String title, String status, boolean completed, boolean failed) {
        TextView row = preparationSteps[index];
        row.setTextColor(completed ? (dark ? 0xffa3d6bb : 0xff225b40) :
                failed ? (dark ? 0xffffb4b5 : 0xff862d37) : secondary);
        UiIcon.Kind kind = completed ? UiIcon.Kind.CHECK : failed ? UiIcon.Kind.ERROR :
                index == 4 ? UiIcon.Kind.MINUS : UiIcon.Kind.WAIT;
        int stateKey = kind.ordinal();
        ImageView indicator = preparationIcons[index];
        if (!Integer.valueOf(stateKey).equals(indicator.getTag())) {
            indicator.setTag(stateKey);
            indicator.setImageDrawable(new UiIcon(kind, row.getCurrentTextColor(), dp(16)));
        }
        setText(row, title + " · " + status);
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
        nextBatteryRead = 0;
        battery = subtitle("");
        header.addView(battery);
        LinearLayout navigation = sideBySide ? header : row();
        navigation.addView(button("Settings", this::settings, false));
        navigation.addView(button("Dashboard", activity::showDashboard, false));
        navigation.addView(button("Disconnect", () ->
                showDialog(new AlertDialog.Builder(dialogContext()).setTitle("Disconnect from your PC?")
                        .setNegativeButton("Cancel", null)
                        .setPositiveButton("Disconnect", (dialog, choice) -> activity.disconnectCompanion())), false));
        if (!sideBySide) header.addView(navigation);
        page.addView(header);
        latencyBar = sideBySide ? row() : column();
        latencyOverlay = subtitle("");
        latencyStages = subtitle("");
        latencyBar.addView(latencyOverlay, sideBySide
                ? new LinearLayout.LayoutParams(0, -2, 1) : new LinearLayout.LayoutParams(-1, -2));
        latencyBar.addView(latencyStages, sideBySide
                ? new LinearLayout.LayoutParams(0, -2, 1) : new LinearLayout.LayoutParams(-1, -2));
        latencyBar.setVisibility(latencyMode("latencyDisplay") == 0 ? View.GONE : View.VISIBLE);
        page.addView(latencyBar);
        nextOverlayUpdate = 0;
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

    void render(boolean connected, boolean ready, String host, String network, String physical, String features, String controllerPrerequisite, OtgReadiness otg,
            PlaybackSession.Permission permission) {
        if (connected && battery != null && android.os.SystemClock.elapsedRealtime() >= nextBatteryRead) {
            nextBatteryRead = android.os.SystemClock.elapsedRealtime() + 30000;
            BatteryManager power = (BatteryManager)activity.getSystemService(Context.BATTERY_SERVICE);
            int percent = power == null ? -1 : power.getIntProperty(BatteryManager.BATTERY_PROPERTY_CAPACITY);
            setText(battery, percent >= 0 && percent <= 100 ? "Battery " + percent + "%" : "");
        }
        if (connected && controllerStatus != null) {
            updateOverlay();
            setText(controllerStatus, features);
        }
        if (!connected && connection != null) {
            setText(guidance, ready ? "Ready to play on your PC" :
                    !StreamingService.running ? "Choose a PC on your local network" :
                    !StreamingService.authenticated ? "Check the connection on your PC" :
                    !activity.reports().standalone ? "PC connected" :
                    permission == PlaybackSession.Permission.NONE ? "Attach your USB controller" :
                    permission != PlaybackSession.Permission.GRANTED ? "Allow USB access on this phone" :
                    "Check controller readiness");
            setText(pcIdentity, host);
            setText(connection, network);
            connection.setVisibility(network.isEmpty() ? View.GONE : View.VISIBLE);
            setText(physicalIdentity, physical);
            readiness.setVisibility(features.isEmpty() ? View.GONE : View.VISIBLE);
            setText(readiness, features);
            grantUsb.setVisibility(permission == PlaybackSession.Permission.REQUIRED ||
                    permission == PlaybackSession.Permission.DENIED ? View.VISIBLE : View.GONE);
            boolean missingUsb = permission == PlaybackSession.Permission.NONE;
            setText(otgStatus, otg.label);
            otgStatus.setVisibility(missingUsb && otg == OtgReadiness.DISABLED ? View.VISIBLE : View.GONE);
            usbSetup.setVisibility(missingUsb && otg.action != null ? View.VISIBLE : View.GONE);
            if (otg.action != null) setText(usbSetup, otg.action);
            boolean library = activity.hasIntegratedLibrary();
            boolean canPrepare = StreamingService.authenticated && activity.reports().standalone;
            controllerMode.setEnabled(canPrepare);
            UiIcon.Kind controllerIndicator = ready ? UiIcon.Kind.CHEVRON :
                    canPrepare ? UiIcon.Kind.WAIT : UiIcon.Kind.LOCK;
            if (controllerArrow.getTag() != controllerIndicator) {
                controllerArrow.setTag(controllerIndicator);
                controllerArrow.setImageDrawable(new UiIcon(controllerIndicator, secondary, dp(18)));
                controllerIcon.setImageDrawable(new UiIcon(UiIcon.Kind.CONTROLLER, ready ? accent : secondary, dp(24)));
            }
            streamingMode.setEnabled(library);
            setText(controllerRequirement, ready ? "Ready" : controllerPrerequisite);
            controllerRequirement.setTextColor(ready ? (dark ? 0xffa3d6bb : 0xff225b40) : secondary);
            streamingArrow.setVisibility(library ? View.VISIBLE : View.INVISIBLE);
            streamingRequirement.setContentDescription(library ? "Experimental. Emulator tested. Physical verification pending." : null);
            setText(streamingRequirement, library ? "Experimental · Emulator tested" :
                    "Requires the Artemis preview.");
            start.setVisibility(!StreamingService.running ? View.VISIBLE : View.GONE);
            dashboardDisconnect.setVisibility(StreamingService.running ? View.VISIBLE : View.GONE);

        }
    }

    private long nextOverlayUpdate;
    private void updateOverlay() {
        if (latencyBar == null || latencyBar.getVisibility() != View.VISIBLE) return;
        long now = android.os.SystemClock.uptimeMillis();
        if (now < nextOverlayUpdate) return;
        nextOverlayUpdate = now + 750;
        boolean detailed = latencyMode("latencyDisplay") == 2;
        String timings = LiveLatency.INSTANCE.headlines(detailed);
        int firstBreak = timings.indexOf('\n');
        int stageBreak = firstBreak < 0 ? -1 : timings.indexOf('\n', firstBreak + 1);
        setText(latencyOverlay, detailed && stageBreak >= 0 ? timings.substring(0, stageBreak) :
                timings.replace("\n", "  ·  "));
        setText(latencyStages, detailed && stageBreak >= 0 ? timings.substring(stageBreak + 1) : "");
        latencyStages.setVisibility(detailed && stageBreak >= 0 ? View.VISIBLE : View.GONE);
        latencyOverlay.setTextSize(detailed && wide() ? 12 : 14);
        latencyStages.setTextSize(12);
        latencyOverlay.setPadding(0, 0, dp(6), dp(4));
        latencyStages.setPadding(0, 0, 0, dp(4));
    }

    private static void setText(TextView view, String value) {
        if (!android.text.TextUtils.equals(view.getText(), value)) view.setText(value);
    }

    private boolean wide() {
        Configuration configuration = ui.getResources().getConfiguration();
        return configuration.screenWidthDp >= (configuration.fontScale > 1.2f ? 720 : 660);
    }

    private TextView heading(String title) {
        TextView view = text(title, 19, true);
        view.setAccessibilityHeading(true);
        return view;
    }

    private void settings() {
        showDialog(new AlertDialog.Builder(dialogContext()).setTitle("Settings").setItems(
                new String[]{"Appearance", "Motion", "Haptics", "Game audio", "Connections", "Controller", "Latency overlay", "Wireless latency", "Streaming preview"}, (dialog, choice) -> {
                    switch (choice) {
                        case 0: appearance(); break;
                        case 1: motion(); break;
                        case 2: haptics(); break;
                        case 3: audio(); break;
                        case 4: activity.connectionSettings(); break;
                        case 5: controller(); break;
                        case 6: chooseLatencyMode("latencyDisplay", () -> {
                            if (latencyBar != null)
                                latencyBar.setVisibility(latencyMode("latencyDisplay") == 0 ? View.GONE : View.VISIBLE);
                            activity.refreshMotion();
                            nextOverlayUpdate = 0;
                            updateOverlay();
                        }); break;
                        case 7: latency(); break;
                        case 8: showDialog(new AlertDialog.Builder(dialogContext())
                                .setTitle("Game Streaming preview")
                                .setMessage("Artemis streaming is experimental. The integrated launch and session controls were tested in an emulator. Physical controller and haptic output verification is pending.")
                                .setPositiveButton("Done", null)); break;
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

    int latencyMode(String key) {
        int previous = key.equals("latencyDisplay") && prefs.getBoolean("latencyOverlay", false) ? 1 : 0;
        return prefs.getInt(key, previous);
    }

    void chooseLatencyMode(String key, Runnable apply) {
        showDialog(new AlertDialog.Builder(dialogContext()).setTitle("HapticBridge latency overlay")
                .setSingleChoiceItems(new String[]{"Off", "Compact", "Detailed"}, latencyMode(key), (dialog, choice) -> {
                    prefs.edit().putInt(key, choice).apply();
                    dialog.dismiss();
                    apply.run();
                }).setNegativeButton("Cancel", null));
    }

    void haptics() {
        LinearLayout content = settingsContent();
        Configuration config = ui.getResources().getConfiguration();
        boolean twoColumn = config.orientation == Configuration.ORIENTATION_LANDSCAPE &&
                config.screenWidthDp >= 650 && config.fontScale <= 1.2f;
        LinearLayout primary = content;
        LinearLayout adjustments = content;
        if (twoColumn) {
            LinearLayout settings = row();
            primary = column();
            adjustments = column();
            LinearLayout.LayoutParams first = new LinearLayout.LayoutParams(0, -2, 1);
            first.setMarginEnd(dp(16));
            settings.addView(primary, first);
            settings.addView(adjustments, new LinearLayout.LayoutParams(0, -2, 1));
            content.addView(settings);
        }
        primary.addView(heading("Playback renderer"));
        String renderer = activity == null ? StreamingService.FIRMWARE_NATIVE : activity.currentRenderer();
        primary.addView(text(renderer, 16, true));
        primary.addView(subtitle("Direct stereo game-authored haptics."));
        addSection(primary, heading("Strength"), 12);
        SeekBar master = slider(primary, "Digital strength", "strength", 100, value -> {
            if (activity != null) activity.setStrength(value);
            else StreamingService.updateStrength(value);
        });
        primary.addView(subtitle("100% is unity digital gain."));

        addSection(adjustments, heading("Grip balance"), 12);
        SeekBar left = slider(adjustments, "Left grip", "left", 100, value -> applyGripBalance());
        SeekBar right = slider(adjustments, "Right grip", "right", 100, value -> applyGripBalance());
        adjustments.addView(button("Reset grip balance", () -> {
            prefs.edit().putInt("left", 100).putInt("right", 100).apply();
            left.setProgress(100);
            right.setProgress(100);
            applyGripBalance();
        }, false));

        addSection(adjustments, heading("Digital presets"), 12);
        adjustments.addView(subtitle("Save strength and both grip levels. Firmware settings stay unchanged."));
        LinearLayout slots = row();
        for (String name : new String[]{"A", "B", "C"}) {
            Button slot = button(name, () -> preset(name, master, left, right), false);
            slot.setContentDescription("Digital preset " + name);
            LinearLayout.LayoutParams layout = new LinearLayout.LayoutParams(0, -2, 1);
            layout.setMargins(dp(2), dp(4), dp(2), 0);
            slots.addView(slot, layout);
        }
        adjustments.addView(slots);

        addSection(adjustments, heading("Profile E controller sensitivity"), 12);
        adjustments.addView(subtitle("Both grips · applies on next session or local playback."));
        android.widget.Spinner sensitivity = picker("Controller sensitivity", new String[]{"Low", "Medium", "High"});
        sensitivity.setSelection(StreamingService.nativeSensitivity(ui).ordinal());
        sensitivity.setOnItemSelectedListener(new android.widget.AdapterView.OnItemSelectedListener() {
            @Override public void onItemSelected(android.widget.AdapterView<?> parent, View view, int position, long id) {
                prefs.edit().putInt("nativeSensitivity", position).apply();
            }
            @Override public void onNothingSelected(android.widget.AdapterView<?> parent) { }
        });
        adjustments.addView(sensitivity);

        LinearLayout advanced = column();
        advanced.setVisibility(View.GONE);
        Button disclosure = button("Advanced ▸", null, false);
        disclosure.setOnClickListener(view -> {
            boolean open = advanced.getVisibility() != View.VISIBLE;
            advanced.setVisibility(open ? View.VISIBLE : View.GONE);
            disclosure.setText(open ? "Advanced ▾" : "Advanced ▸");
        });
        addSection(content, disclosure, 12);
        content.addView(advanced);
        advanced.addView(subtitle("Independent firmware master request: " + StreamingService.DEFAULT_NATIVE_MASTER +
                ". Matched 66 / 33 is available for local waveform comparisons."));
        toggle(advanced, "Use Android media volume for Profile E firmware master", "linkNativeMasterToMedia", false, () -> { });
        advanced.addView(subtitle("Compatibility mode samples media volume at wireless session start or local playback start."));
        if (activity != null) {
            advanced.addView(button("Export haptic diagnostics", activity::exportHapticTrace, false));
            advanced.addView(button("Open Diagnostics", activity::showDiagnostics, false));
        }
        showSettingsPanel("Haptics", content);
    }

    private void preset(String name, SeekBar master, SeekBar left, SeekBar right) {
        String key = "digitalPreset" + name;
        int saved = prefs.getInt(key, -1);
        int strength = saved >> 16, l = (saved >> 8) & 255, r = saved & 255;
        boolean valid = saved >= 0 && strength <= 100 && l <= 100 && r <= 100;
        String current = levels(master.getProgress(), left.getProgress(), right.getProgress());
        AlertDialog.Builder dialog = new AlertDialog.Builder(dialogContext()).setTitle("Preset " + name)
                .setMessage((valid ? "Saved   " + levels(strength, l, r) : "Empty") + "\nCurrent   " + current)
                .setNegativeButton("Cancel", null)
                .setNeutralButton(valid ? "Overwrite" : "Save", (d, which) -> {
                    int value = master.getProgress() << 16 | left.getProgress() << 8 | right.getProgress();
                    prefs.edit().putInt(key, value).apply();
                    android.widget.Toast.makeText(ui, "Preset " + name + " saved", android.widget.Toast.LENGTH_SHORT).show();
                });
        if (valid) dialog.setPositiveButton("Apply", (d, which) -> {
            prefs.edit().putInt("strength", strength).putInt("left", l).putInt("right", r).apply();
            master.setProgress(strength);
            left.setProgress(l);
            right.setProgress(r);
            applyGripBalance();
            if (activity != null) activity.setStrength(strength);
            else StreamingService.updateStrength(strength);
        });
        showDialog(dialog);
    }

    private static String levels(int strength, int left, int right) {
        return strength + "%   ·   L " + left + "%   R " + right + "%";
    }

    private void applyGripBalance() {
        StreamingService.updateGrips(prefs.getInt("left", 100), prefs.getInt("right", 100));
    }

    private void showSettingsPanel(String title, LinearLayout content) {
        ScrollView scroll = new ScrollView(dialogContext());
        scroll.addView(content);
        showDialog(new AlertDialog.Builder(dialogContext()).setTitle(title).setView(scroll)
                .setPositiveButton("Done", null));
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
        content.addView(heading("Standalone listening audio"));
        content.addView(subtitle(ListeningAudio.playbackStatus()));
        LinearLayout volume = column();
        TextView volumeHelp = subtitle("Set the volume to use when standalone listening is enabled.");
        Runnable updateVolumePresentation = () -> {
            volume.setAlpha(ListeningAudio.enabled ? 1f : .72f);
            volumeHelp.setVisibility(ListeningAudio.enabled ? View.GONE : View.VISIBLE);
        };
        toggle(content, "Play PC audio on phone", "audio", false, () -> {
            ListeningAudio.enabled = prefs.getBoolean("audio", false);
            updateVolumePresentation.run();
        });
        slider(volume, "Standalone listening volume", "volume", 70, value -> ListeningAudio.volume = value);
        content.addView(volume);
        content.addView(volumeHelp);
        updateVolumePresentation.run();
        addSection(content, heading("Artemis game audio"), 12);
        content.addView(subtitle("Streaming audio uses Artemis settings and Android media volume."));
        addSection(content, heading("Android media volume"), 12);
        content.addView(subtitle("Use your phone’s volume buttons to adjust the audio you hear."));
        showSettingsPanel("Audio", content);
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

    private SeekBar slider(LinearLayout parent, String label, String key, int fallback, java.util.function.IntConsumer apply) {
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
        return bar;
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
        return new ContextThemeWrapper(ui, dark ? android.R.style.Theme_Material_Dialog_Alert :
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
        if (view instanceof SeekBar) {
            SeekBar slider = (SeekBar)view;
            android.content.res.ColorStateList tint = buttonColors(accent);
            slider.setProgressTintList(tint);
            slider.setThumbTintList(tint);
            slider.setMinimumHeight(dp(48));
        }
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
                    new int[][]{new int[]{-android.R.attr.state_enabled},
                            new int[]{android.R.attr.state_selected}, new int[]{}},
                    new int[]{background, dark ? 0xff493966 : 0xffe4d8f9, surface}));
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
                (ui.getResources().getConfiguration().uiMode & Configuration.UI_MODE_NIGHT_MASK) == Configuration.UI_MODE_NIGHT_YES);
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
        card.setBackground(shape(surface, surface, 6));
        return card;
    }

    private LinearLayout settingsContent() {
        LinearLayout block = column();
        block.setPadding(dp(16), dp(16), dp(16), dp(16));
        return block;
    }

    private LinearLayout column() {
        LinearLayout view = new LinearLayout(ui);
        view.setOrientation(LinearLayout.VERTICAL);
        return view;
    }

    private LinearLayout row() { return new LinearLayout(ui); }

    private TextView text(String value, int size, boolean medium) {
        TextView view = new TextView(ui);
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
        Button button = new Button(ui);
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

    private int dp(int value) { return Math.round(ui.getResources().getDisplayMetrics().density * value); }
}
