package dev.hapticbridge.mobile;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.hardware.usb.UsbDevice;
import android.hardware.usb.UsbManager;
import android.os.IBinder;
import android.os.PowerManager;
import android.os.SystemClock;
import dev.kishilab.diagnostics.HyperSenseOutput;
import dev.kishilab.diagnostics.LivePcmBuffer;
import dev.kishilab.diagnostics.PcmPlayback;

/** Owns the streaming session independently of the foreground Activity. */
public final class StreamingService extends Service {
    static volatile String status = "Disconnected";
    static volatile boolean authenticated;
    static final ControllerReports controllerReports = new ControllerReports();
    static volatile boolean running;
    static volatile int strength = 100;
    static volatile boolean autoReconnect = true;
    private static volatile int leftStrength = 100, rightStrength = 100;
    private volatile boolean stopping;
    private volatile WirelessReceiver receiver;
    private final StreamingUsbState<UsbDevice> usbState = new StreamingUsbState<>();
    private volatile String usbError;
    private volatile LivePcmBuffer buffer;
    private Thread worker;

    private static final java.util.concurrent.ThreadPoolExecutor DIAGNOSTICS =
            new java.util.concurrent.ThreadPoolExecutor(1, 1, 15, java.util.concurrent.TimeUnit.SECONDS,
                    new java.util.concurrent.ArrayBlockingQueue<>(16), task -> {
                Thread thread = new Thread(task, "haptic-diagnostics");
                thread.setDaemon(true);
                return thread;
            }, new java.util.concurrent.ThreadPoolExecutor.DiscardOldestPolicy());

    private void diagnostic(String message) {
        long timestamp = System.currentTimeMillis();
        android.util.Log.i("HapticBridgeStream", message);
        DIAGNOSTICS.execute(() -> {
            try {
                java.io.File directory = getExternalFilesDir(null);
                if (directory == null) return;
                java.io.File file = new java.io.File(directory, "haptic-stream-diagnostics.txt");
                try (java.io.FileOutputStream stream = new java.io.FileOutputStream(file, file.length() < 128 * 1024)) {
                    stream.write((timestamp + " " + message + "\n").getBytes(java.nio.charset.StandardCharsets.UTF_8));
                }
            } catch (java.io.IOException | SecurityException error) {
                android.util.Log.w("HapticBridgeStream", "Could not save streaming diagnostics", error);
            }
        });
    }

    private final BroadcastReceiver detach = new BroadcastReceiver() {
        @Override public void onReceive(Context context, Intent intent) {
            UsbDevice removed = intent.getParcelableExtra(UsbManager.EXTRA_DEVICE);
            usbState.detach(removed, SystemClock.elapsedRealtimeNanos());
        }
    };

    @Override public void onCreate() {
        super.onCreate();
        NotificationManager manager = (NotificationManager)getSystemService(NOTIFICATION_SERVICE);
        manager.createNotificationChannel(new NotificationChannel("haptics", "Haptic streaming",
                NotificationManager.IMPORTANCE_LOW));
        Intent open = new Intent(this, MainActivity.class)
                .addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        PendingIntent content = PendingIntent.getActivity(this, 0, open, PendingIntent.FLAG_IMMUTABLE);
        Intent stop = new Intent(this, StreamingService.class).setAction("stop");
        PendingIntent stopAction = PendingIntent.getService(this, 0, stop, PendingIntent.FLAG_IMMUTABLE);
        Notification notification = new Notification.Builder(this, "haptics")
                .setSmallIcon(android.R.drawable.stat_sys_data_bluetooth)
                .setContentTitle("HapticBridge Mobile")
                .setContentText("Wireless haptic streaming active")
                .setContentIntent(content)
                .addAction(new Notification.Action.Builder(null, "Stop", stopAction).build())
                .setOngoing(true).build();
        startForeground(1, notification);
        registerReceiver(detach, new IntentFilter(UsbManager.ACTION_USB_DEVICE_DETACHED));
    }

    @Override public int onStartCommand(Intent intent, int flags, int startId) {
        if (intent == null) { stopSelf(); return START_NOT_STICKY; }
        if ("stop".equals(intent.getAction())) {
            stopSession();
            stopSelf();
            return START_NOT_STICKY;
        }
        if (worker != null || running) {
            if (worker == null) stopSelf();
            return START_NOT_STICKY;
        }
        String host = intent.getStringExtra("host");
        String fingerprint = intent.getStringExtra("fingerprint");
        String token = intent.getStringExtra("token");
        strength = Math.max(0, Math.min(100, intent.getIntExtra("strength", 100)));
        UsbManager usb = (UsbManager)getSystemService(USB_SERVICE);
        if (host == null || fingerprint == null || token == null) {
            status = "Pairing information unavailable";
            stopSelf();
            return START_NOT_STICKY;
        }
        running = true;
        owner = this;
        PowerManager power = (PowerManager)getSystemService(POWER_SERVICE);
        PowerManager.WakeLock wake = power.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "HapticBridge:stream");
        wake.acquire();
        worker = new Thread(() -> {
            try {
                String[] address = { host };
                boolean[] retry = { false };
                WirelessReceiver.reconnect(() -> !stopping, () -> {
                    LivePcmBuffer current = new LivePcmBuffer();
                    buffer = current;
                    current.setStrength(strength);
                    current.setGripStrength(leftStrength, rightStrength);
                    WirelessReceiver network = new WirelessReceiver();
                    receiver = network;
                    if (stopping) {
                        network.close();
                        current.close();
                        receiver = null;
                        buffer = null;
                        return false;
                    }
                    status = "Connecting";
                    authenticated = false;
                    java.util.concurrent.atomic.AtomicBoolean networkEnded = new java.util.concurrent.atomic.AtomicBoolean();
                    java.util.concurrent.atomic.AtomicBoolean rejected = new java.util.concurrent.atomic.AtomicBoolean();
                    java.util.concurrent.atomic.AtomicBoolean paired = new java.util.concurrent.atomic.AtomicBoolean();
                    Thread receive = new Thread(() -> {
                        try (ListeningAudio listening = new ListeningAudio()) {
                            network.listening = listening::offer;
                            if (retry[0]) address[0] = HostDiscovery.locate(fingerprint, address[0]);
                            if (stopping) return;
                            network.receive(address[0], fingerprint, token, current, () -> {
                                diagnostic("Authenticated Windows Wi-Fi session");
                                authenticated = true;
                                if (!stopping) status = "Paired. Waiting for haptics";
                                paired.set(true);
                            }, controllerReports);
                        }
                        catch (WirelessReceiver.PairingException error) {
                            rejected.set(true);
                            if (!stopping) status = error.getMessage();
                        }
                        catch (java.io.EOFException error) {
                            if (!stopping) logLoss("Windows closed the stream. Reconnecting.");
                        }
                        catch (java.net.SocketTimeoutException error) {
                            if (!stopping) logLoss("Windows stopped responding. Reconnecting.");
                        }
                        catch (Exception error) {
                            if (!stopping) logLoss("Connection lost: " +
                                    (error.getMessage() == null ? error.getClass().getSimpleName() : error.getMessage()));
                        }
                        finally {
                            authenticated = false;
                            networkEnded.set(true);
                            current.close();
                            usbState.stop(SystemClock.elapsedRealtimeNanos());
                        }
                    }, "haptic-network");
                    receive.start();
                    try {
                        while (!stopping && !networkEnded.get()) {
                            if (!paired.get()) {
                                Thread.sleep(25);
                                continue;
                            }
                            UsbDevice attached = UsbController.findCompatible(usb);
                            if (attached == null || !usb.hasPermission(attached)) {
                                usbError = null;
                                if (!networkEnded.get())
                                    status = "Paired. Waiting for Kishi USB · " + network.receivedPackets + " PCM packets received";
                                Thread.sleep(50);
                                continue;
                            }
                            PcmPlayback.Stop stop = new PcmPlayback.Stop();
                            usbState.begin(attached, stop);
                            try {
                                if (stopping || networkEnded.get()) break;
                                if (!attached.equals(usb.getDeviceList().get(attached.getDeviceName()))) continue;
                                HyperSenseOutput.runLive(usb, attached, current, stop, new HyperSenseOutput.Events() {
                                    @Override public void initialized() {
                                        usbError = null;
                                        usbState.initialized(stop);
                                        status = "Streaming";
                                        diagnostic("HyperSense USB initialized");
                                    }
                                    @Override public void progress(int packets, long first, long last) {
                                    if (!stopping && !networkEnded.get()) status = "Streaming · " + current.underrunPairs() +
                                                " underrun pairs · " + current.timingRecoveries() + " timing recoveries · " +
                                                network.latePackets + " late packets";
                                        if (packets > 0 && packets % 960 == 0)
                                            diagnostic(streamStats(current, network, packets));
                                    }
                                    @Override public void transferFailed() {
                                        status = "USB transfer failed";
                                        diagnostic(status);
                                    }
                                });
                            } catch (java.io.IOException | SecurityException error) {
                                if (!stopping && !networkEnded.get()) {
                                    usbError = error.getMessage() == null ? "USB transfer failed" : error.getMessage();
                                    usbState.stop(SystemClock.elapsedRealtimeNanos());
                                    logLoss("USB playback paused. " + usbError);
                                    Thread.sleep(250);
                                }
                            } finally {
                                current.discard();
                                usbState.finish(stop);
                            }
                        }
                    } catch (Exception error) {
                        if (!stopping) logLoss("Playback stopped: " + error.getMessage());
                    } finally {
                        if (paired.get()) diagnostic(streamStats(current, network, -1));
                        network.close();
                        current.close();
                        try { receive.join(); } catch (InterruptedException ignored) { Thread.currentThread().interrupt(); }
                        receiver = null;
                        buffer = null;
                    }
                    retry[0] = true;
                    return !rejected.get() && autoReconnect;
                });
            } finally {
                wake.release();
                owner = null;
                running = false;
                stopSelf();
            }
        }, "haptic-stream");
        worker.start();
        return START_NOT_STICKY;
    }

    static boolean hyperSenseReady(UsbDevice controller) {
        StreamingService service = owner;
        return service != null && service.usbState.ready(controller);
    }

    static String hyperSenseError() {
        StreamingService service = owner;
        return service == null ? null : service.usbError;
    }

    private void logLoss(String message) {
        status = message;
        diagnostic(message);
    }

    private static String streamStats(LivePcmBuffer output, WirelessReceiver network, int usbPackets) {
        return "usbPackets=" + usbPackets + " receivedPackets=" + network.receivedPackets +
                " latePackets=" + network.latePackets + " gapPackets=" + network.missingPackets +
                " queueDiscardedPairs=" + output.droppedPairs() + " underrunPairs=" + output.underrunPairs() +
                " idleSilencePairs=" + output.idlePairs() + " timingRecoveries=" + output.timingRecoveries() +
                " concealedGapPairs=" + output.concealedPairs();
    }

    private void stopSession() {
        stopping = true;
        WirelessReceiver network = receiver;
        if (network != null) network.close();
        LivePcmBuffer current = buffer;
        if (current != null) current.close();
        usbState.stop(SystemClock.elapsedRealtimeNanos());
    }

    static void updateStrength(int value) {
        strength = value;
        StreamingService service = owner;
        if (service != null) {
            LivePcmBuffer current = service.buffer;
            if (current != null) current.setStrength(value);
        }
    }

    static void updateGrips(int left, int right) {
        leftStrength = left;
        rightStrength = right;
        StreamingService service = owner;
        LivePcmBuffer current = service == null ? null : service.buffer;
        if (current != null) current.setGripStrength(left, right);
    }

    private static volatile StreamingService owner;

    @Override public void onDestroy() {
        stopSession();
        unregisterReceiver(detach);
        if (running && !status.equals("Controller detached")) status = "Disconnected";
        super.onDestroy();
    }

    @Override public IBinder onBind(Intent intent) { return null; }
}
