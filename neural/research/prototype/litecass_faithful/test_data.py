"""Engineering fixtures only; no music creation, DnR waveform or learning."""
import hashlib
import io
import json
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import numpy as np
import torch
import data as d


class VersionedPanelTests(unittest.TestCase):
    def test_v1_and_unapproved_fail_before_metadata_access(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"candidate.json";p.write_text("{}")
            with patch.object(d,'sha',return_value=d.CANDIDATE_SHA),patch.object(d,'existing_tools',return_value=(None,None)):
                with self.assertRaisesRegex(ValueError,"narrator leakage"):
                    d.bound_manifest(p,None,None)
            with patch.object(d,'existing_tools',return_value=(None,None)):
                with self.assertRaisesRegex(ValueError,"Unapproved candidate"):
                    d.bound_manifest(p,None,None)
    def test_exact_v2_rejects_wrong_proof_before_manifest_parse(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"candidate.json";p.write_text("{}")
            proof=Path(t)/d.V2_PROOF_NAME;proof.write_text("{}")
            with patch.object(d,'sha',side_effect=[d.V2_CANDIDATE_SHA,'not pinned']),patch.object(d,'existing_tools',return_value=(None,None)):
                with self.assertRaisesRegex(ValueError,"proof digest"):
                    d.bound_manifest(p,None,None)


class PrivateScopeReviewTests(unittest.TestCase):
    def test_exact_private_review_preserves_conditional_hold(self):
        here=Path(__file__).resolve().parent
        p=here/'DNR_105_V2_PRIVATE_RESEARCH_RIGHTS_REVIEW_V2.private.json'
        manifest=here/'DNR_105_PROSPECTIVE_V2.private.json'
        proof=here/d.PRIVATE_RIGHTS_V2_VALIDATION_NAME
        if not all(f.exists() for f in (p,manifest,proof)):self.skipTest('Private exact metadata artifacts not checked into Git')
        with self.assertRaisesRegex(ValueError,'fsd:366419'):
            d.scoped_private_review(p,json.loads(manifest.read_bytes()),json.loads(p.read_bytes()))
    def test_unapproved_private_review_rejected_before_proof(self):
        with tempfile.TemporaryDirectory() as t:
            f=Path(t)/'unapproved.json';f.write_text('{}')
            with self.assertRaisesRegex(ValueError,'independent approval'):
                d.scoped_private_review(f,{}, {})


class SpatialTests(unittest.TestCase):
    def test_constant_power_and_mirror(self):
        x=np.array([.2,-.3,.6],np.float32)
        a=d.spatialize_mono(x,d.Spatial(-.4,0,1,1.))
        b=d.spatialize_mono(x,d.Spatial(.4,0,0,1.))
        np.testing.assert_allclose(a[::-1],b,atol=4e-8)
        np.testing.assert_allclose(np.sum(a*a,axis=0),x*x,atol=4e-8)
        c=d.spatialize_mono(x,d.Spatial(0,0,1,1.))
        np.testing.assert_array_equal(c[0],c[1])

    def test_haas_delay_exact_no_wrap(self):
        x=np.zeros(16,np.float32);x[1]=.4;x[-1]=.2
        y=d.spatialize_mono(x,d.Spatial(0,3,1,1.))
        self.assertEqual(np.argmax(y[0]),1)
        self.assertEqual(np.argmax(y[1]),4)
        self.assertEqual(np.count_nonzero(y[1]),1)
        np.testing.assert_array_equal(y[1,:3],0)
        self.assertEqual(y.shape,(2,len(x)))

    def test_mid_preserved_width_scales_side(self):
        x=np.array([.2,-.3,.6],np.float32)
        a=d.spatialize_mono(x,d.Spatial(.4,0,1,1.))
        b=d.spatialize_mono(x,d.Spatial(.4,0,1,1.6))
        np.testing.assert_allclose(a.sum(axis=0),b.sum(axis=0),atol=6e-8)
        np.testing.assert_allclose((a[0]-a[1])*1.6,b[0]-b[1],atol=6e-8)

    def test_exact_sum_and_shared_mastering(self):
        mono=np.array([[.7,-.4,0.,.2],[.7,.5,0.,-.5],[-.2,.1,.2,.9]],np.float32)
        params=(d.Spatial(-.25,0,1,1.),d.Spatial(.3,0,0,1.3),d.Spatial(.6,1,0,1.))
        mix,stems,r=d.make_stereo(mono,params)
        raw=np.stack([d.spatialize_mono(x,p) for x,p in zip(mono,params)])
        self.assertLessEqual(float(np.max(np.abs(mix))),1.)
        self.assertLessEqual(float(np.max(np.abs(stems))),1.)
        np.testing.assert_array_equal(mix,stems.sum(axis=0,dtype=np.float32))
        np.testing.assert_allclose(stems,raw*r['shared_gain'],atol=2e-7)
        # Cancellation case: even if mixture peak vanishes, targets stay within range.
        mono=np.array([[.8,-.6],[ -.8,.6],[0.,0.]],np.float32)
        params=(d.Spatial(0,0,0,1.),)*3
        mix,stems,r=d.make_stereo(mono,params)
        np.testing.assert_array_equal(mix,np.zeros_like(mix));self.assertLessEqual(float(np.max(np.abs(stems))),1)
        np.testing.assert_allclose(stems[0],-stems[1],atol=1e-7)

    def test_silence_finite_no_activation(self):
        m,s,r=d.make_stereo(np.zeros((3,9),np.float32),(d.Spatial(0,1,0,1.),)*3)
        np.testing.assert_array_equal(m,np.zeros_like(m));np.testing.assert_array_equal(s,np.zeros_like(s));self.assertEqual(r['shared_gain'],1.)

    def test_role_seed_and_partition(self):
        a=d.spatial_params('train','000001',0);b=d.spatial_params('train','000001',0)
        self.assertEqual(a,b);self.assertNotEqual(a,d.spatial_params('train','000001',1))
        self.assertEqual(d.spatial_params('val','000001',0),d.spatial_params('val','000001',999))
        self.assertNotEqual(d.spatial_params('val','000001',0),d.spatial_params('test','000001',0))
        self.assertLessEqual(abs(a[0].pan),.15);self.assertTrue(1.2<=a[1].width<=1.6)
        self.assertGreaterEqual(a[2].pan,-1);self.assertLessEqual(a[2].pan,1)

    def test_segment_exact_centered_geometry(self):
        starts=d.segment_starts('train','000001',1)
        self.assertEqual(len(starts),11)
        self.assertTrue(all(b-a==d.SEGMENT_SAMPLES for a,b in zip(starts,starts[1:])))
        self.assertGreaterEqual(starts[0],0);self.assertLessEqual(starts[-1]+d.SEGMENT_SAMPLES,d.SCENE_SAMPLES)
        self.assertNotEqual(starts,d.segment_starts('train','000001',2))
        self.assertEqual(d.segment_starts('val','000001',0),d.segment_starts('val','000001',9))
        q=torch.zeros((2,d.SEGMENT_SAMPLES))
        X=torch.stft(q,n_fft=d.FFT,hop_length=d.HOP,win_length=d.FFT,window=torch.hann_window(d.FFT),center=True,return_complex=True)
        self.assertEqual(tuple(X.shape),(2,1025,512))


class GateTests(unittest.TestCase):
    def test_fail_before_decoder_and_test_unlock(self):
        with patch.object(d,'gate_status',return_value=({'gate_pass':False,'checks':{'all_315_role_stems_verified':False}},{})), patch.object(d,'decode_scene') as decode:
            with self.assertRaisesRegex(ValueError,'NO-GO'):
                d.PaperDNrDataset('x','x','x','x',None)
            with self.assertRaisesRegex(ValueError,'sealed'):
                d.PaperDNrDataset('x','x','x','x',None,split='test')
            decode.assert_not_called()

    def test_dataset_shapes_and_held_epoch(self):
        status={'gate_pass':True,'ready':True,'all_splits_verified':True,'candidate_sha256':'a','candidate_version':'prospective-v2','independent_proof_sha256':'p','netflix_metadata_sha256':'b','hf_metadata_sha256':'c','review_evidence_sha256':'d','split_counts':{},'checks':{},'role_required_files':0,'role_verified_files':0,'rows':[]}
        scene={'split':'val','scene':'000002'}
        mono=np.zeros((3,d.SCENE_SAMPLES),np.float32)
        mono[2,:1000]=.1
        with patch.object(d,'gate_status',return_value=(status,{'scenes':[scene]})), patch.object(d,'decode_scene',return_value=(mono,{})) as decode:
            ds=d.PaperDNrDataset('x','x','x','x',None,split='val')
            self.assertEqual(len(ds),11)
            mix,stem=ds[0]
            self.assertEqual(tuple(mix.shape),(2,d.SEGMENT_SAMPLES));self.assertEqual(tuple(stem.shape),(3,2,d.SEGMENT_SAMPLES))
            self.assertEqual(mix.dtype,torch.float32);self.assertTrue(torch.equal(mix,stem.sum(dim=0)))
            ds.set_epoch(4);self.assertEqual(ds.epoch,0)
            ds[1];self.assertEqual(decode.call_count,1)
            self.assertTrue(ds.gate_receipt['all_splits_verified'])
            self.assertEqual(ds.gate_receipt['role_files_sha256'],hashlib.sha256(b'[]').hexdigest())

    def test_import_exact_and_reject_wrong_or_paths(self):
        payload=b'fixture-no-audio'; path='flac/train/000001/speech.flac'
        record={'path':path,'bytes':len(payload),'sha256':hashlib.sha256(payload).hexdigest()}
        manifest={'scenes':[{'split':'train','scene':'000001','files':{'speech':record}}]}
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)/'local/flac'; arc=Path(folder)/'one.zip'
            with zipfile.ZipFile(arc,'w') as z:z.writestr(path,payload)
            self.assertEqual(d.import_authorized_archive(arc,root,manifest,split='train'),[path])
            self.assertEqual((root/'train/000001/speech.flac').read_bytes(),payload)
            # Existing exact bytes may be reused, never replaced.
            self.assertEqual(d.import_authorized_archive(arc,root,manifest,split='train'),[path])
            with self.assertRaises(ValueError):d.import_authorized_archive(arc,root,manifest,split='test')
            with zipfile.ZipFile(arc,'w') as z:z.writestr(path,b'wrong' + b'x'*(len(payload)-5))
            with self.assertRaisesRegex(ValueError,'hash'):d.import_authorized_archive(arc,root,manifest,split='train')
            self.assertEqual((root/'train/000001/speech.flac').read_bytes(),payload)
            with zipfile.ZipFile(arc,'w') as z:z.writestr('../escape',payload)
            with self.assertRaisesRegex(ValueError,'Unexpected'):d.import_authorized_archive(arc,root,manifest,split='train')
            self.assertFalse((Path(folder)/'escape').exists())

    def test_tar_symlink_rejected(self):
        path='flac/train/000001/speech.flac';manifest={'scenes':[{'split':'train','scene':'000001','files':{'speech':{'path':path,'bytes':0,'sha256':hashlib.sha256(b'').hexdigest()}}}]}
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)/'flac';arc=Path(folder)/'bad.tar'
            with tarfile.open(arc,'w') as t:
                m=tarfile.TarInfo(path);m.type=tarfile.SYMTYPE;m.linkname='/etc/passwd';t.addfile(m)
            with self.assertRaisesRegex(ValueError,'Nonregular'):d.import_authorized_archive(arc,root,manifest,split='train')


    def test_bounded_lru_and_epoch_invalidation(self):
        status={'gate_pass':True,'ready':True,'all_splits_verified':True,'candidate_sha256':'a','candidate_version':'prospective-v2','independent_proof_sha256':'p','netflix_metadata_sha256':'b','hf_metadata_sha256':'c','review_evidence_sha256':'d','split_counts':{},'checks':{},'role_required_files':0,'role_verified_files':0,'rows':[]}
        scenes=[{'split':'train','scene':x} for x in ('000001','000002')]
        mono=np.zeros((3,8),np.float32)
        mix=np.zeros((2,8),np.float32);stems=np.zeros((3,2,8),np.float32)
        size=mix.nbytes+stems.nbytes
        with patch.object(d,'gate_status',return_value=(status,{'scenes':scenes})), patch.object(d,'decode_scene',return_value=(mono,{})) as dec, patch.object(d,'make_stereo',return_value=(mix,stems,{})), patch.object(d,'segment_starts',return_value=(0,4)), patch.object(d,'SCENE_SAMPLES',8), patch.object(d,'SEGMENTS_PER_SCENE',2), patch.object(d,'SEGMENT_SAMPLES',4):
            ds=d.PaperDNrDataset('x','x','x','x',None,scene_cache_bytes=size)
            ds[0];ds[1]
            self.assertEqual(ds.scene_cache_stats['hits'],1)
            self.assertEqual(ds.scene_cache_stats['misses'],1)
            self.assertEqual(ds.scene_cache_stats['current_bytes'],size)
            ds[2];ds[0]
            self.assertEqual(dec.call_count,3)
            self.assertEqual(ds.scene_cache_stats['evictions'],2)
            self.assertEqual(ds.scene_cache_stats['current_bytes'],size)
            ds.set_epoch(1);self.assertEqual(ds.scene_cache_stats['current_bytes'],0)
            ds[0]
            self.assertEqual(ds.scene_cache_stats['cached_scenes'],1)
            self.assertLessEqual(ds.scene_cache_stats['peak_bytes'],size)
            off=d.PaperDNrDataset('x','x','x','x',None,scene_cache_bytes=size-1)
            off[0];off[1]
            self.assertEqual(off.scene_cache_stats['hits'],0);self.assertEqual(off.scene_cache_stats['current_bytes'],0)

    def test_pcm24_decode_and_optional_additive_validation(self):
        import soundfile as sf
        n=64
        # Arithmetic impulse vectors are engineering fixtures, not music/audio training.
        speech=np.zeros(n,np.int32);speech[11]=1023
        music=np.zeros(n,np.int32);music[5]=-384
        fg=np.zeros(n,np.int32);fg[9]=482
        bg=np.zeros(n,np.int32);bg[9]=-31
        roles={'speech':speech,'music':music,'sfx':fg+bg}
        with tempfile.TemporaryDirectory() as folder, patch.object(d,'SCENE_SAMPLES',n):
            root=Path(folder)/'flac'; q=root/'train/000001';q.mkdir(parents=True)
            scene={'split':'train','scene':'000001','files':{}}
            def write(stem, pcm):
                p=q/(stem+'.flac'); sf.write(p,(pcm<<8),d.RATE,format='FLAC',subtype='PCM_24')
                scene['files'][stem]={'path':'flac/train/000001/'+stem+'.flac','bytes':p.stat().st_size,'sha256':d.sha(p)}
            for stem,pcm in roles.items():write(stem,pcm)
            for stem in ('mixture','sfx_fg','sfx_bg'):
                scene['files'][stem]={'path':'flac/train/000001/'+stem+'.flac','bytes':1,'sha256':'x'}
            a,info=d.decode_scene(root,scene)
            np.testing.assert_array_equal(a,np.stack([roles[x] for x in d.ROLES]).astype(np.float32)/(1<<23))
            self.assertFalse(info['original_mix_audited']);self.assertFalse(info['fg_bg_audited'])
            write('mixture',sum(roles.values()));write('sfx_fg',fg);write('sfx_bg',bg)
            _,info=d.decode_scene(root,scene)
            self.assertTrue(info['original_mix_audited']);self.assertTrue(info['fg_bg_audited'])
            write('mixture',sum(roles.values())+3)
            with self.assertRaisesRegex(ValueError,'2 PCM24 LSB'):d.decode_scene(root,scene)
            write('mixture',sum(roles.values()));write('sfx_fg',fg+2)
            with self.assertRaisesRegex(ValueError,r'FG\+BG'):d.decode_scene(root,scene)

    def test_archive_metadata_preflight_before_write(self):
        payload=b'fixture';path='flac/train/000001/speech.flac'
        manifest={'scenes':[{'split':'train','scene':'000001','files':{'speech':{'path':path,'bytes':len(payload),'sha256':hashlib.sha256(payload).hexdigest()}}}]}
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)/'flac';arc=Path(folder)/'bad.zip'
            with zipfile.ZipFile(arc,'w') as z:z.writestr(path,payload);z.writestr('unexpected',b'x')
            with self.assertRaises(ValueError):d.import_authorized_archive(arc,root,manifest,split='train')
            self.assertFalse((root/'train/000001/speech.flac').exists())

if __name__=='__main__':
    unittest.main()
