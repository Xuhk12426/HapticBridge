package dev.hapticbridge.mobile;

/** Persisted update state behind a string store so tests need no Android APIs. */
final class UpdateSettings {
    interface Store {
        String get(String key);
        void put(String key, String value);
    }

    static final int CHANNEL_STABLE = 0;
    static final int CHANNEL_PRERELEASE = 1;

    private static final long CHECK_INTERVAL_MILLIS = 6L * 60L * 60L * 1000L;

    private UpdateSettings() { }

    /** The stored channel, or a prerelease build defaulting to prerelease and a stable build to stable. */
    static int channel(Store store, UpdateVersion installed) {
        String stored = store.get("updateChannel");
        if ("0".equals(stored)) return CHANNEL_STABLE;
        if ("1".equals(stored)) return CHANNEL_PRERELEASE;
        return installed != null && !installed.pre.isEmpty() ? CHANNEL_PRERELEASE : CHANNEL_STABLE;
    }

    static void setChannel(Store store, int channel) {
        store.put("updateChannel", channel == CHANNEL_PRERELEASE ? "1" : "0");
    }

    static long lastCheck(Store store) {
        String stored = store.get("updateLastCheck");
        if (stored == null) return 0;
        try {
            return Long.parseLong(stored);
        } catch (NumberFormatException ignored) {
            return 0;
        }
    }

    static void setLastCheck(Store store, long millis) {
        store.put("updateLastCheck", Long.toString(millis));
    }

    static boolean checkDue(Store store, long now) {
        long last = lastCheck(store);
        return last == 0 || now - last >= CHECK_INTERVAL_MILLIS;
    }

    static String lastResult(Store store) {
        String stored = store.get("updateLastResult");
        return stored == null || stored.isEmpty() ? null : stored;
    }

    static void setLastResult(Store store, String value) {
        store.put("updateLastResult", value == null ? "" : value);
    }

    static String dismissed(Store store) {
        String stored = store.get("updateDismissed");
        return stored == null || stored.isEmpty() ? null : stored;
    }

    static void dismiss(Store store, String tag) {
        store.put("updateDismissed", tag);
    }
}