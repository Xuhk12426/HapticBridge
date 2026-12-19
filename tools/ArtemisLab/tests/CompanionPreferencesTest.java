package dev.hapticbridge.mobile;

import android.app.Activity;
import android.content.Context;
import android.content.SharedPreferences;
import java.util.HashMap;
import java.util.Map;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.Robolectric;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;
import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;

@RunWith(RobolectricTestRunner.class)
@Config(sdk = 33)
public class CompanionPreferencesTest {
    @Test public void migrationRemovesOnlyTheObsoleteComparisonSetting() {
        Activity activity = Robolectric.buildActivity(Activity.class).setup().get();
        SharedPreferences prefs = activity.getSharedPreferences("appearance_and_features", Context.MODE_PRIVATE);
        prefs.edit().putBoolean("matchLocalIntensity", true).putInt("strength", 67)
                .putInt("left", 32).putInt("right", 84).putInt("nativeSensitivity", 45)
                .putInt("appearance", 2).putInt("preset0", 73).putString("preset0Name", "Example")
                .putBoolean("gyro", true).putBoolean("reconnect", false).commit();
        Map<String, ?> expected = new HashMap<String, Object>(prefs.getAll());
        expected.remove("matchLocalIntensity");
        new CompanionScreen(activity);
        assertFalse(prefs.contains("matchLocalIntensity"));
        assertEquals(expected, prefs.getAll());
        new CompanionScreen(activity);
        assertEquals(expected, prefs.getAll());
    }
}
