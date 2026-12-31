package dev.hapticbridge.mobile;

import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.hardware.usb.UsbDevice;
import android.hardware.usb.UsbManager;
import android.net.Uri;
import android.os.Build;
import android.os.SystemClock;
import dev.kishilab.diagnostics.HyperSenseOutput;
import dev.kishilab.diagnostics.PcmPlayback;
import dev.kishilab.diagnostics.SensaHdOutput;
import dev.kishilab.diagnostics.SensaPreviewTarget;
import dev.kishilab.diagnostics.SensaHdProtocol.Mode;
import dev.kishilab.diagnostics.SensaHdProtocol.Route;
import java.util.Collection;
import java.util.Collections;
import java.util.UUID;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Android USB discovery and permission orchestration, called on the main thread. */
final class UsbController implements AutoCloseable {
    private static final ExecutorService USB_WORKER =
            Executors.newSingleThreadExecutor(task -> new Thread(task, "hapticbridge-usb"));
    private static final String PERMISSION_ACTION = "dev.hapticbridge.mobile.USB_PERMISSION";

    private static volatile SensaApproval confirmedSensa;

    private static final class SensaApproval {
        final UsbDevice device;
        final Mode mode;
        final String reportedFirmware;
        final boolean universal;

        SensaApproval(UsbDevice device, Mode mode, String revision, boolean universal) {
            this.device = device;
            this.mode = mode;
            reportedFirmware = revision;
            this.universal = universal;
        }
    }

    private final Context context;
    private final UsbManager usb;
    final PlaybackSession<UsbDevice> session;
    private final Runnable changed;
    private UsbDevice controller;
    private OtgReadiness otg = OtgReadiness.UNKNOWN;
    private PendingIntent permissionCallback;
    private Uri permissionRequest;

    private final BroadcastReceiver topology = new BroadcastReceiver() {
        @Override public void onReceive(Context context, Intent intent) {
            UsbDevice event = intent.getParcelableExtra(UsbManager.EXTRA_DEVICE);
            UsbDevice removed = UsbManager.ACTION_USB_DEVICE_DETACHED.equals(intent.getAction()) ? event : null;
            forgetSensa(removed);
            refresh(removed);
            changed.run();
        }
    };

    UsbController(Context context, Runnable changed) {
        this.context = context.getApplicationContext();
        this.changed = changed;
        usb = (UsbManager) this.context.getSystemService(Context.USB_SERVICE);
        session = new PlaybackSession<>(USB_WORKER, (device, clip, rate, stop, events) -> {
            HapticCurvePreferences.refresh(this.context);
            HyperSenseOutput.Events callbacks = new HyperSenseOutput.Events() {
                @Override public void initialized() { events.initialized(); }
                @Override public void progress(int packets, long firstNs, long lastNs) {
                    events.progress(packets, firstNs, lastNs);
                }
                @Override public void transferFailed() { events.transferFailed(); }
                @Override public void finished(PcmPlayback.Result result) { events.finished(result); }
            };
            OutputGate.INSTANCE.acquire(SystemClock.elapsedRealtimeNanos());
            try {
            SessionEvents.add(clip == null ? SessionEvents.Event.INITIALIZING : SessionEvents.Event.LOCAL_STARTED);
            if (stop.requestedAt() >= 0) return;
            if (!device.equals(findCompatible(usb)) || !usb.hasPermission(device))
                throw new java.io.IOException("Controller changed. Check USB access.");
            Mode mode = sensaMode(device);
            if (mode != null && sensaUniversal(device)) SensaHdOutput.runUniversal(usb, device, clip, null, stop, callbacks);
            else if (mode != null) SensaHdOutput.run(usb, device, clip, null, mode, stop, callbacks);
            else if (previewTarget(device) != null)
                HyperSenseOutput.runPreview(usb, device, clip, null, null, previewTarget(device), stop, callbacks);
            else HyperSenseOutput.run(usb, device, clip, rate, stop, callbacks);
            } catch (java.io.IOException | RuntimeException failure) {
                SessionEvents.add(SessionEvents.Event.LOCAL_FAILED);
                throw failure;
            } finally {
                if (clip != null) SessionEvents.add(SessionEvents.Event.LOCAL_FINISHED);
                OutputGate.INSTANCE.release();
            }
        }, SystemClock::elapsedRealtimeNanos, PcmPlayback.PACKETS_PER_SECOND,
                this::pairsPerFrame);
        UsbPermissionReceiver.owner = this;
        IntentFilter filter = new IntentFilter(UsbManager.ACTION_USB_DEVICE_ATTACHED);
        filter.addAction(UsbManager.ACTION_USB_DEVICE_DETACHED);
        this.context.registerReceiver(topology, filter);
    }

    void refresh() { refresh(null); }

    private void refresh(UsbDevice removed) {
        Collection<UsbDevice> peripherals = hostPeripherals(usb);
        boolean hasPeripheral = false;
        for (UsbDevice peripheral : peripherals) {
            if (!peripheral.equals(removed)) {
                hasPeripheral = true;
                break;
            }
        }
        // An empty device list and a launchable Vivo settings page cannot reveal the switch state.
        otg = OtgReadiness.resolve(hasPeripheral, OtgReadiness.UNKNOWN);
        update(selectCompatible(peripherals, removed));
    }

    OtgReadiness otgReadiness() { return otg; }

    static UsbDevice findCompatible(UsbManager usb) {
        return selectCompatible(hostPeripherals(usb), null);
    }

    private static Collection<UsbDevice> hostPeripherals(UsbManager usb) {
        return usb == null ? Collections.emptyList() : usb.getDeviceList().values();
    }

    private static UsbDevice selectCompatible(Collection<UsbDevice> peripherals, UsbDevice removed) {
        UsbDevice found = null;
        for (UsbDevice device : peripherals) {
            if (RenderingMode.selected == RenderingMode.SENSA ||
                    device.equals(removed) || !HyperSenseOutput.isCompatible(device)) continue;
            if (found == null || device.getDeviceName().compareTo(found.getDeviceName()) < 0) found = device;
        }
        if (found != null) return found; // Keep Profile E preferred when both are docked.
        for (UsbDevice device : peripherals) {
            if (RenderingMode.selected != RenderingMode.V2 && !device.equals(removed) &&
                    approvedSensa(device) && sensaUniversal(device) == (RenderingMode.selected == RenderingMode.UNIVERSAL))
                return device;
        }
        return null;
    }

    static final class InputAttachment {
        final UsbDevice device;
        final boolean ambiguous;
        InputAttachment(UsbDevice device, boolean ambiguous) { this.device=device; this.ambiguous=ambiguous; }
    }
    InputAttachment inputAttachment() {
        UsbDevice match = null;
        for (UsbDevice d : hostPeripherals(usb)) {
            if (!HyperSenseOutput.isCompatible(d) && Route.identify(d.getVendorId(), d.getProductId()) == null) continue;
            if (match != null) return new InputAttachment(null,true);
            match = d;
        }
        return new InputAttachment(match,false);
    }
    UsbDevice physicalDevice() {
        if (controller != null) return controller;
        for (UsbDevice device : hostPeripherals(usb))
            if (HyperSenseOutput.isCompatible(device) ||
                    Route.identify(device.getVendorId(), device.getProductId()) != null) return device;
        return null;
    }

    String unavailableReason() {
        for (UsbDevice device : hostPeripherals(usb)) {
            Route route = Route.identify(device.getVendorId(), device.getProductId());
            if (route != null) return route.title + (SensaHdOutput.isCandidate(device) ?
                    " · Attach only one Sensa controller." : " · Unsupported haptics interface. Check USB mode in Nexus.");
        }
        return "Attach a Kishi using USB";
    }

    UsbDevice sensaCandidate() {
        if (controller != null && !approvedSensa(controller)) return null;
        UsbDevice candidate = null;
        for (UsbDevice device : hostPeripherals(usb)) {
            if (!SensaHdOutput.isCandidate(device)) continue;
            if (candidate != null) return null;
            candidate = device;
        }
        return candidate;
    }

    private static boolean matches(UsbDevice original, UsbDevice current, Mode mode) {
        if (current == null || !original.equals(current) || original.getVendorId() != current.getVendorId()
                || original.getProductId() != current.getProductId() || !original.getVersion().equals(current.getVersion()))
            return false;
        Route route = Route.identify(current.getVendorId(), current.getProductId());
        return route != null && route.accepts(mode) && SensaHdOutput.isCandidate(current);
    }

    void confirmSensa(UsbDevice device, Mode mode, String revision) {
        if (device != null && matches(device, sensaCandidate(), mode)) {
            session.disconnect();
            confirmedSensa = new SensaApproval(device, mode, revision, false);
            refresh();
        }
    }

    void confirmSensaUniversal(UsbDevice device, String revision) {
        Route route = device == null ? null : Route.identify(device.getVendorId(), device.getProductId());
        if (route == null || !SensaHdOutput.isCandidate(device) || !device.equals(sensaCandidate())) return;
        Mode mode = dev.kishilab.diagnostics.SensaHdCapabilities.forApprovedRoute(route).mode;
        session.disconnect();
        confirmedSensa = new SensaApproval(device, mode, revision, true);
        refresh();
    }

    static SensaPreviewTarget previewTarget(UsbDevice device) {
        return RenderingMode.selected == RenderingMode.UNIVERSAL && device != null &&
                HyperSenseOutput.isCompatible(device) ? RenderingMode.preview : null;
    }

    String approvalSummary() {
        SensaPreviewTarget preview = previewTarget(controller);
        if (preview != null) return "Profile G · " + preview.label + "\nReconstruction preview through V2 Pro PCM";
        SensaApproval approval = confirmedSensa;
        if (approval == null || !matches(approval.device, controller, approval.mode)) return null;
        return (approval.universal ? "Profile G · Universal custom provider · " : "Profile F · Direct · ") +
                approval.mode.display + "\nFirmware " + approval.reportedFirmware + " · user entered";
    }

    void revokeSensa() {
        if (session.status().busy || (!approvedSensa(controller) && previewTarget(controller) == null)) return;
        session.disconnect();
        forgetSensa(controller);
        refresh();
    }

    static boolean approvedSensa(UsbDevice device) {
        return sensaMode(device) != null;
    }

    static Mode sensaMode(UsbDevice device) {
        SensaApproval approval = confirmedSensa;
        return approval != null && RenderingMode.selected != RenderingMode.V2 &&
                approval.universal == (RenderingMode.selected == RenderingMode.UNIVERSAL) &&
                matches(approval.device, device, approval.mode) ? approval.mode : null;
    }

    static boolean sensaUniversal(UsbDevice device) {
        SensaApproval approval = confirmedSensa;
        return approval != null && approval.universal && sensaMode(device) != null;
    }

    int pairsPerFrame(UsbDevice device) {
        Mode mode = sensaMode(device);
        return mode == null ? PcmPlayback.PAIRS_PER_PACKET : mode.pairs();
    }

    static boolean approvedSensaInput(int vendor, int product) {
        SensaApproval approval = confirmedSensa;
        return approval != null && approval.device.getVendorId() == vendor && approval.device.getProductId() == product;
    }

    static void forgetSensa(UsbDevice removed) {
        SensaApproval approval = confirmedSensa;
        if (removed != null && approval != null && removed.equals(approval.device)) confirmedSensa = null;
    }


    private void update(UsbDevice device) {
        if (controller != null && !controller.equals(device)) cancelPermissionCallback();
        if (!java.util.Objects.equals(controller, device))
            SessionEvents.add(device == null ? SessionEvents.Event.USB_DETACHED : SessionEvents.Event.USB_ATTACHED);
        controller = device;
        session.observeDevice(device, device != null && usb.hasPermission(device));
    }

    UsbDevice attached() { return controller; }

    String controllerName() {
        if (controller == null) return "No supported Kishi haptics attachment";
        String name = controller.getProductName();
        if (name != null && !name.isEmpty()) return name;
        return approvedSensa(controller) ? "Razer " + Route.identify(controller.getVendorId(), controller.getProductId()).title : "Razer Kishi V2 Pro";
    }

    private long requestDeadline;

    void checkRequest() {
        refresh(); // Android may have granted access without delivering the broadcast.
        if (permissionRequest == null) return;
        if (session.status().permission == PlaybackSession.Permission.GRANTED) cancelPermissionCallback();
        else if (android.os.SystemClock.elapsedRealtime() >= requestDeadline) {
            cancelPermissionCallback();
            session.permissionResult(controller, false, "No USB response. Retry access.");
        }
    }

    void requestPermission() {
        refresh();
        if (!session.requestPermission()) return;
        UsbPermissionReceiver.owner = this;
        permissionRequest = Uri.parse("hapticbridge://usb/" + UUID.randomUUID());
        Intent intent = new Intent(context, UsbPermissionReceiver.class)
                .setAction(PERMISSION_ACTION).setData(permissionRequest);
        int flags = PendingIntent.FLAG_ONE_SHOT;
        // Mutable so Android can supply its device and permission result. The receiver is explicit and private.
        if (Build.VERSION.SDK_INT >= 31) flags |= 0x02000000; // PendingIntent.FLAG_MUTABLE
        try {
            permissionCallback = PendingIntent.getBroadcast(context, 0, intent, flags);
            requestDeadline = android.os.SystemClock.elapsedRealtime() + 30000;
            usb.requestPermission(controller, permissionCallback);
        } catch (RuntimeException exception) {
            cancelPermissionCallback();
            session.permissionResult(controller, false, "Android could not request USB permission.");
        }
    }

    void permissionResult(Intent intent) {
        if (!PERMISSION_ACTION.equals(intent.getAction()) || permissionRequest == null ||
                !permissionRequest.equals(intent.getData())) return;
        UsbDevice requested = intent.getParcelableExtra(UsbManager.EXTRA_DEVICE);
        boolean granted = controller != null && controller.equals(requested) && usb.hasPermission(controller);
        cancelPermissionCallback();
        SessionEvents.add(granted ? SessionEvents.Event.PERMISSION_GRANTED : SessionEvents.Event.PERMISSION_DENIED);
        session.permissionResult(controller, granted, "USB permission was denied or canceled.");
        refresh();
        changed.run();
    }

    private void cancelPermissionCallback() {
        if (permissionCallback != null) permissionCallback.cancel();
        permissionCallback = null;
        permissionRequest = null;
    }

    @Override public void close() {
        session.close();
        if (!StreamingService.running) forgetSensa(controller);
        cancelPermissionCallback();
        if (UsbPermissionReceiver.owner == this) UsbPermissionReceiver.owner = null;
        context.unregisterReceiver(topology);
    }
}
