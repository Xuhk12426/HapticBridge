package dev.hapticbridge.mobile;

import android.app.Activity;
import android.content.Intent;
import android.hardware.input.InputManager;
import android.os.Handler;
import android.os.Looper;
import android.view.InputDevice;
import android.view.KeyEvent;
import android.view.MotionEvent;
import android.widget.Toast;
import android.widget.FrameLayout;
import android.widget.TextView;
import android.view.Gravity;
import android.view.View;
import android.view.DisplayCutout;
import dev.kishilab.diagnostics.LiveLatency;
import java.security.cert.X509Certificate;

/** Binds one Artemis activity to the exact HapticBridge connection that authorized it. */
public final class ArtemisSession implements InputManager.InputDeviceListener {
    private static final String TICKET = "dev.hapticbridge.artemislab.ownership";
    private static volatile ArtemisSession active;
    private static final Object ASSOCIATION_GATE = new Object();
    private static boolean associationPending;
    private static long nextTicket;

    private final long ticket = ++nextTicket;
    private final StreamingService service;
    private final WirelessReceiver connection;
    private final KishiInput input = new KishiInput(StreamingService.controllerReports);
    private final Handler main = new Handler(Looper.getMainLooper());
    private final Runnable check = this::checkOwnership;
    private static final String OVERLAY_MODE = "artemisLatencyDisplay";
    private CompanionScreen settings;
    private TextView latencyOverlay;
    private long streamStartedAt;
    private final Activity parent;
    private final Intent launchIntent;
    private final String hostUuid, companionPin;
    private final X509Certificate hostCertificate;
    private static long recoveryGeneration, recoveryWindow;
    private static int recoveryAttempts;
    private final Runnable refreshOverlay = this::updateOverlay;
    private Activity game;
    private InputManager devices;
    private boolean focused;
    private PhoneMotion sensors;
    private int sensorRotation = -1;

    private ArtemisSession(StreamingService service, WirelessReceiver connection, Activity parent,
            Intent intent, String uuid, X509Certificate certificate) {
        this.service = service;
        this.connection = connection;
        this.parent = parent;
        this.launchIntent = new Intent(intent);
        this.hostUuid = uuid;
        this.hostCertificate = certificate;
        this.companionPin = StreamingService.authenticatedHostPin();
    }

    public static void launch(Activity parent, Intent intent, String uuid, X509Certificate apollo) {
        if (RemoteGameHaptics.profiling()) {
            message(parent, WirelessReceiver.PROFILING_WAIT);
            return;
        }
        if (active != null) {
            message(parent, "A HapticBridge gameplay session is already active.");
            return;
        }
        if (uuid == null || apollo == null) {
            message(parent, "Pair this Apollo host in Artemis before launching.");
            return;
        }
        StreamingService service = StreamingService.artemisOwner();
        WirelessReceiver connection = service == null ? null : service.artemisConnection();
        if (connection == null) {
            message(parent, StreamingService.artemisUnavailable());
            return;
        }
        String error = HostAssociation.launchError(parent, uuid, apollo);
        if (error != null) {
            if (HostAssociation.needsAutomaticAssociation(parent, uuid, apollo)) {
                if (!connection.associationSupported) {
                    showAssociationFailure(parent,
                            "Update Windows HapticBridge for automatic Apollo association, or use the advanced Diagnostics import as a fallback.",
                            intent, uuid, apollo, connection, false);
                    return;
                }
                beginAssociation(parent, intent, uuid, apollo, connection);
                return;
            }
            showAssociationFailure(parent, error, intent, uuid, apollo, connection, false);
            return;
        }
        // Only after the signed proof binds this Apollo UUID and certificate to
        // the current companion. Discovery can retain a different interface.
        String route = StreamingService.activeAddress();
        if (route == null || service.artemisConnection() != connection) {
            message(parent, "The PC connection changed. Wait for reconnection and retry.");
            return;
        }
        String hostKey = com.limelight.Game.EXTRA_HOST;
        android.util.Log.i("HBRoute", "Video route changed=" + !route.equals(intent.getStringExtra(hostKey)));
        intent.putExtra(hostKey, route);
        ++recoveryGeneration;
        ArtemisSession session = new ArtemisSession(service, connection, parent, intent, uuid, apollo);
        active = session;
        service.setArtemisStage(1);
        SessionEvents.metric(SessionEvents.Event.ARTEMIS_STAGE, 1);
        session.main.postDelayed(() -> {
            if (active != session || session.streamStartedAt != 0) return;
            SessionEvents.metric(SessionEvents.Event.ARTEMIS_FAILURE, 1);
            Activity screen = session.game;
            session.end();
            message(screen == null ? parent : screen, "Video did not start. Check Apollo and retry from the library.");
            if (screen != null) screen.finish();
        }, 30000);
        intent.putExtra(TICKET, session.ticket);
        try {
            parent.startActivity(intent);
            session.main.postDelayed(session.check, 3000);
        } catch (RuntimeException errorStarting) {
            session.end();
            message(parent, "Could not open Artemis gameplay. " + errorStarting.getMessage());
        }
    }

    /** Verify a deliberately selected Apollo host without launching any game.
     * Shares the normal association gate and signed proof path. The caller
     * must recheck its launch ticket and game authorization on completion. */
    public static void verifyHost(Activity parent,String uuid,X509Certificate apollo,Runnable verified) {
        if (HostAssociation.launchError(parent,uuid,apollo)==null) { verified.run(); return; }
        StreamingService service=StreamingService.artemisOwner();
        WirelessReceiver connection=service==null?null:service.artemisConnection();
        if (connection==null || uuid==null || apollo==null || !connection.associationSupported ||
                !HostAssociation.needsAutomaticAssociation(parent,uuid,apollo)) {
            message(parent,"Connect to the paired HapticBridge PC and verify its Apollo host first.");
            return;
        }
        synchronized(ASSOCIATION_GATE) {
            if(associationPending){message(parent,"Apollo host verification is already in progress.");return;}
            associationPending=true;
        }
        final AssociationTransfer.Transfer transfer;
        try { transfer=connection.requestAssociation(HostAssociation.createTransfer(uuid,apollo)); }
        catch(Exception error) {
            synchronized(ASSOCIATION_GATE){associationPending=false;}
            message(parent,"Could not start secure Apollo host verification.");return;
        }
        long generation=recoveryGeneration;
        Runnable dismiss=AssociationDialog.show(parent,null,null,null,()->connection.cancelAssociation(transfer));
        new Thread(()->{
            boolean ok=false;
            try{
                AssociationTransfer.Result result=transfer.await(12,java.util.concurrent.TimeUnit.SECONDS);
                HostAssociation.storeResponse(parent.getApplicationContext(),transfer,result);
                ok=true;
            }catch(Exception error){
                connection.cancelAssociation(transfer);
                if(error instanceof InterruptedException)Thread.currentThread().interrupt();
            }
            final boolean accepted=ok;
            new Handler(Looper.getMainLooper()).post(()->{
                synchronized(ASSOCIATION_GATE){associationPending=false;}
                dismiss.run();
                if(parent.isFinishing()||parent.isDestroyed()||generation!=recoveryGeneration)return;
                if(!accepted||HostAssociation.launchError(parent,uuid,apollo)!=null||
                    service.artemisConnection()!=connection){
                    message(parent,"Apollo could not be verified for this PC. Check pairing and Remote play setup.");return;
                }
                verified.run();
            });
        },"hb-verify-stream-host").start();
    }

    private static void beginAssociation(Activity parent, Intent intent, String uuid, X509Certificate apollo,
            WirelessReceiver connection) {
        synchronized (ASSOCIATION_GATE) {
            if (associationPending) {
                message(parent, "Apollo host verification is already in progress.");
                return;
            }
            associationPending = true;
        }
        final AssociationTransfer.Transfer transfer;
        try {
            transfer = connection.requestAssociation(HostAssociation.createTransfer(uuid, apollo));
        } catch (Exception error) {
            synchronized (ASSOCIATION_GATE) { associationPending = false; }
            showAssociationFailure(parent,
                    error.getMessage() == null ? "Could not start secure Apollo host verification." : error.getMessage(),
                    intent, uuid, apollo, connection, true);
            return;
        }

        long generation = recoveryGeneration;
        Runnable dismissProgress = AssociationDialog.show(parent, null, null, null,
                () -> connection.cancelAssociation(transfer));
        Handler main = new Handler(Looper.getMainLooper());
        Thread worker = new Thread(() -> {
            String failure = null;
            try {
                AssociationTransfer.Result result = transfer.await(12, java.util.concurrent.TimeUnit.SECONDS);
                HostAssociation.storeResponse(parent.getApplicationContext(), transfer, result);
            } catch (Exception error) {
                connection.cancelAssociation(transfer);
                if (error instanceof InterruptedException) Thread.currentThread().interrupt();
                failure = error.getMessage() == null ? "Automatic Apollo association failed. Retry when both hosts are connected." : error.getMessage();
            }
            String outcome = failure;
            main.post(() -> {
                synchronized (ASSOCIATION_GATE) { associationPending = false; }
                dismissProgress.run();
                if (generation != recoveryGeneration || parent.isFinishing() || parent.isDestroyed()) return;
                if (outcome != null) {
                    boolean retryable = !(outcome.contains("does not match") || outcome.contains("Update Windows") ||
                            outcome.contains("could not be verified"));
                    showAssociationFailure(parent, outcome, intent, uuid, apollo, connection, retryable);
                    return;
                }
                String verification = HostAssociation.launchError(parent, uuid, apollo);
                if (verification != null) {
                    showAssociationFailure(parent, verification, intent, uuid, apollo, connection, false);
                    return;
                }
                message(parent, "Apollo host verified. Starting gameplay.");
                launch(parent, intent, uuid, apollo);
            });
        }, "haptic-apollo-association");
        worker.start();
    }

    private static void showAssociationFailure(Activity parent, String reason, Intent intent, String uuid,
            X509Certificate apollo, WirelessReceiver connection, boolean retryable) {
        if (parent.isFinishing() || parent.isDestroyed()) return;
        new Handler(Looper.getMainLooper()).post(() -> {
            if (!parent.isFinishing() && !parent.isDestroyed())
                AssociationDialog.show(parent, reason, () -> dashboard(parent),
                        retryable ? () -> beginAssociation(parent, intent, uuid, apollo, connection) : null, null);
        });
    }

    public static ArtemisSession attach(Activity game) {
        ArtemisSession session = active;
        if (session == null || session.game != null ||
                game.getIntent().getLongExtra(TICKET, 0) != session.ticket) return null;
        if (!session.ready()) {
            message(game, StreamingService.artemisUnavailable());
            session.end();
            return null;
        }
        session.game = game;
        session.settings = new CompanionScreen(game);
        session.sensors = new PhoneMotion(game, StreamingService.controllerReports);
        session.devices = game.getSystemService(InputManager.class);
        session.devices.registerInputDeviceListener(session, session.main);
        session.main.removeCallbacks(session.check);
        session.main.post(session.check);
        return session;
    }

    public static void applyAppearance(Activity activity, int lightTheme) {
        int appearance = activity.getSharedPreferences("appearance_and_features", Activity.MODE_PRIVATE)
                .getInt("appearance", 0);
        int night = activity.getResources().getConfiguration().uiMode &
                android.content.res.Configuration.UI_MODE_NIGHT_MASK;
        if (appearance == 1 || (appearance == 0 && night == android.content.res.Configuration.UI_MODE_NIGHT_NO))
            activity.setTheme(lightTheme);
    }

    public static void configureDashboard(Activity from, int controlId) {
        View navigation = from.findViewById(controlId);
        navigation.setOnClickListener(view -> from.onBackPressed());
    }

    public void installOverlay(FrameLayout parent, View artemisStats) {
        latencyOverlay = new TextView(game);
        latencyOverlay.setTextSize(12);
        latencyOverlay.setTextColor(android.graphics.Color.WHITE);
        latencyOverlay.setPadding(dp(8), dp(4), dp(8), dp(4));
        android.graphics.drawable.GradientDrawable background = new android.graphics.drawable.GradientDrawable();
        background.setColor(0xdc19171e);
        background.setCornerRadius(dp(8));
        latencyOverlay.setBackground(background);
        latencyOverlay.setVisibility(View.GONE);
        latencyOverlay.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        latencyOverlay.setClickable(false);
        latencyOverlay.setFocusable(false);
        latencyOverlay.setMaxWidth(dp(410));
        FrameLayout.LayoutParams position = new FrameLayout.LayoutParams(-2, -2, Gravity.BOTTOM | Gravity.END);
        position.setMargins(dp(12), dp(8), dp(12), dp(12));
        parent.addView(latencyOverlay, position);
        artemisStats.addOnLayoutChangeListener((view, left, top, right, bottom, oldLeft, oldTop, oldRight, oldBottom) ->
                latencyOverlay.requestApplyInsets());
        latencyOverlay.setOnApplyWindowInsetsListener((view, insets) -> {
            DisplayCutout cutout = insets.getDisplayCutout();
            int left = Math.max(insets.getSystemWindowInsetLeft(), cutout == null ? 0 : cutout.getSafeInsetLeft());
            int right = Math.max(insets.getSystemWindowInsetRight(), cutout == null ? 0 : cutout.getSafeInsetRight());
            int bottom = Math.max(insets.getSystemWindowInsetBottom(), cutout == null ? 0 : cutout.getSafeInsetBottom());
            boolean statsAtBottom = artemisStats.isShown() &&
                    artemisStats.getLayoutParams() instanceof FrameLayout.LayoutParams &&
                    ((((FrameLayout.LayoutParams) artemisStats.getLayoutParams()).gravity &
                            Gravity.VERTICAL_GRAVITY_MASK) == Gravity.BOTTOM);
            int statsClearance = statsAtBottom ? artemisStats.getHeight() + dp(6) : 0;
            position.setMargins(left + dp(12), dp(8), right + dp(12), bottom + dp(12) + statsClearance);
            view.setLayoutParams(position);
            return insets;
        });
        latencyOverlay.requestApplyInsets();
        updateOverlay();
    }

    private int dp(int amount) {
        return Math.round(amount * game.getResources().getDisplayMetrics().density);
    }

    public void openHaptics() {
        if (ready()) settings.haptics();
    }

    public String latencyModeLabel() {
        int mode = settings == null ? 0 : settings.latencyMode(OVERLAY_MODE);
        return mode == 2 ? "Detailed" : mode == 1 ? "Compact" : "Off";
    }

    public void openLatency() {
        if (ready()) settings.chooseLatencyMode(OVERLAY_MODE, this::updateOverlay);
    }

    private void updateOverlay() {
        main.removeCallbacks(refreshOverlay);
        int mode = settings == null ? 0 : settings.latencyMode(OVERLAY_MODE);
        boolean visible = latencyOverlay != null && streamStartedAt != 0 && ready() && mode != 0;
        LiveLatency timing = LiveLatency.INSTANCE;
        timing.gameplayOverlaySelected = visible ? LiveLatency.INPUT | LiveLatency.HAPTIC : 0;
        if (latencyOverlay == null) return;
        latencyOverlay.setVisibility(visible ? View.VISIBLE : View.GONE);
        if (!visible) {
            latencyOverlay.setText("");
            return;
        }
        String readings = timing.headlines(mode == 2, streamStartedAt);
        if (mode == 1) readings = readings.replace("\n", " · ");
        if (!readings.contentEquals(latencyOverlay.getText())) latencyOverlay.setText(readings);
        main.postDelayed(refreshOverlay, 1000);
    }

    public static void dashboard(Activity from) {
        from.startActivity(new Intent(from, MainActivity.class)
                .setAction(MainActivity.ACTION_SHOW_DASHBOARD)
                .addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP));
        from.finish();
    }

    static boolean holds(StreamingService service) {
        ArtemisSession session = active;
        return session != null && session.service == service;
    }

    static void dashboardResumed() {
        ++recoveryGeneration;
        ArtemisSession session = active;
        if (session == null) return;
        Activity screen = session.game;
        session.end();
        if (screen != null && !screen.isFinishing()) screen.finish();
    }

    static boolean playing() { return active != null; }

    public boolean ready() { return active == this && service.artemisConnection() == connection; }

    public void connected() {
        if (!ready() || streamStartedAt != 0) return;
        SessionEvents.add(SessionEvents.Event.ARTEMIS_STARTED);
        SessionEvents.metric(SessionEvents.Event.ARTEMIS_STAGE, 2);
        service.setArtemisStage(2);
        streamStartedAt = System.nanoTime();
        focus(game.hasWindowFocus());
        updateOverlay();
    }

    private void checkOwnership() {
        if (active != this) return;
        if (game == null || !ready()) {
            SessionEvents.metric(SessionEvents.Event.ARTEMIS_FAILURE, 2);
            if (recover()) return;
            Activity activity = game;
            if (activity != null) message(activity, StreamingService.artemisUnavailable());
            end();
            if (activity != null) activity.finish();
        } else main.postDelayed(check, 50);
    }

    /** Restart the same authorized app after a companion route interruption. */
    public boolean recover() {
        if (active != this || game == null || ready() || !service.canRecoverArtemis() ||
                companionPin == null || parent.isFinishing() || parent.isDestroyed()) return false;
        long now = android.os.SystemClock.elapsedRealtime();
        if (now - recoveryWindow > 120000) { recoveryWindow = now; recoveryAttempts = 0; }
        if (++recoveryAttempts > 2) return false;
        long generation = ++recoveryGeneration;
        Activity screen = game;
        end();
        screen.finish();
        message(parent, "Restoring the stream after a connection interruption.");
        main.post(new Runnable() {
            final long deadline = android.os.SystemClock.elapsedRealtime() + 30000;
            @Override public void run() {
                if (generation != recoveryGeneration || active != null || parent.isFinishing() ||
                        parent.isDestroyed() || !service.canRecoverArtemis()) return;
                String pin = StreamingService.authenticatedHostPin();
                if (parent.hasWindowFocus() && companionPin.equals(pin) && service.artemisConnection() != null) {
                    launch(parent, new Intent(launchIntent), hostUuid, hostCertificate);
                } else if (android.os.SystemClock.elapsedRealtime() < deadline) {
                    main.postDelayed(this, 500);
                } else message(parent, "Stream recovery timed out. Open the library to retry.");
            }
        });
        return true;
    }

    public void focus(boolean hasFocus) {
        if (active != this) return;
        focused = hasFocus;
        boolean usable = hasFocus && ready();
        input.refresh(usable);
        if (sensors == null) return;
        StreamingService.controllerReports.setGameplayMotion(usable);
        if (!usable) {
            sensors.stop();
            sensorRotation = -1;
            return;
        }
        int rotation = game.getWindowManager().getDefaultDisplay().getRotation();
        if (rotation == sensorRotation) return;
        sensorRotation = rotation;
        android.content.SharedPreferences preferences =
                game.getSharedPreferences("appearance_and_features", Activity.MODE_PRIVATE);
        sensors.start(preferences.getBoolean("gyro", true), preferences.getBoolean("accel", true), rotation);
    }

    private boolean accepts(InputDevice device) {
        if (!ready() || game == null || !game.hasWindowFocus() || !KishiInput.isSupported(device)) return false;
        if (!focused || !input.matches(device.getId())) focus(true);
        return input.matches(device.getId());
    }

    public boolean key(KeyEvent event) {
        if (!event.isFromSource(InputDevice.SOURCE_GAMEPAD) && !event.isFromSource(InputDevice.SOURCE_DPAD)
                && !(KishiInput.isSupported(event.getDevice()) && KeyEvent.isGamepadButton(event.getKeyCode())))
            return false;
        if (accepts(event.getDevice())) input.key(event);
        return true;
    }

    public boolean motion(MotionEvent event) {
        if (!event.isFromSource(InputDevice.SOURCE_JOYSTICK)) return false;
        if (accepts(event.getDevice())) input.motion(event);
        return true;
    }

    @Override public void onInputDeviceAdded(int id) { focus(focused); }
    @Override public void onInputDeviceRemoved(int id) { focus(focused); }
    @Override public void onInputDeviceChanged(int id) { focus(focused); }

    public void launchFailed(int code) {
        if (active == this) SessionEvents.metric(SessionEvents.Event.ARTEMIS_FAILURE, code == 403 ? 403 : 3);
    }

    public void end() {
        if (active != this) return;
        focus(false);
        main.removeCallbacksAndMessages(null);
        streamStartedAt = 0;
        updateOverlay();
        if (devices != null) devices.unregisterInputDeviceListener(this);
        SessionEvents.add(SessionEvents.Event.ARTEMIS_ENDED);
        service.endArtemis();
        active = null;
    }

    private static void message(Activity activity, String message) {
        Toast.makeText(activity, message, Toast.LENGTH_LONG).show();
    }
}
