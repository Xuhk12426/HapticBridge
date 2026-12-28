#!/usr/bin/env python3
"""Validate the unified launcher against the exact clean pinned Artemis source.
No build, signing, SDK redistribution or device connection. This is source
integration verification, not native Android compilation or video streaming."""
import argparse
import runpy
import shutil
import subprocess
import tempfile
from pathlib import Path

def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("checkout", type=Path)
    options = args.parse_args()
    root = Path(__file__).resolve().parent / "ArtemisLab"
    prep = runpy.run_path(str(root / "prepare.py"))
    actual = subprocess.check_output(["git","-C",str(options.checkout),"rev-parse","HEAD"],text=True).strip()
    if actual != prep["PIN"] or subprocess.check_output(["git","-C",str(options.checkout),"status","--porcelain"],text=True).strip():
        raise SystemExit("Use the clean official pinned Artemis checkout.")
    with tempfile.TemporaryDirectory(prefix="hb-artemis-source-") as tmp:
        clone = Path(tmp)
        shutil.copytree(options.checkout/"app",clone/"app",symlinks=False)
        prep["adapt_upstream_tests"](clone)
        runpy.run_path(str(root/"integrate_hosts.py"))["integrate_hosts"](clone,prep["replace_once"])
        java=clone/"app/src/main/java/com/limelight"
        pc=(java/"PcView.java").read_text()
        app=(java/"AppView.java").read_text()
        http=(java/"nvstream/http/NvHTTP.java").read_text()
        assert "requireHapticBridgePinnedCertificate" in http and "e.getErrorCode() == 401 && hbStrictPin" in http
        assert pc.count("UnifiedGameStream.launchMapped")==2
        assert "UnifiedGameStream.verifySelectedHost" in pc and "maybeOpenUnifiedGame();" in pc
        assert "i.putExtra(dev.hapticbridge.mobile.RemoteGameHaptics.STREAM_GAME_EXTRA, hbToken)" in pc
        assert app.count("UnifiedGameStream.linkAndLaunch")==1
        assert "PC launch request expired" in app and "LinkedGameHapticsUi.show" in app
        assert "ServerHelper.doStart(AppView.this, app.app" in app # original ordinary launch preserved
        print("PASS actual pinned Artemis source patches: unified direct launch and explicit link; existing app menu preserved")
if __name__=="__main__":
    main()
