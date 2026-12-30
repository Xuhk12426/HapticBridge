"""Small safety/math checks; no third-party media required by these unit tests."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from dnr_nonmusic_transform_smoke import (
    FULL_SCALE, FULL_ROLES, STEMS, TOTAL, WINDOW, SEED, cropped_events, decode_stem, read_exact,
    sha, transform,
)


class NonmusicSmokeTests(unittest.TestCase):
    def test_exact_local_bytes_and_no_music(self):
        with tempfile.TemporaryDirectory() as d:
            directory = Path(d)
            valid = directory / "fixture"
            valid.write_bytes(b"small non-audio fixture")
            digest = sha(valid.read_bytes())
            self.assertEqual(read_exact(valid, valid.stat().st_size, digest), valid.read_bytes())
            alias = directory / "alias"
            alias.symlink_to(valid)
            with self.assertRaises(OSError):
                read_exact(alias, valid.stat().st_size, digest)
            with self.assertRaises(ValueError):
                read_exact(valid, 1, digest)
            with self.assertRaises(ValueError):
                read_exact(valid, valid.stat().st_size, "0"*64)
            with patch("subprocess.run") as invoked:
                for role in ("music", "mixture", "sfx", "../music"):
                    with self.assertRaises(ValueError):
                        decode_stem(directory, role)
                invoked.assert_not_called()
                with self.assertRaises(ValueError):
                    decode_stem(directory, "other-music", full_scene=True)
                # Explicit full-scene mode still refuses non-allowlisted bytes.
                (directory/"train-002919-music.flac").write_bytes(b"not authorized")
                with self.assertRaises(ValueError):
                    decode_stem(directory, "music", full_scene=True)
                invoked.assert_not_called()

    def test_exact_crop_provenance(self):
        original = [(9, 6, 101, "fixture:one", -20.0),
                    (16, 9, 31, "fixture:two", -36.0),
                    (28, 3, 0, "fixture:outside", -21.0)]
        self.assertEqual(cropped_events(original, 12, 10),
                         [(0, 3, 104, "fixture:one", -20.0),
                          (4, 6, 31, "fixture:two", -36.0)])

    def test_common_headroom_no_boost_and_reproducibility(self):
        # Broadcast constant mathematical test values; not generated audio.
        stems = {k:np.broadcast_to(np.int64(FULL_SCALE-1), (TOTAL,)) for k in STEMS}
        events = {k:[(0,TOTAL,0,"fixture:"+k,-20.0)] for k in STEMS}
        clipped = transform(stems,events)
        self.assertAlmostEqual(clipped["common_gain"], 1/3)
        self.assertLessEqual(clipped["sum_peak"], 1.0)
        self.assertEqual(clipped["target_rms"]["speech"],clipped["target_rms"]["sfx_fg"])
        self.assertLessEqual(clipped["linear_reference_max_abs_error"],1e-15)
        self.assertEqual(clipped,transform(stems,events))
        quiet = {k:np.broadcast_to(np.int64(1), (TOTAL,)) for k in STEMS}
        unchanged = transform(quiet,events)
        self.assertEqual(unchanged["common_gain"],1.0)
        self.assertEqual(unchanged["target_rms"]["speech"],1/FULL_SCALE)
        self.assertTrue(unchanged["unity_exact_additivity"])
        self.assertEqual(unchanged["crop_frames"],WINDOW)
        self.assertNotEqual(unchanged["crop_start_sample"],transform(quiet,events,SEED+1)["crop_start_sample"])
        with self.assertRaises(ValueError):
            transform(dict(stems,music=stems["speech"]),events)
        # Even cancellation in the final sum cannot hide composite over-range.
        cancelling = dict(stems,speech=np.broadcast_to(np.int64(-FULL_SCALE+1),(TOTAL,)))
        self.assertAlmostEqual(transform(cancelling,events)["common_gain"],0.5)

    def test_full_reference_lsb_bound(self):
        stems={k:np.broadcast_to(np.int64(1),(TOTAL,)) for k in FULL_ROLES}
        events={k:[(0,TOTAL,0,"fixture:"+k,-20.0)] for k in FULL_ROLES}
        ref=np.broadcast_to(np.int64(4),(TOTAL,))
        fx=np.broadcast_to(np.int64(2),(TOTAL,))
        good=transform(stems,events,full_scene=True,official_mixture=ref,official_effects=fx)
        self.assertEqual(good["official_mixture_four_stem_error_max_lsb"],0)
        self.assertEqual(good["official_effects_fg_bg_error_max_lsb"],0)
        with self.assertRaises(ValueError):
            transform(stems,events,full_scene=True)
        bad=np.broadcast_to(np.int64(8),(TOTAL,))
        with self.assertRaises(AssertionError):
            transform(stems,events,full_scene=True,official_mixture=bad,official_effects=fx)


if __name__ == "__main__":
    unittest.main()
