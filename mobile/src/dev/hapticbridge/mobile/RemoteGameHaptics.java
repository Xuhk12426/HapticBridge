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
    public static final String STREAM_GAME_EXTRA = "dev.hapticbridge.mobile.STREAM_GAME";
    private static final GameStreamTicket streamingTicket = new GameStreamTicket();
    public static String beginStream(String gameId) { return beginStream(gameId,false); }
    public static String beginStream(String gameId,boolean remap) {
        if(!mayLaunch(gameId)) return null;
        return streamingTicket.begin(gameId,epoch(),System.nanoTime(),remap);
    }
    public static boolean remapping(String token) {
        return streamGame(token)!=null && streamingTicket.remapping(token,epoch(),System.nanoTime());
    }
    public static String streamGame(String token) {
        String id=streamingTicket.peek(token,epoch(),System.nanoTime());
        return mayLaunch(id)?id:null;
    }
    public static boolean consumeStream(String token) {
        String id=streamGame(token);
        return id!=null && id.equals(streamingTicket.take(token,epoch(),System.nanoTime())) && mayLaunch(id);
    }
    public static boolean connected() {
        return StreamingService.running && StreamingService.authenticated && StreamingService.activeAddress()!=null;
    }
    public static boolean ready() {
        return connected() && StreamingService.controllerReports.gameControlProtocolSupported();
    }
    public static long epoch() { return StreamingService.controllerReports.gameControlEpoch(); }
    public static boolean profiling() {
        if (StreamingService.hostProfiling()) return true;
        if (!ready()) return false;
        for (Entry e : catalog()) if (WirelessReceiver.PROFILING_WAIT.equals(e.status)) return true;
        return false;
    }
    public static final String ADAPTER_WAIT = WirelessReceiver.ADAPTER_WAIT;
    public static boolean maintenance() {
        if (StreamingService.hostMaintenance()) return true;
        if (!ready()) return false;
        for (Entry e : catalog()) if (ADAPTER_WAIT.equals(e.status)) return true;
        return false;
    }
    public static boolean mayLaunch(String gameId) {
        if (profiling() || maintenance() || !ready() || gameId == null) return false;
        for (Entry e : catalog()) if (e.id.equals(gameId) && e.launchEnabled) return true;
        return false;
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
        return !profiling() && !maintenance() && ready() && StreamingService.controllerReports.requestGameControl(gameId, strength, universalSpatial);
    }
    public static boolean launch(String gameId) {
        return mayLaunch(gameId) && StreamingService.controllerReports.requestGameControl(gameId, 0, false, true);
    }
    public static boolean catalogReceived() { return ready() && StreamingService.controllerReports.gameCatalogReceived(); }
    public static boolean truncated() { return ready() && StreamingService.controllerReports.gameCatalogTruncated(); }
    private static java.util.List<ControllerReports.GameEntry> sourceCache;
    private static java.util.List<Entry> catalogCache=java.util.Collections.emptyList();
    public static synchronized java.util.List<Entry> catalog() {
        if (!ready()) { sourceCache=null; catalogCache=java.util.Collections.emptyList(); return catalogCache; }
        java.util.List<ControllerReports.GameEntry> source=StreamingService.controllerReports.gameCatalog();
        if(source==sourceCache)return catalogCache;
        java.util.ArrayList<Entry> result=new java.util.ArrayList<>(source.size());
        for (ControllerReports.GameEntry entry : source) result.add(new Entry(entry));
        sourceCache=source;
        catalogCache=java.util.Collections.unmodifiableList(result);
        return catalogCache;
    }
}
