"""Lightweight failure-path tests only; no dotnet build or runtime execution."""
from pathlib import Path
import tempfile
import subprocess
import unittest

from verify_renderer_parity import validate_artifacts, verify_checkout

class ProvenanceTests(unittest.TestCase):
    def test_distinct_cli_cannot_hide_same_core(self):
        with tempfile.TemporaryDirectory() as tmp:
            a,b=(Path(tmp)/part for part in ("before","after"))
            a.mkdir();b.mkdir()
            old,new=a/"NeuralLab.dll",b/"NeuralLab.dll"
            old.write_bytes(b"old CLI");new.write_bytes(b"new CLI")
            old_core,new_core=a/"HapticBridge.Core.dll",b/"HapticBridge.Core.dll"
            old_core.write_bytes(b"old Core")
            with self.assertRaises(FileNotFoundError):
                validate_artifacts(old,new)
            new_core.write_bytes(b"old Core")
            with self.assertRaisesRegex(ValueError,"distinct adjacent"):
                validate_artifacts(old,new)
            new_core.write_bytes(b"new Core")
            self.assertEqual(validate_artifacts(old,new),(old,new))
            new_core.unlink();new_core.symlink_to(old_core)
            with self.assertRaisesRegex(ValueError,"physically adjacent"):
                validate_artifacts(old,new)

    def test_exact_commit_required(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError,"full exact source commit"):
                verify_checkout(Path(tmp),"4922dfa")

    def test_clean_exact_tree(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            def git(*args):
                return subprocess.check_output(["git","-C",tmp,*args],text=True,stderr=subprocess.DEVNULL).strip()
            git("init")
            (root/"tracked.txt").write_text("baseline")
            git("add","tracked.txt")
            git("-c","user.name=Parity test","-c","user.email=fixture@example.invalid","commit","-m","test")
            actual=git("rev-parse","HEAD")
            self.assertEqual(verify_checkout(root,actual),(root,git("rev-parse","HEAD^{tree}")))
            with self.assertRaisesRegex(ValueError,"Source commit mismatch"):
                verify_checkout(root,"0"*40)
            (root/"tracked.txt").write_text("dirty")
            with self.assertRaisesRegex(ValueError,"worktree must be clean"):
                verify_checkout(root,actual)
            (root/"tracked.txt").write_text("baseline")
            (root/"untracked.txt").write_text("not part of commit")
            with self.assertRaisesRegex(ValueError,"worktree must be clean"):
                verify_checkout(root,actual)

if __name__=="__main__":
    unittest.main()
