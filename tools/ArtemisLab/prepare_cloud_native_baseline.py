"""Configure a disposable combined-source build to use verified prior Moonlight JNI.

Only for cloud/Java/Compose qualification when the exact Android NDK is unavailable.
Does not modify the clean checkout, rebuild native code, sign or publish.
"""
import argparse
import hashlib
import json
import re
from pathlib import Path
from zipfile import ZipFile
from stage_unsigned_android import ABIS, GRAPHICS_PATH, SIGNER, run, verify_badging, tool
from package_android_candidate import native

def configure(prepared, prior_source, prior_apks, prior_version, prior_code, java, build_tools):
    gradle = prepared / "app/build.gradle"
    original = gradle.read_text()
    if not (prepared / "HapticBridge-source-revisions.txt").is_file():
        raise ValueError("Require a privately prepared combined-source tree")
    if (prepared / "app/src/main/jniLibs").exists():
        raise ValueError("Use a new prepared tree; existing native inputs will not be replaced")
    # Exact pinned Artemis build syntax. Fail closed if any structure differs.
    changed = original
    for fragment in (
        '    ndkVersion "27.0.12077973"\n',
        "        ndk.debugSymbolLevel = 'FULL'\n",
        '            externalNativeBuild {\n                ndkBuild {\n                    arguments "PRODUCT_FLAVOR=root"\n                }\n            }',
        '            externalNativeBuild {\n                ndkBuild {\n                    arguments "PRODUCT_FLAVOR=nonRoot"\n                }\n            }',
        '    externalNativeBuild {\n        ndkBuild {\n            path "src/main/jni/Android.mk"\n        }\n    }',
    ):
        if changed.count(fragment) != 1:
            raise ValueError("Unexpected pinned Gradle native build structure")
        changed = changed.replace(fragment, "", 1)
    with ZipFile(prior_source) as source:
        approved = json.loads(source.read("receipts/native-baseline.json"))["abis"]
    if set(approved) != set(ABIS):
        raise ValueError("Missing prior native receipt")
    extracted = {}
    for abi in ABIS:
        baseline = prior_apks / f"HapticBridge-Mobile-{prior_version}-{abi}.apk"
        verify_badging(run(tool(build_tools, "aapt2"), "dump", "badging", baseline), prior_version, prior_code, abi)
        cert = run(java, "-jar", build_tools / "lib/apksigner.jar", "verify", "--print-certs", baseline)
        if [x.lower() for x in re.findall(r"certificate SHA-256 digest: ([0-9a-fA-F]+)", cert)] != [SIGNER]:
            raise ValueError("Prior APK signer mismatch")
        expected = dict(approved[abi])
        expected[f"lib/{abi}/libandroidx.graphics.path.so"] = GRAPHICS_PATH[abi]
        with ZipFile(baseline) as archive:
            if native(archive) != expected:
                raise ValueError("Prior APK differs from approved native receipt")
            name = f"lib/{abi}/libmoonlight-core.so"
            extracted[abi] = archive.read(name)
    # All baseline inputs validated before changing the private build source.
    for abi, data in extracted.items():
        dest = prepared / "app/src/main/jniLibs" / abi / "libmoonlight-core.so"
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
    gradle.write_text(changed)
    (prepared / "HapticBridge-cloud-native-baseline.json").write_text(json.dumps({
        "prior": prior_version, "nativeRebuilt": False, "native": {
            abi: hashlib.sha256(data).hexdigest() for abi, data in extracted.items()
        }}, indent=2) + "\n")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("prepared","prior-source","prior-apks","java","build-tools"):
        p.add_argument("--"+name,required=True,type=Path)
    p.add_argument("--prior-version",required=True)
    p.add_argument("--prior-code",required=True,type=int)
    a=p.parse_args()
    configure(a.prepared,a.prior_source,a.prior_apks,a.prior_version,a.prior_code,a.java,a.build_tools)

if __name__=="__main__":
    main()
