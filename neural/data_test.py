"""python neural/data_test.py. vgmstream integration runs when CLI available."""
import hashlib
import io
import json
from pathlib import Path
import shutil
import struct
import tempfile
import unittest
from unittest.mock import Mock, patch

import numpy as np
import soundfile as sf

import data
import data_steam as steam


class Tests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.guard = Mock()

    def test_audio(self):
        paths = []
        rng = np.random.default_rng(491)
        x = rng.normal(0, .04, 48000)
        for i, y in enumerate((x, x, x/4, x*0, np.sign(x))):
            path = self.root/f"sample{i}.wav"
            sf.write(path, y, 48000, subtype="FLOAT")
            paths.append(data.asset(path, "source"+str(i), "origin", "r", "CC0", "effect",
                                    str(i), "train" if i == 0 else "test"))
        Path(paths[-1]["path"]).with_suffix(".bad").write_bytes(b"bogus")
        paths.append(dict(paths[-1], path=self.root/"sample4.bad"))
        results = list(data.audit(paths, self.guard))
        self.assertEqual(["train"]+["quarantine"]*5, [r["split"] for r in results])
        self.assertEqual(results[2]["duplicate_of"], results[0]["sha256"])
        # Strong 3 kHz at 48 kHz with exactly cancelling channels is still narrowband.
        tone = np.sin(2*np.pi*3000*np.arange(48000)/48000)*.2
        p = self.root/"anti.wav"
        sf.write(p, np.stack([tone, -tone], axis=1), 48000)
        d = data.analyze(p)
        self.assertTrue(2900 < d["bandwidth_hz"] < 8000)
        self.assertGreater(d["rms"], .05)

    def test_groups_and_lock(self):
        links = ["1|2|3|dev|4|5|6", "2|6|3|dev|8|5|6", "3|6|3|dev|7|9|6"]
        result = data.libri_groups(links, "dev")
        self.assertEqual(result["2"], result["6"])
        a = dict(group="engine", split="train", source="base", label="effect")
        with self.assertRaises(ValueError):
            data.write_manifest(self.root, [a, dict(a, split="test")])
        (self.root/"corpus.lock").write_text("old")
        with self.assertRaises(ValueError):
            data.write_manifest(self.root, [a])

    def test_container_integrity_and_permission(self):
        bank = self.root/"source.bnk"
        bank.write_bytes(b"old")
        grant = dict(training_allowed=True,license="fixture",evidence="  ",group="same",
                     split="train",unencrypted=True,streams={"1":"effect"})
        def approved():
            return list(steam.approved(bank,grant,self.root,self.guard,"test","1",data.digest(bank),{}))
        with self.assertRaisesRegex(ValueError,"rights metadata"):
            approved()
        grant["evidence"]="permission fixture"
        def mutate(*_):
            bank.write_bytes(b"new")
            return bank,{}
        with patch("data_steam.unpack",side_effect=mutate):
            with self.assertRaisesRegex(ValueError,"changed"):
                approved()

    def test_private_grant_rechecked_on_restart_and_while_running(self):
        from local_guard import Guard
        from mix import verify
        path = self.root/'approved.wav'
        sf.write(path,np.sin(np.arange(4800)*.02)*.4,48000)
        grants = self.root/'rights.json'
        grant = dict(path=str(path),source='fixture',sha256=data.digest(path),
                     training_allowed=True,license='fixture',evidence='created',
                     label='effect',group='family',split='train')
        data.atomic(grants,dict(files=[grant]))
        rows = list(data.audit(steam.local(self.root,self.guard,False),self.guard))
        self.assertEqual(rows[0]['split'],'train')
        data.write_manifest(self.root,rows)
        guard = Guard(self.root)
        verify(self.root,guard)
        data.atomic(grants,dict(files=[]))
        guard.last_check = float('-inf')
        with self.assertRaisesRegex(ValueError,'permission record changed'):
            guard.check()
        with self.assertRaisesRegex(ValueError,'permission record changed'):
            verify(self.root)
        grants.unlink()
        with self.assertRaisesRegex(ValueError,'permission record unavailable'):
            verify(self.root)

    def test_private_parent_rechecked_after_decode(self):
        from mix import verify
        bank = self.root/'approved.bnk'
        bank.write_bytes(b'fixture')
        path = self.root/'decoded.wav'
        sf.write(path,np.sin(np.arange(4800)*.03)*.4,48000)
        grant = dict(path=str(bank),source='fixture',sha256=data.digest(bank),
                     training_allowed=True,license='fixture',evidence='created',
                     streams={'1':'effect'},unencrypted=True,group='family',split='train')
        data.atomic(self.root/'rights.json',dict(files=[grant]))
        with patch('data_steam.unpack',return_value=(path,{})):
            data.write_manifest(self.root,data.audit(steam.local(self.root,self.guard,False),self.guard))
        verify(self.root)
        bank.write_bytes(b'changed after import')
        with self.assertRaisesRegex(ValueError,'container changed'):
            verify(self.root)

    def test_resume(self):
        path = self.root/"a"
        (self.root/"a.part").write_bytes(b"abc")
        response = io.BytesIO(b"def")
        response.status = 206
        response.headers = {"Content-Range": "bytes 3-5/6"}
        with patch("urllib.request.urlopen", return_value=response) as get:
            data.download(self.guard, "https://example.invalid", path,
                          hashlib.sha256(b"abcdef").hexdigest(), 6)
            self.assertEqual(get.call_args.args[0].headers["Range"], "bytes=3-")
        self.assertEqual(path.read_bytes(), b"abcdef")
        with patch("urllib.request.urlopen", side_effect=ValueError("bad")), patch("time.sleep"):
            with self.assertRaises(ValueError):
                data.download(self.guard, "https://example.invalid", path, "wrong", 6)
        self.assertEqual(path.read_bytes(), b"abcdef")

    def test_steam(self):
        self.root = self.root/"managed"
        self.root.mkdir()
        primary = self.root.parent/"steam"
        secondary = self.root.parent/"steam library"
        game = secondary/"steamapps/common/Test"
        game.mkdir(parents=True)
        (primary/"steamapps").mkdir(parents=True)
        (primary/"steamapps/libraryfolders.vdf").write_text('"libraryfolders" { "1" { "path" "'+str(secondary)+'" }}')
        (secondary/"steamapps/appmanifest_20.acf").write_text(
            '"AppState" { "appid" "20" "name" "A" "buildid" "321" "installdir" "Test" }')
        (game/"opaque.pak").write_bytes(b"?")
        audio = game/"footstep.wav"
        sf.write(audio, np.arange(5000)/10000, 48000)
        before = data.digest(audio)
        self.assertEqual([], list(steam.local(self.root, self.guard, True, [primary])))
        rows = list(map(json.loads, (self.root/"inventory.jsonl").read_text().splitlines()))
        self.assertIn("unsupported", [x.get("status") for x in rows])
        self.assertIn("effect", [x.get("hint") for x in rows])
        grant = dict(training_allowed=True, license="fixture", evidence="created", group="game",
                     split="external", label="effect")
        data.atomic(self.root/"rights.json", {"steam": {"20": {before: grant}}, "splits": {"20": "external"}})
        rows = list(steam.local(self.root, self.guard, True, [primary]))
        self.assertEqual(str(audio), rows[0]["path"])
        self.assertEqual(data.digest(audio), before)
        audio.write_bytes(b"changed")
        self.assertEqual([], list(steam.local(self.root, self.guard, True, [primary])))

    @unittest.skipUnless(shutil.which("vgmstream-cli"), "vgmstream-cli not available")
    def test_lossless_middleware(self):
        # Synthetic PCM Wwise-compatible RIFF and FMOD FSB5, not proprietary assets.
        samples = np.arange(4800, dtype="<i2")
        for ext in ("wem", "fsb"):
            path = self.root/f"audio.{ext}"
            if ext == "fsb":
                header = struct.pack("<4s6I32xQ", b"FSB5", 1, 1, 8, 0, 9600, 2,
                                     (len(samples) << 34) | (9 << 1))
                path.write_bytes(header+samples.tobytes())
            else:
                sf.write(path, samples, 48000, format="WAV")
            wav, info = steam.unpack(path, "1", self.root, self.guard)
            decoded, rate = sf.read(wav, dtype="int16")
            self.assertEqual(rate, 48000)
            np.testing.assert_array_equal(decoded, samples)


if __name__ == "__main__":
    unittest.main(verbosity=2)
