"""Restore verified source inputs and native baselines from a prior release stage."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
from zipfile import ZipFile


def digest(data):
    return hashlib.sha256(data).hexdigest()


def file_digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('assets', 'android-receipt', 'output'):
        parser.add_argument('--' + name, required=True, type=Path)
    args = parser.parse_args()
    manifest = json.loads((args.assets / 'manifest.json').read_text(encoding='utf-8-sig'))
    source_name = 'HapticBridge-' + manifest['version'] + '-Corresponding-Source.zip'
    if file_digest(args.assets / source_name) != manifest['sha256'][source_name]:
        raise SystemExit('Source archive digest mismatch')
    rows = json.loads(args.android_receipt.read_text(encoding='utf-8-sig'))
    expected_signer = 'ffd1026ddaba1920d758e7aecb82f3e5061a8209df2b3d3825ab2cee11f4836c'
    for folder in ('dependency-sources', 'native'):
        if (args.output / folder).exists():
            raise SystemExit('Use a fresh output directory')
    with ZipFile(args.assets / source_name) as source:
        stage = json.loads(source.read('receipts/stage.json'))
        for name, expected in stage['sources'].items():
            parts = PurePosixPath(name).parts
            if len(parts) != 2 or parts[0] != 'dependency-sources' or parts[1] in ('.', '..') or '\\' in name:
                raise SystemExit('Unsafe dependency name')
            data = source.read(name)
            if digest(data) != expected:
                raise SystemExit('Dependency digest mismatch: ' + name)
            dest = args.output / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
        for name in ('additional-source-inputs.json', 'final-source-inputs.json', 'gradle-source-catalog.json',
                     'opencv-build-inputs.json', 'opencv-arm-sources.json', 'native-baseline.json'):
            (args.output / name).write_bytes(source.read('receipts/' + name))
    native = json.loads((args.output / 'native-baseline.json').read_text())['abis']
    if len(rows) != len(native):
        raise SystemExit('Incomplete Android receipt')
    for abi, entries in native.items():
        name = f'HapticBridge-Mobile-{manifest["version"]}-{abi}.apk'
        row = next((r for r in rows if r['file'] == name), None)
        if not row or row['signer'] != expected_signer or file_digest(args.assets / name) != manifest['sha256'][name] or row['sha256'] != manifest['sha256'][name]:
            raise SystemExit('Android baseline receipt mismatch: ' + abi)
        with ZipFile(args.assets / name) as apk:
            for entry, expected in entries.items():
                parts = PurePosixPath(entry).parts
                if len(parts) != 3 or parts[:2] != ('lib', abi) or not parts[2].endswith('.so') or '\\' in entry:
                    raise SystemExit('Unsafe native entry')
                data = apk.read(entry)
                if digest(data) != expected:
                    raise SystemExit('Native digest mismatch: ' + entry)
                dest = args.output / 'native' / abi / parts[2]
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(data)
    print('Verified source inputs and native baselines restored.')


if __name__ == '__main__':
    main()
