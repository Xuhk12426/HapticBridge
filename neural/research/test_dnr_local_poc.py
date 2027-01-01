"""Offline gate negative cases and a controlled silence-only decode smoke."""
import copy
import hashlib
import json
import pathlib
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock
from types import SimpleNamespace
import dnr_subset_manifest as subset
import dnr_local_poc as runner

class GateTests(unittest.TestCase):
    def base(self):
        rows=[]
        for split,count in subset.COUNTS.items():
            for i in range(count):
                scene=f'{i:06d}'
                rows.append({'split':split,'scene':scene,'files':{stem:{'path':f'flac/{split}/{scene}/{stem}.flac','bytes':1,'sha256':'0'*64} for stem in subset.STEMS}})
        return {'revision':subset.REVISION,'netflix_metadata_sha256':subset.META_SHA,'hf_metadata_sha256':subset.HF_SHA,'source_manifest_sha256':subset.SOURCE_SHA,'counts':subset.COUNTS,'scenes':rows,'compressed_bytes':630,'primary_test_scenes':[f'{i:06d}' for i in range(3,33)],'secondary_test_scenes':[f'{i:06d}' for i in range(30)],'supplement_test_scenes':[f'{i:06d}' for i in range(30,33)]}
    def test_empty_duplicate_bad_count_missing_stem_path(self):
        base=self.base();subset.validate_plan_shape(base)
        for mutate in (lambda m:m['scenes'].clear(),lambda m:m['scenes'].__setitem__(1,m['scenes'][0]),lambda m:m.__setitem__('compressed_bytes',629),lambda m:m['scenes'][0]['files'].pop('music'),lambda m:m['scenes'][0]['files']['music'].__setitem__('path','../music.flac')):
            altered=copy.deepcopy(base);mutate(altered)
            with self.assertRaises(ValueError):subset.validate_plan_shape(altered)
    def test_canonical_regeneration_rejects_self_attestation(self):
        base=self.base();mutated=copy.deepcopy(base);mutated['scenes'][0]['files']['music']['sha256']='1'*64
        with tempfile.TemporaryDirectory() as td:
            p=pathlib.Path(td)/'manifest.json';p.write_text(json.dumps(mutated))
            with mock.patch.object(subset,'build_plan',return_value=base):
                with self.assertRaisesRegex(ValueError,'independently regenerated'):subset.bound_plan(SimpleNamespace(manifest=p,netflix_metadata=None,hf_metadata=None))
            p.write_text('{"a":1,"a":2}')
            with self.assertRaises(ValueError):subset.read_json(p)
    def test_hf_envelope_binding_and_duplicate_paths(self):
        path='flac/train/000001/music.flac'
        file={'rfilename':path,'size':1,'lfs':{'sha256':'1'*64,'size':1}}
        meta={'id':subset.HF_REPOSITORY,'sha':subset.REVISION,'siblings':[file],'downloads':42}
        self.assertEqual(subset.publisher_files(meta),{path:file})
        meta['downloads']=43
        self.assertEqual(subset.publisher_files(meta),{path:file})
        for bad in ({**meta,'id':'another/repository'},{**meta,'sha':'0'*40},
                    {**meta,'siblings':[file,file]},{**meta,'siblings':None},
                    {**meta,'siblings':[{'rfilename':path}, {'rfilename':path}]}):
            with self.assertRaises(ValueError):subset.publisher_files(bad)
    def test_frozen_candidate_exact_bytes_and_selected_hash(self):
        base=self.base()
        raw=(json.dumps(base,indent=2,allow_nan=False)+'\n').encode()
        digest=hashlib.sha256(raw).hexdigest()
        changed=copy.deepcopy(base);changed['scenes'][0]['files']['music']['sha256']='1'*64
        with mock.patch.object(subset,'FROZEN_CANDIDATE_SHA',digest):
            self.assertEqual(subset.verify_frozen_payload(base),digest)
            with self.assertRaisesRegex(ValueError,'historical frozen digest'):
                subset.verify_frozen_payload(changed)
            with tempfile.TemporaryDirectory() as td:
                p=pathlib.Path(td)/'manifest.json';p.write_bytes(raw)
                with mock.patch.object(subset,'build_plan',return_value=base):
                    args=SimpleNamespace(manifest=p,netflix_metadata=None,hf_metadata=None)
                    self.assertEqual(subset.bound_plan(args),base)
                    p.write_text(json.dumps(base))
                    with self.assertRaisesRegex(ValueError,'Manifest bytes differ'):
                        subset.bound_plan(args)
    def test_no_gate_from_asserted_pass(self):
        with tempfile.TemporaryDirectory() as td:
            gate=pathlib.Path(td)/'gate.json';gate.write_text('{"gate_pass":true}')
            with mock.patch.object(runner,'evaluate_gate',return_value=({'gate_pass':False,'checks':{'stereo':{'pass':False}}},{})):
                with self.assertRaisesRegex(ValueError,'no prototype training'):runner.require_gate(None,None,gate,None,None,None,None)
    def test_connected_recording_family_counts(self):
        links={"a":{"recording:a","near_duplicate:x"},"b":{"recording:b","near_duplicate:x","near_duplicate:y"},"c":{"recording:c","near_duplicate:y"},"d":{"recording:d","artist:shared"},"e":{"recording:e","artist:shared"}}
        canonical=runner.canonical_recording_families(links)
        self.assertEqual(canonical["a"],canonical["b"]);self.assertEqual(canonical["b"],canonical["c"])
        self.assertNotEqual(canonical["d"],canonical["e"])
        self.assertEqual(canonical,runner.canonical_recording_families(dict(reversed(list(links.items())))))
    def test_resume_exact_run_no_new_or_finished_trial(self):
        with tempfile.TemporaryDirectory() as td:
            work=pathlib.Path(td);output=work/"prototype-123";output.mkdir();(output/"run.json").write_text('{}')
            self.assertEqual(runner.run_paths(work,"prototype-123"),(work/"integrity-123.json",work/"gate-123.json",output))
            with self.assertRaisesRegex(ValueError,"Existing private prototype run"):runner.run_paths(work)
            with self.assertRaises(ValueError):runner.run_paths(work,"../prototype-123")
            (output/"result.json").write_text('{}')
            with self.assertRaisesRegex(ValueError,"frozen"):runner.run_paths(work,"prototype-123")
    def test_storage_reserve_and_200gb_budget(self):
        with tempfile.TemporaryDirectory() as td:
            folder=pathlib.Path(td);work=folder/"work";root=folder/"flac";work.mkdir();root.mkdir()
            manifest={"counts":{"test":33},"compressed_bytes":2798710864,"scenes":[{"split":"test","scene":f"{i:06d}"} for i in range(33)]}
            with mock.patch.object(runner.shutil,"disk_usage",return_value=SimpleNamespace(free=40_000_000_000)):
                self.assertEqual(runner.storage_preflight(work,root,None,manifest)["free_reserve_bytes"],25_000_000_000)
                with self.assertRaisesRegex(ValueError,"200 GB"):runner.storage_preflight(work,root,None,{**manifest,"compressed_bytes":199_000_000_000})
            with mock.patch.object(runner.shutil,"disk_usage",return_value=SimpleNamespace(free=20_000_000_000)):
                with self.assertRaisesRegex(ValueError,"free space"):runner.storage_preflight(work,root,None,manifest)
    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'local ffmpeg/ffprobe required')
    def test_local_silence_decode_and_hash(self):
        # Engineering smoke only: original generated silence, not DnR or learning evidence.
        with tempfile.TemporaryDirectory() as td:
            root=pathlib.Path(td);p=root/'train'/'000001';p.mkdir(parents=True)
            sample=subprocess.check_output(['ffmpeg','-v','error','-f','lavfi','-i','anullsrc=r=48000:cl=mono','-t','60','-c:a','flac','-sample_fmt','s32','-bits_per_raw_sample','24','-f','flac','-'])
            # FFmpeg streaming FLAC can lack final frame count: write seekable file and reread.
            q=p/'temporary.flac';subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','anullsrc=r=48000:cl=mono','-t','60','-c:a','flac','-sample_fmt','s32','-bits_per_raw_sample','24',str(q)],check=True);sample=q.read_bytes();q.unlink()
            files={}
            for stem in subset.STEMS:
                (p/(stem+'.flac')).write_bytes(sample);files[stem]={'path':f'flac/train/000001/{stem}.flac','bytes':len(sample),'sha256':hashlib.sha256(sample).hexdigest()}
            row={'split':'train','scene':'000001','files':files,'fg_events':[{'source_id':'control','start_sample':0,'end_sample':4800}],'speech_events':[],'music_events':[],'bg_events':[]}
            receipt=subset.verify_scene(root,row);self.assertEqual(receipt['max_mix_lsb24'],0);self.assertEqual(len(receipt['foreground_windows'][0]['simultaneous_20ms_rms_bins']),5)
            (p/'music.flac').write_bytes(sample+b'x')
            with self.assertRaisesRegex(ValueError,'digest/size'):subset.verify_scene(root,row)

if __name__=='__main__':unittest.main()
