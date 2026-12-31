package dev.hapticbridge.mobile;

import android.app.Activity;
import android.content.Context;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.net.NetworkRequest;
import android.net.wifi.WifiNetworkSpecifier;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import org.json.JSONObject;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;

/** One system-approved Wi-Fi request per companion service. Credentials expire after 30 seconds. */
final class DirectRoute {
    interface Explanation { void explainRoute(Runnable ready); }
    static final int FOLLOW_PC = 0, ALLOW_HOTSPOT = 1, BLOCK_HOTSPOT = 2;
    static final String HOTSPOT_POLICY = "hotspotPolicy";
    private static int nextPermissionCode = 5841, awaitingCode = -1;
    private static final long OFFER_LIFETIME = 30000, MIGRATION_LIMIT = 15000;
    private static Activity foreground;
    private static DirectRoute awaiting;
    private static volatile DirectRoute active;
    private volatile String stage;
    static String status() {
        DirectRoute route = active;
        return route == null || route.stopped ? null : route.stage;
    }
    private final ConnectivityManager manager;
    private final SharedPreferences preferences;
    private final Handler main = new Handler(Looper.getMainLooper());
    private volatile ConnectivityManager.NetworkCallback callback;
    private volatile Network network;
    private volatile String address;
    private volatile boolean stopped, switching, routeReady;
    private final String fingerprint, token;
    private volatile WirelessReceiver previous, directReceiver;
    private NetworkRequest request;
    private byte[] pending;
    private WirelessReceiver pendingSource;
    private long expires, retryAt;
    private boolean denied, permissionPending, explaining;
    private volatile int failures, generation, policyGeneration;
    // A single-radio phone can lose the old socket before onAvailable.
    // Keep the one reconnect worker parked until the pinned probe finishes.
    boolean awaitingRoute() {
        return !stopped && !blocked() && callback != null && !routeReady;
    }

    DirectRoute(Context context, String fingerprint, String token) {
        manager = context.getSystemService(ConnectivityManager.class);
        preferences = context.getSharedPreferences("appearance_and_features", Context.MODE_PRIVATE);
        this.fingerprint = fingerprint;
        this.token = token;
        active = this;
        if (blocked()) stage = "PC hotspot blocked on this phone. Using the current network.";
    }

    static int hotspotPolicy(SharedPreferences prefs) {
        try {
            int value = prefs.getInt(HOTSPOT_POLICY, FOLLOW_PC);
            return value == ALLOW_HOTSPOT || value == BLOCK_HOTSPOT ? value : FOLLOW_PC;
        } catch (ClassCastException invalid) { return FOLLOW_PC; }
    }

    private boolean blocked() { return hotspotPolicy(preferences) == BLOCK_HOTSPOT; }

    static void setHotspotPolicy(Context context, int value) {
        // Preferences and negotiation callbacks are serialized on the main
        // looper. Re-enabling the preference must not revive an old offer.
        DirectRoute route = active;
        if (route != null && Looper.myLooper() != Looper.getMainLooper()) {
            Context app = context.getApplicationContext();
            route.main.post(() -> setHotspotPolicy(app, value));
            return;
        }
        SharedPreferences prefs = context.getSharedPreferences("appearance_and_features", Context.MODE_PRIVATE);
        int policy = value == ALLOW_HOTSPOT || value == BLOCK_HOTSPOT ? value : FOLLOW_PC;
        int old = hotspotPolicy(prefs);
        prefs.edit().putInt(HOTSPOT_POLICY, policy).apply();
        if (route != null && policy != old) {
            if (old == BLOCK_HOTSPOT || policy == BLOCK_HOTSPOT) ++route.policyGeneration;
            route.policyChanged();
        }
    }

    private synchronized boolean established() {
        return network != null && routeReady && !switching;
    }

    private synchronized void policyChanged() {
        if (stopped) return;
        if (blocked()) {
            // Do not interrupt an already authenticated, working stream. The
            // next reconnect will use the ordinary network instead.
            if (established()) {
                discardPending();
                stage = "PC hotspot connected. New hotspot requests blocked; reconnect uses the ordinary network.";
            } else {
                if (pending != null || request != null || callback != null || switching || explaining || permissionPending || awaiting == this)
                    release(false);
                stage = "PC hotspot blocked on this phone. Using the current network.";
            }
        } else if (established()) {
            stage = "Direct connection established — PC hotspot";
        } else if (callback == null && pending == null && request == null) {
            stage = null; // Await a fresh authenticated offer from the current PC.
        }
    }

    static void resume(Activity activity) {
        foreground = activity;
        if (active != null) active.processPending();
    }
    static void pause(Activity activity) { if (foreground == activity) foreground = null; }

    static void permission(int code, int[] grants) {
        if (code != awaitingCode || awaiting == null) return;
        DirectRoute route = awaiting;
        awaiting = null;
        awaitingCode = -1;
        route.permissionPending = false;
        if (route.stopped || route.blocked()) { route.policyChanged(); return; }
        if (grants.length > 0 && grants[0] == PackageManager.PERMISSION_GRANTED) {
            if (route.foregroundAvailable()) route.request();
            else route.permissionPending = true;
        } else {
            route.denied = true;
            SessionEvents.metric(SessionEvents.Event.NETWORK_DENIED, 1);
            route.release(false);
        }
    }

    private boolean foregroundAvailable() {
        return foreground != null && !foreground.isFinishing() && !foreground.isDestroyed();
    }

    void offer(WirelessReceiver source, byte[] data) {
        final int policyAttempt = policyGeneration;
        if (blocked() || stopped) { Arrays.fill(data, (byte)0); return; }
        byte[] copy = data.clone();
        Arrays.fill(data, (byte)0);
        main.post(() -> {
            if (policyAttempt != policyGeneration || stopped || blocked() || denied || failures >= 2 || explaining || permissionPending || source.isClosed() || callback != null || awaiting == this) {
                Arrays.fill(copy, (byte)0);
                return;
            }
            discardPending();
            pending = copy;
            pendingSource = source;
            expires = SystemClock.elapsedRealtime() + OFFER_LIFETIME;
            main.postDelayed(this::expirePending, OFFER_LIFETIME);
            processPending();
        });
    }

    private void expirePending() {
        if (pending != null && SystemClock.elapsedRealtime() >= expires) discardPending();
        if ((explaining || permissionPending || awaiting == this) && SystemClock.elapsedRealtime() >= expires) release(false);
    }

    private void discardPending() {
        if (pending != null) Arrays.fill(pending, (byte)0);
        pending = null;
        pendingSource = null;
    }

    private void processPending() {
        expirePending();
        if (stopped || denied || !foregroundAvailable()) return;
        if (blocked()) { policyChanged(); return; }
        if (permissionPending) {
            if (SystemClock.elapsedRealtime() >= expires) { release(false); return; }
            permissionPending = false;
            request();
            return;
        }
        if (explaining || pending == null || callback != null || awaiting == this) return;
        if (pendingSource == null || pendingSource.isClosed()) { discardPending(); return; }
        long delay = retryAt - SystemClock.elapsedRealtime();
        if (delay > 0) {
            main.postDelayed(this::processPending, Math.min(delay, OFFER_LIFETIME));
            return;
        }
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
            stage = "Waiting for Wi-Fi approval. Approve a direct connection to your PC for a more stable connection, or decline to keep your current network.";
            previous = pendingSource;
            address = endpoint;
            if (foreground instanceof Explanation) {
                explaining = true;
                final int attempt = generation;
                ((Explanation)foreground).explainRoute(() -> {
                    if (attempt != generation || !explaining || stopped || blocked()) return;
                    explaining = false;
                    if (!foregroundAvailable() || previous.isClosed() || SystemClock.elapsedRealtime() >= expires) {
                        release(false);
                        return;
                    }
                    approve();
                });
            } else approve();
        } catch (RuntimeException | java.io.IOException | org.json.JSONException failure) { release(true); }
        finally { discardPending(); }
    }

    private void approve() {
        if (blocked()) { policyChanged(); return; }
        try {
            String permission = Build.VERSION.SDK_INT >= 33 ? "android.permission.NEARBY_WIFI_DEVICES"
                    : "android.permission.ACCESS_FINE_LOCATION";
            if (foreground.checkSelfPermission(permission) == PackageManager.PERMISSION_GRANTED) request();
            else {
                awaiting = this;
                // Never let a cancelled Android permission result approve a
                // later request after the user changes their hotspot policy.
                awaitingCode = nextPermissionCode++;
                if (nextPermissionCode > 65534) nextPermissionCode = 5841;
                foreground.requestPermissions(Build.VERSION.SDK_INT >= 31 && Build.VERSION.SDK_INT < 33
                        ? new String[]{permission, "android.permission.ACCESS_COARSE_LOCATION"} :
                        new String[]{permission}, awaitingCode);
            }
        } catch (RuntimeException failure) { release(true); }
    }

    private void request() {
        if (blocked()) { policyChanged(); return; }
        if (stopped || previous == null || previous.isClosed() || request == null ||
                SystemClock.elapsedRealtime() >= expires) { release(true); return; }
        SessionEvents.add(SessionEvents.Event.HOTSPOT_REQUEST);
        final int attempt = ++generation;
        callback = new ConnectivityManager.NetworkCallback() {
            @Override public void onAvailable(Network candidate) {
                if (callback != this || stopped || network != null) return;
                if (blocked()) { policyChanged(); return; }
                if (!StreamingService.canSwitchNetwork()) { release(true); return; }
                android.util.Log.i("HBRoute", "Candidate available, original closed=" + previous.isClosed());
                network = candidate;
                stage = "Verifying PC connection…";
                switching = true;
                main.postDelayed(() -> {
                    if (generation != attempt || !switching) return;
                    WirelessReceiver current = directReceiver;
                    release(true);
                    if (current != null) current.close();
                }, MIGRATION_LIMIT);
                String endpoint = address;
                WirelessReceiver original = previous;
                if (!original.routeProbeSupported) {
                    // Older hosts permit only one session and cannot preflight a second one.
                    routeReady = true;
                    original.close();
                    return;
                }
                new Thread(() -> {
                    boolean usable;
                    try {
                        usable = WirelessReceiver.probe(candidate.getSocketFactory(), endpoint, fingerprint, token);
                    } catch (java.io.IOException | RuntimeException error) { usable = false; }
                    final boolean accepted = usable;
                    main.post(() -> {
                        if (generation != attempt || callback != this || stopped) return;
                        if (blocked()) { policyChanged(); return; }
                        android.util.Log.i("HBRoute", "Pinned probe accepted=" + accepted);
                        if (!accepted) { release(true); return; }
                        routeReady = true;
                        original.close();
                    });
                }, "haptic-route-check").start();
            }
            @Override public void onLost(Network lost) {
                if (callback != this) return;
                WirelessReceiver current = directReceiver;
                release(true);
                if (current != null) current.close();
            }
            @Override public void onUnavailable() {
                if (callback != this) return;
                // Android does not distinguish rejection from timeout here. Avoid repeated prompts.
                denied = true;
                SessionEvents.metric(SessionEvents.Event.NETWORK_DENIED, 1);
                release(false);
            }
        };
        try { manager.requestNetwork(request, callback, main, 30000); }
        catch (RuntimeException error) { release(true); }
        finally { request = null; }
    }

    boolean switching() { return switching; }
    synchronized String target(WirelessReceiver receiver) {
        if (blocked()) {
            if (network != null || callback != null || switching) release(false);
            stage = "PC hotspot blocked on this phone. Using the current network.";
            return null;
        }
        Network route = network;
        if (route == null || !routeReady) return null;
        directReceiver = receiver;
        receiver.socketFactory = route.getSocketFactory();
        return address;
    }
    void bindSocket(java.net.Socket socket) throws java.io.IOException {
        Network route = network;
        if (route == null) throw new java.io.IOException("Direct network is unavailable.");
        route.bindSocket(socket);
    }

    // Native Artemis sockets require process binding. It is released on every fallback and stop.
    synchronized boolean verified() {
        Network route = network;
        if (blocked()) { policyChanged(); return false; }
        if (stopped || route == null || !manager.bindProcessToNetwork(route)) return false;
        switching = false;
        // A brief authenticated session must not reset the service retry budget.
        stage = "Direct connection established · PC hotspot";
        SessionEvents.add(SessionEvents.Event.DIRECT_VERIFIED);
        return true;
    }

    synchronized void fallback() { if (network != null || switching || callback != null) release(true); }

    private synchronized void release(boolean retry) {
        explaining = false;
        ++generation;
        stage = "Direct Wi-Fi unavailable. Using your current network when available.";
        if (!stopped) SessionEvents.add(SessionEvents.Event.HOTSPOT_FALLBACK);
        if (network != null && network.equals(manager.getBoundNetworkForProcess()))
            manager.bindProcessToNetwork(null);
        network = null;
        routeReady = false;
        directReceiver = null;
        switching = false;
        boolean lostOriginal = previous != null && previous.isClosed();
        previous = null;
        request = null;
        permissionPending = false;
        if (awaiting == this) { awaiting = null; awaitingCode = -1; }
        ConnectivityManager.NetworkCallback old = callback;
        callback = null;
        if (old != null) {
            try { manager.unregisterNetworkCallback(old); } catch (RuntimeException ignored) { }
        }
        if (retry) {
            android.util.Log.i("HBRoute", "Fallback, attempt " + (failures + 1));
            // A failed request that broke the original link must not interrupt fallback again.
            if (lostOriginal) denied = true;
            failures = Math.min(5, failures + 1);
            retryAt = SystemClock.elapsedRealtime() + Math.min(120000L, 15000L << (failures - 1));
        }
        discardPending();
    }

    void stop() {
        stopped = true;
        main.post(() -> { release(false); if (active == this) active = null; });
    }
}
