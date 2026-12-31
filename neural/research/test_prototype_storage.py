"""Research disk budget tests; no downloaded audio, Torch, or training."""
import pathlib
import shutil
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import dnr_local_poc as runner
import prototype_storage as storage


class PrototypeStorageTests(unittest.TestCase):
    def test_realistic_full_renderer_budget(self):
        ids=[f"{i:06d}" for i in range(33)]
        models=("cascade","direct","complex")
        self.assertEqual(storage.remaining_output_bytes(None,ids,models,True),10_123_840_000)
        self.assertEqual(storage.remaining_output_bytes(None,ids,models,False),5_561_920_000)
        self.assertEqual(storage.remaining_output_bytes(None,ids,models[:1],True),4_041_280_000)

    def test_explicit_cloud_scope_and_local_unchanged(self):
        with tempfile.TemporaryDirectory() as td:
            base=pathlib.Path(td);work=base/"work";root=base/"flac";work.mkdir();root.mkdir()
            manifest={"counts":{"test":33},"compressed_bytes":2_798_710_864,
                "scenes":[{"split":"test","scene":f"{i:06d}"} for i in range(33)]}
            usage=SimpleNamespace(total=20_957_446_144,free=15_043_116_976)
            with patch.object(storage.shutil,"disk_usage",return_value=usage):
                with self.assertRaisesRegex(ValueError,"free space"):
                    runner.storage_preflight(work,root,None,manifest) # explicit opt-in only
                b=runner.storage_preflight(work,root,None,manifest,storage.CLOUD)
                self.assertEqual(b["allocation_bytes"],20_957_446_144)
                self.assertEqual(b["free_reserve_bytes"],2_095_744_615)
                self.assertEqual(b["output_estimate_bytes"],10_123_840_000)
                self.assertFalse((work/"run.json").exists())
                with self.assertRaisesRegex(ValueError,"cloud allocation"):
                    runner.storage_preflight(work,root,None,{**manifest,"compressed_bytes":20_000_000_000},storage.CLOUD)
            with patch.object(storage.shutil,"disk_usage",return_value=SimpleNamespace(total=20_957_446_144,free=12_000_000_000)):
                with self.assertRaisesRegex(ValueError,"free space"):
                    runner.storage_preflight(work,root,None,manifest,storage.CLOUD)

    def test_actual_volume_policy_and_floor(self):
        with tempfile.TemporaryDirectory() as td:
            usage=shutil.disk_usage(td)
            policy=storage.policy_limits(storage.LOCAL,usage)
            self.assertEqual(policy,{"storage_policy":"local-200gb","allocation_bytes":200_000_000_000,"free_reserve_bytes":25_000_000_000})
            cloud=storage.policy_limits(storage.CLOUD,usage)
            self.assertEqual(cloud["allocation_bytes"],min(200_000_000_000,usage.total))
            self.assertEqual(cloud["free_reserve_bytes"],max(2_000_000_000,(cloud["allocation_bytes"]+9)//10))
        with self.assertRaisesRegex(ValueError,"too small"):
            storage.policy_limits(storage.CLOUD,SimpleNamespace(total=1_000_000_000))
        with self.assertRaisesRegex(ValueError,"Unknown"):
            storage.policy_limits("invalid",SimpleNamespace(total=20_000_000_000))

    def test_exact_resume_credit_only_and_frozen_policy(self):
        with tempfile.TemporaryDirectory() as td:
            output=pathlib.Path(td)
            folder=output/"renderer-inputs";folder.mkdir()
            (folder/"direct-000123-0-baseline.pcm").write_bytes(b"x"*40)
            (folder/"direct-000123-0-baseline.rendered.raw").write_bytes(b"x"*40)
            (folder/"direct-000123-0-clean.pcm").write_bytes(b"x"*39) # partial: no credit
            (folder/"unrelated.raw").write_bytes(b"x"*40) # no credit
            self.assertEqual(storage.regular_bytes(output),159)
            complete=storage.remaining_output_bytes(None,["000123"],["direct"],True,frames=10)
            remaining=storage.remaining_output_bytes(output,["000123"],["direct"],True,frames=10)
            self.assertEqual(remaining,complete-80)
            limits=storage.policy_limits(storage.CLOUD,SimpleNamespace(total=20_000_000_000))
            with patch.object(storage.shutil,"disk_usage",return_value=SimpleNamespace(total=20_000_000_000,free=18_000_000_000)):
                self.assertEqual(storage.volume_check(output,storage.CLOUD,159,remaining,limits),limits)
                with self.assertRaisesRegex(ValueError,"differs from frozen"):
                    storage.volume_check(output,storage.LOCAL,159,remaining,limits)
            with patch.object(storage.shutil,"disk_usage",return_value=SimpleNamespace(total=21_000_000_000,free=19_000_000_000)):
                with self.assertRaisesRegex(ValueError,"differs from frozen"):
                    storage.volume_check(output,storage.CLOUD,159,remaining,limits)
            with self.assertRaisesRegex(ValueError,"Duplicate"):
                storage.remaining_output_bytes(output,["000123","000123"],["direct"],True,frames=10)

    def test_unsafe_owned_output_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            output=pathlib.Path(td)
            folder=output/"renderer-inputs";folder.mkdir()
            target=output/"target";target.write_bytes(b"x"*40)
            try: (folder/"direct-000123-0-baseline.pcm").symlink_to(target)
            except (OSError,NotImplementedError): self.skipTest("symlink unavailable")
            with self.assertRaisesRegex(ValueError,"linked"):
                storage.remaining_output_bytes(output,["000123"],["direct"],True,frames=10)
            with self.assertRaisesRegex(ValueError,"symlink"):
                storage.regular_bytes(output)


if __name__=="__main__":unittest.main()
