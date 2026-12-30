"""Independent installer safety tests; no real user files or game changes."""
import importlib.util
import json
import pathlib
import tempfile
import unittest

spec=importlib.util.spec_from_file_location("installer",pathlib.Path(__file__).resolve().parents[1]/"setup.py")
installer=importlib.util.module_from_spec(spec)
spec.loader.exec_module(installer)

class ReceiptTests(unittest.TestCase):
    def test_verified_removal_and_interrupted_removal(self):
        with tempfile.TemporaryDirectory() as t:
            root=pathlib.Path(t)
            plugin=root/installer.PLUGIN
            plugin.parent.mkdir(parents=True)
            plugin.write_bytes(b"owned")
            manifest=root/installer.MANIFEST
            manifest.write_bytes(b"owned manifest")
            other=plugin.parent/"unrelated.dll";other.write_bytes(b"private")
            receipt=root/installer.RECEIPT
            receipt.write_text(json.dumps({installer.PLUGIN:installer.digest(plugin),installer.MANIFEST:installer.digest(manifest)}))
            plugin.write_bytes(b"changed")
            with self.assertRaises(ValueError):installer.remove(root)
            self.assertTrue(manifest.exists())
            plugin.write_bytes(b"owned")
            manifest.unlink() # interrupted preceding uninstall
            installer.remove(root)
            self.assertFalse(plugin.exists());self.assertFalse(receipt.exists());self.assertEqual(other.read_bytes(),b"private")
    def test_link_refusal(self):
        with tempfile.TemporaryDirectory() as t:
            root=pathlib.Path(t)
            outside=root/"outside";outside.mkdir()
            (root/"BepInEx").symlink_to(outside,target_is_directory=True)
            with self.assertRaises(ValueError):installer.plain(root,root/installer.PLUGIN,missing=True)

if __name__=="__main__":unittest.main()
