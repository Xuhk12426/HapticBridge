package dev.hapticbridge.mobile;

import android.content.Context;
import android.content.SharedPreferences;
import dev.kishilab.diagnostics.HapticResponseCurve;

/** Separate F/G response settings; never consulted by Profile E. */
final class HapticCurvePreferences {
    private static String key(boolean universal) { return universal ? "hapticResponseG.v1" : "hapticResponseF.v1"; }

    static HapticResponseCurve read(SharedPreferences prefs, boolean universal) {
        try { return HapticResponseCurve.decode(prefs.getString(key(universal), null)); }
        catch (ClassCastException invalid) { return HapticResponseCurve.IDENTITY; }
    }

    static void save(SharedPreferences prefs, boolean universal, HapticResponseCurve curve) {
        if (curve.isIdentity()) prefs.edit().remove(key(universal)).apply();
        else prefs.edit().putString(key(universal), curve.encode()).apply();
        HapticResponseCurve.configure(universal, curve);
    }

    static void refresh(Context context) {
        SharedPreferences prefs = context.getSharedPreferences("appearance_and_features", Context.MODE_PRIVATE);
        HapticResponseCurve.configure(false, read(prefs, false));
        HapticResponseCurve.configure(true, read(prefs, true));
    }
}