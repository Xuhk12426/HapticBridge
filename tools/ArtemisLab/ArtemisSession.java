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
import java.security.cert.X509Certificate;

/** Binds one Artemis activity to the exact HapticBridge connection that authorized it. */
public final class ArtemisSession implements InputManager.InputDeviceListener {
    private static final String TICKET = "dev.hapticbridge.artemislab.ownership";
    private static volatile ArtemisSession active;
    private static long nextTicket;

    private final long ticket = ++nextTicket;
    private final StreamingService service;
    private final WirelessReceiver connection;
    private final KishiInput input = new KishiInput(StreamingService.controllerReports);
    private final Handler main = new Handler(Looper.getMainLooper());
    private final Runnable check = this::checkOwnership;
    private Activity game;
    private InputManager devices;
    private boolean focused;
    private PhoneMotion sensors;
    private int sensorRotation = -1;

    private ArtemisSession(StreamingService service, WirelessReceiver connection) {
        this.service = service;
        this.connection = connection;
    }

    public static void launch(Activity parent, Intent intent, String uuid, X509Certificate apollo) {
        if (active != null) {
            message(parent, "A HapticBridge gameplay session is already active.");
            return;
        }
        String error = HostAssociation.launchError(parent, uuid, apollo);
        if (error != null) {
            message(parent, error);
            return;
        }
        StreamingService service = StreamingService.artemisOwner();
        WirelessReceiver connection = service == null ? null : service.artemisConnection();
        if (connection == null) {
            message(parent, StreamingService.artemisUnavailable());
            return;
        }
        ArtemisSession session = new ArtemisSession(service, connection);
        active = session;
        service.setArtemisStage(1);
        intent.putExtra(TICKET, session.ticket);
        try {
            parent.startActivity(intent);
            session.main.postDelayed(session.check, 3000);
        } catch (RuntimeException errorStarting) {
            session.end();
            message(parent, "Could not open Artemis gameplay. " + errorStarting.getMessage());
        }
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
        session.sensors = new PhoneMotion(game, StreamingService.controllerReports);
        session.devices = game.getSystemService(InputManager.class);
        session.devices.registerInputDeviceListener(session, session.main);
        session.main.removeCallbacks(session.check);
        session.main.post(session.check);
        return session;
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

    static boolean playing() { return active != null; }

    public boolean ready() { return active == this && service.artemisConnection() == connection; }

    public void connected() {
        if (ready()) service.setArtemisStage(2);
    }

    private void checkOwnership() {
        if (active != this) return;
        if (game == null || !ready()) {
            Activity activity = game;
            if (activity != null) message(activity, StreamingService.artemisUnavailable());
            end();
            if (activity != null) activity.finish();
        } else main.postDelayed(check, 50);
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

    public boolean key(KeyEvent event) {
        if (!event.isFromSource(InputDevice.SOURCE_GAMEPAD) && !event.isFromSource(InputDevice.SOURCE_DPAD))
            return false;
        if (focused && ready()) input.key(event);
        return true;
    }

    public boolean motion(MotionEvent event) {
        if (!event.isFromSource(InputDevice.SOURCE_JOYSTICK)) return false;
        if (focused && ready()) input.motion(event);
        return true;
    }

    @Override public void onInputDeviceAdded(int id) { focus(focused); }
    @Override public void onInputDeviceRemoved(int id) { focus(focused); }
    @Override public void onInputDeviceChanged(int id) { focus(focused); }

    public void end() {
        if (active != this) return;
        focus(false);
        main.removeCallbacks(check);
        if (devices != null) devices.unregisterInputDeviceListener(this);
        service.endArtemis();
        active = null;
    }

    private static void message(Activity activity, String message) {
        Toast.makeText(activity, message, Toast.LENGTH_LONG).show();
    }
}
