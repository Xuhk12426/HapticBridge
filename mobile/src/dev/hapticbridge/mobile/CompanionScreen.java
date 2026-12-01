package dev.hapticbridge.mobile;

import android.app.AlertDialog;
import android.content.Context;
import android.content.SharedPreferences;
import android.content.res.Configuration;
import android.graphics.Typeface;
import android.graphics.drawable.Drawable;
import android.graphics.drawable.GradientDrawable;
import android.os.BatteryManager;
import android.view.ContextThemeWrapper;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.widget.Button;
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
    private Button start, grantUsb, usbSetup;
    private boolean dark;
    private int background, surface, border, ink, secondary, accent;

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
        page.setPadding(dp(25), dp(12), dp(25), dp(14));
        scroll.addView(page);
        LinearLayout header = row();
        header.setGravity(Gravity.CENTER_VERTICAL);
        ImageView logo = new ImageView(activity);
        try (java.io.InputStream stream = activity.getAssets().open("logo.png")) {
            logo.setImageDrawable(Drawable.createFromStream(stream, null));
        } catch (IOException ignored) { }
        header.addView(logo, new LinearLayout.LayoutParams(dp(42), dp(42)));
        LinearLayout brand = column();
        brand.setPadding(dp(10), 0, 0, 0);
        brand.addView(text("HapticBridge", 25, true));
        brand.addView(subtitle("MOBILE  /  2.2.6"));
        header.addView(brand, new LinearLayout.LayoutParams(0, -2, 1));
        battery = subtitle("");
        header.addView(battery);
        header.addView(button("Settings", this::settings, false));
        page.addView(header);

        LinearLayout panels = row();
        panels.setPadding(0, dp(12), 0, 0);
        LinearLayout network = card();
        network.addView(text("PC connection", 23, true));
        connection = subtitle("");
        network.addView(connection);
        start = button("Connect", activity::chooseHost, true);
        network.addView(start);
        LinearLayout actions = row();
        actions.addView(button("Scan network", activity::scanHosts, false));

        network.addView(actions);
        panels.addView(network, new LinearLayout.LayoutParams(0, -1, 1.1f));

        LinearLayout device = card();
        device.addView(text("Controller readiness", 23, true));
        readiness = subtitle("");
        device.addView(readiness);
        otgStatus = subtitle("");
        device.addView(otgStatus);
        LinearLayout extras = row();
        grantUsb = button("Grant USB access", activity::grantController, false);
        usbSetup = button("USB setup", activity::openUsbSetup, false);
        extras.addView(grantUsb);
        extras.addView(usbSetup);
        extras.addView(button("Diagnostics", activity::showDiagnostics, false));
        device.addView(extras);
        LinearLayout.LayoutParams deviceLayout = new LinearLayout.LayoutParams(0, -1, 1);
        deviceLayout.leftMargin = dp(12);
        panels.addView(device, deviceLayout);
        page.addView(panels, new LinearLayout.LayoutParams(-1, -2));
        return scroll;
    }

    View connected() {
        palette(true);
        LinearLayout page = column();
        page.setBackgroundColor(background);
        page.setPadding(dp(16), dp(8), dp(16), dp(10));
        LinearLayout header = row();
        header.setGravity(Gravity.CENTER_VERTICAL);
        controllerStatus = subtitle("");
        header.addView(controllerStatus, new LinearLayout.LayoutParams(0, -2, 1));
        battery = subtitle("");
        header.addView(battery);
        header.addView(button("Settings", this::settings, false));
        header.addView(button("Disconnect", activity::disconnectCompanion, false));
        page.addView(header);
        LinearLayout controls = row();
        controls.setGravity(Gravity.CENTER_VERTICAL);
        LinearLayout left = column();
        left.addView(padButton("Create", 0x1000, false));
        left.addView(padButton("PS", 1, true));
        controls.addView(left, new LinearLayout.LayoutParams(dp(98), -2));
        View touch = new View(activity);
        touch.setContentDescription("DualSense touchpad");
        touch.setBackground(new android.graphics.drawable.RippleDrawable(
                android.content.res.ColorStateList.valueOf(dark ? 0x26ffffff : 0x19000000),
                shape(surface, border, 20), null));
        touch.setOnTouchListener(new ControllerTouchpad(touch, activity.reports(), prefs.getBoolean("tapClick", false)));
        LinearLayout.LayoutParams pad = new LinearLayout.LayoutParams(0, -1, 1);
        pad.setMargins(dp(12), dp(3), dp(12), 0);
        controls.addView(touch, pad);
        LinearLayout right = column();
        if (prefs.getBoolean("virtualOptions", false)) right.addView(padButton("Options", 0x2000, false));
        right.addView(padButton("Touchpad click", 2, true));
        controls.addView(right, new LinearLayout.LayoutParams(dp(116), -2));
        page.addView(controls, new LinearLayout.LayoutParams(-1, 0, 1));
        return page;
    }

    void render(boolean connected, String network, String features, OtgReadiness otg,
            PlaybackSession.Permission permission) {
        BatteryManager power = (BatteryManager)activity.getSystemService(Context.BATTERY_SERVICE);
        int percent = power == null ? -1 : power.getIntProperty(BatteryManager.BATTERY_PROPERTY_CAPACITY);
        if (battery != null) battery.setText(percent >= 0 && percent <= 100 ? "Phone " + percent + "%" : "");
        if (connected && controllerStatus != null)
            controllerStatus.setText(StreamingService.status.startsWith("Streaming") ? "DualSense connected  ·  Haptics active" :
                    "DualSense connected  ·  " + StreamingService.status);
        if (!connected && connection != null) {
            connection.setText(network);
            readiness.setText(features);
            grantUsb.setVisibility(permission == PlaybackSession.Permission.REQUIRED ||
                    permission == PlaybackSession.Permission.DENIED ? View.VISIBLE : View.GONE);
            otgStatus.setText(otg.label);
            otgStatus.setTextColor(otg == OtgReadiness.ENABLED ? accent : secondary);
            usbSetup.setVisibility(otg.action == null ? View.GONE : View.VISIBLE);
            if (otg.action != null) usbSetup.setText(otg.action);
            start.setText(StreamingService.running ? "Disconnect" : "Connect");
            start.setOnClickListener(view -> {
                if (StreamingService.running) activity.disconnectCompanion();
                else activity.chooseHost();
            });
        }
    }

    private void settings() {
        new AlertDialog.Builder(dialogContext()).setTitle("Settings").setItems(
                new String[]{"Appearance", "Motion", "Haptics", "Game audio", "Connections", "Controller"}, (dialog, choice) -> {
                    switch (choice) {
                        case 0: appearance(); break;
                        case 1: motion(); break;
                        case 2: haptics(); break;
                        case 3: audio(); break;
                        case 4: activity.connectionSettings(); break;
                        case 5: controller(); break;
                        default: break;
                    }
                }).show();
    }

    private void controller() {
        LinearLayout content = settingsContent();
        content.addView(subtitle(activity.reports().companionReady ? "Standalone DualSense active" :
                "Connect to a Windows standalone listener to enable the touchpad"));
        toggle(content, "Tap touchpad to click", "tapClick", false, () -> { });
        toggle(content, "Show virtual Options button", "virtualOptions", false, () -> { });
        new AlertDialog.Builder(dialogContext()).setTitle("Controller").setView(content)
                .setPositiveButton("Done", null).setOnDismissListener(dialog -> activity.rebuildCompanion()).show();
    }

    private void appearance() {
        new AlertDialog.Builder(dialogContext()).setTitle("Appearance").setItems(
                new String[]{"System", "Light", "Dark", "Accent color", "Toggle black touchpad screen", "Touchpad brightness"}, (dialog, choice) -> {
                    if (choice < 3) prefs.edit().putInt("appearance", choice).apply();
                    if (choice == 4) prefs.edit().putBoolean("black", !prefs.getBoolean("black", false)).apply();
                    if (choice == 3) {
                        new AlertDialog.Builder(dialogContext()).setTitle("Accent color")
                                .setSingleChoiceItems(ACCENTS, prefs.getInt("accent", 0), (colors, selected) -> {
                                    prefs.edit().putInt("accent", selected).apply();
                                    colors.dismiss();
                                    activity.rebuildCompanion();
                                }).show();
                    } else if (choice == 5) {
                        LinearLayout content = settingsContent();
                        slider(content, "Brightness", "brightness", 100, value -> activity.updateBrightness());
                        new AlertDialog.Builder(dialogContext()).setTitle("Touchpad brightness").setView(content)
                                .setPositiveButton("Done", null).show();
                    } else activity.rebuildCompanion();
                }).show();
    }

    private void motion() {
        LinearLayout content = settingsContent();
        android.widget.Switch gyro = toggle(content, activity.motion.hasGyroscope() ? "Gyroscope" : "Gyroscope unavailable",
                "gyro", true, activity::refreshMotion);
        gyro.setEnabled(activity.motion.hasGyroscope());
        android.widget.Switch accel = toggle(content, activity.motion.hasAccelerometer() ? "Accelerometer" : "Accelerometer unavailable",
                "accel", true, activity::refreshMotion);
        accel.setEnabled(activity.motion.hasAccelerometer());
        content.addView(button("Zero gyroscope for current session", () -> activity.requestGyroZero(), false));
        new AlertDialog.Builder(dialogContext()).setTitle("Motion").setView(content).setPositiveButton("Done", null).show();
    }

    private void haptics() {
        LinearLayout content = settingsContent();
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
        content.addView(button("Grip tests and waveform replay", activity::showDiagnostics, false));
        new AlertDialog.Builder(dialogContext()).setTitle("Haptics").setView(content).setPositiveButton("Done", null).show();
    }

    private void audio() {
        LinearLayout content = settingsContent();
        content.addView(subtitle(ListeningAudio.playbackStatus()));
        toggle(content, "Play PC audio on phone", "audio", false, () -> ListeningAudio.enabled = prefs.getBoolean("audio", false));
        slider(content, "Listening volume", "volume", 70, value -> ListeningAudio.volume = value);
        new AlertDialog.Builder(dialogContext()).setTitle("Game audio").setView(content).setPositiveButton("Done", null).show();
    }

    private android.widget.Switch toggle(LinearLayout parent, String label, String key, boolean fallback, Runnable apply) {
        android.widget.Switch widget = new android.widget.Switch(dialogContext());
        widget.setText(label);
        widget.setTextColor(ink);
        widget.setMinHeight(dp(48));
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
        SeekBar bar = new SeekBar(dialogContext());
        bar.setMax(100);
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
            activity.reports().panelButton(mask, special, true);
            activity.getWindow().getDecorView().postDelayed(() -> activity.reports().panelButton(mask, special, false), 60);
        }, false);
        button.setOnTouchListener((target, event) -> {
            int action = event.getActionMasked();
            if (action == MotionEvent.ACTION_DOWN) {
                target.setPressed(true);
                activity.reports().panelButton(mask, special, true);
            }
            if (action == MotionEvent.ACTION_UP || action == MotionEvent.ACTION_CANCEL) {
                target.setPressed(false);
                activity.reports().panelButton(mask, special, false);
            }
            return true;
        });
        return button;
    }

    Context dialogContext() {
        return new ContextThemeWrapper(activity, dark ? android.R.style.Theme_Material_Dialog_Alert :
                android.R.style.Theme_Material_Light_Dialog_Alert);
    }

    void styleDiagnostics(View view) {
        palette(false);
        view.setBackgroundColor(background);
        paintDiagnostics(view);
    }

    private void paintDiagnostics(View view) {
        if (view instanceof Button && !(view instanceof android.widget.CompoundButton)) {
            Button button = (Button)view;
            button.setAllCaps(false);
            button.setTextColor(accent);
            button.setBackgroundTintList(android.content.res.ColorStateList.valueOf(surface));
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
        card.setBackground(shape(surface, border, 18));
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
        button.setTextColor(primary ? (dark ? 0xff1a1721 : 0xffffffff) : accent);
        button.setMinimumHeight(dp(48));
        button.setMinWidth(0);
        button.setPadding(dp(12), 0, dp(12), 0);
        button.setBackground(new android.graphics.drawable.RippleDrawable(
                android.content.res.ColorStateList.valueOf(dark ? 0x33ffffff : 0x22000000),
                shape(primary ? accent : surface, primary ? accent : border, 12), null));
        LinearLayout.LayoutParams layout = new LinearLayout.LayoutParams(-2, -2);
        layout.setMargins(dp(3), dp(3), dp(3), dp(3));
        button.setLayoutParams(layout);
        button.setOnClickListener(view -> click.run());
        return button;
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
