"""Plan, actual WOLA/PCM derivative and optimizer mechanics, no training corpus."""
import copy
from pathlib import Path
import random
import tempfile
import unittest
from types import SimpleNamespace

import torch
from subband import Head
from n1_gain_renderer_diagnostic import verify_completed_lineage
from train_n1_gain_diversity import analysis, build_plan, digest, train_update
from train_n1_waveform_fork import (PCM_MAX,PCM_MIN,SPAN,CONTEXT,SCORE,
    approved_weights,calibration_summary,check_optimizer,extend_exact_plan,
    fork_payload,loss_terms,restore_fork,update_fork,waveform_pcm_terms,verify_evaluated,snapshot_path,fork_source_sha256)


class PlanTests(unittest.TestCase):
    def test_original_plan_prefix_and_global_continuation(self):
        selected={(s,r):[{'id':f'{s}-{r}-{i}','family':f'{s}-{r}-{i}'}
                         for i in range(1 if r=='mx' else 3)]
                  for s in ('train','val') for r in ('dx','fx','mx')}
        old=build_plan(selected,8,17)
        fork=extend_exact_plan(selected,old,17,8,4)
        self.assertEqual([v['step'] for v in fork['updates']],[1,2,3,4])
        self.assertEqual([v['global_step'] for v in fork['updates']],[9,10,11,12])
        self.assertEqual(fork['diagnostics'],old['diagnostics'])
        bad=copy.deepcopy(old);bad['updates'][0]['batch'][0]['gain_db']=-99
        with self.assertRaises(ValueError):extend_exact_plan(selected,bad,17,8,4)

    def test_evaluated_snapshot_exact_recovery_and_tamper_guard(self):
        with tempfile.TemporaryDirectory() as d:
            out=Path(d);data=b'fixture exact milestone bytes'
            (out/'current.pt').write_bytes(data);sha=digest(data)
            self.assertEqual(verify_evaluated(out,80,sha),{'80':sha})
            self.assertEqual(snapshot_path(out,80).read_bytes(),data)
            snapshot_path(out,80).write_bytes(b'tampered')
            with self.assertRaises(ValueError):verify_evaluated(out,100,'unrelated')

    def test_strict_renderer_fork_identity_and_completed_global_step(self):
        sha='a'*64
        run={'schema':'HB-N1-WAVEFORM-PCM-FORK-1','arm':'waveform-pcm',
             'fork_source_sha256':fork_source_sha256(),'parent_global_step':400,'updates':160}
        evaluations=[{'step':80,'global_step':480,'evaluations':{'fixture':1}},
                     {'step':160,'global_step':560,'evaluations':{'fixture':2}}]
        result={'config':run,'checkpoint_sha256':sha,
                'evaluated_checkpoint_sha256':{'80':'b'*64,'160':sha},
                'interim':evaluations[:-1],'final':evaluations[-1]['evaluations']}
        state={'config':run,'cursor':160,'global_step':560,'evaluations':evaluations}
        self.assertTrue(verify_completed_lineage(run,result,state,sha))
        for identity in ('missing','forged'):
            bad=dict(run)
            if identity=='missing':bad.pop('fork_source_sha256')
            else:bad['fork_source_sha256']='c'*64
            with self.assertRaises(ValueError):
                verify_completed_lineage(bad,dict(result,config=bad),dict(state,config=bad),sha)
        for bad in (dict(state,global_step=559),dict(state,cursor=159)):
            with self.assertRaises(ValueError):verify_completed_lineage(run,result,bad,sha)
        with self.assertRaises(ValueError):
            verify_completed_lineage(run,dict(result,final={'forged':1}),state,sha)
        legacy={'schema':'HB-N1-GAIN-DIAGNOSTIC-1','arm':'native','updates':400}
        legacy_result={'config':legacy,'checkpoint_sha256':sha}
        self.assertFalse(verify_completed_lineage(legacy,legacy_result,{'config':legacy,'cursor':400},sha))
        with self.assertRaises(ValueError):
            verify_completed_lineage(legacy,legacy_result,{'config':legacy,'cursor':399},sha)

    def test_probe_weight_adjustment_gate(self):
        records=[{'terms':{'spectral':{'gradient_l2':1.,'loss':.1},
                           'waveform':{'gradient_l2':100.,'loss':.1},
                           'pcm':{'gradient_l2':0.,'loss':0.}}}]
        calibration={'summary':calibration_summary(records),'records':records}
        self.assertEqual(calibration['summary']['flags'],
                         {'waveform':'over10x','pcm':'effectively_zero'})
        with self.assertRaises(ValueError):
            approved_weights(calibration,SimpleNamespace(waveform_weight=1.,pcm_weight=20.,weight_decision='test'))
        chosen=approved_weights(calibration,SimpleNamespace(waveform_weight=.05,pcm_weight=20.,
            weight_decision='train-only gradient scale reduced; inactive safety applies on later excursions'))
        self.assertEqual(chosen['weighted_probe_ratios'],{'waveform':5.,'pcm':0.})


class NumericalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):torch.set_num_threads(1)

    def test_true_input_energy_quiet_and_zero(self):
        labels=[True,False]
        x=torch.full((2,2,SPAN),1e-5)
        pred=torch.zeros_like(x,requires_grad=True)
        waveform,pcm=waveform_pcm_terms(pred,x,labels)
        self.assertAlmostEqual(float(waveform.detach()),.5,places=6)
        self.assertEqual(float(pcm.detach()),0.)
        zero=torch.zeros_like(x)
        w,p=waveform_pcm_terms(zero,zero,labels)
        self.assertEqual(float(w),0.)
        self.assertEqual(float(p),0.)

    def test_absolute_pcm_peak_gradient_sign_and_routed_prefix(self):
        x=torch.zeros(2,2,SPAN);residual=torch.zeros_like(x)
        residual[0,0,0]=PCM_MAX+.1
        residual[1,1,1]=PCM_MIN-.1
        residual[0,1,CONTEXT+SCORE]=2. # suffix not routed
        residual.requires_grad_()
        _,safety=waveform_pcm_terms(residual,x,[True,False]);safety.backward()
        self.assertGreater(float(residual.grad[0,0,0]),0.)
        self.assertLess(float(residual.grad[1,1,1]),0.)
        self.assertEqual(float(residual.grad[0,1,CONTEXT+SCORE]),0.)
        self.assertGreater(float(safety.detach()),.01)

    def test_actual_shared_wola_wave_and_pcm_gradients(self):
        # Nonmusical numerical constant, deliberately signed-negative mask
        # reproducing an amplified residual crossing both rails.
        head=Head(4,1,phase=True,signed=True,frequency_layout='ordered')
        with torch.no_grad():
            head.out.weight.zero_();head.out.bias.zero_()
            head.out.bias[:2].fill_(-10.);head.out.bias[2:4].fill_(-2.)
        wave=torch.full((2,2,SPAN),.9);wave[:,1].mul_(-1.)
        z=torch.cat([analysis(a.numpy()) for a in wave],0)
        spec,waveform,safety=loss_terms(head,z,wave,[True,False])
        self.assertGreater(float(safety.detach()),0.)
        self.assertGreater(float(waveform.detach()),0.)
        gw=torch.autograd.grad(waveform,head.out.bias,retain_graph=True)[0]
        gp=torch.autograd.grad(safety,head.out.bias)[0]
        self.assertTrue(bool(torch.isfinite(gw).all() and torch.isfinite(gp).all()))
        self.assertGreater(float(gw.norm()),0.);self.assertGreater(float(gp.norm()),0.)

    def test_control_objective_and_exact_global_step_resume(self):
        torch.manual_seed(72);random.seed(72)
        head=Head(4,1,phase=True,signed=True,frequency_layout='ordered')
        opt=torch.optim.Adam(head.parameters(),lr=.001)
        wave=torch.randn(4,2,SPAN)*.01;z=torch.cat([analysis(a.numpy()) for a in wave],0)
        labels=[True,False,True,False]
        train_update(head,opt,z,labels)
        # One numerical update only; fixture step to test lineage guards.
        for state in opt.state.values():state['step'].fill_(400)
        other=copy.deepcopy(head);other_opt=torch.optim.Adam(other.parameters(),lr=.001)
        other_opt.load_state_dict(copy.deepcopy(opt.state_dict()))
        config={'parent_global_step':400,'updates':2,'evaluated_local_steps':[2]}
        weights={'waveform':1.,'pcm':20.}
        old_loss,_=train_update(head,opt,z,labels)
        new_loss,_=update_fork(other,other_opt,z,wave,labels,'control',weights)
        self.assertEqual(old_loss,new_loss['total'])
        for a,b in zip(head.parameters(),other.parameters()):torch.testing.assert_close(a,b,atol=0,rtol=0)
        check_optimizer(other,other_opt,401)
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'current.pt'
            torch.save(fork_payload(other,other_opt,config,1,[{'step':1,'global_step':401}],[],0.),path)
            expected_hash=digest(path.read_bytes())
            expected_random=random.random();expected_tensor=torch.rand(1)
            resumed=copy.deepcopy(other);resumed_opt=torch.optim.Adam(resumed.parameters(),lr=.001)
            restore_fork(path,expected_hash,resumed,resumed_opt,config)
            self.assertEqual(random.random(),expected_random)
            torch.testing.assert_close(torch.rand(1),expected_tensor,atol=0,rtol=0)
            update_fork(other,other_opt,z,wave,labels,'waveform-pcm',weights)
            update_fork(resumed,resumed_opt,z,wave,labels,'waveform-pcm',weights)
            for a,b in zip(other.parameters(),resumed.parameters()):torch.testing.assert_close(a,b,atol=0,rtol=0)
            check_optimizer(resumed,resumed_opt,402)


if __name__=='__main__':unittest.main()
