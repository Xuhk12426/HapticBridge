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
    private final ConnectivityManager manager;
    private final Handler main = new Handler(Looper.getMainLooper());
    private ConnectivityManager.NetworkCallback callback;
    private NetworkRequest request;
    private volatile Network network;
    private volatile String address;
    private volatile boolean stopped, attempted;
    private volatile WirelessReceiver previous;
    private volatile boolean switching;

    DirectRoute(Context context) { manager = context.getSystemService(ConnectivityManager.class); }

    static void resume(Activity activity) { foreground = activity; }
    static void pause(Activity activity) { if (foreground == activity) foreground = null; }

    static void permission(int code, int[] grants) {
        if (code != REQUEST || awaiting == null) return;
        DirectRoute route = awaiting;
        awaiting = null;
        if (grants.length > 0 && grants[0] == PackageManager.PERMISSION_GRANTED) route.request();
        else route.fallback();
    }

    void offer(WirelessReceiver source, byte[] data) {
        if (attempted || stopped) return;
        attempted = true;
        main.post(() -> {
            try {
                Activity activity = foreground;
                if (activity == null || stopped || source.isClosed()) return;
                JSONObject config = new JSONObject(new String(data, StandardCharsets.UTF_8));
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
                previous = source;
                address = endpoint;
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
            finally { java.util.Arrays.fill(data, (byte)0); }
        });
    }

    private void request() {
        if (stopped || previous == null || previous.isClosed()) { fallback(); return; }
        SessionEvents.add(SessionEvents.Event.HOTSPOT_REQUEST);
        callback = new ConnectivityManager.NetworkCallback() {
            @Override public void onAvailable(Network candidate) {
                if (callback != this || stopped) return;
                if (previous.isClosed() || !StreamingService.canSwitchNetwork()) { fallback(); return; }
                network = candidate;
                switching = true;
                previous.close();
            }
            @Override public void onLost(Network lost) { if (callback == this) fallback(); }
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

    void stop() { stopped = true; fallback(); }
}
