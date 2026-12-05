"""Prepare a private combined-source Artemis build from a pinned checkout."""
import argparse
import hashlib
import runpy
import shutil
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path
from zipfile import ZipFile

PIN = "c5cf27f4dc822db0e863c4691e7a70c74bea977a"
OPENSSL_MOONLIGHT_PIN = "31b700304a9eb2827516f52c33d9da0845fc1ece"
OPENSSL_MOONLIGHT_ZIP_SHA256 = "02806ad7893798fa7e4006130d0e2c288057f0f115c67dc49e33b76232073a27"
NATIVE_CORE = Path("app/src/main/jni/moonlight-core")
ANDROID = "{http://schemas.android.com/apk/res/android}"
ET.register_namespace("android", ANDROID)


def replace_once(path, before, after):
    text = path.read_text(encoding="utf-8")
    if text.count(before) != 1:
        raise RuntimeError(f"Unexpected upstream layout in {path}")
    path.write_text(text.replace(before, after), encoding="utf-8")


def apply_openssl_replacement(output, archive):
    destination = output / NATIVE_CORE / "openssl"
    prefix = f"moonlight-android-{OPENSSL_MOONLIGHT_PIN}/{NATIVE_CORE.as_posix()}/openssl/"
    with ZipFile(archive) as upstream:
        for entry in upstream.infolist():
            if entry.is_dir() or not entry.filename.startswith(prefix):
                continue
            path = destination / entry.filename.removeprefix(prefix)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(upstream.read(entry))
    replace_once(output / NATIVE_CORE / "Android.mk", "libopus libssl libcrypto cpufeatures",
                 "libopus libcrypto cpufeatures")


def dashboard_controls(output):
    main = output / "app/src/main"
    java = main / "java/com/limelight"
    layouts = main / "res/layout"
    (main / "res/values/hapticbridge.xml").write_text(
        '<resources><string name="hb_dashboard">HapticBridge dashboard</string></resources>\n', encoding="utf-8")
    button = """    <Button
        android:id="@+id/hapticBridgeDashboard"
        android:layout_width="wrap_content"
        android:layout_height="wrap_content"
        android:text="@string/hb_dashboard" />
"""
    host = layouts / "activity_pc_view.xml"
    replace_once(host, 'android:layout_below="@+id/settingsButton"',
                 'android:layout_below="@+id/hapticBridgeDashboard"')
    for name, anchor in (("activity_pc_view.xml", "@+id/settingsButton"), ("activity_app_view.xml", None)):
        layout = layouts / name
        text = layout.read_text(encoding="utf-8")
        root_end = text.rindex("</RelativeLayout>")
        placement = 'android:layout_centerHorizontal="true"'
        if anchor:
            placement += f' android:layout_below="{anchor}"'
        if not anchor:
            text = text.replace('android:layout_alignParentTop="true"', 'android:layout_below="@+id/hapticBridgeDashboard"', 1)
            root_end = text.rindex("</RelativeLayout>")
        layout.write_text(text[:root_end] + button.replace('android:text=', placement + ' android:text=') +
                          text[root_end:], encoding="utf-8")
    settings = layouts / "activity_stream_settings.xml"
    settings.write_text("""<LinearLayout xmlns:android="http://schemas.android.com/apk/res/android"
    android:layout_width="match_parent"
    android:layout_height="match_parent"
    android:orientation="vertical">
""" + button + """    <FrameLayout android:id="@+id/stream_settings"
        android:layout_width="match_parent" android:layout_height="0dp" android:layout_weight="1" />
</LinearLayout>
""", encoding="utf-8")
    for activity, layout in (("PcView", "pc_view"), ("AppView", "app_view"),
                             ("preferences/StreamSettings", "stream_settings")):
        anchor = f"        setContentView(R.layout.activity_{layout});"
        replace_once(java / f"{activity}.java", anchor, anchor +
                     "\n        findViewById(R.id.hapticBridgeDashboard).setOnClickListener(" +
                     "view -> dev.hapticbridge.mobile.ArtemisSession.dashboard(this));")


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("artemis", type=Path)
    args.add_argument("output", type=Path)
    args.add_argument("--working-tree", action="store_true", help="label an uncommitted local test build")
    args.add_argument("--openssl-moonlight-archive", type=Path,
                      help="use OpenSSL 4.0.2 from the pinned Moonlight Android source ZIP")
    options = args.parse_args()
    root = Path(__file__).resolve().parents[2]
    inputs = ["mobile/src", "mobile/hypersense/src", "mobile/assets", "mobile/AndroidManifest.xml",
              "src/HapticBridge.UI/Assets/RazerDualSenseInstaller.png", "LICENSE", "tools/ArtemisLab"]
    dirty = subprocess.check_output(["git", "-C", str(root), "status", "--porcelain", "--", *inputs],
                                    text=True).strip()
    if dirty and not options.working_tree:
        raise RuntimeError("Commit the combined-source inputs before preparing a reproducible lab build")
    source = options.artemis.resolve()
    output = options.output.resolve()
    revision = subprocess.check_output(["git", "-C", str(source), "rev-parse", "HEAD"], text=True).strip()
    if revision != PIN:
        raise RuntimeError(f"Expected Artemis {PIN}, found {revision}")
    if subprocess.check_output(["git", "-C", str(source), "status", "--porcelain"], text=True).strip():
        raise RuntimeError("Start from the clean pinned Artemis tree")
    submodules = subprocess.check_output(["git", "-C", str(source), "submodule", "status", "--recursive"], text=True)
    if not submodules.strip() or any(not line.startswith(" ") for line in submodules.splitlines()):
        raise RuntimeError("Initialize the pinned upstream submodules first")
    if output.exists() or source in output.parents or root in output.parents:
        raise RuntimeError("Choose a new output directory outside the checkouts")
    openssl_archive = options.openssl_moonlight_archive
    if openssl_archive and hashlib.sha256(openssl_archive.read_bytes()).hexdigest() != OPENSSL_MOONLIGHT_ZIP_SHA256:
        raise RuntimeError(f"Expected the pinned Moonlight Android source ZIP at {OPENSSL_MOONLIGHT_PIN}")
    ignore_generated = shutil.ignore_patterns(".git", ".gradle", "build", "local.properties")

    def ignore(directory, names):
        ignored = ignore_generated(directory, names)
        if openssl_archive and Path(directory) == source / NATIVE_CORE:
            ignored.add("openssl")
        return ignored

    shutil.copytree(source, output, ignore=ignore)
    if openssl_archive:
        apply_openssl_replacement(output, openssl_archive)
    for src in (root / "mobile/src", root / "mobile/hypersense/src"):
        shutil.copytree(src / "dev", output / "app/src/main/java/dev", dirs_exist_ok=True)
    license_file = next(p for p in root.glob("LICENSE*") if p.is_file())
    shutil.copyfile(license_file, output / "HapticBridge-LICENSE.txt")
    hb_logo = root / "src/HapticBridge.UI/Assets/RazerDualSenseInstaller.png"
    assets = output / "app/src/main/assets"
    assets.mkdir(exist_ok=True)
    shutil.copyfile(hb_logo, assets / "logo.png")
    for asset in (root / "mobile/assets").iterdir():
        if asset.is_file():
            shutil.copyfile(asset, assets / asset.name)

    manifest = output / "app/src/main/AndroidManifest.xml"
    merged = ET.parse(manifest)
    app = merged.find("application")
    # Keep saved HapticBridge authorization local in the combined experiment.
    app.set(ANDROID + "allowBackup", "false")
    for activity in app.findall("activity"):
        if activity.get(ANDROID + "name") == ".PcView":
            activity.set(ANDROID + "exported", "false")
            for intent in activity.findall("intent-filter"):
                activity.remove(intent)
        if activity.get(ANDROID + "name") == ".Game":
            activity.set(ANDROID + "exported", "false")
            activity.set(ANDROID + "supportsPictureInPicture", "false")
    hb = ET.parse(root / "mobile/AndroidManifest.xml").getroot()
    permissions = {p.get(ANDROID + "name") for p in merged.findall("uses-permission")}
    for element in hb.findall("uses-permission"):
        if element.get(ANDROID + "name") not in permissions:
            merged.getroot().insert(0, element)
    ET.SubElement(merged.getroot(), "uses-permission", {
        ANDROID + "name": "android.permission.FOREGROUND_SERVICE_CONNECTED_DEVICE"})
    for component in hb.find("application"):
        component.set(ANDROID + "name", "dev.hapticbridge.mobile" + component.get(ANDROID + "name"))
        if component.tag == "activity":
            component.set(ANDROID + "theme", "@android:style/Theme.Material.Light.NoActionBar")
            component.set(ANDROID + "label", "HapticBridge Streaming Lab")
        app.append(component)
    merged.write(manifest, encoding="utf-8", xml_declaration=True)

    gradle = output / "app/build.gradle"
    replace_once(gradle, 'applicationId "com.limelight"', 'applicationId "dev.hapticbridge.artemislab"')
    replace_once(gradle, "minSdk 21", "minSdk 29")
    replace_once(gradle, "versionCode = 57", "versionCode = 58")
    host_layout = output / "app/src/main/res/layout/activity_pc_view.xml"
    replace_once(host_layout, 'android:id="@+id/manuallyAddPc"',
                 'android:id="@+id/manuallyAddPc"\n        android:contentDescription="@string/title_add_pc"')
    mobile = output / "app/src/main/java/dev/hapticbridge/mobile"
    for name in ("HostAssociation.java", "ArtemisSession.java"):
        shutil.copyfile(root / "tools/ArtemisLab" / name, mobile / name)
    service = mobile / "StreamingService.java"
    replace_once(service, "\n                    authenticated = false;\n",
                 "\n                    authenticated = false;\n                    authenticatedFingerprint = null;\n")
    replace_once(service, "                                authenticated = true;",
                 "                                authenticatedFingerprint = fingerprint;\n"
                 "                                authenticated = true;")
    replace_once(service, "        connectedAddress = null;",
                 "        connectedAddress = null;\n        authenticatedFingerprint = null;")
    replace_once(service, "    static CortexConfiguration.Sensitivity nextSensitivity", """
    private static volatile String authenticatedFingerprint;

    static String authenticatedHostPin() {
        return authenticated ? authenticatedFingerprint : null;
    }

    static StreamingService artemisOwner() { return owner; }

    WirelessReceiver artemisConnection() {
        WirelessReceiver connection = receiver;
        return connection != null && connection.controllerDiagnostics &&
                owner == this && !stopping && authenticated &&
                controllerReports.standalone && controllerReports.companionReady &&
                usbState.isInitialized() ? connection : null;
    }

    static String artemisUnavailable() {
        StreamingService service = owner;
        WirelessReceiver connection = service == null ? null : service.receiver;
        String controllerError = connection == null ? null : connection.controllerError;
        if (controllerError != null) return controllerError;
        if (!authenticated) return "Disconnected".equals(status)
                ? "Connect HapticBridge to Windows before launching." : status;
        if (!controllerReports.standalone)
            return "Connect to Windows using DualSense Wireless for VIIPER ownership.";
        if (connection == null || !connection.controllerDiagnostics)
            return "Update Windows HapticBridge to the integrated Artemis companion build.";
        if (!controllerReports.companionReady)
            return "Waiting for the VIIPER DualSense. See DualSense Wireless on Windows for its status.";
        return "Initialize Kishi USB before launching gameplay.";
    }

    void endArtemis() {
        stopSession();
        stopSelf();
    }

    static CortexConfiguration.Sensitivity nextSensitivity""")
    replace_once(service, "WirelessReceiver.reconnect(() -> !stopping,",
                 "WirelessReceiver.reconnect(() -> !stopping && !ArtemisSession.holds(this),")
    replace_once(service, "                    return !rejected.get() && autoReconnect;",
                 "                    return !ArtemisSession.holds(this) && !rejected.get() && autoReconnect;")
    replace_once(service, "                    network.latency =",
                 "                    network.requestControllerDiagnostics = true;\n                    network.latency =")
    replace_once(service, 'logLoss("Windows closed the stream. Reconnecting.",',
                 'logLoss(network.controllerError == null ? "Windows closed the stream." : network.controllerError,')
    usb_state = mobile / "StreamingUsbState.java"
    replace_once(usb_state, "    synchronized boolean ready(D attached) {",
                 "    synchronized boolean isInitialized() { return initialized; }\n\n"
                 "    synchronized boolean ready(D attached) {")
    audio = mobile / "ListeningAudio.java"
    text = audio.read_text(encoding="utf-8")
    methods = text.index("    synchronized void offer")
    tail = text[methods:].replace("enabled", "isEnabled()")
    tail = tail.replace("boolean isEnabled()", "boolean eligible").replace(
        "return !isEnabled() || sinceWriteNs", "return !eligible || sinceWriteNs")
    audio.write_text(text[:methods] +
                     "    private static boolean isEnabled() { return enabled && !ArtemisSession.playing(); }\n\n" +
                     tail, encoding="utf-8")
    activity = mobile / "MainActivity.java"
    replace_once(mobile / "CompanionScreen.java", "Browse and pair with Apollo hosts in this test build.",
                 "Apollo streams video and audio. Connect to Windows DualSense Wireless for Kishi input and haptics.")
    replace_once(activity, "kishiInput.refresh(resumed && hasWindowFocus()",
                 "kishiInput.refresh(!ArtemisSession.playing() && resumed && hasWindowFocus()")
    replace_once(activity, '        text(advanced, "Wireless haptics and input", 19);', """        text(advanced, "Wireless haptics and input", 19);
        button(advanced, "Import Apollo host association", () -> startActivityForResult(
                new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                        .setType("text/plain"), 701));""")
    replace_once(activity, "        super.onActivityResult(request, result, data);", """        super.onActivityResult(request, result, data);
        if (request == 701) {
            if (result == RESULT_OK && data != null && data.getData() != null) {
                try {
                    HostAssociation.importDocument(this, data.getData());
                    android.widget.Toast.makeText(this, "Apollo host association saved.", 1).show();
                } catch (Exception error) {
                    android.widget.Toast.makeText(this, error.getMessage(), 1).show();
                }
            }
            return;
        }""")
    helper = output / "app/src/main/java/com/limelight/utils/ServerHelper.java"
    replace_once(helper, "        Intent gameIntent = null;",
                 "        Intent gameIntent = new Intent(parent, Game.class);")
    before = helper.read_text(encoding="utf-8")
    start = before.index("        PreferenceConfiguration prefConfig", before.index("public static Intent createStartIntent"))
    after = before.index("        gameIntent.putExtra(Game.EXTRA_HOST", start)
    before = before[:start] + before[after:]
    start = before.index("        if (prefConfig.enableFullExDisplay)", before.index("public static Intent createStartIntent"))
    after = before.index("        return gameIntent;", start)
    helper.write_text(before[:start] + before[after:], encoding="utf-8")
    replace_once(helper, "        Intent intent = createStartIntent(parent, app, computer, managerBinder, withVDisplay);",
                 """        if (NvApp.REMOTE_INPUT_UUID.equals(app.getAppUUID())) {
            Toast.makeText(parent, "Use HapticBridge for controller input.", Toast.LENGTH_LONG).show();
            return;
        }
        Intent intent = createStartIntent(parent, app, computer, managerBinder, withVDisplay);""")
    replace_once(helper, "        parent.startActivity(intent);",
                 "        dev.hapticbridge.mobile.ArtemisSession.launch(parent, intent, computer.uuid, computer.serverCert);")
    patches = runpy.run_path(str(Path(__file__).with_name("integrate_game.py")))
    patches["integrate_game"](output, replace_once)
    dashboard_controls(output)
    # Keep alternate launch routes and the Artemis USB driver out of the integrated build.
    merged = ET.parse(manifest)
    app = merged.find("application")
    blocked_components = {".utils.ExternalDisplayControlActivity", ".ShortcutTrampoline",
                          ".StartExternalDisplayControlReceiver", ".binding.input.driver.UsbDriverService"}
    for component in app:
        name = component.get(ANDROID + "name")
        if name in blocked_components:
            component.set(ANDROID + "enabled", "false")
            blocked_components.remove(name)
    if blocked_components:
        raise RuntimeError(f"Upstream launch components were not found: {sorted(blocked_components)}")
    merged.write(manifest, encoding="utf-8", xml_declaration=True)
    (output / "HapticBridge-source-revisions.txt").write_text(
        f"Artemis {PIN}\n{submodules}HapticBridge " +
        subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True),
        encoding="utf-8")
    if dirty:
        with (output / "HapticBridge-source-revisions.txt").open("a", encoding="utf-8") as record:
            record.write("Includes uncommitted HapticBridge changes. Local testing only.\n")
    print(f"Prepared experimental combined source at {output}")


if __name__ == "__main__":
    main()
