package dev.hapticbridge.mobile;

import android.app.Activity;
import android.content.pm.PackageManager;
import android.net.ConnectivityManager;
import android.net.Network;
import android.os.Looper;
import java.io.IOException;
import java.net.InetAddress;
import java.net.Socket;
import java.nio.charset.StandardCharsets;
import javax.net.SocketFactory;
import org.junit.After;
import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.Robolectric;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;
import org.robolectric.shadows.ShadowNetwork;
import static org.junit.Assert.*;
import static org.robolectric.Shadows.shadowOf;

@RunWith(RobolectricTestRunner.class)
@Config(sdk = 33)
public class DirectRouteTest {
    private Activity activity;
    private DirectRoute route;
    private WirelessReceiver original;
    private ConnectivityManager manager;
    private final String pin = new String(new char[64]).replace('\0', '0');

    @Before public void setup() {
        activity = Robolectric.buildActivity(Activity.class).setup().get();
        manager = activity.getSystemService(ConnectivityManager.class);
        DirectRoute.setHotspotPolicy(activity, DirectRoute.FOLLOW_PC);
        shadowOf(activity.getApplication()).denyPermissions("android.permission.NEARBY_WIFI_DEVICES");
        route = new DirectRoute(activity, pin, pin);
        original = new WirelessReceiver();
    }

    @After public void teardown() {
        DirectRoute.pause(activity);
        route.stop();
        shadowOf(Looper.getMainLooper()).idle();
    }

    private void offer(String password) {
        String json = "{\"Address\":\"192.168.137.1\",\"Ssid\":\"Test\",\"Security\":2,\"Password\":\"" +
                password + "\"}";
        route.offer(original, json.getBytes(StandardCharsets.UTF_8));
        shadowOf(Looper.getMainLooper()).idle();
    }

    public static class Explainer extends Activity implements DirectRoute.Explanation {
        Runnable ready;
        @Override public void explainRoute(Runnable ready) { this.ready = ready; }
    }

    @Test public void explanationComesBeforeApproval() {
        Explainer screen = Robolectric.buildActivity(Explainer.class).setup().get();
        DirectRoute.resume(screen);
        offer("first-password");
        assertNotNull(screen.ready);
        assertNull(shadowOf(screen).getLastRequestedPermission());
        screen.ready.run();
        int permission = shadowOf(screen).getLastRequestedPermission().requestCode;
        assertTrue(permission >= 5841);
        DirectRoute.permission(permission, new int[]{PackageManager.PERMISSION_DENIED});
        assertTrue(DirectRoute.status().contains("current network"));
        DirectRoute.pause(screen);
    }

    @Test public void backgroundOfferWaitsForForegroundAndDelayedPermission() {
        offer("first-password");
        assertNull(shadowOf(activity).getLastRequestedPermission());
        assertTrue(shadowOf(manager).getNetworkCallbacks().isEmpty());
        DirectRoute.resume(activity);
        int permission = shadowOf(activity).getLastRequestedPermission().requestCode;
        assertTrue(permission >= 5841);
        DirectRoute.pause(activity);
        shadowOf(activity.getApplication()).grantPermissions("android.permission.NEARBY_WIFI_DEVICES");
        DirectRoute.permission(permission, new int[]{PackageManager.PERMISSION_GRANTED});
        assertTrue(shadowOf(manager).getNetworkCallbacks().isEmpty());
        DirectRoute.resume(activity);
        assertEquals(1, shadowOf(manager).getNetworkCallbacks().size());
        offer("first-password");
        assertEquals(1, shadowOf(manager).getNetworkCallbacks().size());
    }

    @Test public void lossDuringApprovalParksRetryUntilStop() {
        shadowOf(activity.getApplication()).grantPermissions("android.permission.NEARBY_WIFI_DEVICES");
        DirectRoute.resume(activity);
        offer("first-password");
        original.close();
        assertTrue(route.awaitingRoute());
        route.stop();
        assertFalse(route.awaitingRoute());
        shadowOf(Looper.getMainLooper()).idle();
        assertTrue(shadowOf(manager).getNetworkCallbacks().isEmpty());
    }

    @Test public void denialDoesNotRepeatTheSystemRequest() {
        DirectRoute.resume(activity);
        offer("first-password");
        DirectRoute.permission(shadowOf(activity).getLastRequestedPermission().requestCode,
                new int[]{PackageManager.PERMISSION_DENIED});
        offer("second-password");
        assertTrue(shadowOf(manager).getNetworkCallbacks().isEmpty());
        assertFalse(original.isClosed());
    }

    @Test public void blockRejectsOfferAndKeepsOrdinarySession() {
        DirectRoute.setHotspotPolicy(activity, DirectRoute.BLOCK_HOTSPOT);
        DirectRoute.resume(activity);
        byte[] credentials = "private-offer".getBytes(StandardCharsets.UTF_8);
        route.offer(original, credentials);
        assertArrayEquals(new byte[credentials.length], credentials);
        shadowOf(Looper.getMainLooper()).idle();
        assertNull(shadowOf(activity).getLastRequestedPermission());
        assertTrue(shadowOf(manager).getNetworkCallbacks().isEmpty());
        assertTrue(DirectRoute.status().contains("blocked"));
        assertFalse(original.isClosed());
        assertNull(route.target(new WirelessReceiver()));
    }

    @Test public void blockWipesBackgroundOfferAndDoesNotReviveCredentials() throws Exception {
        offer("first-password");
        java.lang.reflect.Field field = DirectRoute.class.getDeclaredField("pending");
        field.setAccessible(true);
        byte[] pending = (byte[])field.get(route);
        assertNotNull(pending);
        DirectRoute.setHotspotPolicy(activity, DirectRoute.BLOCK_HOTSPOT);
        assertArrayEquals(new byte[pending.length], pending);
        assertNull(field.get(route));
        DirectRoute.setHotspotPolicy(activity, DirectRoute.FOLLOW_PC);
        DirectRoute.resume(activity);
        assertNull(shadowOf(activity).getLastRequestedPermission());
        offer("fresh-password");
        assertNotNull(shadowOf(activity).getLastRequestedPermission());
    }

    @Test public void blockCancelsExplanationAndStalePermissionResult() {
        Explainer screen = Robolectric.buildActivity(Explainer.class).setup().get();
        DirectRoute.resume(screen);
        offer("first-password");
        Runnable cancelledExplanation = screen.ready;
        assertNotNull(cancelledExplanation);
        DirectRoute.setHotspotPolicy(screen, DirectRoute.BLOCK_HOTSPOT);
        cancelledExplanation.run();
        assertNull(shadowOf(screen).getLastRequestedPermission());
        DirectRoute.setHotspotPolicy(screen, DirectRoute.ALLOW_HOTSPOT);
        offer("second-password");
        screen.ready.run();
        int cancelledPermission = shadowOf(screen).getLastRequestedPermission().requestCode;
        DirectRoute.setHotspotPolicy(screen, DirectRoute.BLOCK_HOTSPOT);
        DirectRoute.setHotspotPolicy(screen, DirectRoute.FOLLOW_PC);
        offer("third-password");
        screen.ready.run();
        int currentPermission = shadowOf(screen).getLastRequestedPermission().requestCode;
        assertNotEquals(cancelledPermission, currentPermission);
        DirectRoute.permission(cancelledPermission, new int[]{PackageManager.PERMISSION_GRANTED});
        assertTrue(shadowOf(manager).getNetworkCallbacks().isEmpty());
        DirectRoute.permission(currentPermission, new int[]{PackageManager.PERMISSION_GRANTED});
        assertEquals(1, shadowOf(manager).getNetworkCallbacks().size());
        DirectRoute.pause(screen);
    }

    @Test public void blockCancelsNetworkRequestBeforeAvailability() {
        shadowOf(activity.getApplication()).grantPermissions("android.permission.NEARBY_WIFI_DEVICES");
        DirectRoute.resume(activity);
        offer("first-password");
        ConnectivityManager.NetworkCallback oldCallback = shadowOf(manager).getNetworkCallbacks().iterator().next();
        DirectRoute.setHotspotPolicy(activity, DirectRoute.BLOCK_HOTSPOT);
        assertTrue(shadowOf(manager).getNetworkCallbacks().isEmpty());
        oldCallback.onAvailable(ShadowNetwork.newInstance(23));
        assertFalse(route.awaitingRoute());
        assertFalse(original.isClosed());
        assertNull(route.target(new WirelessReceiver()));
    }

    @Test public void queuedOfferSurvivesFollowToAllow() {
        byte[] data = "{\"Address\":\"192.168.137.1\",\"Ssid\":\"Test\",\"Security\":2,\"Password\":\"queued-password\"}"
                .getBytes(StandardCharsets.UTF_8);
        route.offer(original, data);
        DirectRoute.setHotspotPolicy(activity, DirectRoute.ALLOW_HOTSPOT);
        shadowOf(Looper.getMainLooper()).idle();
        DirectRoute.resume(activity);
        assertNotNull(shadowOf(activity).getLastRequestedPermission());
        assertArrayEquals(new byte[data.length], data);
    }
    @Test public void queuedOfferCannotSurviveABlockAndUnblock() {
        byte[] offer = "{\"Address\":\"192.168.137.1\",\"Ssid\":\"Test\",\"Security\":2,\"Password\":\"queued-password\"}"
                .getBytes(StandardCharsets.UTF_8);
        route.offer(original, offer);
        DirectRoute.setHotspotPolicy(activity, DirectRoute.BLOCK_HOTSPOT);
        DirectRoute.setHotspotPolicy(activity, DirectRoute.FOLLOW_PC);
        shadowOf(Looper.getMainLooper()).idle();
        DirectRoute.resume(activity);
        assertTrue(shadowOf(manager).getNetworkCallbacks().isEmpty());
        assertNull(shadowOf(activity).getLastRequestedPermission());
        assertArrayEquals(new byte[offer.length], offer);
    }

    @Test public void blockPreservesEstablishedRouteUntilReconnect() throws Exception {
        // Controlled state at the real verified() entry point. Robolectric
        // need not negotiate a physical system-approved Wi-Fi network.
        Network candidate = ShadowNetwork.newInstance(24);
        java.lang.reflect.Field networkField = DirectRoute.class.getDeclaredField("network");
        networkField.setAccessible(true);
        networkField.set(route, candidate);
        java.lang.reflect.Field readyField = DirectRoute.class.getDeclaredField("routeReady");
        readyField.setAccessible(true);
        readyField.setBoolean(route, true);
        java.lang.reflect.Field switchingField = DirectRoute.class.getDeclaredField("switching");
        switchingField.setAccessible(true);
        switchingField.setBoolean(route, true);
        assertTrue(route.verified());
        DirectRoute.setHotspotPolicy(activity, DirectRoute.BLOCK_HOTSPOT);
        assertEquals(candidate, networkField.get(route));
        assertEquals(candidate, manager.getBoundNetworkForProcess());
        assertTrue(DirectRoute.status().contains("connected"));
        // A later reconnect does not target the app's old hotspot network.
        assertNull(route.target(new WirelessReceiver()));
        assertNull(networkField.get(route));
        assertNull(manager.getBoundNetworkForProcess());
    }

    @Test public void policyPersistsAndInvalidValueDefaultsToFollowPc() {
        android.content.SharedPreferences prefs = activity.getSharedPreferences("appearance_and_features", Activity.MODE_PRIVATE);
        assertEquals(DirectRoute.FOLLOW_PC, DirectRoute.hotspotPolicy(prefs));
        DirectRoute.setHotspotPolicy(activity, DirectRoute.ALLOW_HOTSPOT);
        assertEquals(DirectRoute.ALLOW_HOTSPOT, DirectRoute.hotspotPolicy(prefs));
        DirectRoute.setHotspotPolicy(activity, DirectRoute.BLOCK_HOTSPOT);
        assertEquals(DirectRoute.BLOCK_HOTSPOT, DirectRoute.hotspotPolicy(prefs));
        prefs.edit().putInt(DirectRoute.HOTSPOT_POLICY, 99).apply();
        assertEquals(DirectRoute.FOLLOW_PC, DirectRoute.hotspotPolicy(prefs));
    }

    @Test public void failedCandidateKeepsOriginalAndChangedCredentialsRespectBackoff() throws Exception {
        shadowOf(activity.getApplication()).grantPermissions("android.permission.NEARBY_WIFI_DEVICES");
        original.routeProbeSupported = true;
        DirectRoute.resume(activity);
        offer("first-password");
        ConnectivityManager.NetworkCallback callback = shadowOf(manager).getNetworkCallbacks().iterator().next();
        Network candidate = ShadowNetwork.newInstance(42);
        ((ShadowNetwork) org.robolectric.shadow.api.Shadow.extract(candidate)).setSocketFactory(new SocketFactory() {
            @Override public Socket createSocket() throws IOException { throw new IOException("simulated route failure"); }
            @Override public Socket createSocket(String h, int p) throws IOException { throw new IOException(); }
            @Override public Socket createSocket(String h, int p, InetAddress l, int lp) throws IOException { throw new IOException(); }
            @Override public Socket createSocket(InetAddress h, int p) throws IOException { throw new IOException(); }
            @Override public Socket createSocket(InetAddress h, int p, InetAddress l, int lp) throws IOException { throw new IOException(); }
        });
        callback.onAvailable(candidate);
        long deadline = System.nanoTime() + 3000000000L;
        while (!shadowOf(manager).getNetworkCallbacks().isEmpty() && System.nanoTime() < deadline) {
            Thread.sleep(10);
            shadowOf(Looper.getMainLooper()).idle();
        }
        assertTrue(shadowOf(manager).getNetworkCallbacks().isEmpty());
        assertFalse(original.isClosed());
        assertNull(manager.getBoundNetworkForProcess());
        offer("first-password");
        assertTrue(shadowOf(manager).getNetworkCallbacks().isEmpty());
        offer("changed-password");
        assertTrue(shadowOf(manager).getNetworkCallbacks().isEmpty());
        shadowOf(Looper.getMainLooper()).idleFor(java.time.Duration.ofSeconds(16));
        assertEquals(1, shadowOf(manager).getNetworkCallbacks().size());
        assertFalse(original.isClosed());
    }
}
