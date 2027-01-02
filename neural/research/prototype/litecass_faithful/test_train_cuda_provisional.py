"""Focused protocol tests, no real data, optimizer, or CUDA."""
import copy,json,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import train_cuda_provisional as p
import torch

KEYS=('sdr','si_sdr','si_sdr_i','ild_absolute_error_db','itd_absolute_error_us','icc_absolute_error')
class ProvisionalTests(unittest.TestCase):
    def metrics(self):
        q={'status':'computed','score':{'pesq':1.5,'stoi':.75},'scored_channels':{'pesq':22,'stoi':22},'silent_reference_channels':0,'pesq_unavailable_channels':0,'stoi_unavailable_channels':0}
        role={k:[1.,1.,1.] for k in KEYS};support={k:[11.,11.,11.] for k in KEYS}
        scene={'scene':'A','segments':11,'waveform_loss':.1,'role_metrics':copy.deepcopy(role),'role_metric_support':copy.deepcopy(support),'speech_perceptual':copy.deepcopy(q)}
        metrics={'segments':11,'scenes':1,'waveform_loss':.1,'role_metrics':role,'scene_macro_role_metrics':copy.deepcopy(role),'role_metric_support':support,'itd_undefined_including_silent':[0.,0.,0.],'speech_perceptual':q,'seconds':1.}
        return metrics,[scene]
    def test_improvement_not_regression_and_failed_equivalence_remains(self):
        cpu,sc=self.metrics();gpu=copy.deepcopy(cpu);gs=copy.deepcopy(sc)
        gpu['speech_perceptual']['score']['pesq']+=.04;gpu['role_metrics']['sdr'][0]+=.2;gpu['waveform_loss']-=.01
        r=p.one_sided_comparison(cpu,gpu,sc,gs)
        self.assertTrue(r['one_sided_useful_quality_pass']);self.assertFalse(r['original_two_sided_comparison']['pass']);self.assertFalse(r['canonical_adoption_authorized']);self.assertFalse(r['original_equivalence_gates_reclassified'])
        gpu['role_metrics']['itd_absolute_error_us'][2]+=21
        self.assertFalse(p.one_sided_comparison(cpu,gpu,sc,gs)['one_sided_useful_quality_pass'])
        gpu['role_metrics']['itd_absolute_error_us'][2]-=21;gpu['speech_perceptual']['score']['pesq']=1.48
        self.assertFalse(p.one_sided_comparison(cpu,gpu,sc,gs)['one_sided_useful_quality_pass'])
    def test_per_scene_support_exact(self):
        cpu,sc=self.metrics();gpu=copy.deepcopy(cpu);gs=copy.deepcopy(sc);gs[0]['role_metric_support']['sdr'][0]-=1
        r=p.one_sided_comparison(cpu,gpu,sc,gs)
        self.assertFalse(r['checks']['per_scene_support_exact']);self.assertFalse(r['one_sided_useful_quality_pass'])
    def test_authorization_exact_scope_hash(self):
        a={**p.PROTOCOL,'source_checkpoint_sha256':'a'*64,'cloud_first_batch_receipt_sha256':'b'*64,'cloud_first_batch_npz_sha256':'c'*64,'user_approved_provisional_only':True}
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'authorization.json'
            def verify(v):
                path.write_text(json.dumps(v));return p.authorization(SimpleNamespace(authorization=path,authorization_sha256=p.sha(path)))
            self.assertEqual(verify(a),a)
            for k,v in [('stop_cursor',1321),('canonical_adoption_authorized',True),('matched_cpu_control_required',False),('original_strict_gate_reclassified',True)]:
                b=copy.deepcopy(a);b[k]=v
                with self.assertRaises(ValueError):verify(b)
    def test_exact_remaining_updates_only(self):
        args=SimpleNamespace(output=Path('/tmp/provisional'),resume_sha256='a'*64,authorization_sha256='b'*64,max_additional_updates=120)
        with patch.object(p,'read_checkpoint',return_value={'cursor':1200,'pending_validation':False}),patch.object(p,'check_provisional'),patch.object(p,'require_finite_state'),patch.object(p.remote,'continue_run') as run:
            p.continue_provisional(args,{})
            run.assert_called_once_with(args)
            args.max_additional_updates=121
            with self.assertRaises(ValueError):p.continue_provisional(args,{})
            run.assert_called_once()
        with patch.object(p,'read_checkpoint',return_value={'cursor':1320,'pending_validation':False}),patch.object(p,'check_provisional'),patch.object(p,'require_finite_state'),patch.object(p.remote,'continue_run') as run:
            with self.assertRaises(ValueError):p.continue_provisional(args,{})
            run.assert_not_called()
    def test_finite_model_bn_and_adam_guard(self):
        state={'model':{'linear.weight':torch.ones(2),'bn.running_mean':torch.zeros(2),'bn.num_batches_tracked':torch.tensor(3)},'optimizer':{'state':{0:{'step':torch.tensor(1200.),'exp_avg':torch.ones(2),'exp_avg_sq':torch.ones(2)}}}}
        self.assertTrue(p.require_finite_state(state))
        for section,key in (('model','linear.weight'),('model','bn.running_mean'),('optimizer','exp_avg'),('optimizer','exp_avg_sq'),('optimizer','step')):
            bad=copy.deepcopy(state)
            if section=='model':bad['model'][key].fill_(float('nan'))
            else:bad['optimizer']['state'][0][key].fill_(float('inf'))
            with self.assertRaises(ValueError):p.require_finite_state(bad)
    def test_bounded_checkpoint_guard_before_original_write_and_restored(self):
        args=SimpleNamespace(output=Path('/tmp/provisional'),resume_sha256='a'*64,authorization_sha256='b'*64,max_additional_updates=120)
        old={'cursor':1200,'pending_validation':False,'model':{'bn.running_mean':torch.zeros(1)},'optimizer':{'state':{0:{'step':torch.tensor(1200.),'exp_avg':torch.ones(1),'exp_avg_sq':torch.ones(1)}}}}
        original=p.remote.check_remote_state
        def simulated_continue(_):
            bad=copy.deepcopy(old);bad['model']['bn.running_mean'].fill_(float('nan'));p.remote.check_remote_state(bad)
            self.fail('nonfinite checkpoint should stop before original check/write')
        with patch.object(p,'read_checkpoint',return_value=old),patch.object(p,'check_provisional'),patch.object(p.remote,'continue_run',side_effect=simulated_continue):
            with self.assertRaises(ValueError):p.continue_provisional(args,{})
        self.assertIs(p.remote.check_remote_state,original)
if __name__=='__main__':unittest.main()
