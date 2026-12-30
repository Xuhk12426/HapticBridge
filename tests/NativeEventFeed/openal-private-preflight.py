#!/usr/bin/env python3
"""Preflight regression with previously acquired, measured local artifacts."""
import importlib.util
from pathlib import Path
import shutil
import sys
import tempfile
from unittest.mock import patch

module_path = Path(__file__).resolve().parents[2] / "integrations/runtime-openal/preflight_linux.py"
spec = importlib.util.spec_from_file_location("preflight", module_path)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
game = Path(sys.argv[1]).resolve(strict=True)
adapter = Path(sys.argv[2]).resolve(strict=True)
with tempfile.TemporaryDirectory() as temp:
    private = Path(temp)
    lib = private / m.LIB
    alias = private / m.SONAME
    shutil.copyfile(adapter, lib)
    alias.symlink_to(m.LIB)
    assert m.check(game, private, {})["structuralPreflightPassed"]
    assert not m.check(game, private, {})["activationAllowed"]
    def reject():
        try:
            m.check(game, private, {})
        except ValueError:
            return
        raise AssertionError("Unsafe preflight accepted")
    try:
        m.check(game, private, {"LD_PRELOAD": "untrusted"})
    except ValueError:
        pass
    else:
        raise AssertionError("Inherited dynamic loader override accepted")
    extra = private / "libunrelated.so"
    extra.touch()
    reject()
    extra.unlink()
    alias.unlink()
    alias.symlink_to(adapter)
    reject()
    alias.unlink()
    alias.symlink_to(m.LIB)
    lib.chmod(0o666)
    reject()
    lib.chmod(0o644)
    with lib.open("ab") as f:
        f.write(b"changed")
    reject()
    shutil.copyfile(adapter, lib)
    with patch.object(m, "readelf", return_value=({m.SONAME}, None, True, "DYN")):
        reject()
print("PASS actual measured Linux ELF preflight and negative paths; activation remains blocked")
