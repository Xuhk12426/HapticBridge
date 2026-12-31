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
    private final java.util.Map<Integer,Node> memberNodes = new java.util.HashMap<>();
    private final java.util.Map<Integer,Integer> nodeButtons = new java.util.HashMap<>(), nodeArrows = new java.util.HashMap<>();
    private String readiness = "Waiting for Kishi input";
    private long physicalEpoch, detachedAt, focusLostAt;
    private boolean wasFocused;
    private final java.util.Set<Integer> removedNodes = new java.util.HashSet<>();
    private final java.util.LinkedHashMap<Integer,Long> removedAt = new java.util.LinkedHashMap<>();
    private long rawKeys, acceptedKeys, rawMotion, acceptedMotion, publications;

    KishiInput(ControllerReports reports) { this.reports = reports; }

    static final class Node {
        final int id, vendor, product, axes, axisMask;
        final boolean gamepad, joystick, left, right;
        final String descriptor;
        Node(int id, int vendor, int product, boolean gamepad, boolean joystick, int axes, boolean left, boolean right) {
            this(id, vendor, product, gamepad, joystick, axes, left, right, axes, "");
        }
        Node(int id, int vendor, int product, boolean gamepad, boolean joystick, int axes, boolean left, boolean right,
                int axisMask, String descriptor) {
            this.id = id; this.vendor = vendor; this.product = product; this.gamepad = gamepad;
            this.joystick = joystick; this.axes = axes; this.left = left; this.right = right;
            this.axisMask = axisMask; this.descriptor = descriptor;
        }
        int rank() { return (joystick ? 100 : 0) + axes; }
        boolean sameTopology(Node other) {
            return other != null && vendor == other.vendor && product == other.product &&
                    gamepad == other.gamepad && joystick == other.joystick && axisMask == other.axisMask &&
                    left == other.left && right == other.right && java.util.Objects.equals(descriptor, other.descriptor);
        }
    }

    void refresh(boolean focused) { refresh(focused, null); }
    void refresh(boolean focused, UsbController.InputAttachment attachment) {
        android.hardware.usb.UsbDevice singlePhysical = attachment == null ? null : attachment.device;
        java.util.List<Node> nodes = new java.util.ArrayList<>();
        if (focused) for (int id : InputDevice.getDeviceIds()) {
            InputDevice d = InputDevice.getDevice(id);
            if (!isSupported(d)) continue;
            int axes = 0, mask = 0, index = 0;
            for (int a : new int[]{MotionEvent.AXIS_X,MotionEvent.AXIS_Y,MotionEvent.AXIS_Z,MotionEvent.AXIS_RZ,
                    MotionEvent.AXIS_LTRIGGER,MotionEvent.AXIS_BRAKE,MotionEvent.AXIS_RTRIGGER,MotionEvent.AXIS_GAS,
                    MotionEvent.AXIS_HAT_X,MotionEvent.AXIS_HAT_Y}) {
                if (hasAxis(d,a)) { mask |= 1 << index; if (index < 4) axes++; }
                index++;
            }
            nodes.add(new Node(id, d.getVendorId(), d.getProductId(), d.supportsSource(InputDevice.SOURCE_GAMEPAD),
                    d.supportsSource(InputDevice.SOURCE_JOYSTICK), axes,
                    hasAxis(d,MotionEvent.AXIS_LTRIGGER)||hasAxis(d,MotionEvent.AXIS_BRAKE),
                    hasAxis(d,MotionEvent.AXIS_RTRIGGER)||hasAxis(d,MotionEvent.AXIS_GAS), mask, d.getDescriptor()));
        }
        if (!focused && wasFocused) focusLostAt = SystemClock.uptimeMillis();
        wasFocused = focused;
        updateTopology(focused, nodes, singlePhysical == null ? -1 : singlePhysical.getVendorId(),
                singlePhysical == null ? -1 : singlePhysical.getProductId(), attachment != null && attachment.ambiguous,
                attachment == null ? physicalEpoch : attachment.epoch,
                attachment == null ? detachedAt : attachment.detachedAt,
                attachment != null && attachment.blockLogicalFallback, SystemClock.uptimeMillis());
    }

    // Android can enumerate a single composite USB controller as several logical
    // input nodes. Only group matching VID/PID when exactly one compatible physical
    // USB attachment has been established. Otherwise ambiguous devices stay detached.
    void updateTopology(boolean focused, java.util.List<Node> nodes, int physicalVendor, int physicalProduct) {
        updateTopology(focused,nodes,physicalVendor,physicalProduct,false);
    }
    void updateTopology(boolean focused, java.util.List<Node> nodes, int physicalVendor, int physicalProduct, boolean ambiguousPhysical) {
        updateTopology(focused, nodes, physicalVendor, physicalProduct, ambiguousPhysical, physicalEpoch, detachedAt, false);
    }

    void inputRemoved(int id, long now) {
        removedNodes.add(id);
        markRemovedTime(id, now);
    }

    private void markRemovedTime(int id, long now) {
        Long prior = removedAt.remove(id);
        removedAt.put(id, prior == null ? now : Math.max(prior, now));
        // Keep stale-event guards bounded even if many unrelated input devices cycle.
        while (removedAt.size() > 64) removedAt.remove(removedAt.keySet().iterator().next());
    }

    void inputAdded(int id) { removedNodes.remove(id); }

    void updateTopology(boolean focused, java.util.List<Node> nodes, int physicalVendor, int physicalProduct,
            boolean ambiguousPhysical, long epoch, long physicalDetachedAt, boolean blockLogicalFallback) {
        updateTopology(focused, nodes, physicalVendor, physicalProduct, ambiguousPhysical, epoch,
                physicalDetachedAt, blockLogicalFallback, 0);
    }

    void updateTopology(boolean focused, java.util.List<Node> nodes, int physicalVendor, int physicalProduct,
            boolean ambiguousPhysical, long epoch, long physicalDetachedAt, boolean blockLogicalFallback, long observedAt) {
        boolean newPhysicalLifetime = epoch != physicalEpoch && (physicalEpoch != 0 || deviceId != -1);
        physicalEpoch = epoch;
        detachedAt = Math.max(detachedAt, physicalDetachedAt);
        if (focused) {
            java.util.Set<Integer> observed = new java.util.HashSet<>();
            for (Node n : nodes) observed.add(n.id);
            removedNodes.retainAll(observed);
            // A real missing logical source is also a lifetime boundary if its
            // InputDeviceRemoved callback never arrived.
            for (int member : members) if (!observed.contains(member)) markRemovedTime(member, observedAt);
        }
        java.util.List<Node> candidates = new java.util.ArrayList<>();
        if (focused) for (Node n : nodes) {
            if (removedNodes.contains(n.id) || !supportedId(n.vendor,n.product) || (!n.gamepad && !n.joystick)) continue;
            if (physicalVendor >= 0 && (n.vendor != physicalVendor || n.product != physicalProduct)) continue;
            candidates.add(n);
        }
        Node selected = null;
        java.util.Set<Integer> next = new java.util.HashSet<>();
        java.util.Map<Integer,Node> nextNodes = new java.util.HashMap<>();
        if (!ambiguousPhysical && !blockLogicalFallback && (physicalVendor >= 0 || candidates.size() == 1)) for (Node n : candidates) {
            next.add(n.id);
            nextNodes.put(n.id, n);
            if (selected == null || n.rank() > selected.rank() ||
                    (n.rank() == selected.rank() && (n.id == deviceId || selected.id != deviceId && n.id < selected.id))) selected = n;
        }
        int id = selected == null ? -1 : selected.id;
        readiness = id != -1 ? "Live Kishi input (" + next.size() + " logical " + (next.size()==1 ? "source" : "sources") + ")" :
                blockLogicalFallback ? "Waiting for Kishi USB reattachment" :
                ambiguousPhysical || candidates.size() > 1 ? "Multiple controller inputs; attach one compatible Kishi" : "Waiting for Kishi input";
        Node oldPrimary = memberNodes.get(deviceId);
        Node newPrimary = nextNodes.get(id);
        boolean replacedPrimary = deviceId != -1 && id != -1 && (oldPrimary == null || !oldPrimary.sameTopology(newPrimary));
        if (replacedPrimary && deviceId == id) markRemovedTime(id, observedAt);
        boolean sameNodes = next.equals(members);
        if (sameNodes) for (Node n : nextNodes.values()) if (!n.sameTopology(memberNodes.get(n.id))) { sameNodes = false; break; }
        if (!newPhysicalLifetime && id == deviceId && sameNodes && analogLeft == (selected != null && selected.left) &&
                analogRight == (selected != null && selected.right)) return;
        if ((newPhysicalLifetime || replacedPrimary) && deviceId != -1) reports.update(ControllerReports.UNAVAILABLE);
        deviceId = id;
        members.clear(); members.addAll(next);
        memberNodes.clear(); memberNodes.putAll(nextNodes);
        nodeButtons.clear(); nodeArrows.clear();
        buttons = arrows = hatX = hatY = lt = rt = 0;
        lx = ly = rx = ry = 128;
        analogLeft = selected != null && selected.left;
        analogRight = selected != null && selected.right;
        publish();
    }

    void rejectedKey() { rawKeys++; }
    void rejectedMotion() { rawMotion++; }

    String readiness() { return readiness; }
    String diagnostics() {
        return "Input acquisition: " + readiness + " | USB attachment epoch " + physicalEpoch +
                " | raw key " + rawKeys + ", accepted " + acceptedKeys +
                " | raw motion " + rawMotion + ", accepted " + acceptedMotion +
                " | physical publications " + publications;
    }

    private boolean currentEvent(int id, long eventTime) {
        long cutoff = Math.max(detachedAt, focusLostAt);
        Long removed = removedAt.get(id);
        if (removed != null) cutoff = Math.max(cutoff, removed);
        return matches(id) && eventTime >= cutoff;
    }
    private static boolean supportedId(int vendor, int product) {
        return vendor == HyperSenseOutput.VENDOR_ID && product == HyperSenseOutput.PRODUCT_ID ||
                UsbController.approvedSensaInput(vendor, product);
    }
    static boolean isSupported(InputDevice device) {
        return device != null && supportedId(device.getVendorId(), device.getProductId());
    }

    boolean matches(int id) { return deviceId != -1 && (id == deviceId || members.contains(id)); }
    boolean matchesDevice(InputDevice device) {
        if (device == null || !matches(device.getId())) return false;
        Node node = memberNodes.get(device.getId());
        return node != null && device.getVendorId() == node.vendor && device.getProductId() == node.product &&
                java.util.Objects.equals(device.getDescriptor(), node.descriptor);
    }
    boolean key(KeyEvent event) {
        rawKeys++;
        long callback = callback();
        long age = callback == 0 ? -1 : (SystemClock.uptimeMillis() - event.getEventTime()) * 1_000_000L;
        if (!currentEvent(event.getDeviceId(), event.getEventTime())) return false;
        boolean down = event.getAction() == KeyEvent.ACTION_DOWN;
        if (down ? event.getRepeatCount() != 0 : event.getAction() != KeyEvent.ACTION_UP) { acceptedKeys++; return true; }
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
            case KeyEvent.KEYCODE_DPAD_UP: arrow(event.getDeviceId(), 1, down, callback, age); acceptedKeys++; return true;
            case KeyEvent.KEYCODE_DPAD_RIGHT: arrow(event.getDeviceId(), 2, down, callback, age); acceptedKeys++; return true;
            case KeyEvent.KEYCODE_DPAD_DOWN: arrow(event.getDeviceId(), 4, down, callback, age); acceptedKeys++; return true;
            case KeyEvent.KEYCODE_DPAD_LEFT: arrow(event.getDeviceId(), 8, down, callback, age); acceptedKeys++; return true;
            case KeyEvent.KEYCODE_BUTTON_MODE: acceptedKeys++; return true;
            default: return false;
        }
        int id = event.getDeviceId(), prior = nodeButtons.getOrDefault(id,0);
        nodeButtons.put(id, down ? prior|bit : prior&~bit);
        buttons = merged(nodeButtons);
        acceptedKeys++;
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
        rawMotion++;
        long callback = callback(), uptime = callback == 0 ? 0 : SystemClock.uptimeMillis();
        if (!currentEvent(event.getDeviceId(), event.getEventTime()) || event.getDeviceId() != deviceId || event.getActionMasked() != MotionEvent.ACTION_MOVE) return false;
        acceptedMotion++;
        for (int sample = 0; sample <= event.getHistorySize(); sample++) {
            long eventTime = sample == event.getHistorySize() ? event.getEventTime() : event.getHistoricalEventTime(sample);
            if (!currentEvent(event.getDeviceId(), eventTime)) continue;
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
        publications++;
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
