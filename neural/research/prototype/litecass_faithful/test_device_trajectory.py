"""Tiny model-free/synthetic protocol tests only; no real data/CUDA training."""
import copy,unittest
from unittest.mock import patch
import torch
from device_trajectory import trajectory_step_checks,cumulative_comparison
from device_trajectory_dev import compare_dev,validate_with_scene_capture
from model import Estimates
import train as original

class TrajectoryTests(unittest.TestCase):
    def test_previous_strict_failure_is_not_reclassified(self):
        cmp={'rel_l2':0.,'absmax':0.,'cosine':1.,'cpu_norm':1.,'gpu_norm':1.};roles=('speech','music','sfx','non_speech');stages=('all','stage1','stage2');lv={'cpu':.1,'gpu':.1,'absolute_error':0.,'limit':.0001}
        r={'pass':False,'checks':{k:True for k in ('outputs','losses','moments','bn_counters_and_adam_step','bn_running_buffers')},'outputs':{k:dict(cmp) for k in roles},'losses':{k:lv for k in (*roles,'joint')},'gradients':{k:{**cmp,'rel_l2':.006,'cosine':.99998} for k in stages},'parameter_updates':{k:{**cmp,'rel_l2':.006,'absmax':.0001} for k in stages},'moments':{k:dict(cmp) for k in ('exp_avg','exp_avg_sq')},'batchnorm_running_buffers':cmp};r['checks'].update({'gradients':False,'updates':False})
        self.assertTrue(all(trajectory_step_checks(r).values()));self.assertFalse(r['pass']);r['gradients']['stage1']['cosine']=.99;self.assertFalse(trajectory_step_checks(r)['gradient_cosine_all_and_stages'])
    def test_cumulative_relative_gate(self):
        old={'stage1.w':torch.zeros(2),'stage2.w':torch.zeros(2)};a={k:torch.ones(2) for k in old};b={k:v.clone() for k,v in a.items()};self.assertTrue(cumulative_comparison(old,a,b,list(old))['pass']);b['stage2.w']+=.1;self.assertFalse(cumulative_comparison(old,a,b,list(old))['pass'])
    def test_same_original_validation_with_per_scene_capture(self):
        class D(torch.utils.data.Dataset):
            scenes=[{'scene':'a'},{'scene':'b'}]
            def __len__(self):return 6
            def __getitem__(self,i):
                stem=torch.arange(1,97,dtype=torch.float32).reshape(3,2,16)*.001*(i+1);return stem.sum(0),stem
        class M(torch.nn.Module):
            def forward(self,x):return Estimates(x*.2,x*.3,x*.5,x*.8)
        def speech(a,b,backend):
            n=a.shape[0]*2;return {'pesq':[1.5]*n,'stoi':[.75]*n,'silent_reference_channels':0,'pesq_unavailable_channels':0,'stoi_unavailable_channels':0}
        with patch.object(original,'verify_batch',lambda *x:None),patch.object(original,'speech_scores',speech):
            full=original.validate(M(),D(),2,True);captured,scenes=validate_with_scene_capture(M(),D(),2,True)
        full.pop('seconds');captured.pop('seconds');self.assertEqual(full,captured);self.assertEqual([s['segments'] for s in scenes],[3,3]);self.assertEqual([s['speech_perceptual']['scored_channels']['pesq'] for s in scenes],[6,6]);self.assertEqual(sum(s['segments'] for s in scenes),captured['segments'])
        self.assertTrue(compare_dev(captured,captured,scenes,scenes)['pass']);bad=copy.deepcopy(captured);bad['role_metrics']['sdr'][0]+=.2;self.assertFalse(compare_dev(captured,bad,scenes,scenes)['pass']);bad=copy.deepcopy(scenes);bad[0]['speech_perceptual']['scored_channels']['pesq']-=1;self.assertFalse(compare_dev(captured,captured,scenes,bad)['pass'])
if __name__=='__main__':unittest.main()
