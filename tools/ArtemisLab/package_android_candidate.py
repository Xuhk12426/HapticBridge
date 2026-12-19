from __future__ import annotations
import argparse, hashlib, importlib.util, json, re, subprocess
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

SIGNATURE = re.compile(r'META-INF/(?:[^/]+\.(?:SF|RSA|DSA|EC)|MANIFEST\.MF)', re.I)
ABIS = ('arm64-v8a', 'armeabi-v7a', 'x86', 'x86_64')
def run(*args):
    return subprocess.check_output([str(a) for a in args], encoding='utf-8', errors='replace')
def sha(data):
    return hashlib.sha256(data).hexdigest()
def native(archive):
    return {e.filename: sha(archive.read(e)) for e in archive.infolist()
            if e.filename.startswith('lib/') and e.filename.endswith('.so')}
# AndroidX graphics-path 1.0.1, hashes of the four JNI entries in the Maven AAR.
GRAPHICS_PATH = {
  "arm64-v8a": "41e9a793c43a0f4fddb19e33f346bace464f30f888ba7b9eaf96294ea115bfb6",
  "armeabi-v7a": "41399eba6fc2a60f6f14642375c1824f3cf25eb8fec7397d753730a3ceda3e2b",
  "x86": "eb0570b41fd3bff25d8204a967c03bd7550719e768b791f680cc40cbe35f29af",
  "x86_64": "4e56c996f13670e70082658de7880c4020eabf4f25e43387f88ed78a713fc9f0"
}

def main():
    p = argparse.ArgumentParser()
    p.add_argument('--version', default='2.5.3')
    p.add_argument('--version-code', type=int, default=63)
    p.add_argument('--build-dir', type=Path, required=True)
    p.add_argument('--native-baseline-dir', type=Path, required=True)
    p.add_argument('--native-manifest', type=Path, required=True)
    p.add_argument('--assets-dir', type=Path, required=True)
    p.add_argument('--keystore', type=Path, required=True)
    p.add_argument('--keytool', type=Path, required=True)
    p.add_argument('--signer-preflight', type=Path, required=True)
    p.add_argument('--java', type=Path, required=True)
    p.add_argument('--build-tools', type=Path, required=True)
    p.add_argument('--branding-check', type=Path, required=True)
    a = p.parse_args()
    a.assets_dir.mkdir(parents=True, exist_ok=True)
    expected_native = json.loads(a.native_manifest.read_text(encoding='utf-8'))['abis']
    expected_signer = 'ffd1026ddaba1920d758e7aecb82f3e5061a8209df2b3d3825ab2cee11f4836c'
    signer_spec = importlib.util.spec_from_file_location('signer_preflight', a.signer_preflight)
    signer_preflight = importlib.util.module_from_spec(signer_spec)
    signer_spec.loader.exec_module(signer_preflight)
    signer_preflight.verify_keystore(a.keytool, a.keystore)
    spec = importlib.util.spec_from_file_location('branding', a.branding_check)
    branding = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(branding)
    apksigner = a.build_tools / 'lib' / 'apksigner.jar'
    zipalign = a.build_tools / 'zipalign.exe'
    aapt2 = a.build_tools / 'aapt2.exe'
    rows = []
    for abi in ABIS:
        built = a.build_dir / f'app-nonRoot_game-{abi}-debug.apk'
        final = a.assets_dir / f'HapticBridge-Mobile-{a.version}-{abi}.apk'
        presign = a.assets_dir / f'.{abi}-presign.apk'
        aligned = a.assets_dir / f'.{abi}-aligned.apk'
        if not built.is_file():
            raise FileNotFoundError(f'Missing built APK for {abi}')
        expected = dict(expected_native[abi])
        expected[f'lib/{abi}/libandroidx.graphics.path.so'] = GRAPHICS_PATH[abi]
        with ZipFile(built) as current:
            current_native = native(current)
            if set(current_native) != set(expected):
                raise RuntimeError(f'Native library layout changed for {abi}')
            replacements = {}
            for name, wanted in expected.items():
                if current_native[name] == wanted:
                    continue
                replacement = a.native_baseline_dir / abi / Path(name).name
                if not replacement.is_file():
                    raise RuntimeError(f'Build output differs from approved native hash and no baseline input exists: {name}')
                data = replacement.read_bytes()
                if sha(data) != wanted:
                    raise RuntimeError(f'Native baseline hash mismatch: {replacement}')
                replacements[name] = data
        with ZipFile(built) as current, ZipFile(presign, 'w', ZIP_DEFLATED, compresslevel=6) as package:
            for entry in current.infolist():
                if SIGNATURE.fullmatch(entry.filename):
                    continue
                data = replacements.get(entry.filename)
                if data is None:
                    data = current.read(entry)
                package.writestr(entry, data)
        run(zipalign, '-P', '16', '-f', '4', presign, aligned)
        run(a.java, '-jar', apksigner, 'sign', '--ks', a.keystore,
            '--ks-pass', 'env:HAPTICBRIDGE_ANDROID_KEYSTORE_PASSWORD',
            '--ks-key-alias', 'androiddebugkey', '--v4-signing-enabled', 'false', '--out', final, aligned)
        run(zipalign, '-c', '-P', '16', '4', final)
        verify = run(a.java, '-jar', apksigner, 'verify', '--verbose', '--print-certs', final)
        signer_match = re.search(r'certificate SHA-256 digest: ([0-9a-fA-F]+)', verify)
        if not signer_match or signer_match.group(1).lower() != expected_signer:
            raise RuntimeError(f'Unexpected Android signer for {final.name}: {verify}')
        badging = run(aapt2, 'dump', 'badging', final)
        branding.check_badging(badging, 'HapticBridge')
        metadata = [line for line in badging.splitlines() if line.startswith((
            'package:', 'native-code:', 'minSdkVersion:', 'targetSdkVersion:',
            'application-label:', 'launchable-activity:'))]
        package_line = next((x for x in metadata if x.startswith('package:')), '')
        if "name='dev.hapticbridge.artemislab.noirdebug'" not in package_line or f"versionCode='{a.version_code}'" not in package_line or f"versionName='{a.version}'" not in package_line:
            raise RuntimeError(f'Unexpected package identity: {metadata}')
        if "minSdkVersion:'29'" not in metadata or "targetSdkVersion:'34'" not in metadata:
            raise RuntimeError(f'Unexpected SDK bounds: {metadata}')
        if f"native-code: '{abi}'" not in metadata or 'application-debuggable' in badging:
            raise RuntimeError(f'Unexpected ABI or debug state: {metadata}')
        with ZipFile(final) as archive:
            final_native = native(archive)
        if final_native != expected:
            raise RuntimeError(f'Final native libraries do not match the approved inputs: {abi}')
        rows.append({'file': final.name, 'sha256': sha(final.read_bytes()), 'signer': expected_signer,
                     'badging': metadata, 'native': final_native})
        presign.unlink()
        aligned.unlink()
        print(f'{final.name}: signer, branding, version, ABI and native hashes verified')
    report = a.assets_dir.parent / 'android-verified.json'
    report.write_text(json.dumps(rows, indent=2) + '\n', encoding='utf-8')
    print(f'Wrote {report}')
if __name__ == '__main__':
    main()
