package dev.hapticbridge.mobile;

/** Per-game commands travel only on the currently authenticated HapticBridge TLS session. */
public final class RemoteGameHaptics {
    public static final class Entry {
        public final String id, title, status;
        public final boolean launchEnabled;
        public final int currentStrength,currentMode;
        Entry(ControllerReports.GameEntry source) {
            id=source.id; title=source.title; status=source.status; launchEnabled=source.launchEnabled;
            currentStrength=source.currentStrength;currentMode=source.currentMode;
        }
    }
    private RemoteGameHaptics() { }
    public static boolean ready() {
        return StreamingService.running && StreamingService.controllerReports.gameControlProtocolSupported();
    }
    public static boolean optIn(android.content.Context context) {
        return context.getSharedPreferences("appearance_and_features", android.content.Context.MODE_PRIVATE)
                .getBoolean("remoteGameHapticsOptIn", false);
    }
    public static void setOptIn(android.content.Context context, boolean enabled) {
        context.getSharedPreferences("appearance_and_features", android.content.Context.MODE_PRIVATE)
                .edit().putBoolean("remoteGameHapticsOptIn", enabled).apply();
    }
    public static boolean apply(String gameId, int strength, boolean universalSpatial) {
        return ready() && StreamingService.controllerReports.requestGameControl(gameId, strength, universalSpatial);
    }
    public static boolean launch(String gameId) {
        return ready() && StreamingService.controllerReports.requestGameControl(gameId, 0, false, true);
    }
    public static boolean truncated() { return StreamingService.controllerReports.gameCatalogTruncated(); }
    private static java.util.List<ControllerReports.GameEntry> sourceCache;
    private static java.util.List<Entry> catalogCache=java.util.Collections.emptyList();
    public static synchronized java.util.List<Entry> catalog() {
        java.util.List<ControllerReports.GameEntry> source=StreamingService.controllerReports.gameCatalog();
        if(source==sourceCache)return catalogCache;
        java.util.ArrayList<Entry> result=new java.util.ArrayList<>(source.size());
        for (ControllerReports.GameEntry entry : source) result.add(new Entry(entry));
        sourceCache=source;
        catalogCache=java.util.Collections.unmodifiableList(result);
        return catalogCache;
    }
}
