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

final class CompanionScreen {
    private static final String[] ACCENTS = {"Violet", "Blue", "Green", "Red", "Orange", "Graphite", "Lagoon"};
    private static final int[] DARK_ACCENTS = {0xffcbb8ff, 0xff9dc7ff, 0xffa3d6bb, 0xffffb4b5, 0xffffc18c, 0xffc9cbd2, 0xff5beaca};
    private static final int[] LIGHT_ACCENTS = {0xff543684, 0xff194d85, 0xff225b40, 0xff862d37, 0xff793d14, 0xff424655, 0xff006c61};
    private final MainActivity activity;
    private final android.app.Activity ui;
    final SharedPreferences prefs;
    private TextView pcIdentity, connection, physicalIdentity, readiness, otgStatus, battery, controllerStatus;
    private ImageView controllerIcon, controllerArrow, streamingArrow;
    private Button start, dashboardDisconnect, grantUsb, usbSetup;
    private boolean dark;
    private int background, surface, border, ink, secondary, accent;

    private LinearLayout controllerMode;
    private TextView controllerRequirement, streamingRequirement;
    private TextView latencyOverlay, latencyStages;
    private LinearLayout latencyBar;
    private TouchFeedbackView padVisual;

    CompanionScreen(android.app.Activity ui) {
        this.ui = ui;
        activity = ui instanceof MainActivity ? (MainActivity)ui : null;
        prefs = ui.getSharedPreferences("appearance_and_features", Context.MODE_PRIVATE);
        // The obsolete local picker was transient. Drop its comparison override only.
        if (prefs.contains("matchLocalIntensity")) prefs.edit().remove("matchLocalIntensity").apply();
        palette(false);
    }

    private int workspace;
    private TextView guidance, routeStatus, equipment;
    private GripMap map;
    private Button approval, revoke, reviewDevice;
    private long nextBatteryRead, nextDeviceScan;

    private TextView label(String value) {
        TextView view = text(value.toUpperCase(java.util.Locale.ROOT), 11, true);
        view.setLetterSpacing(.12f);
        view.setTextColor(accent);
        view.setPadding(0,dp(10),0,dp(7));
        return view;
    }

    private void selectWorkspace(int index, Button[] tabs, View[] screens, ScrollView scroll, boolean animate) {
        workspace = index;
        nextDeviceScan = 0;
        for (int i = 0; i < tabs.length; i++) {
            boolean active = index == i;
            tabs[i].setSelected(active);
            tabs[i].setTextColor(active ? accent : secondary);
            tabs[i].setBackground(shape(active ? surface : background, active ? border : background, 9));
            screens[i].animate().cancel();
            screens[i].setVisibility(active ? View.VISIBLE : View.GONE);
            screens[i].setAlpha(1);
            screens[i].setTranslationY(0);
        }
        scroll.scrollTo(0,0);
        if (animate && android.animation.ValueAnimator.areAnimatorsEnabled()) {
            View target = screens[index];
            target.setTranslationY(dp(5));
            target.setAlpha(.55f);
            target.animate().alpha(1).translationY(0).setDuration(145).start();
        }
    }

    View dashboard() {
        palette(false);
        Configuration config = ui.getResources().getConfiguration();
        boolean landscape = wide() && config.orientation == Configuration.ORIENTATION_LANDSCAPE;
        boolean inline = landscape && config.fontScale <= 1.2f;
        LinearLayout root = column();
        root.setBackgroundColor(background);
        root.setPadding(dp(16),dp(6),dp(16),0);
        LinearLayout header = row();
        header.setGravity(Gravity.CENTER_VERTICAL);
        addIcon(header,UiIcon.Kind.WAVE,accent,30);
        TextView title = text("HapticBridge",21,true);
        title.setLetterSpacing(-.035f);
        title.setAccessibilityHeading(true);
        header.addView(title,new LinearLayout.LayoutParams(0,-2,1));
        root.addView(header);
        ScrollView scroll = new ScrollView(activity);
        scroll.setVerticalScrollBarEnabled(false);
        LinearLayout page = column();
        page.setPadding(0,dp(8),0,dp(22));
        scroll.addView(page);
        LinearLayout session = column(), studio = column(), devices = column();
        View[] screens = {session,studio,devices};
        for (View screen : screens) page.addView(screen);
        Button[] tabs = new Button[3];
        LinearLayout nav = row();
        String[] titles = {"Play","Studio","Devices"};
        for (int i=0;i<tabs.length;i++) {
            final int at = i;
            tabs[i] = button(titles[i], () -> selectWorkspace(at,tabs,screens,scroll,true),false);
            tabs[i].setPadding(dp(2),0,dp(2),0);
            nav.addView(tabs[i],new LinearLayout.LayoutParams(0,-2,1));
        }
        if (inline) header.addView(nav,new LinearLayout.LayoutParams(dp(270),-2));
        header.addView(button("Settings",this::settings,false));
        if (!inline) root.addView(nav);
        root.addView(scroll,new LinearLayout.LayoutParams(-1,0,1));
        selectWorkspace(workspace,tabs,screens,scroll,false);

        LinearLayout deck = settingsContent();
        deck.setBackground(shape(0xff12212b,0xff304451,16));
        routeStatus = label("");
        routeStatus.setTextColor(0xff5beaca);
        deck.addView(routeStatus);
        guidance = text("",19,true);
        guidance.setTextColor(0xfff1f8fa);
        guidance.setAccessibilityHeading(true);
        guidance.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        deck.addView(guidance);
        map = new GripMap(ui,0xff5beaca);
        map.setOnClickListener(v -> selectWorkspace(2,tabs,screens,scroll,true));
        deck.addView(map,new LinearLayout.LayoutParams(-1,dp(landscape ? 86 : 112)));
        LinearLayout pc = row();
        pc.setGravity(Gravity.CENTER_VERTICAL);
        LinearLayout copy = column();
        pcIdentity = text("",15,true);
        pcIdentity.setTextColor(0xffeff8ff);
        copy.addView(pcIdentity);
        connection = statusText();
        connection.setTextColor(0xffadc3ce);
        connection.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        copy.addView(connection);
        pc.addView(copy,new LinearLayout.LayoutParams(0,-2,1));
        deck.addView(pc);
        start = button("Connect",activity::chooseHost,true);
        start.setTextColor(0xff06241e);
        start.setBackground(shape(0xff5beaca,0xff5beaca,9));
        dashboardDisconnect = button("Disconnect",activity::disconnectCompanion,false);
        connectionActions(deck,pc,start,dashboardDisconnect);

        LinearLayout modes = column();
        addPair(session,deck,modes,landscape);
        modes.addView(label("Controller"));
        LinearLayout physical = statusRow(modes,UiIcon.Kind.USB);
        LinearLayout details = column();
        physicalIdentity = text("",16,true);
        details.addView(physicalIdentity);
        readiness = statusText();
        details.addView(readiness);
        otgStatus = statusText();
        details.addView(otgStatus);
        physical.addView(details,new LinearLayout.LayoutParams(0,-2,1));
        grantUsb = button("Grant USB",activity::grantController,false);
        usbSetup = button("USB setup",activity::openUsbSetup,false);
        connectionActions(modes,physical,grantUsb,usbSetup);
        reviewDevice = button("Review Sensa HD in Devices", () -> selectWorkspace(2,tabs,screens,scroll,true),false);
        reviewDevice.setVisibility(View.GONE);
        modes.addView(reviewDevice);
        modes.addView(label("Choose a display"));
        controllerRequirement = subtitle("");
        controllerMode = modeCard(modes,UiIcon.Kind.CONTROLLER,"PC display",
                "Use your phone as a touchpad.",controllerRequirement,activity::returnToController);
        streamingRequirement = subtitle("");
        modeCard(modes,UiIcon.Kind.STREAMING,"Stream to phone",
                "Open the Artemis game library.",streamingRequirement,() -> {
                    if (activity.hasIntegratedLibrary()) activity.openIntegratedLibrary();
                    else option(8);
                });

        LinearLayout tune = column(), lab = column();
        addPair(studio,tune,lab,landscape);
        tune.addView(label("Playback"));
        modeCard(tune,UiIcon.Kind.WAVE,"Haptic mixer","Strength, grip balance and presets",null,this::haptics);
        modeCard(tune,UiIcon.Kind.AUDIO,"Listening","PC audio and streaming volume",null,this::audio);
        modeCard(tune,UiIcon.Kind.USB,"Local playback","Try a cue or import a WAV file",null,() -> activity.openLab(1));
        lab.addView(label("Diagnostics"));
        modeCard(lab,UiIcon.Kind.CONTROLLER,"Input monitor","Buttons, sticks and touch contacts",null,() -> activity.openLab(0));
        modeCard(lab,UiIcon.Kind.STREAMING,"Motion","Calibrate and inspect sensors",null,() -> activity.openLab(2));
        modeCard(lab,UiIcon.Kind.PC,"Wireless latency","Measure input and haptic timing",null,this::latency);
        modeCard(lab,UiIcon.Kind.WAVE,"Advanced tools","USB, waveform tools and reports",null,() -> activity.openLab(4));

        LinearLayout hardware = column(), network = column();
        addPair(devices,hardware,network,landscape);
        hardware.addView(label("USB device"));
        equipment = text("",16,true);
        equipment.setLineSpacing(dp(3),1);
        hardware.addView(equipment);
        approval = button("Review Sensa HD options",activity::confirmSensa,false);
        approval.setVisibility(View.GONE);
        hardware.addView(approval);
        revoke = button("Return to default rendering",activity::disableSensa,false);
        revoke.setVisibility(View.GONE);
        hardware.addView(revoke);
        hardware.addView(subtitle("HyperSense Native starts automatically on Kishi V2 Pro."));
        hardware.addView(subtitle("On V2 Pro, select Profile G to compare reconstructed effects through its PCM output."));
        hardware.addView(subtitle("Profile G uses a custom capability-qualified USB provider. Official runtime integration is unavailable."));
        hardware.addView(subtitle("Approve a model-specific experimental route for each connected Sensa HD controller."));
        modeCard(hardware,UiIcon.Kind.CONTROLLER,"Check controller","Permissions and live input",null,() -> activity.openLab(0));
        network.addView(label("PC and streaming"));
        modeCard(network,UiIcon.Kind.PC,"Paired PCs","Manage saved hosts and reconnect",null,activity::connectionSettings);
        modeCard(network,UiIcon.Kind.STREAMING,"Streaming setup","Artemis availability and requirements",null,() -> option(8));
        modeCard(network,UiIcon.Kind.USB,"USB setup","Check phone USB host settings",null,activity::openUsbSetup);
        return root;
    }

    private void addPair(LinearLayout parent, View first, View second, boolean horizontal) {
        if (horizontal) {
            parent.setOrientation(LinearLayout.HORIZONTAL);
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
                shape(surface, surface, 10), null));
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
        GripMap progressMap = new GripMap(ui,accent);
        progressMap.setFocusable(false);
        progressMap.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        page.addView(progressMap, new LinearLayout.LayoutParams(-1, dp(78)));
        TextView message = text("Starting your session", 23, true);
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
        addIcon(header, UiIcon.Kind.WAVE,accent,22);
        controllerStatus = subtitle("");
        controllerStatus.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        header.addView(controllerStatus, sideBySide ? new LinearLayout.LayoutParams(0, -2, 1) :
                new LinearLayout.LayoutParams(-1, -2));
        nextBatteryRead = 0;
        battery = subtitle("");
        header.addView(battery);
        LinearLayout navigation = sideBySide ? header : row();
        navigation.addView(button("Settings", this::settings, false));
        navigation.addView(button("Home", activity::showDashboard, false));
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
        touch.setBackground(shape(dark ? 0xff12212b : 0xffe9f1f3, border, 12));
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
            boolean linked = StreamingService.authenticated;
            map.state(linked, permission == PlaybackSession.Permission.GRANTED, ready);
            setText(routeStatus, ready ? "READY" : linked ? "PC LINKED" :
                    StreamingService.running ? "CONNECTING" : "DUALSENSE WIRELESS");
            if (workspace != 1 && android.os.SystemClock.elapsedRealtime() >= nextDeviceScan) {
                nextDeviceScan = android.os.SystemClock.elapsedRealtime() + 1000;
                boolean approved = activity.sensaSelected() || activity.previewSelected();
                boolean candidate = activity.canReviewSensa();
                reviewDevice.setVisibility(activity.canReviewSensaHardware() && !approved ? View.VISIBLE : View.GONE);
                if (workspace == 2) {
                    setText(equipment, activity.deviceDetails());
                    approval.setVisibility(candidate ? View.VISIBLE : View.GONE);
                    approval.setText(activity.previewSelected() ? "Change preview constraints" :
                            candidate && !activity.sensaSelected() ? "Review rendering options" : "Review Sensa HD options");
                    approval.setEnabled(activity.canChangeSensa());
                    revoke.setVisibility(approved ? View.VISIBLE : View.GONE);
                    revoke.setEnabled(activity.canChangeSensa());
                }
            }
            setText(guidance, ready ? "Ready to play on your PC" :
                    !StreamingService.running ? "Connect to your PC" :
                    !StreamingService.authenticated ? "Check the connection on your PC" :
                    !activity.reports().standalone ? "PC connected" :
                    permission == PlaybackSession.Permission.NONE ? "Attach your USB controller" :
                    permission != PlaybackSession.Permission.GRANTED ? "Allow USB access on this phone" :
                    "Check controller readiness");
            setText(pcIdentity, linked ? host : "Local network");
            setText(connection, network);
            connection.setVisibility(network.isEmpty() ? View.GONE : View.VISIBLE);
            setText(physicalIdentity, reviewDevice.getVisibility() == View.VISIBLE ? "Sensa HD detected" : physical);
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

            setText(controllerRequirement, ready ? "Ready" : controllerPrerequisite);
            controllerRequirement.setTextColor(ready ? (dark ? 0xffa3d6bb : 0xff225b40) : secondary);
            streamingArrow.setVisibility(View.VISIBLE);
            streamingRequirement.setContentDescription(library ? "Experimental. Emulator tested. Physical verification pending." : null);
            setText(streamingRequirement, library ? "Experimental · Emulator tested" :
                    "View setup requirements");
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
        TextView view = text(title, 17, true);
        view.setAccessibilityHeading(true);
        return view;
    }

    private void settings() {
        LinearLayout list = settingsContent();
        String[] titles = {"Appearance","Motion","Haptic mixer","Listening","Paired PCs","Touchpad","Timing overlay","Wireless latency","Streaming setup"};
        int[] order = {4,8,5,1,2,3,6,7,0};
        AlertDialog[] sheet = new AlertDialog[1];
        for (int i=0; i<order.length; i++) {
            if (i==0 || i==2 || i==6) list.addView(label(i==0 ? "Connections" : i==2 ? "Controller and audio" : "Display and timing"));
            int index = order[i];
            Button item = button(titles[index], () -> { sheet[0].dismiss(); option(index); },false);
            item.setGravity(Gravity.START | Gravity.CENTER_VERTICAL);
            item.setCompoundDrawablesRelative(null,null,new UiIcon(UiIcon.Kind.CHEVRON,secondary,dp(17)),null);
            item.setTextColor(ink);
            list.addView(item,new LinearLayout.LayoutParams(-1,-2));
        }
        ScrollView scroll = new ScrollView(dialogContext());
        scroll.addView(list);
        sheet[0] = showDialog(new AlertDialog.Builder(dialogContext()).setTitle("Settings").setView(scroll)
                .setNegativeButton("Close",null));
    }

    private void option(int choice) {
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
            case 8:
                boolean installed = activity.hasIntegratedLibrary();
                AlertDialog.Builder guide = new AlertDialog.Builder(dialogContext())
                        .setTitle(installed ? "Stream to phone" : "Artemis preview required")
                        .setMessage((installed ? "" : "This build supports PC display. Install the integrated Artemis build for video.\n\n") +
                                "1. On Windows, open Remote Play and start Apollo.\n\n" +
                                "2. Join the same network and connect in Play.\n\n" +
                                "3. Open the Artemis library and select your PC. Enter its PIN in Apollo, then choose a game.\n\n" +
                                "Experimental. Physical haptic output during streaming is unverified.")
                        .setNegativeButton("Close", null);
                if (installed) guide.setPositiveButton("Open library", (d, w) -> activity.openIntegratedLibrary());
                showDialog(guide);
                break;
            default: break;
        }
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
                                .setSingleChoiceItems(ACCENTS, prefs.getInt("accent", 6), (colors, selected) -> {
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
        primary.addView(label("Selected renderer"));
        String renderer = activity == null ? StreamingService.FIRMWARE_NATIVE : activity.currentRenderer();
        primary.addView(text(renderer, 16, true));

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
            Button slot = button("", null, false);
            showPreset(slot, name);
            slot.setOnClickListener(v -> preset(slot, name, master, left, right));
            LinearLayout.LayoutParams layout = new LinearLayout.LayoutParams(0, -2, 1);
            layout.setMargins(dp(2), dp(4), dp(2), 0);
            slots.addView(slot, layout);
        }
        adjustments.addView(slots);

        addSection(adjustments, heading("HyperSense controller sensitivity"), 12);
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
                "."));
        toggle(advanced, "Use Android media volume for HyperSense firmware master", "linkNativeMasterToMedia", false, () -> { });
        advanced.addView(subtitle("Compatibility mode samples media volume at wireless session start or local playback start."));
        if (activity != null) {
            advanced.addView(button("Export haptic diagnostics", activity::exportHapticTrace, false));
            advanced.addView(button("Open Diagnostics", activity::showDiagnostics, false));
        }
        showSettingsPanel("Haptic mixer", content);
    }

    private void showPreset(Button slot, String name) {
        String key = "digitalPreset" + name;
        String title = prefs.getString(key + "Name", name);
        int saved = prefs.getInt(key, -1);
        slot.setText(title + "\n" + (saved < 0 ? "Empty" : (saved >> 16) + "%"));
        slot.setPadding(dp(3), dp(8), dp(3), dp(8));
        slot.setContentDescription("Preset " + title + (saved < 0 ? ", empty" :
                ", " + levels(saved >> 16, saved >> 8 & 255, saved & 255)));
    }

    private void preset(Button slot, String name, SeekBar master, SeekBar left, SeekBar right) {
        String key = "digitalPreset" + name;
        int saved = prefs.getInt(key, -1);
        int strength = saved >> 16, l = (saved >> 8) & 255, r = saved & 255;
        boolean valid = saved >= 0 && strength <= 100 && l <= 100 && r <= 100;
        String current = levels(master.getProgress(), left.getProgress(), right.getProgress());
        android.widget.EditText title = new android.widget.EditText(dialogContext());
        title.setHint("Name when saving");
        title.setSingleLine();
        title.setFilters(new android.text.InputFilter[]{new android.text.InputFilter.LengthFilter(12)});
        title.setText(prefs.getString(key + "Name", ""));
        title.setSelectAllOnFocus(true);
        AlertDialog.Builder dialog = new AlertDialog.Builder(dialogContext()).setTitle("Preset " + name)
                .setView(title)
                .setMessage((valid ? "Saved   " + levels(strength, l, r) : "Empty") + "\nCurrent   " + current)
                .setNegativeButton("Cancel", null)
                .setNeutralButton(valid ? "Overwrite" : "Save", (d, which) -> {
                    int value = master.getProgress() << 16 | left.getProgress() << 8 | right.getProgress();
                    String label = title.getText().toString().trim();
                    prefs.edit().putInt(key, value).putString(key + "Name", label.isEmpty() ? name : label).apply();
                    showPreset(slot, name);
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
        AlertDialog sheet = showDialog(new AlertDialog.Builder(dialogContext()).setTitle(title).setView(scroll)
                .setPositiveButton("Done", null));
        android.view.Window window = sheet.getWindow();
        window.setGravity(Gravity.BOTTOM);
        window.setLayout(Math.min(dp(740),ui.getResources().getDisplayMetrics().widthPixels), -2);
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
        dialog.getWindow().setBackgroundDrawable(shape(surface, border, 18));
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
            button.setLetterSpacing(0);
            button.setTextColor(buttonColors(accent));
            button.setStateListAnimator(null);
            button.setBackground(new android.graphics.drawable.RippleDrawable(
                    android.content.res.ColorStateList.valueOf(dark ? 0x33ffffff : 0x22000000),
                    shape(surface,border,8),null));
            button.setBackgroundTintList(new android.content.res.ColorStateList(
                    new int[][]{new int[]{-android.R.attr.state_enabled},
                            new int[]{android.R.attr.state_selected}, new int[]{}},
                    new int[]{background, dark ? 0xff214445 : 0xffd6f1eb, surface}));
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
        background = black ? 0xff000000 : dark ? 0xff091117 : 0xffeff4f5;
        surface = dark ? 0xff15232d : 0xffffffff;
        border = dark ? 0xff314651 : 0xffcedcde;
        ink = dark ? 0xffeff8fa : 0xff10232b;
        secondary = dark ? 0xffa9c0cb : 0xff49626c;
        accent = (dark ? DARK_ACCENTS : LIGHT_ACCENTS)[Math.max(0, Math.min(6, prefs.getInt("accent", 6)))];
    }

    private LinearLayout card() {
        LinearLayout card = settingsContent();
        card.setBackground(shape(surface, surface, 10));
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
        button.setLetterSpacing(0);
        button.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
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
