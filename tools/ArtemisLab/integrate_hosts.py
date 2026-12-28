"""Connect the Compose host list to the pinned Artemis host manager."""


def integrate_hosts(output, replace):
    java = output / "app/src/main/java/com/limelight"
    pc = java / "PcView.java"
    text = pc.read_text(encoding="utf-8")
    start = text.index("    private void initializeViews() {")
    end = text.index("    @Override\n    protected void onCreate(", start)
    text = text[:start] + """    private dev.hapticbridge.mobile.ArtemisHostUi hostUi;
    private boolean hbQuickOpened;

    private final android.os.Handler discoveryHandler = new android.os.Handler(android.os.Looper.getMainLooper());
    private final Runnable updateDiscovery = new Runnable() {
        @Override public void run() {
            if (!runningPolling || hostUi == null) return;
            hostUi.discovery(managerBinder == null ? 0 : managerBinder.discoveryState());
            discoveryHandler.postDelayed(this, 1000);
        }
    };

    private void initializeViews() {
        hostUi = new dev.hapticbridge.mobile.ArtemisHostUi(this, this::hostAction);
        setContentView(hostUi.getView());
        UiHelper.notifyNewRootView(this);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) setShouldDockBigOverlays(false);
        PreferenceManager.setDefaultValues(this, R.xml.preferences, false);
        refreshHostUi();
    }

    private void refreshHostUi() {
        if (hostUi == null || pcGridAdapter == null) return;
        java.util.ArrayList<dev.hapticbridge.mobile.ArtemisHostRow> rows = new java.util.ArrayList<>();
        for (int i = 0; i < pcGridAdapter.getCount(); i++) {
            ComputerDetails d = ((ComputerObject) pcGridAdapter.getItem(i)).details;
            boolean online = d.state == ComputerDetails.State.ONLINE;
            boolean paired = d.pairState == PairState.PAIRED;
            String status = !online ? (d.state == ComputerDetails.State.OFFLINE ? "Offline" : "Checking") :
                    paired ? (d.runningGameId != 0 ? "Online · Game running" : "Online · Paired") : "Online · Pairing required";
            rows.add(new dev.hapticbridge.mobile.ArtemisHostRow(d.uuid,
                    d.name == null ? "Host" : d.name, (managerBinder != null && managerBinder.wasSavedAtStartup(d.uuid) ? "Saved · " : "Discovered · ") + status, online, paired, d.runningGameId != 0));
        }
        hostUi.update(rows);
        maybeOpenUnifiedGame();
    }

    private String hbStreamToken() {
        return getIntent().getStringExtra(dev.hapticbridge.mobile.RemoteGameHaptics.STREAM_GAME_EXTRA);
    }
    private void maybeOpenUnifiedGame() {
        String token = hbStreamToken();
        if (hbQuickOpened || managerBinder == null || pcGridAdapter == null ||
                dev.hapticbridge.mobile.RemoteGameHaptics.streamGame(token) == null) return;
        dev.hapticbridge.mobile.GameStreamBinding link =
            dev.hapticbridge.mobile.UnifiedGameStream.mapping(this, token);
        ComputerDetails only = null;
        int eligible = 0;
        for (int i = 0; i < pcGridAdapter.getCount(); i++) {
            ComputerDetails candidate = ((ComputerObject)pcGridAdapter.getItem(i)).details;
            if (!dev.hapticbridge.mobile.UnifiedGameStream.eligible(this, token, candidate)) continue;
            if (link != null) {
                if (dev.hapticbridge.mobile.UnifiedGameStream.mappedHost(this, token, candidate)) {
                    hbQuickOpened = true;
                    dev.hapticbridge.mobile.UnifiedGameStream.launchMapped(this, token, candidate, managerBinder);
                    return;
                }
            } else { only = candidate; eligible++; }
        }
        if (link == null && eligible == 1) {
            hbQuickOpened = true;
            doAppList(only, false, false);
        }
    }
    private boolean handleUnifiedHost(ComputerDetails computer, boolean showHidden) {
        String token = hbStreamToken();
        if (dev.hapticbridge.mobile.RemoteGameHaptics.streamGame(token) == null) return false;
        if (!dev.hapticbridge.mobile.UnifiedGameStream.eligible(this, token, computer)) {
            // Only a deliberately selected host can start the signed association.
            dev.hapticbridge.mobile.UnifiedGameStream.verifySelectedHost(this, token, computer,
                () -> handleUnifiedHost(computer, showHidden));
            return true;
        }
        dev.hapticbridge.mobile.GameStreamBinding link =
            dev.hapticbridge.mobile.UnifiedGameStream.mapping(this, token);
        hbQuickOpened = true;
        if (link != null) {
            if (dev.hapticbridge.mobile.UnifiedGameStream.mappedHost(this, token, computer))
                dev.hapticbridge.mobile.UnifiedGameStream.launchMapped(this, token, computer, managerBinder);
            else Toast.makeText(this,"This game is linked to a different host. Use Link / change streaming app.",Toast.LENGTH_LONG).show();
        } else doAppList(computer, false, showHidden);
        return true;
    }

    private void hostAction(String id, String action) {
        switch (action) {
            case "dashboard": onBackPressed(); return;
            case "retry": recreate(); return;
            case "add": startActivity(new Intent(this, AddComputerManually.class)); return;
            case "settings": startActivity(new Intent(this, StreamSettings.class)); return;
            case "profiles": startActivity(new Intent(this, ProfilesActivity.class)); return;
        }
        if (managerBinder == null) return;
        ComputerObject host = null;
        for (int i = 0; i < pcGridAdapter.getCount(); i++) {
            ComputerObject candidate = (ComputerObject) pcGridAdapter.getItem(i);
            if (id.equals(candidate.details.uuid)) { host = candidate; break; }
        }
        if (host == null) return;
        final ComputerObject selected = host;
        final ComputerDetails d = selected.details;
        if (("open".equals(action) || "games".equals(action) || "hidden".equals(action)) &&
                handleUnifiedHost(d, "hidden".equals(action))) return;
        switch (action) {
            case "open":
                if (d.state != ComputerDetails.State.ONLINE) return;
                if (d.pairState != PairState.PAIRED) doPair(d, null, null);
                else doAppList(d, false, false);
                break;
            case "games": doAppList(d, false, false); break;
            case "hidden": doAppList(d, false, true); break;
            case "pair": doPair(d, null, null); break;
            case "otp": doOTPPair(d); break;
            case "unpair": doUnpair(d); break;
            case "wake": doWakeOnLan(d); break;
            case "resume":
                ServerHelper.doStart(this, new NvApp("app", null, d.runningGameId, false), d, managerBinder, false);
                break;
            case "quit":
                UiHelper.displayQuitConfirmationDialog(this, () ->
                        ServerHelper.doQuit(this, d, new NvApp("app", null, 0, false), managerBinder, null), null);
                break;
            case "delete":
                if (!ActivityManager.isUserAMonkey())
                    UiHelper.displayDeletePcConfirmationDialog(this, d, () -> {
                        if (managerBinder != null) removeComputer(d);
                    }, null);
                break;
            case "details":
                Dialog.displayDialog(this, getString(R.string.title_details), d.toString(), false);
                break;
            case "network": ServerHelper.doNetworkTest(this); break;
            case "management":
                String url = selected.guessManagementUrl();
                if (url != null) HelpLauncher.launchUrl(this, url);
                else Toast.makeText(this, R.string.pcview_error_no_management_url, Toast.LENGTH_LONG).show();
                break;
        }
    }

""" + text[end:]
    text = text.replace("            runningPolling = true;", """            runningPolling = true;
            runOnUiThread(() -> {
                discoveryHandler.removeCallbacks(updateDiscovery);
                discoveryHandler.post(updateDiscovery);
            });
            String companionAddress = dev.hapticbridge.mobile.StreamingService.activeAddress();
            if (companionAddress != null) {
                ComputerManagerService.ComputerManagerBinder binder = managerBinder;
                new Thread(() -> {
                    try {
                        ComputerDetails candidate = new ComputerDetails();
                        candidate.manualAddress = new ComputerDetails.AddressTuple(companionAddress, NvHTTP.DEFAULT_HTTP_PORT);
                        if (binder != null) binder.addComputerBlocking(candidate);
                    } catch (InterruptedException stopped) { Thread.currentThread().interrupt(); }
                    catch (RuntimeException ignored) { /* mDNS continues independently */ }
                }, "Apollo-companion-discovery").start();
            }""")
    text = text.replace("            runningPolling = false;", "            runningPolling = false; discoveryHandler.removeCallbacks(updateDiscovery); if (hostUi != null) hostUi.discovery(0);")
    text = text.replace("    private RelativeLayout noPcFoundLayout;\n", "")
    text = text.replace("                    noPcFoundLayout.setVisibility(View.VISIBLE);\n", "")
    text = text.replace("            noPcFoundLayout.setVisibility(View.INVISIBLE);\n", "")
    text = text.replace("        pcGridAdapter.notifyDataSetChanged();\n",
                        "        pcGridAdapter.notifyDataSetChanged();\n        refreshHostUi();\n")
    pc.write_text(text, encoding="utf-8")
    # Keep upstream dismissal, focus, Help and closeDialogs semantics for PIN and stream errors.
    replace(pc, "import android.app.AlertDialog;", "import androidx.appcompat.app.AlertDialog;")
    replace(pc, "Context context = PcView.this;\n\n        LinearLayout layout = new LinearLayout(context);",
            """Context context = new android.view.ContextThemeWrapper(PcView.this,
                com.google.android.material.R.style.Theme_Material3_DayNight);

        LinearLayout layout = new LinearLayout(context);""")
    replace(pc, "new AlertDialog.Builder(context)",
            "new com.google.android.material.dialog.MaterialAlertDialogBuilder(context)")
    dialogs = java / "utils/Dialog.java"
    replace(dialogs, "import android.app.AlertDialog;", "import androidx.appcompat.app.AlertDialog;")
    replace(dialogs, "new AlertDialog.Builder(activity).create()",
            "new com.google.android.material.dialog.MaterialAlertDialogBuilder(new android.view.ContextThemeWrapper(activity, com.google.android.material.R.style.Theme_Material3_DayNight)).create()")
    replace(java / "EditProfileActivity.java", "new android.widget.EditText(this);",
            """new android.widget.EditText(new android.view.ContextThemeWrapper(this,
                com.google.android.material.R.style.Theme_Material3_Dark));""")
    replace(java / "EditProfileActivity.java", "new AlertDialog.Builder(this)",
            "new com.google.android.material.dialog.MaterialAlertDialogBuilder(new android.view.ContextThemeWrapper(this, com.google.android.material.R.style.Theme_Material3_Dark))")

    manager = java / "computers/ComputerManagerService.java"
    # Persist the certificate at successful PIN exchange, before a fresh poll or process exit.
    replace(pc, "managerBinder.getComputer(computer.uuid).serverCert = pm.getPairedCert();",
            """if (managerBinder == null || !managerBinder.savePairing(computer.uuid, pm.getPairedCert())) {
                                success = false;
                                throw new IOException("Apollo pairing could not be saved. Refresh the host and retry.");
                            }""")
    replace(manager, "        public ComputerDetails getComputer(String uuid) {",
            """        public boolean savePairing(String uuid, java.security.cert.X509Certificate certificate) {
            if (certificate == null || !getLocalDatabaseReference()) return false;
            try {
                synchronized (pollingTuples) {
                    ComputerDetails known = getComputer(uuid);
                    if (known == null || !dbManager.saveCertificate(uuid, certificate)) return false;
                    known.serverCert = certificate;
                    return true;
                }
            } finally { releaseLocalDatabaseReference(); }
        }

        public ComputerDetails getComputer(String uuid) {""")
    replace(java / "computers/ComputerDatabaseManager.java", "    public boolean updateComputer(ComputerDetails details) {",
            """    boolean saveCertificate(String uuid, X509Certificate certificate) {
        ContentValues values = new ContentValues();
        try {
            values.put(SERVER_CERT_COLUMN_NAME, certificate.getEncoded());
            return computerDb.update(COMPUTER_TABLE_NAME, values, COMPUTER_UUID_COLUMN_NAME + " = ?",
                    new String[] { uuid }) == 1;
        } catch (CertificateEncodingException | android.database.sqlite.SQLiteException error) {
            return false;
        }
    }

    public boolean updateComputer(ComputerDetails details) {""")
    replace(manager, "    private ComputerDatabaseManager dbManager;",
            """    private ComputerDatabaseManager dbManager;
    private final java.util.Set<String> savedAtStartup = new java.util.HashSet<>();
    private volatile int discoveryState;""")
    replace(manager, "    public class ComputerManagerBinder extends Binder {",
            """    public class ComputerManagerBinder extends Binder {
        public boolean wasSavedAtStartup(String uuid) { return savedAtStartup.contains(uuid); }
        public int discoveryState() { return discoveryState; }""")
    replace(manager, "        for (ComputerDetails computer : dbManager.getAllComputers()) {",
            """        for (ComputerDetails computer : dbManager.getAllComputers()) {
            savedAtStartup.add(computer.uuid);""")
    replace(manager, "            discoveryBinder.startDiscovery(MDNS_QUERY_PERIOD_MS);",
            """            discoveryState = 1;
            discoveryBinder.startDiscovery(MDNS_QUERY_PERIOD_MS);""")
    replace(manager, "            discoveryBinder.stopDiscovery();",
            """            discoveryState = 0;
            discoveryBinder.stopDiscovery();""")
    replace(manager, '                LimeLog.severe("mDNS discovery failed");',
            """                discoveryState = 2;
                LimeLog.severe("mDNS discovery failed");""")

    audio = java / "binding/audio/AndroidAudioRenderer.java"
    replace(audio, "                track = createAudioTrack(channelConfig, sampleRate, bufferSize, lowLatency);",
            """                track = createAudioTrack(channelConfig, sampleRate, bufferSize, lowLatency);
                track.setVolume(dev.hapticbridge.mobile.ArtemisAudio.enabled ? 1f : 0f);""")
    replace(pc, """        i.putExtra(AppView.SHOW_HIDDEN_APPS_EXTRA, showHiddenGames);
        startActivity(i);""", """        i.putExtra(AppView.SHOW_HIDDEN_APPS_EXTRA, showHiddenGames);
        String hbToken = hbStreamToken();
        if (dev.hapticbridge.mobile.UnifiedGameStream.eligible(this, hbToken, computer))
            i.putExtra(dev.hapticbridge.mobile.RemoteGameHaptics.STREAM_GAME_EXTRA, hbToken);
        startActivity(i);""")
    # Only the unified direct-launch preflight opts into exact peer pinning.
    # Existing Artemis pairing, discovery and ordinary launcher behavior remain unchanged.
    http = java / "nvstream/http/NvHTTP.java"
    replace(http, "    private X509Certificate serverCert;", """    private X509Certificate serverCert;
    private boolean hbStrictPin;
    public void requireHapticBridgePinnedCertificate() throws IOException {
        if (serverCert == null) throw new IOException("A paired Apollo certificate is required.");
        hbStrictPin = true;
    }""")
    replace(http, """            public void checkServerTrusted(X509Certificate[] certs, String authType) throws CertificateException {
                try {""", """            public void checkServerTrusted(X509Certificate[] certs, String authType) throws CertificateException {
                if (hbStrictPin) {
                    if (certs.length == 0 || serverCert == null || !certs[0].equals(serverCert))
                        throw new CertificateException("Server certificate mismatch");
                    return;
                }
                try {""")
    replace(http, """            public boolean verify(String hostname, SSLSession session) {
                try {""", """            public boolean verify(String hostname, SSLSession session) {
                if (hbStrictPin) {
                    try {
                        Certificate[] chain = session.getPeerCertificates();
                        return chain.length > 0 && chain[0].equals(NvHTTP.this.serverCert);
                    } catch (SSLPeerUnverifiedException error) { return false; }
                }
                try {""")
    replace(http, """                if (e.getErrorCode() == 401) {
                    // Cert validation error - fall back to HTTP""", """                if (e.getErrorCode() == 401 && hbStrictPin) throw e;
                if (e.getErrorCode() == 401) {
                    // Cert validation error - fall back to HTTP""")
    library = java / "AppView.java"
    replace(library, """        label.setText(computerName);

        this.prefConfig""", """        label.setText(computerName);
        String hbToken = getIntent().getStringExtra(dev.hapticbridge.mobile.RemoteGameHaptics.STREAM_GAME_EXTRA);
        String hbTitle = dev.hapticbridge.mobile.UnifiedGameStream.selectedGameTitle(hbToken);
        if (!hbTitle.isEmpty()) label.setText("Choose streaming app for " + hbTitle);

        this.prefConfig""")
    replace(library, """                AppObject app = (AppObject) appGridAdapter.getItem(pos);

                // Only open the context menu""", """                AppObject app = (AppObject) appGridAdapter.getItem(pos);
                String hbToken = getIntent().getStringExtra(dev.hapticbridge.mobile.RemoteGameHaptics.STREAM_GAME_EXTRA);
                if (hbToken != null) {
                    if (dev.hapticbridge.mobile.RemoteGameHaptics.streamGame(hbToken) == null) {
                        Toast.makeText(AppView.this,"PC launch request expired. Return to Play and retry.",Toast.LENGTH_LONG).show();
                        return;
                    }
                    dev.hapticbridge.mobile.UnifiedGameStream.linkAndLaunch(AppView.this, hbToken, computer, app.app, managerBinder);
                    return;
                }

                // Only open the context menu""")
    replace(library, """        menu.setHeaderTitle(selectedApp.app.getAppName());""",
            """        menu.setHeaderTitle(selectedApp.app.getAppName());
        if (dev.hapticbridge.mobile.UnifiedGameStream.mappedGame(this, computer, selectedApp.app) != null)
            menu.add(Menu.NONE, 901, 8, "PC game haptics");""")
    replace(library, """        int itemId = item.getItemId();
        switch (itemId) {""", """        int itemId = item.getItemId();
        if (itemId == 901) {
            String linkedGame = dev.hapticbridge.mobile.UnifiedGameStream.mappedGame(this, computer, app.app);
            if (linkedGame != null) dev.hapticbridge.mobile.LinkedGameHapticsUi.show(this, linkedGame);
            else Toast.makeText(this, "Game link or approval changed.", Toast.LENGTH_LONG).show();
            return true;
        }
        switch (itemId) {""")
    marker = "                getResources().getString(R.string.applist_refresh_msg), true);"
    replace(library, marker, marker + """
        SpinnerDialog pending = blockingLoadSpinner;
        new android.os.Handler(android.os.Looper.getMainLooper()).postDelayed(() -> {
            if (isDestroyed() || isFinishing() || pending == null || pending != blockingLoadSpinner) return;
            pending.dismiss();
            blockingLoadSpinner = null;
            new com.google.android.material.dialog.MaterialAlertDialogBuilder(
                    new android.view.ContextThemeWrapper(this, com.google.android.material.R.style.Theme_Material3_DayNight))
                    .setTitle("Apollo library unavailable")
                    .setMessage("Check Apollo and the selected Wi-Fi connection, then retry.")
                    .setPositiveButton("Retry", (dialog, which) -> recreate())
                    .setNegativeButton("Back", (dialog, which) -> finish())
                    .setOnCancelListener(dialog -> finish()).show();
        }, 15000);""")
    adapt_host_tests(output, replace)


def adapt_host_tests(output, replace):
    test = output / "app/src/test/java/com/limelight/profiles/ProfilesNavigationTest.java"
    replace(test, """    public void clickingProfileButton_launchesProfilesActivity() {
        prepareEnvironment();
        ActivityController<PcView> controller = Robolectric.buildActivity(PcView.class).setup();
        PcView pcView = controller.get();

        ExtendedFloatingActionButton btn = pcView.findViewById(R.id.profilesButton);
        assertNotNull("profilesButton not found", btn);

        btn.performClick();""", """    public void clickingProfileButton_launchesProfilesActivity() throws Exception {
        prepareEnvironment();
        ActivityController<PcView> controller = Robolectric.buildActivity(PcView.class).setup();
        PcView pcView = controller.get();
        // The Compose button delegates to the same host action.
        java.lang.reflect.Method action = PcView.class.getDeclaredMethod("hostAction", String.class, String.class);
        action.setAccessible(true);
        action.invoke(pcView, "", "profiles");""")
