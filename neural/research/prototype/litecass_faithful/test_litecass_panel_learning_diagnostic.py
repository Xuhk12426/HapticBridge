"""Generated numerical/identity fixture tests, no actual inference/audio/render."""
import copy,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
import litecass_panel_learning_diagnostic as d
from test_litecass_dev_renderer import fixture,pass_pcm

class LearningDiagnosticTests(unittest.TestCase):
    def test_amplitude_separation_and_spatial(self):
        f=np.random.default_rng(5).normal(size=(2,512)).astype(np.float32)*.01
        e=f*.1
        a=d.amplitude(e,f)['joint']
        self.assertAlmostEqual(a['signed_projection_gain'],.1,places=6)
        self.assertAlmostEqual(a['rms_ratio'],.1,places=6)
        self.assertLess(a['orthogonal_residual_ratio'],1e-14)
        self.assertLess(a['scale_dependent_sdr_db'],2)
        with patch.object(d.train,'metrics',side_effect=AssertionError('must use base metrics, not diagnostic hook')):
            s=d.spatial_acoustic(e,f,f)
        self.assertGreater(s['si_sdr'],s['sdr']+40)
        self.assertAlmostEqual(s['ild_absolute_error_db'],0,places=5)
        self.assertIsNotNone(s['clean_spatial']['itd_us'])
        z=d.amplitude(np.zeros((2,0)),np.zeros((2,0)))['joint']
        self.assertIsNone(z['energy_ratio'])
    def test_observed_actual_metric_and_ground_truth_support(self):
        x,t,f=fixture()
        # Reduce one quiet physical clean block below digital activation while
        # retaining it acoustically; numeric identity renderer only.
        t[2,:,d.original.SCORE_START:d.original.SCORE_START+240]=.00032
        x=t.sum(0,dtype=np.float32);f=t[2].copy();f[:,d.original.SCORE_START+240:d.original.SCORE_START+480]=0
        with tempfile.TemporaryDirectory() as folder,patch.object(d.original.original_renderer.subprocess,'run',side_effect=pass_pcm):
            row,clean,candidate=d.observed_renderer(x,t,f,('dll','profile','dotnet'),Path(folder),0)
            _,wt,_=d.original.fixed_window(x,t,f)
            ctrl=d.clean_support(wt,clean,row['renderer'])
            pred=d.candidate_support(wt,clean,candidate,row)
            self.assertEqual(ctrl['physical_clean_identity_retained_blocks'],row['renderer']['clean_threshold_active_blocks'])
            self.assertEqual(pred['acoustic_physical_clean_active_missed'],1)
            self.assertEqual(pred['acoustic_quiet_clean_active_missed'],1)
            bad=clean.copy();bad[0,0]+=1000
            with self.assertRaises(ValueError):d.clean_support(wt,bad,row['renderer'])
    def test_reconstructed_history_verification_and_scope(self):
        d.authorize_arm('initialization',0,d.CPU[660])
        with self.assertRaises(ValueError):d.authorize_arm('initialization',0,d.CPU[1320])
        with self.assertRaises(ValueError):d.authorize_arm('gpu',1650,'a'*64)
        d.authorize_arm('gpu',1800,'f30926d8e515c323951a4e9762d58ce8e3b430a8fa6d5a09b690a460d8ec1a70')
        with self.assertRaises(ValueError):d.authorize_arm('gpu',1800,d.GPU[1700])
        r={'segments':132,'scenes':12,'waveform_loss':.1,'role_metrics':{'x':[1.]},'scene_macro_role_metrics':{'x':[1.]},'role_metric_support':{'x':[132.]},'itd_undefined_including_silent':[0.],'speech_perceptual':{'status':'computed','score':{'pesq':1.2},'scored_channels':{'pesq':260},'silent_reference_channels':4,'pesq_unavailable_channels':0,'stoi_unavailable_channels':0}}
        changed=copy.deepcopy(r);changed['speech_perceptual']['score']['pesq']=1.25
        v=d.compare_original_acoustic(changed,r)
        self.assertTrue(v['original_acoustic_and_support_verified']);self.assertFalse(v['original_speech_scores_match'])
        changed['waveform_loss']=.11
        self.assertFalse(d.compare_original_acoustic(changed,r)['original_acoustic_and_support_verified'])
if __name__=='__main__':unittest.main()
