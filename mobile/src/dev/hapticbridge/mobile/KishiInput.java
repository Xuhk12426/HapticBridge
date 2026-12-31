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
    private final java.util.Set<Integer> members = new java.util.HashSet<>();
    private final java.util.Map<Integer,Integer> nodeButtons = new java.util.HashMap<>(), nodeArrows = new java.util.HashMap<>();
    private String readiness = "Waiting for Kishi input";

    KishiInput(ControllerReports reports) { this.reports = reports; }

    static final class Node {
        final int id, vendor, product, axes;
        final boolean gamepad, joystick, left, right;
        Node(int id, int vendor, int product, boolean gamepad, boolean joystick, int axes, boolean left, boolean right) {
            this.id = id; this.vendor = vendor; this.product = product; this.gamepad = gamepad;
            this.joystick = joystick; this.axes = axes; this.left = left; this.right = right;
        }
        int rank() { return (joystick ? 100 : 0) + axes; }
    }

    void refresh(boolean focused) { refresh(focused, null); }
    void refresh(boolean focused, UsbController.InputAttachment attachment) {
        android.hardware.usb.UsbDevice singlePhysical = attachment == null ? null : attachment.device;
        java.util.List<Node> nodes = new java.util.ArrayList<>();
        if (focused) for (int id : InputDevice.getDeviceIds()) {
            InputDevice d = InputDevice.getDevice(id);
            if (!isSupported(d)) continue;
            int axes = 0;
            for (int a : new int[]{MotionEvent.AXIS_X,MotionEvent.AXIS_Y,MotionEvent.AXIS_Z,MotionEvent.AXIS_RZ})
                if (hasAxis(d,a)) axes++;
            nodes.add(new Node(id, d.getVendorId(), d.getProductId(), d.supportsSource(InputDevice.SOURCE_GAMEPAD),
                    d.supportsSource(InputDevice.SOURCE_JOYSTICK), axes,
                    hasAxis(d,MotionEvent.AXIS_LTRIGGER)||hasAxis(d,MotionEvent.AXIS_BRAKE),
                    hasAxis(d,MotionEvent.AXIS_RTRIGGER)||hasAxis(d,MotionEvent.AXIS_GAS)));
        }
        updateTopology(focused, nodes, singlePhysical == null ? -1 : singlePhysical.getVendorId(),
                singlePhysical == null ? -1 : singlePhysical.getProductId(), attachment != null && attachment.ambiguous);
    }

    // Android can enumerate a single composite USB controller as several logical
    // input nodes. Only group matching VID/PID when exactly one compatible physical
    // USB attachment has been established. Otherwise ambiguous devices stay detached.
    void updateTopology(boolean focused, java.util.List<Node> nodes, int physicalVendor, int physicalProduct) {
        updateTopology(focused,nodes,physicalVendor,physicalProduct,false);
    }
    void updateTopology(boolean focused, java.util.List<Node> nodes, int physicalVendor, int physicalProduct, boolean ambiguousPhysical) {
        java.util.List<Node> candidates = new java.util.ArrayList<>();
        if (focused) for (Node n : nodes) {
            if (!supportedId(n.vendor,n.product) || (!n.gamepad && !n.joystick)) continue;
            if (physicalVendor >= 0 && (n.vendor != physicalVendor || n.product != physicalProduct)) continue;
            candidates.add(n);
        }
        Node selected = null;
        java.util.Set<Integer> next = new java.util.HashSet<>();
        if (!ambiguousPhysical && (physicalVendor >= 0 || candidates.size() == 1)) for (Node n : candidates) {
            next.add(n.id);
            if (selected == null || n.rank() > selected.rank() ||
                    (n.rank() == selected.rank() && (n.id == deviceId || selected.id != deviceId && n.id < selected.id))) selected = n;
        }
        int id = selected == null ? -1 : selected.id;
        readiness = id != -1 ? "Live Kishi input (" + next.size() + " logical " + (next.size()==1 ? "source" : "sources") + ")" :
                ambiguousPhysical || candidates.size() > 1 ? "Multiple controller inputs; attach one compatible Kishi" : "Waiting for Kishi input";
        if (id == deviceId && next.equals(members) && analogLeft == (selected != null && selected.left) &&
                analogRight == (selected != null && selected.right)) return;
        deviceId = id;
        members.clear(); members.addAll(next);
        nodeButtons.clear(); nodeArrows.clear();
        buttons = arrows = hatX = hatY = lt = rt = 0;
        lx = ly = rx = ry = 128;
        analogLeft = selected != null && selected.left;
        analogRight = selected != null && selected.right;
        publish();
    }

    String readiness() { return readiness; }
    private static boolean supportedId(int vendor, int product) {
        return vendor == HyperSenseOutput.VENDOR_ID && product == HyperSenseOutput.PRODUCT_ID ||
                UsbController.approvedSensaInput(vendor, product);
    }
    static boolean isSupported(InputDevice device) {
        return device != null && supportedId(device.getVendorId(), device.getProductId());
    }

    boolean matches(int id) { return deviceId != -1 && (id == deviceId || members.contains(id)); }
    boolean key(KeyEvent event) {
        long callback = callback();
        long age = callback == 0 ? -1 : (SystemClock.uptimeMillis() - event.getEventTime()) * 1_000_000L;
        if (!matches(event.getDeviceId())) return false;
        boolean down = event.getAction() == KeyEvent.ACTION_DOWN;
        if (down ? event.getRepeatCount() != 0 : event.getAction() != KeyEvent.ACTION_UP) return true;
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
            case KeyEvent.KEYCODE_DPAD_UP: arrow(event.getDeviceId(), 1, down, callback, age); return true;
            case KeyEvent.KEYCODE_DPAD_RIGHT: arrow(event.getDeviceId(), 2, down, callback, age); return true;
            case KeyEvent.KEYCODE_DPAD_DOWN: arrow(event.getDeviceId(), 4, down, callback, age); return true;
            case KeyEvent.KEYCODE_DPAD_LEFT: arrow(event.getDeviceId(), 8, down, callback, age); return true;
            case KeyEvent.KEYCODE_BUTTON_MODE: return true;
            default: return false;
        }
        int id = event.getDeviceId(), prior = nodeButtons.getOrDefault(id,0);
        nodeButtons.put(id, down ? prior|bit : prior&~bit);
        buttons = merged(nodeButtons);
        publish(callback, age);
        return true;
    }

    private static int merged(java.util.Map<Integer,Integer> values) {
        int mask=0; for (int v:values.values()) mask|=v; return mask;
    }
    private void arrow(int id, int bit, boolean down, long callback, long age) {
        int prior=nodeArrows.getOrDefault(id,0);
        nodeArrows.put(id,down?prior|bit:prior&~bit);
        arrows=merged(nodeArrows);
        publish(callback, age);
    }

    boolean motion(MotionEvent event) {
        long callback = callback(), uptime = callback == 0 ? 0 : SystemClock.uptimeMillis();
        if (!matches(event.getDeviceId()) || event.getDeviceId() != deviceId || event.getActionMasked() != MotionEvent.ACTION_MOVE) return false;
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
        return true;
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
