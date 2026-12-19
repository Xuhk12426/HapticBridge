"""Prepare a disposable standalone API 29 installer fixture. Never use as a release source."""
import argparse
import re
import shutil
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("candidate", type=Path, help="QA-signed dev.hapticbridge.mobile APK")
parser.add_argument("destination", type=Path, help="new disposable directory outside the checkout")
args = parser.parse_args()
repo = Path(__file__).resolve().parents[1]
out = args.destination.resolve()
if out.is_relative_to(repo) or not args.candidate.is_file():
    parser.error("Supply an existing QA APK and an external build directory")
out.mkdir(parents=True, exist_ok=False)
shutil.copytree(repo / "mobile", out / "mobile", ignore=shutil.ignore_patterns("build", ".gradle"))
art = Path("src/HapticBridge.UI/Assets/RazerDualSenseInstaller.png")
(out / art).parent.mkdir(parents=True)
shutil.copyfile(repo / art, out / art)
shutil.copyfile(args.candidate, out / "mobile/assets/upgrade.bin")
manifest = out / "mobile/AndroidManifest.xml"
text = manifest.read_text(encoding="utf8")
code = re.search(r'versionCode="(\d+)"', text)
version = re.search(r'versionName="(\d+\.\d+\.\d+)"', text)
if not code or int(code.group(1)) < 2 or not version or 'package="dev.hapticbridge.mobile"' not in text:
    raise ValueError("Unexpected standalone fixture input")
major, minor, patch = map(int, version.group(1).split('.'))
previous = f'{major}.{minor}.{max(0, patch - 1)}'
manifest.write_text(text.replace(code.group(0), f'versionCode="{int(code.group(1)) - 1}"').replace(
    version.group(0), f'versionName="{previous}"'), encoding="utf8")
activity = out / "mobile/src/dev/hapticbridge/mobile/MainActivity.java"
text = activity.read_text(encoding="utf8")
marker = "        super.onCreate(saved);"
if text.count(marker) != 1:
    raise ValueError("Missing unique onCreate fixture location")
fixture = r"""        super.onCreate(saved);
        if (getIntent().getBooleanExtra("qa", false)) {
            java.io.File f = new java.io.File(getCacheDir(), "candidate.apk");
            try (java.io.InputStream in=getAssets().open("upgrade.bin"); java.io.OutputStream out=new java.io.FileOutputStream(f)) {
                byte[] buf=new byte[32768]; int n;
                while((n=in.read(buf))!=-1) out.write(buf,0,n);
            } catch(java.io.IOException e){throw new IllegalStateException(e);}
            android.content.pm.PackageManager pm=getPackageManager();
            android.content.pm.PackageInfo legacy=pm.getPackageArchiveInfo(f.getPath(),android.content.pm.PackageManager.GET_SIGNING_CERTIFICATES);
            android.util.Log.i("HBQA","Original lookup signingInfo missing="+(legacy==null||legacy.signingInfo==null));
            UpdateInstaller.install(this,f,(message,success)->android.util.Log.i("HBQA",message));
        }"""
activity.write_text(text.replace(marker, fixture), encoding="utf8")
