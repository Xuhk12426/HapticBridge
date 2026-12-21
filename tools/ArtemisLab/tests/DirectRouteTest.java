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
        assertEquals(5841, shadowOf(screen).getLastRequestedPermission().requestCode);
        DirectRoute.permission(5841, new int[]{PackageManager.PERMISSION_DENIED});
        assertTrue(DirectRoute.status().contains("current network"));
        DirectRoute.pause(screen);
    }

    @Test public void backgroundOfferWaitsForForegroundAndDelayedPermission() {
        offer("first-password");
        assertNull(shadowOf(activity).getLastRequestedPermission());
        assertTrue(shadowOf(manager).getNetworkCallbacks().isEmpty());
        DirectRoute.resume(activity);
        assertEquals(5841, shadowOf(activity).getLastRequestedPermission().requestCode);
        DirectRoute.pause(activity);
        shadowOf(activity.getApplication()).grantPermissions("android.permission.NEARBY_WIFI_DEVICES");
        DirectRoute.permission(5841, new int[]{PackageManager.PERMISSION_GRANTED});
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
        DirectRoute.permission(5841, new int[]{PackageManager.PERMISSION_DENIED});
        offer("second-password");
        assertTrue(shadowOf(manager).getNetworkCallbacks().isEmpty());
        assertFalse(original.isClosed());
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
