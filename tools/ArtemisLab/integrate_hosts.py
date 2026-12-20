"""Connect the Compose host list to the pinned Artemis host manager."""


def integrate_hosts(output, replace):
    java = output / "app/src/main/java/com/limelight"
    pc = java / "PcView.java"
    text = pc.read_text(encoding="utf-8")
    start = text.index("    private void initializeViews() {")
    end = text.index("    @Override\n    protected void onCreate(", start)
    text = text[:start] + """    private dev.hapticbridge.mobile.ArtemisHostUi hostUi;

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
    library = java / "AppView.java"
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
