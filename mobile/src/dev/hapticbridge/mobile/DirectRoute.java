package dev.hapticbridge.mobile;

import android.app.Activity;
import android.content.Context;
import android.content.pm.PackageManager;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.net.NetworkRequest;
import android.net.wifi.WifiNetworkSpecifier;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import org.json.JSONObject;
import java.nio.charset.StandardCharsets;

/** One system-approved Wi-Fi request per companion service. No persisted network password. */
final class DirectRoute {
    private static final int REQUEST = 5841;
    private static Activity foreground;
    private static DirectRoute awaiting;
    private static DirectRoute active;
    private final ConnectivityManager manager;
    private final Handler main = new Handler(Looper.getMainLooper());
    private ConnectivityManager.NetworkCallback callback;
    private NetworkRequest request;
    private volatile Network network;
    private volatile String address;
    private volatile boolean stopped, attempted;
    private volatile WirelessReceiver previous;
    private volatile WirelessReceiver directReceiver;
    private volatile boolean switching;

    DirectRoute(Context context) { manager = context.getSystemService(ConnectivityManager.class); active = this; }

    static void resume(Activity activity) { foreground = activity; if (active != null) active.processPending(); }
    static void pause(Activity activity) { if (foreground == activity) foreground = null; }

    static void permission(int code, int[] grants) {
        if (code != REQUEST || awaiting == null) return;
        DirectRoute route = awaiting;
        awaiting = null;
        if (grants.length > 0 && grants[0] == PackageManager.PERMISSION_GRANTED) route.request();
        else {
            route.denied = true;
            SessionEvents.metric(SessionEvents.Event.NETWORK_DENIED, 1);
            route.fallback();
        }
    }

    private byte[] pending;
    private WirelessReceiver pendingSource;
    private long expires;
    private boolean denied;
    private byte[] lastOfferDigest;

    private static byte[] digest(byte[] data) {
        try { return java.security.MessageDigest.getInstance("SHA-256").digest(data); }
        catch (java.security.NoSuchAlgorithmException impossible) { throw new AssertionError(impossible); }
    }

    void offer(WirelessReceiver source, byte[] data) {
        byte[] copy = data.clone();
        java.util.Arrays.fill(data, (byte)0);
        main.post(() -> {
            try {
                if (stopped || denied || source.isClosed()) return;
                byte[] offerDigest = digest(copy);
                if (attempted) {
                    if (network != null || callback != null || awaiting == this ||
                            java.util.Arrays.equals(lastOfferDigest, offerDigest)) return;
                    attempted = false;
                }
                lastOfferDigest = offerDigest;
                discardPending();
                pending = copy.clone();
                pendingSource = source;
                expires = android.os.SystemClock.elapsedRealtime() + 30000;
                main.postDelayed(this::expirePending, 30000);
                processPending();
            } finally { java.util.Arrays.fill(copy, (byte)0); }
        });
    }

    private void expirePending() {
        if (pending != null && android.os.SystemClock.elapsedRealtime() >= expires) discardPending();
    }

    private void discardPending() {
        if (pending != null) java.util.Arrays.fill(pending, (byte)0);
        pending = null;
        pendingSource = null;
    }

    private void processPending() {
        expirePending();
        Activity activity = foreground;
        if (pending == null || activity == null || stopped || attempted) return;
        if (pendingSource == null || pendingSource.isClosed()) { discardPending(); return; }
            try {
                JSONObject config = new JSONObject(new String(pending, StandardCharsets.UTF_8));
                String endpoint = config.getString("Address");
                WirelessReceiver.localAddress(endpoint);
                if (endpoint.equals(StreamingService.connectedAddress)) return;
                WifiNetworkSpecifier.Builder wifi = new WifiNetworkSpecifier.Builder().setSsid(config.getString("Ssid"));
                int security = config.getInt("Security");
                if (security == 3) wifi.setWpa3Passphrase(config.getString("Password"));
                else if (security == 2) wifi.setWpa2Passphrase(config.getString("Password"));
                else return;
                request = new NetworkRequest.Builder().addTransportType(NetworkCapabilities.TRANSPORT_WIFI)
                        .removeCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)
                        .setNetworkSpecifier(wifi.build()).build();
                previous = pendingSource;
                address = endpoint;
                attempted = true;
                String permission = Build.VERSION.SDK_INT >= 33 ? "android.permission.NEARBY_WIFI_DEVICES"
                        : "android.permission.ACCESS_FINE_LOCATION";
                if (activity.checkSelfPermission(permission) == PackageManager.PERMISSION_GRANTED) request();
                else {
                    awaiting = this;
                    activity.requestPermissions(Build.VERSION.SDK_INT >= 31 && Build.VERSION.SDK_INT < 33 ?
                            new String[]{permission, "android.permission.ACCESS_COARSE_LOCATION"} :
                            new String[]{permission}, REQUEST);
                }
            } catch (Exception failure) { fallback(); }
            finally { discardPending(); }
    }

    private void request() {
        if (stopped || previous == null || previous.isClosed()) { fallback(); return; }
        SessionEvents.add(SessionEvents.Event.HOTSPOT_REQUEST);
        callback = new ConnectivityManager.NetworkCallback() {
            @Override public void onAvailable(Network candidate) {
                if (callback != this || stopped || network != null) return;
                if (previous.isClosed() || !StreamingService.canSwitchNetwork()) { fallback(); return; }
                network = candidate;
                switching = true;
                previous.close();
            }
            @Override public void onLost(Network lost) {
                if (callback != this) return;
                WirelessReceiver current = directReceiver;
                fallback();
                if (current != null) current.close();
            }
            @Override public void onUnavailable() { if (callback == this) fallback(); }
        };
        try { manager.requestNetwork(request, callback, main, 30000); }
        catch (RuntimeException error) { fallback(); }
        finally { request = null; }
    }

    boolean switching() { return switching; }
    String target(WirelessReceiver receiver) {
        Network route = network;
        if (route == null) return null;
        directReceiver = receiver;
        receiver.socketFactory = route.getSocketFactory();
        return address;
    }

    // Called only after the original Windows certificate and companion token are verified.
    synchronized boolean verified() {
        Network route = network;
        if (stopped || route == null || !manager.bindProcessToNetwork(route)) return false;
        switching = false;
        SessionEvents.add(SessionEvents.Event.DIRECT_VERIFIED);
        return true;
    }

    synchronized void fallback() {
        if (!stopped) SessionEvents.add(SessionEvents.Event.HOTSPOT_FALLBACK);
        if (network != null && network.equals(manager.getBoundNetworkForProcess()))
            manager.bindProcessToNetwork(null);
        network = null;
        directReceiver = null;
        switching = false;
        main.post(() -> {
            if (awaiting == this) awaiting = null;
            if (callback != null) {
                try { manager.unregisterNetworkCallback(callback); } catch (RuntimeException ignored) { }
                callback = null;
            }
            request = null;
        });
    }

    void stop() {
        stopped = true;
        main.post(() -> { discardPending(); if (active == this) active = null; });
        fallback();
    }
}
