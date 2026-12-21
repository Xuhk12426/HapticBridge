package dev.hapticbridge.mobile;

import android.view.InputDevice;
import android.os.SystemClock;
import dev.kishilab.diagnostics.LiveLatency;
import android.view.KeyEvent;
import android.view.MotionEvent;
import dev.kishilab.diagnostics.HyperSenseOutput;

final class KishiInput {
    private final ControllerReports reports;
    private int deviceId = -1;
    private int buttons, arrows, hatX, hatY, lt, rt;
    private int lx = 128, ly = 128, rx = 128, ry = 128;
    private boolean analogLeft, analogRight;

    KishiInput(ControllerReports reports) { this.reports = reports; }

    void refresh(boolean focused) {
        int selected = -1;
        if (focused) {
            for (int id : InputDevice.getDeviceIds()) {
                InputDevice device = InputDevice.getDevice(id);
                if (!isSupported(device) || !device.supportsSource(InputDevice.SOURCE_GAMEPAD)) continue;
                if (selected != -1) { selected = -1; break; }
                selected = id;
            }
        }
        if (selected == deviceId) return;
        deviceId = selected;
        buttons = arrows = hatX = hatY = lt = rt = 0;
        lx = ly = rx = ry = 128;
        InputDevice device = selected == -1 ? null : InputDevice.getDevice(selected);
        analogLeft = hasAxis(device, MotionEvent.AXIS_LTRIGGER) || hasAxis(device, MotionEvent.AXIS_BRAKE);
        analogRight = hasAxis(device, MotionEvent.AXIS_RTRIGGER) || hasAxis(device, MotionEvent.AXIS_GAS);
        publish();
    }

    static boolean isSupported(InputDevice device) {
        return device != null && ((device.getVendorId() == HyperSenseOutput.VENDOR_ID &&
                device.getProductId() == HyperSenseOutput.PRODUCT_ID) ||
                UsbController.approvedSensaInput(device.getVendorId(), device.getProductId()));
    }

    boolean matches(int id) { return deviceId != -1 && id == deviceId; }

    void key(KeyEvent event) {
        long callback = callback();
        long age = callback == 0 ? -1 : (SystemClock.uptimeMillis() - event.getEventTime()) * 1_000_000L;
        if (!matches(event.getDeviceId())) return;
        boolean down = event.getAction() == KeyEvent.ACTION_DOWN;
        if (down ? event.getRepeatCount() != 0 : event.getAction() != KeyEvent.ACTION_UP) return;
        int bit;
        switch (event.getKeyCode()) {
            case KeyEvent.KEYCODE_BUTTON_X: bit = 0x10; break;
            case KeyEvent.KEYCODE_BUTTON_A: bit = 0x20; break;
            case KeyEvent.KEYCODE_BUTTON_B: bit = 0x40; break;
            case KeyEvent.KEYCODE_BUTTON_Y: bit = 0x80; break;
            case KeyEvent.KEYCODE_BUTTON_L1: bit = 0x100; break;
            case KeyEvent.KEYCODE_BUTTON_R1: bit = 0x200; break;
            case KeyEvent.KEYCODE_BUTTON_L2: bit = 0x400; break;
            case KeyEvent.KEYCODE_BUTTON_R2: bit = 0x800; break;
            case KeyEvent.KEYCODE_BUTTON_SELECT: bit = 0x1000; break;
            case KeyEvent.KEYCODE_BUTTON_START: bit = 0x2000; break;
            case KeyEvent.KEYCODE_BUTTON_THUMBL: bit = 0x4000; break;
            case KeyEvent.KEYCODE_BUTTON_THUMBR: bit = 0x8000; break;
            case KeyEvent.KEYCODE_DPAD_UP: arrow(1, down, callback, age); return;
            case KeyEvent.KEYCODE_DPAD_RIGHT: arrow(2, down, callback, age); return;
            case KeyEvent.KEYCODE_DPAD_DOWN: arrow(4, down, callback, age); return;
            case KeyEvent.KEYCODE_DPAD_LEFT: arrow(8, down, callback, age); return;
            default: return;
        }
        buttons = down ? buttons | bit : buttons & ~bit;
        publish(callback, age);
    }

    private void arrow(int bit, boolean down, long callback, long age) {
        arrows = down ? arrows | bit : arrows & ~bit;
        publish(callback, age);
    }

    void motion(MotionEvent event) {
        long callback = callback(), uptime = callback == 0 ? 0 : SystemClock.uptimeMillis();
        if (!matches(event.getDeviceId()) || event.getActionMasked() != MotionEvent.ACTION_MOVE) return;
        for (int sample = 0; sample <= event.getHistorySize(); sample++) {
            lx = ControllerReports.stick(axis(event, MotionEvent.AXIS_X, sample));
            ly = ControllerReports.stick(axis(event, MotionEvent.AXIS_Y, sample));
            rx = ControllerReports.stick(axis(event, MotionEvent.AXIS_Z, sample));
            ry = ControllerReports.stick(axis(event, MotionEvent.AXIS_RZ, sample));
            lt = ControllerReports.trigger(Math.max(axis(event, MotionEvent.AXIS_LTRIGGER, sample),
                    axis(event, MotionEvent.AXIS_BRAKE, sample)));
            rt = ControllerReports.trigger(Math.max(axis(event, MotionEvent.AXIS_RTRIGGER, sample),
                    axis(event, MotionEvent.AXIS_GAS, sample)));
            hatX = Math.round(axis(event, MotionEvent.AXIS_HAT_X, sample));
            hatY = Math.round(axis(event, MotionEvent.AXIS_HAT_Y, sample));
            long eventTime = sample == event.getHistorySize() ? event.getEventTime() : event.getHistoricalEventTime(sample);
            publish(callback, callback == 0 ? -1 : (uptime - eventTime) * 1_000_000L);
        }
    }

    private static float axis(MotionEvent event, int axis, int sample) {
        return sample == event.getHistorySize() ? event.getAxisValue(axis) :
                event.getHistoricalAxisValue(axis, sample);
    }

    private static boolean hasAxis(InputDevice device, int axis) {
        return device != null && device.getMotionRange(axis, InputDevice.SOURCE_JOYSTICK) != null;
    }

    private static long callback() { return LiveLatency.INSTANCE.enabled(LiveLatency.INPUT) ? System.nanoTime() : 0; }

    private void publish() { publish(0, -1); }

    private void publish(long callback, long age) {
        int x = Integer.signum(hatX + ((arrows & 2) != 0 ? 1 : 0) - ((arrows & 8) != 0 ? 1 : 0));
        int y = Integer.signum(hatY + ((arrows & 4) != 0 ? 1 : 0) - ((arrows & 1) != 0 ? 1 : 0));
        int left = analogLeft ? lt : (buttons & 0x400) != 0 ? 255 : 0;
        int right = analogRight ? rt : (buttons & 0x800) != 0 ? 255 : 0;
        // Android may also synthesize digital L2/R2 keys. VIIPER turns a digital
        // press with zero travel into travel 1. Let analog release always win.
        int pressed = (buttons & ~0xc00) | (left > 12 ? 0x400 : 0) | (right > 12 ? 0x800 : 0);
        reports.update(deviceId == -1 ? ControllerReports.UNAVAILABLE : new ControllerReports.State(true,
                pressed, ControllerReports.hat(x, y), lx, ly, rx, ry, left, right), callback, age);
    }
}
