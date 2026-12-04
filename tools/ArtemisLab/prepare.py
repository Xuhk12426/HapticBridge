"""Prepare a private combined-source Artemis library experiment from a pinned checkout."""
import argparse
import shutil
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

PIN = "c5cf27f4dc822db0e863c4691e7a70c74bea977a"
ANDROID = "{http://schemas.android.com/apk/res/android}"
ET.register_namespace("android", ANDROID)


def replace_once(path, before, after):
    text = path.read_text(encoding="utf-8")
    if text.count(before) != 1:
        raise RuntimeError(f"Unexpected upstream layout in {path}")
    path.write_text(text.replace(before, after), encoding="utf-8")


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("artemis", type=Path)
    args.add_argument("output", type=Path)
    options = args.parse_args()
    root = Path(__file__).resolve().parents[2]
    inputs = ["mobile/src", "mobile/hypersense/src", "mobile/assets", "mobile/AndroidManifest.xml",
              "src/HapticBridge.UI/Assets/RazerDualSenseInstaller.png", "LICENSE", "tools/ArtemisLab"]
    if subprocess.check_output(["git", "-C", str(root), "status", "--porcelain", "--", *inputs],
                               text=True).strip():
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
    shutil.copytree(source, output, ignore=shutil.ignore_patterns(".git", ".gradle", "build", "local.properties"))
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
    host_layout = output / "app/src/main/res/layout/activity_pc_view.xml"
    replace_once(host_layout, 'android:id="@+id/manuallyAddPc"',
                 'android:id="@+id/manuallyAddPc"\n        android:contentDescription="@string/title_add_pc"')
    mobile = output / "app/src/main/java/dev/hapticbridge/mobile"
    shutil.copyfile(root / "tools/ArtemisLab/HostAssociation.java", mobile / "HostAssociation.java")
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

    static CortexConfiguration.Sensitivity nextSensitivity""")
    activity = mobile / "MainActivity.java"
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
    replace_once(helper, """        Intent intent = createStartIntent(parent, app, computer, managerBinder, withVDisplay);
        parent.startActivity(intent);""", """        Toast.makeText(parent, dev.hapticbridge.mobile.HostAssociation.status(parent, computer.uuid, computer.serverCert),
                Toast.LENGTH_LONG).show();""")
    # Disabled stream components cannot acquire input, audio or decoder resources.
    merged = ET.parse(manifest)
    app = merged.find("application")
    blocked_components = {".Game", ".utils.ExternalDisplayControlActivity", ".ShortcutTrampoline",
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
    print(f"Prepared experimental combined source at {output}")


if __name__ == "__main__":
    main()
