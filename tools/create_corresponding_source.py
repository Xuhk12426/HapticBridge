"""Assemble a local source stage from pinned, previously verified inputs. Never signs or publishes."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import zipfile

EXCLUDED_DIRS = {'.git', '.gradle', 'build', '.idea', '.cxx', '__pycache__'}
EXCLUDED_SUFFIXES = {'.a', '.so', '.dll', '.exe', '.apk', '.aar', '.jar', '.jks', '.keystore',
                     '.pfx', '.p12', '.pyc', '.tflite'}


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('repo', 'prepared', 'native-source', 'native-manifest', 'dependency-dir', 'opencv-source', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--frontend-dir', type=Path, required=True)
    a = parser.parse_args()
    if a.output.exists():
        raise SystemExit('Use a fresh output path')
    if subprocess.check_output(['git', '-C', str(a.repo), 'status', '--porcelain'], text=True).strip():
        raise SystemExit('Commit the source tree before staging')
    revision = subprocess.check_output(['git', '-C', str(a.repo), 'rev-parse', 'HEAD'], text=True).strip()
    if sha(a.native_source) != '56cbb4cf3b566ef78c6db1f3668be5f032042a1aeb830d29fff0f89ccb572160':
        raise SystemExit('Native source archive differs from the verified receipt')
    if sha(a.opencv_source) != 'fa3faf7581f1fa943c9e670cf57dd6ba1c5b4178f363a188a2c8bff1eb28b7e4':
        raise SystemExit('OpenCV source differs from the verified receipt')
    required_inputs = set()
    for receipt in ('additional-source-inputs.json', 'final-source-inputs.json', 'opencv-arm-sources.json'):
        for name, row in json.loads((a.dependency_dir.parent / receipt).read_text(encoding='utf-8-sig')).items():
            if Path(name).name != name or '/' in name or '\\' in name:
                raise SystemExit('Unsafe dependency source name')
            if not (a.dependency_dir / name).is_file() or sha(a.dependency_dir / name) != row['sha256']:
                raise SystemExit('Dependency source receipt mismatch: ' + name)
            required_inputs.add(a.dependency_dir / name)
    archive = subprocess.check_output(['git', '-C', str(a.repo), 'archive', '--format=zip', '--prefix=first-party/', 'HEAD'])
    receipts = {}
    with zipfile.ZipFile(a.output, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=6) as out:
        with zipfile.ZipFile(io.BytesIO(archive)) as first_party:
            for entry in first_party.infolist():
                out.writestr(entry, first_party.read(entry))
        for parent, dirs, files in os.walk(a.prepared):
            dirs[:] = sorted(d for d in dirs if d not in EXCLUDED_DIRS)
            for name in sorted(files):
                path = Path(parent) / name
                if path.suffix.lower() in EXCLUDED_SUFFIXES or name == 'local.properties':
                    continue
                out.write(path, 'prepared/' + path.relative_to(a.prepared).as_posix())
        inputs = a.dependency_dir
        selected = [a.native_source, a.opencv_source, *required_inputs]
        selected += [p for p in inputs.glob('*') if p.is_file() and
                     (p.name.endswith(('-sources.jar', '.tar.gz', '.zip', '.txt', '.md', '.json', '.pt')))]
        selected += list((inputs.parent / 'gradle-source-jars').glob('*-sources.jar'))
        catalog = a.frontend_dir / 'gradle-source-catalog.json'
        for row in json.loads(catalog.read_text(encoding='utf-8-sig')).values():
            name = row.get('file', '')
            if not name.endswith('-sources.jar'):
                continue
            if Path(name).name != name or '/' in name or '\\' in name:
                raise SystemExit('Unsafe source jar name')
            jar = a.frontend_dir / 'gradle-source-jars' / name
            if not jar.exists():
                jar = inputs / name
            if not jar.is_file() or sha(jar) != row['sha256']:
                raise SystemExit('Source jar mismatch: ' + name)
            selected.append(jar)
        out.write(catalog, 'receipts/262-gradle-source-catalog.json')
        for path in sorted(selected, key=lambda p: p.name):
            if not path.is_file():
                raise SystemExit('Missing source input: ' + path.name)
            name = 'dependency-sources/' + path.name
            if name in receipts:
                if receipts[name] != sha(path):
                    raise SystemExit('Conflicting inputs: ' + name)
                continue
            receipts[name] = sha(path)
            out.write(path, name, compress_type=zipfile.ZIP_STORED)
        for name in ('additional-source-inputs.json', 'final-source-inputs.json', 'gradle-source-catalog.json',
                     'opencv-build-inputs.json', 'opencv-arm-sources.json'):
            out.write(inputs.parent / name, 'receipts/' + name)
        out.write(a.native_manifest, 'receipts/native-baseline.json')
        out.writestr('receipts/stage.json', json.dumps({'firstPartyRevision': revision, 'sources': receipts}, indent=2))
        out.writestr('BUILD.md', '''# Build the corresponding source\n\nStart with first-party/docs/FRONTENDS.md for this alpha. See first-party/docs/LOCAL_RELEASE_HANDOFF.md for the pinned Artemis checkout,\nSDK, NDK, native baseline, signer and build commands. `prepared/` contains the\ncombined source. Generated binaries, native archives, the Gradle wrapper JAR,\nlocal configuration and signing keys are omitted. Restore build inputs from the\npinned upstream checkout and the native source recipes in dependency-sources.\nThe source receipts identify the matching dependency versions and hashes.\nUse your own signing identities for independent builds.\n''')
    print('Source stage:', a.output.name, sha(a.output))


if __name__ == '__main__':
    main()
