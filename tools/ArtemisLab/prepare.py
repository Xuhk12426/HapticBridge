"""Prepare a private combined-source Artemis build from a pinned checkout."""
import argparse
import hashlib
import runpy
import shutil
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path
from zipfile import ZipFile
from PIL import Image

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


def adapt_upstream_tests(output):
    """Use the actual Material theme, button type and attached Robolectric application."""
    tests = output / "app/src/test/java/com/limelight"
    replace_once(tests / "LayoutInflationTest.java", "androidx.appcompat.R.style.Theme_AppCompat",
                 "com.limelight.R.style.AppTheme")
    replace_once(tests / "StartupTest.java", "ArtemisApplication app = new ArtemisApplication();",
                 "ArtemisApplication app = ApplicationProvider.getApplicationContext();")
    replace_once(tests / "SimpleStartupTest.java", "ArtemisApplication app = new ArtemisApplication();\n            app.onCreate();",
                 "ArtemisApplication app = ApplicationProvider.getApplicationContext();\n            app.onCreate();")
    navigation = tests / "profiles/ProfilesNavigationTest.java"
    replace_once(navigation, "import android.widget.ImageButton;",
                 "import com.google.android.material.floatingactionbutton.ExtendedFloatingActionButton;")
    replace_once(navigation, "ImageButton btn = pcView.findViewById", "ExtendedFloatingActionButton btn = pcView.findViewById")
    replace_once(navigation, "ImageButton btn = appView.findViewById", "ExtendedFloatingActionButton btn = appView.findViewById")


def install_hapticbridge_icons(app, logo):
    """Render deterministic density assets from the original transparent artwork."""
    res = app / "src/main/res"
    with Image.open(logo) as source:
        original = source.convert("RGBA")
        # Android adaptive foreground safe zone is 66% of the 108dp canvas.
        adaptive = Image.new("RGBA", (432, 432), (0, 0, 0, 0))
        artwork = original.copy()
        artwork.thumbnail((276, 276), Image.Resampling.LANCZOS)
        adaptive.alpha_composite(artwork, ((432-artwork.width)//2, (432-artwork.height)//2))
        for folder, size in (("mipmap-mdpi", 108), ("mipmap-hdpi", 162),
                             ("mipmap-xhdpi", 216), ("mipmap-xxhdpi", 324),
                             ("mipmap-xxxhdpi", 432)):
            target = res / folder
            target.mkdir(parents=True, exist_ok=True)
            foreground = adaptive.resize((size, size), Image.Resampling.LANCZOS)
            foreground.save(target / "ic_launcher_foreground.png", format="PNG", optimize=False)
            legacy = Image.new("RGBA", (size, size), (0, 0, 0, 0))
            legacy_art = original.copy()
            legacy_art.thumbnail((size, size), Image.Resampling.LANCZOS)
            legacy.alpha_composite(legacy_art, ((size-legacy_art.width)//2, (size-legacy_art.height)//2))
            legacy.save(target / "ic_launcher.png", format="PNG", optimize=False)
    adaptive_xml = res / "mipmap-anydpi-v26/ic_launcher.xml"
    text = adaptive_xml.read_text(encoding="utf-8")
    text = text.replace('@color/ic_launcher_background', '@android:color/transparent')
    text = text.replace('@mipmap/ic_launcher_foreground', '@mipmap/ic_launcher_foreground')
    adaptive_xml.write_text(text, encoding="utf-8")
    values = res / "values"
    values.mkdir(exist_ok=True)
    (values / "hapticbridge_icon.xml").write_text(
        '''<resources>
    <color name="hapticbridge_splash_background">#000000</color>
    <style name="HapticBridgeMobileTheme" parent="@android:style/Theme.Material.Light.NoActionBar">
        <item name="android:windowBackground">@drawable/hapticbridge_splash</item>
    </style>
</resources>
''', encoding="utf-8")
    drawable = res / "drawable/hapticbridge_splash.xml"
    drawable.parent.mkdir(parents=True, exist_ok=True)
    drawable.write_text('''<layer-list xmlns:android="http://schemas.android.com/apk/res/android">
    <item android:drawable="@android:color/black" />
    <item android:drawable="@mipmap/ic_launcher" android:gravity="center" />
</layer-list>
''', encoding="utf-8")
    # Android 10 and 11 use the launch window background instead of the API 31
    # system splash attributes. Use the same unmodified logo on both surfaces.
    styles = ET.parse(values / "styles.xml")
    app_theme = styles.find("style[@name='AppTheme']")
    if app_theme is None:
        raise RuntimeError("Expected Artemis AppTheme for the legacy launch screen")
    item = app_theme.find("item[@name='android:windowBackground']")
    if item is None:
        item = ET.SubElement(app_theme, "item", {"name": "android:windowBackground"})
    item.text = "@drawable/hapticbridge_splash"
    styles.write(values / "styles.xml", encoding="utf-8", xml_declaration=True)
    v31 = res / "values-v31"
    v31.mkdir(exist_ok=True)
    (v31 / "hapticbridge_splash.xml").write_text('''<resources>
    <style name="AppTheme" parent="AppBaseTheme">
        <item name="android:windowSplashScreenAnimatedIcon">@mipmap/ic_launcher</item>
        <item name="android:windowSplashScreenBackground">@color/hapticbridge_splash_background</item>
    </style>
</resources>
''', encoding="utf-8")
    (v31 / "hapticbridge_mobile_theme.xml").write_text('''<resources>
    <style name="HapticBridgeMobileTheme" parent="@android:style/Theme.Material.Light.NoActionBar">
        <item name="android:windowSplashScreenAnimatedIcon">@mipmap/ic_launcher</item>
        <item name="android:windowSplashScreenBackground">@color/hapticbridge_splash_background</item>
    </style>
</resources>
''', encoding="utf-8")
    manifest = app / "src/main/AndroidManifest.xml"
    tree = ET.parse(manifest)
    tree.find("application").set(ANDROID + "icon", "@mipmap/ic_launcher")
    tree.find("application").set(ANDROID + "roundIcon", "@mipmap/ic_launcher")
    tree.write(manifest, encoding="utf-8", xml_declaration=True)


def apply_branding(output, app_name):
    app = output / "app"
    gradle = app / "build.gradle"
    replace_once(gradle, "    defaultConfig {", f"""    defaultConfig {{
        resValue "string", "hapticbridge_app_label", "{app_name}"
        buildConfigField "String", "STREAMING_CLIENT_NAME", '"{app_name}"'""")
    for flavor, upstream_label in (("nonRoot_game", "app_label"), ("root", "app_label_root"),
                                   ("game", "app_label_game")):
        replace_once(app / "src" / flavor / "AndroidManifest.xml",
                     f'android:label="@string/{upstream_label}"',
                     'android:label="@string/hapticbridge_app_label"')

    manifest = app / "src/main/AndroidManifest.xml"
    tree = ET.parse(manifest)
    application = tree.find("application")
    application.set(ANDROID + "label", "@string/hapticbridge_app_label")
    launcher = application.find(f'activity[@{ANDROID}name="dev.hapticbridge.mobile.MainActivity"]')
    launcher.attrib.pop(ANDROID + "label", None)
    tree.write(manifest, encoding="utf-8", xml_declaration=True)

    # Keep the installed package suffix while disabling Android debugging for distribution.
    replace_once(gradle, 'applicationIdSuffix ".noirdebug"',
                 'applicationIdSuffix ".noirdebug"\n            debuggable false')

    # Apollo reads devicename when pairing. The client ID and certificate stay the same.
    http = app / "src/main/java/com/limelight/nvstream/http/NvHTTP.java"
    replace_once(http, "import com.limelight.utils.DeviceUtils;\n", "")
    replace_once(http, "this.deviceName = DeviceUtils.getModel();",
                 "this.deviceName = BuildConfig.STREAMING_CLIENT_NAME;")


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
        """<resources>
    <style name="HapticBridgeArtemisLight" parent="Theme.Material3.Light.NoActionBar">
        <item name="android:colorBackground">#F3F2F6</item>
        <item name="android:windowBackground">#F3F2F6</item>
        <item name="android:statusBarColor">#F3F2F6</item>
        <item name="android:navigationBarColor">#F3F2F6</item>
        <item name="android:windowLightStatusBar">true</item>
        <item name="android:windowLightNavigationBar">true</item>
        <item name="android:forceDarkAllowed">false</item>
    </style>
    <string name="hb_dashboard">Back</string>
    <string name="hb_dashboard_nav">‹  Back</string>
    <string name="hb_stream_settings">Streaming settings</string>
    <string name="hb_host_help">Artemis help</string>
    <string name="hb_add_pc">Add PC</string>
    <string name="hb_haptics">HapticBridge haptics</string>
    <string name="hb_latency">HapticBridge latency overlay</string>
    <string name="hb_input_managed">Controller input, motion, USB and haptics are managed by HapticBridge during integrated sessions.</string>
    <string name="hb_launch_ready">Host association verified\\nVirtual DualSense acquired\\nUSB haptic interface initialized</string>
</resources>
""", encoding="utf-8")
    ns = """xmlns:android="http://schemas.android.com/apk/res/android"
    xmlns:tools="http://schemas.android.com/tools"
    xmlns:app="http://schemas.android.com/apk/res-auto" """
    header = """    <TextView
        android:id="@+id/hapticBridgeDashboard"
        android:layout_width="match_parent"
        android:layout_height="wrap_content"
        android:minHeight="48dp"
        android:paddingStart="16dp"
        android:paddingEnd="16dp"
        android:gravity="center_vertical"
        android:background="?android:attr/selectableItemBackground"
        android:textAppearance="?android:attr/textAppearanceMedium"
        android:text="@string/hb_dashboard_nav"
        android:contentDescription="@string/hb_dashboard"
        android:focusable="true"
        android:clickable="true" />
"""
    shell = f"""<LinearLayout {ns}
    android:layout_width="match_parent"
    android:layout_height="match_parent"
    android:orientation="vertical"
    android:background="?android:attr/colorBackground">
{header}"""
    hosts = sorted(layouts.parent.glob("layout*/activity_pc_view.xml"))
    library = layouts / "activity_app_view.xml"
    for path in (*hosts, library):
        text = path.read_text(encoding="utf-8")
        root = text.index("<RelativeLayout")
        begin = text.index(">", root)
        body = text[begin + 1:]
        attrs = text[root:begin].replace(ns, "")
        for attribute in ('xmlns:android="http://schemas.android.com/apk/res/android"',
                          'xmlns:tools="http://schemas.android.com/tools"',
                          'xmlns:app="http://schemas.android.com/apk/res-auto"'):
            attrs = attrs.replace(attribute, "")
        attrs = attrs.replace('android:layout_height="match_parent"',
                              'android:layout_height="0dp" android:layout_weight="1"')
        path.write_text(shell + attrs + ">" + body + "</LinearLayout>\n", encoding="utf-8")
    for host in hosts:
        replace_once(host, 'android:background="#1A1A1A"', 'android:background="?android:attr/colorBackground"')
        for control, label in (("settingsButton", "hb_stream_settings"), ("helpButton", "hb_host_help"),
                               ("manuallyAddPc", "hb_add_pc")):
            anchor = f'android:id="@+id/{control}"'
            replace_once(host, anchor, anchor + f'\n        android:contentDescription="@string/{label}" android:tint="?android:attr/textColorPrimary"')
    host_tile = layouts / "pc_grid_item.xml"
    for control in ("grid_image", "grid_overlay"):
        anchor = f'android:id="@+id/{control}"'
        replace_once(host_tile, anchor, anchor + '\n            android:tint="?android:attr/textColorPrimary"')

    replace_once(library, 'android:textSize="28sp" />',
                 'android:textSize="22sp" android:maxLines="2" android:ellipsize="end" android:paddingHorizontal="16dp" />')
    (layouts / "activity_stream_settings.xml").write_text(shell + """    <FrameLayout android:id="@+id/stream_settings"
        android:layout_width="match_parent" android:layout_height="0dp" android:layout_weight="1" />
</LinearLayout>
""", encoding="utf-8")
    for activity, layout in (("PcView", "pc_view"), ("AppView", "app_view"),
                             ("preferences/StreamSettings", "stream_settings")):
        anchor = f"        setContentView(R.layout.activity_{layout});"
        source = java / f"{activity}.java"
        replace_once(source, anchor, anchor +
                     "\n        dev.hapticbridge.mobile.ArtemisSession.configureDashboard(this, R.id.hapticBridgeDashboard);")
        replace_once(source, "        super.onCreate(savedInstanceState);",
                     "        dev.hapticbridge.mobile.ArtemisSession.applyAppearance(this, R.style.HapticBridgeArtemisLight);\n"
                     "        super.onCreate(savedInstanceState);")

    helper = java / "utils/UiHelper.java"
    replace_once(helper,
                 "            activity.getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_LAYOUT_STABLE | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION);",
                 """            View decor = activity.getWindow().getDecorView();
            int appearanceFlags = decor.getSystemUiVisibility() &
                    (View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR | View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR);
            decor.setSystemUiVisibility(View.SYSTEM_UI_FLAG_LAYOUT_STABLE |
                    View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION | appearanceFlags);""")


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
    adapt_upstream_tests(output)
    test_dir = output / "app/src/test/java/dev/hapticbridge/mobile"
    test_dir.mkdir(parents=True, exist_ok=True)
    for name in ("CompanionPreferencesTest.java", "DirectRouteTest.java", "WirelessConnectionIntentTest.java"):
        shutil.copyfile(Path(__file__).with_name("tests") / name, test_dir / name)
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
    install_hapticbridge_icons(output / "app", hb_logo)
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
        if element.get(ANDROID + "name") == "android.permission.NEARBY_WIFI_DEVICES":
            element.set(ANDROID + "usesPermissionFlags", "neverForLocation")
        if element.get(ANDROID + "name") not in permissions:
            merged.getroot().insert(0, element)
    ET.SubElement(merged.getroot(), "uses-permission", {
        ANDROID + "name": "android.permission.FOREGROUND_SERVICE_CONNECTED_DEVICE"})
    for component in hb.find("application"):
        component.set(ANDROID + "name", "dev.hapticbridge.mobile" + component.get(ANDROID + "name"))
        if component.tag == "activity":
            theme = ("@style/HapticBridgeMobileTheme"
                     if component.get(ANDROID + "name") == "dev.hapticbridge.mobile.MainActivity"
                     else "@android:style/Theme.Material.Light.NoActionBar")
            component.set(ANDROID + "theme", theme)
        app.append(component)
    merged.write(manifest, encoding="utf-8", xml_declaration=True)

    gradle = output / "app/build.gradle"
    replace_once(gradle, 'applicationId "com.limelight"', 'applicationId "dev.hapticbridge.artemislab"')
    project = output / "build.gradle"
    replace_once(project, "    dependencies {", """    dependencies {
        classpath 'org.jetbrains.kotlin:kotlin-gradle-plugin:2.2.21'
        classpath 'org.jetbrains.kotlin:compose-compiler-gradle-plugin:2.2.21'""")
    replace_once(gradle, "apply plugin: 'com.android.application'", """apply plugin: 'com.android.application'
apply plugin: 'org.jetbrains.kotlin.android'
apply plugin: 'org.jetbrains.kotlin.plugin.compose'

kotlin {
    compilerOptions.jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_11)
}
dependencies {
    implementation platform('androidx.compose:compose-bom:2025.10.01')
    implementation 'androidx.compose.material3:material3'
    implementation 'androidx.activity:activity-compose:1.11.0'
}""")
    replace_once(gradle, "buildConfig = true", "buildConfig = true\n        compose = true")
    replace_once(gradle, "minSdk 21", "minSdk 29")
    replace_once(gradle, "versionCode = 57", f'versionCode = {hb.get(ANDROID + "versionCode")}')
    replace_once(gradle, 'versionName "20.2.6"', f'versionName "{hb.get(ANDROID + "versionName")}"')
    apply_branding(output, hb.find("application").get(ANDROID + "label"))
    mobile = output / "app/src/main/java/dev/hapticbridge/mobile"
    for name in ("HostAssociation.java", "ArtemisSession.java", "UnifiedGameStream.java"):
        shutil.copyfile(root / "tools/ArtemisLab" / name, mobile / name)
    service = mobile / "StreamingService.java"
    replace_once(service, "\n                    authenticated = false;\n",
                 "\n                    authenticated = false;\n                    authenticatedFingerprint = null;\n")
    replace_once(service, "                                authenticated = true;",
                 "                                authenticatedFingerprint = fingerprint;\n"
                 "                                authenticated = true;")
    replace_once(service, "        connectedAddress = null;",
                 "        connectedAddress = null;\n        authenticatedFingerprint = null;")
    replace_once(service, "    static final int DEFAULT_NATIVE_MASTER", """
    private static volatile String authenticatedFingerprint;

    static String authenticatedHostPin() {
        return authenticated ? authenticatedFingerprint : null;
    }

    static StreamingService artemisOwner() { return owner; }

    WirelessReceiver artemisConnection() {
        WirelessReceiver connection = receiver;
        return connection != null && connection.controllerDiagnostics &&
                owner == this && !stopping && authenticated &&
                controllerReports.standalone && controllerReports.companionReady ? connection : null;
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
        return "The HapticBridge gameplay connection is unavailable.";
    }

    boolean canRecoverArtemis() { return owner == this && !stopping && running; }

    void endArtemis() {
        setArtemisStage(0);
        requestMetadata();
    }

    static final int DEFAULT_NATIVE_MASTER""")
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
    replace_once(activity, "        super.onResume();",
                 "        super.onResume();\n        ArtemisSession.dashboardResumed();")
    replace_once(activity, "kishiInput.refresh(resumed && hasWindowFocus()",
                 "kishiInput.refresh(!ArtemisSession.playing() && resumed && hasWindowFocus()")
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
    hosts = runpy.run_path(str(Path(__file__).with_name("integrate_hosts.py")))
    hosts["integrate_hosts"](output, replace_once)
    replace_once(output / "app/src/main/java/com/limelight/ProfilesActivity.java",
                 "setContentView(R.layout.activity_profiles);",
                 'setContentView(R.layout.activity_profiles);\n        setTitle("Streaming profiles");')
    res = output / "app/src/main/res"
    strings = res / "values/strings.xml"
    labels = strings.read_text(encoding="utf-8")
    labels = labels.replace("New Profile", "New streaming profile").replace("Edit Profile", "Edit streaming profile")
    strings.write_text(labels.replace(">Profiles<", ">Streaming profiles<").replace("Edit streaming profile Name", "Edit streaming profile name"), encoding="utf-8")
    for layout in ("activity_profiles.xml", "row_profile.xml"):
        path = res / "layout" / layout
        xml = path.read_text(encoding="utf-8")
        xml = xml.replace('android:textColor="#CCCCCC"', 'android:textColor="?android:attr/textColorSecondary"')
        xml = xml.replace('android:textColor="#FFFFFF"', 'android:textColor="?android:attr/textColorPrimary"')
        path.write_text(xml, encoding="utf-8")
    replace_once(res / "layout/activity_profiles.xml", 'android:id="@+id/profilesDescription"',
                 """android:id="@+id/streamingHeading"
        android:layout_width="match_parent" android:layout_height="wrap_content"
        android:layout_marginHorizontal="16dp" android:layout_marginTop="12dp"
        android:text="Streaming profiles" android:textSize="20sp" android:textStyle="bold"
        android:textColor="?android:attr/textColorPrimary" />
    <TextView
        android:id="@+id/profilesDescription"
        android:layout_below="@id/streamingHeading" """)
    replace_once(res / "layout/activity_profiles.xml", 'android:layout_centerInParent="true"',
                 'android:layout_below="@id/profilesDescription" android:layout_centerHorizontal="true" android:layout_marginTop="16dp"')
    replace_once(res / "layout/activity_edit_profile.xml", 'android:layout_height="?attr/actionBarSize" />',
                 """android:layout_height="wrap_content" android:minHeight="?attr/actionBarSize">
        <TextView android:id="@+id/streamingTitle" android:layout_width="match_parent"
            android:layout_height="wrap_content" android:textSize="16sp" android:maxLines="2"
            android:ellipsize="end" android:textColor="?android:attr/textColorPrimary" />
    </androidx.appcompat.widget.Toolbar>""")
    editor = output / "app/src/main/java/com/limelight/EditProfileActivity.java"
    replace_once(editor, "setSupportActionBar(toolbar);",
                 "setSupportActionBar(toolbar);\n        getSupportActionBar().setDisplayShowTitleEnabled(false);")
    replace_once(editor, "    protected void onCreate(Bundle savedInstanceState) {",
                 """    public void setTitle(CharSequence title) {
        super.setTitle(title);
        android.widget.TextView label = findViewById(R.id.streamingTitle);
        if (label != null) label.setText(title);
    }

    @Override
    protected void onCreate(Bundle savedInstanceState) {""")
    for layout in ("activity_profiles.xml", "activity_edit_profile.xml"):
        replace_once(res / "layout" / layout, 'android:layout_width="match_parent"\n    android:layout_height="match_parent"',
                     'android:background="#1B1B1B"\n    android:layout_width="match_parent"\n    android:layout_height="match_parent"')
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
