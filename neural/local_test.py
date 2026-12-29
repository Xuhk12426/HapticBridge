"""Adversarial portable controls. These do not emulate Windows Task Scheduler."""
import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch, Mock

import local
from local_guard import GB, Guard, Pause, atomic, check_capacity, digest, read, used


class Policy(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)

    def test_headroom(self):
        check_capacity(170 * GB, 30 * GB, 5 * GB, True)
        with self.assertRaises(Pause):
            check_capacity(170 * GB + 1, 31 * GB, 5 * GB, True)
        with self.assertRaises(Pause):
            check_capacity(0, 30 * GB - 1, 5 * GB, True)
        with self.assertRaises(ValueError):
            Guard(self.root).reserve(-1)
        with self.assertRaises(Pause):
            Guard(self.root).reserve(175 * GB)

    def test_no_escape(self):
        (self.root / "file").write_bytes(b"a")
        self.assertGreaterEqual(used(self.root), 8192)
        try:
            (self.root / "j").symlink_to(self.root, target_is_directory=True)
        except OSError as error:
            self.skipTest(str(error))
        with self.assertRaises(Pause):
            used(self.root)

    def test_atomic_heartbeat_and_control(self):
        guard = Guard(self.root)
        guard.progress(7, loss=1.)
        with self.assertRaises(ValueError):
            atomic(self.root / "heartbeat.json", float("nan"))
        self.assertEqual(read(self.root / "heartbeat.json")["step"], 7)
        atomic(self.root / "control.json", "stop")
        with self.assertRaises(Pause):
            guard.check()

    def test_sensors_and_cooldown(self):
        good = dict(temp=79, vram=6 * GB, available=4 * GB,
                    rss=11 * GB, occupied=174 * GB, free=26 * GB)
        self.assertIsNone(local.reason(good))
        self.assertIsNotNone(local.reason(good, paused=True))
        for key, value in dict(temp=80, vram=7 * GB, available=4 * GB-1, rss=12 * GB,
                               occupied=174 * GB+1, free=26 * GB-1).items():
            with self.subTest(key=key):
                self.assertIsNotNone(local.reason({**good, key: value}))

    def test_device_mismatch(self):
        row = "NVIDIA GeForce RTX 2080, GPU-01, 1, 78, 300, 8192, 98\n"
        for text in ("", row * 2, row.replace("2080", "3080"),
                     row.replace("2080", "2080 Ti"), row.replace("2080", "2080 SUPER"),
                     row.replace("GPU-01", ""), row.replace("78", "-1"),
                     row.replace("300", "-1"), row.replace("300", "8300"),
                     row.replace("8192", "4096"), row.replace("98", "101"),
                     row.replace("78", "N/A")):
            with patch("local.subprocess.check_output", return_value=text):
                with self.assertRaises(Pause):
                    local.gpu()
        with patch("local.subprocess.check_output", return_value=row):
            self.assertEqual(local.gpu()["vram"], 300 * 2**20)

    def test_retries_and_failures(self):
        s = dict(stage=0)
        for _ in range(3):
            local.transition(s, 1, None, 1.)
            self.assertEqual(s["status"], "ready")
        local.transition(s, 1, None, 1.)
        self.assertEqual(s["status"], "failed")
        s = dict(stage=0)
        for i in range(7):
            local.transition(s, 75, "pause", float(i))
        self.assertEqual(s["status"], "failed")
        s = dict(stage=0)
        local.transition(s, 2, None, 1.)
        self.assertEqual(s["status"], "failed")
        s = dict(stage=0)
        for i in range(len(local.STAGES)):
            local.transition(s, 0, None, 0.)
            self.assertEqual(s["stage"], i + 1)
        self.assertEqual(s["status"], "finished")

    def test_crash_near_budget(self):
        state = dict(stage=2,status="running",retries=0,commit="test",
                     train_seconds=local.BUDGET-1)
        atomic(self.root/"state.json",state)
        with (patch.object(local,"approved"),patch.object(local,"job_limits",return_value=1),
              patch.object(subprocess,"Popen") as start):
            local.supervise_locked(self.root)
            start.assert_not_called()
        self.assertEqual(read(self.root/"state.json")["reason"],"compute budget exhausted")
        state["train_seconds"]=local.BUDGET
        local.transition(state,0,None,0.)
        self.assertEqual(state["status"],"failed")

    def test_observer(self):
        root = self.root
        file = root / "qualification" / "gru" / "checkpoints" / "0.pt"
        file.parent.mkdir(parents=True)
        file.write_bytes(b"checkpoint")
        file.with_suffix(".pt.sha256").write_text(digest(file))
        self.assertTrue(all(local.checkpoint_health(root).values()))
        file.write_bytes(b"corrupt")
        atomic(root / "state.json", dict(stage=2, status="running", retries=1))
        with contextlib.redirect_stdout(io.StringIO()):
            for error in [.1, .2]:
                atomic(root / "heartbeat.json", dict(step=100, goal=150, elapsed_s=60,
                       at=time.time()-901, validation=dict(effect=dict(error=error))))
                local.inspect(root)
        report = read(root / "inspections" / "latest.json")
        self.assertIn("stale progress", report["alarms"])
        self.assertIn("missing monitor", report["alarms"])
        self.assertEqual(report["current_stage_eta_sec"], 30)
        self.assertTrue(any("effect" in s for s in report["alarms"]))
        self.assertFalse(any(report["checksums"].values()))

    def test_stages_cli(self):
        for i in range(len(local.STAGES)):
            result = subprocess.run(local.command(i, self.root) + ["--help"], timeout=120,
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_real_subprocess_lifecycle(self):
        # Only Windows job, byte lock, hardware sensors and script names are fixtures.
        # Launch three actual subprocesses and persist the same recovery state.
        init = dict(stage=0, status="ready", commit="fixture", retries=0, train_seconds=0)
        root = self.root
        atomic(root / "state.json", init)
        script = root / "worker.py"
        script.write_text("import sys,os\nfrom pathlib import Path\n"
                          "assert os.environ['HB_MONITOR']\n"
                          "assert os.environ['CUDA_VISIBLE_DEVICES']=='GPU-fixture'\n"
                          "with Path(sys.argv[-1], 'stages').open('a') as f: f.write(sys.argv[1])\n")
        stages = [(str(i), str(script), [str(i)]) for i in range(3)]
        healthy = dict(temp=50, vram=0, available=10 * GB, rss=GB, free=100 * GB,
                       uuid="GPU-fixture", cpu_seconds=1)
        sleep = time.sleep
        with (patch.dict(sys.modules, msvcrt=Mock()), patch.dict(local.os.environ),
              patch.object(local, "STAGES", stages), patch.object(local, "approved"),
              patch.object(local, "job_limits", return_value=123),
              patch.object(local, "sample", return_value=healthy),
              patch.object(time, "sleep", side_effect=lambda _: sleep(.05))):
            local.supervise(root)
            local.supervise(root)  # terminal states do not retrain
        self.assertEqual((root / "stages").read_text(), "012")
        state = read(root / "state.json")
        self.assertEqual(state["status"], "finished")
        self.assertGreater(state["train_seconds"], 0.)

    def test_lock_fails_closed(self):
        from local_preflight import lock_corpus
        root = self.root
        manifest = root / "manifest.jsonl"
        rows = [dict(label=a, split=b, eligible=True, channels=2, confidence=1, license="example")
                for a in ("dialogue", "music", "effect", "environment")
                for b in ("train", "validation", "test")]
        rows[-1]["eligible"] = False
        manifest.write_text("\n".join(map(json.dumps, rows)))
        with self.assertRaises(ValueError):
            lock_corpus(root, digest(manifest))
        self.assertEqual(read(root / "missing.json")["test"], ["environment"])
        self.assertFalse((root / "corpus.lock").exists())
        rows[-1]["eligible"] = True
        manifest.write_text("\n".join(map(json.dumps, rows)))
        lock_corpus(root, digest(manifest))
        lock_corpus(root, digest(manifest))
        manifest.write_text("\n".join(map(json.dumps, reversed(rows))))
        with self.assertRaises(ValueError):
            lock_corpus(root, digest(manifest))


if __name__ == "__main__":
    unittest.main()
