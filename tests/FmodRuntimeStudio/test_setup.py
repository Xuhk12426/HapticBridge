"""Receipt, conflicts and no-extra-file-delete checks; no actual game deployment."""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

module=Path(__file__).resolve().parents[2]/"integrations/runtime-fmodstudio/setup.py"
spec=importlib.util.spec_from_file_location("fmod_setup",module)
setup=importlib.util.module_from_spec(spec)
spec.loader.exec_module(setup)


class ReceiptTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        (self.root/"BepInEx/plugins").mkdir(parents=True)
        (self.root/"Test_Data/Managed").mkdir(parents=True)
        self.game=self.root/"Test.exe"
        self.game.write_bytes(b"fixture")
        (self.root/"Test_Data/Managed/ActualFMOD.dll").write_bytes(b"mock binding")
        self.unrelated=self.root/"BepInEx/plugins/Other.dll"
        self.unrelated.write_bytes(b"do not touch")

    def install(self):
        def compiler(args,check):
            output=next(x[5:] for x in args if x.startswith("-out:"))
            Path(output).write_bytes(b"compiled candidate")
        with patch.object(setup.mono,"inspect",return_value=("2019.4.40f1",[],[])), patch.object(setup.subprocess,"run",side_effect=compiler):
            setup.install(self.game,["ActualFMOD.dll"],"compiler",False)

    def test_installs_partial_descriptor_and_removes_owned_only(self):
        self.install()
        desc=json.loads((self.root/setup.DESCRIPTOR).read_text())
        self.assertEqual(desc["Adapter"],"FmodStudio")
        self.assertFalse(desc["CompleteEffects"])
        self.assertEqual(desc["Effects"],[])
        with self.assertRaises(ValueError):
            self.install()
        setup.remove(self.root)
        self.assertEqual(self.unrelated.read_bytes(),b"do not touch")
        for name in (setup.PLUGIN,setup.DESCRIPTOR,setup.RECEIPT):
            self.assertFalse((self.root/name).exists())

    def test_modified_plugin_prevents_removal(self):
        self.install()
        plugin=self.root/setup.PLUGIN
        plugin.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            setup.remove(self.root)
        self.assertEqual(plugin.read_bytes(),b"changed")
        self.assertTrue((self.root/setup.DESCRIPTOR).is_file())

    def test_compiler_failure_leaves_no_owned_files(self):
        with patch.object(setup.mono,"inspect",return_value=("2019.4.40f1",[],[])), patch.object(setup.subprocess,"run",side_effect=setup.subprocess.CalledProcessError(1,"compiler")):
            with self.assertRaises(setup.subprocess.CalledProcessError):
                setup.install(self.game,["ActualFMOD.dll"],"compiler",False)
        for name in (setup.PLUGIN,setup.DESCRIPTOR,setup.RECEIPT):
            self.assertFalse((self.root/name).exists())


if __name__=="__main__":
    unittest.main()
