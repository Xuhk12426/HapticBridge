"""Focused numeric and exact schedule tests; no real data reads or training."""
import copy
import math
from pathlib import Path
import random
import tempfile
import unittest
import numpy as np
import torch
from subband import Head
from train_n1_gain_diversity import analysis,build_plan,digest
from train_n1_waveform_fork import loss_terms,update_fork,check_optimizer,fork_payload,restore_fork
from train_n1_mixture_fork import (SPAN,CONTEXT,SCORE,BLOCK,RATIOS,source_plan,partition,
    aligned_pair,activity,direct_terms,update,verify_snapshots,snapshot,normalized_role_errors,
    real_crop,realized_case,recover_target,batch_targets)


class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):torch.set_num_threads(1)

    def test_source_plan_fixed_counts_and_holdout(self):
        selected={(s,r):[{'id':f'{s}-{r}-{i}','family':f'{s}-{r}-{i}','role':r,'split':s}
            for i in range(1 if r=='mx' else (124 if r=='fx' else 85) if s=='train' else 6)]
            for s in ('train','val') for r in ('dx','mx','fx')}
        census=[];ref=[]
        for r in ('dx','mx','fx'):
            for i,row in enumerate(selected['train',r]):
                near=r=='fx' and i<34;high=near and i<29
                census.append({'id':row['id'],'role':r,'component':row['id'],'selected_is_near':near,
                  'selected_is_high':high,'crest_db':14. if high else 5.,'start':0,'cap':1.,
                  'score_peak':.9 if near else .2,'score_rms':.02})
                ref.append({'id':row['id'],'score_rms':.001+i*.0002,'gain_db':0})
        p=source_plan(selected,build_plan(selected,160,17),{'census':census,'reference_features':ref},17741)
        self.assertEqual(sum(x['mixed'] for x in p['updates'][:80]),40)
        self.assertEqual(sum(x['mixed'] for x in p['updates'][80:]),180)
        self.assertEqual(len(p['natural_replay_families']),30)
        hold={r['id'] for r in p['corrective_excluded']}
        self.assertEqual(len(hold),12)
        self.assertTrue(all(c['id'] not in hold and all(d['id'] not in hold for d in c.get('donors',[]))
            for x in p['updates'] for c in x['batch']))
        self.assertEqual(len(p['mixed_diagnostic_pairs']),6)

    def test_active_overlap_ratio_all_attenuation_and_clean_subtraction(self):
        t=np.arange(SPAN,dtype=np.float32);d=np.repeat((.2*np.sin(t*.03))[None],2,axis=0)
        f=np.repeat((.7*np.cos(t*.07))[None],2,axis=0)
        for ratio in RATIOS:
            y,m=aligned_pair(d,f,ratio);self.assertAlmostEqual(m['actual_ratio_db'],ratio,places=4)
            self.assertEqual(m['shared_active_blocks'],40);self.assertLessEqual(max(m['dx_ratio_gain'],m['fx_ratio_gain'],m['common_cap']),1)
            self.assertLessEqual(float(np.abs(y.sum(0)).max()),.950001)
            np.testing.assert_allclose(y.sum(0)-y[0],y[1],atol=1e-7,rtol=1e-6)
        a=np.zeros_like(d);b=np.zeros_like(f);a[:,CONTEXT:CONTEXT+BLOCK]=.1;b[:,CONTEXT+2*BLOCK:CONTEXT+3*BLOCK]=.1
        with self.assertRaises(ValueError):aligned_pair(a,b,0)

    def test_matched_control_exact_primary_stem(self):
        g=np.random.default_rng(23);bank={}
        for role in ('dx','fx'):
            row={'id':role,'role':role,'split':'train','family':role,'scored_valid_starts':[0,240,480]}
            bank[role]=(row,(g.normal(size=(2,SPAN+480))*.03).astype(np.float32))
        c={'id':'dx','role':'dx','component':'dx','crop_seed':12,'gain_db':0,'slot':0,'ratio_db':-30,
            'requested_shift_samples':480,'donors':[{'id':'fx','role':'fx','component':'fx','crop_seed':43,'gain_db':-6}]}
        case,t=realized_case(bank,c,{'dx':{'dx'},'fx':set(),'mx':set()})
        np.testing.assert_array_equal(t,recover_target(bank,case))
        item={'batch':[case]*4}
        a,ta=batch_targets(bank,item,'isolated');b,tb=batch_targets(bank,item,'mixed')
        torch.testing.assert_close(ta[:,0],tb[:,0],rtol=0,atol=0)
        self.assertEqual(float(ta[:,1].abs().max()),0.)
        torch.testing.assert_close(a,ta[:,0],rtol=0,atol=0)
        torch.testing.assert_close(b,tb.sum(1),rtol=0,atol=0)

    def test_sparse_genuine_offset_search_and_no_feasible_case(self):
        def source(role,starts,block):
            row={'id':role,'role':role,'split':'train','family':role,'scored_valid_starts':starts}
            x=np.zeros((2,SPAN+1440),np.float32)
            x[:,CONTEXT+block*BLOCK:CONTEXT+(block+1)*BLOCK]=.2
            return row,x
        bank={'dx':source('dx',[0],4),'fx':source('fx',[0,1440],10)}
        c={'id':'dx','role':'dx','component':'dx','crop_seed':0,'gain_db':0,'slot':0,
            'ratio_db':-20,'requested_shift_samples':0,
            'donors':[{'id':'fx','role':'fx','component':'fx','crop_seed':0,'gain_db':0}]}
        case,target=realized_case(bank,c,{'dx':{'dx'},'fx':set(),'mx':set()},step=157)
        self.assertEqual(case['donor_pcm']['start'],1440)
        self.assertGreater(case['donor_geometry']['alternate_index'],0)
        self.assertEqual(case['pair']['shared_block_indices'],[4])
        np.testing.assert_array_equal(target,recover_target(bank,case))
        bank['fx'][0]['scored_valid_starts']=[0]
        with self.assertRaisesRegex(ValueError,'step=157 slot=0 primary_role=dx'):
            realized_case(bank,c,{'dx':{'dx'},'fx':set(),'mx':set()},step=157)

    def test_native_activity_not_discarded_by_scheduled_quiet_gain(self):
        def source(role,amplitude):
            row={'id':role,'role':role,'split':'train','family':role,'scored_valid_starts':[0]}
            x=np.zeros((2,SPAN),np.float32);x[:,CONTEXT:CONTEXT+22*BLOCK]=amplitude
            return row,x
        bank={'fx':source('fx',.0021),'dx':source('dx',.018)}
        c={'id':'fx','role':'fx','component':'fx','crop_seed':0,'gain_db':-12,'slot':3,
            'ratio_db':-30,'requested_shift_samples':0,
            'donors':[{'id':'dx','role':'dx','component':'dx','crop_seed':0,'gain_db':-6}]}
        w,m=real_crop(bank,c)
        self.assertEqual(int(activity(w)[1].sum()),0)
        self.assertEqual(len(m['native_active_block_indices']),22)
        case,t=realized_case(bank,c,{'fx':{'fx'},'dx':set(),'mx':set()},step=157)
        self.assertEqual(case['pair']['shared_active_blocks'],22)
        self.assertEqual(case['pair']['fx_shared_blocks_below_minus70dbfs'],22)
        self.assertAlmostEqual(case['pair']['actual_ratio_db'],-30.,places=4)
        np.testing.assert_array_equal(t,recover_target(bank,case))

    def test_direct_isolated_matches_original_and_quiet_gradients(self):
        torch.manual_seed(11);head=Head(4,1,phase=True,signed=True,frequency_layout='ordered')
        wave=torch.randn(2,2,SPAN)*.03;t=torch.zeros(2,2,2,SPAN);t[0,0]=wave[0];t[1,1]=wave[1]
        old=loss_terms(head,torch.cat([analysis(a.numpy()) for a in wave]),wave,[True,False])
        new=direct_terms(head,wave,t)
        for a,b in zip(old,new):torch.testing.assert_close(a,b,rtol=3e-5,atol=2e-7)
        # Independent gradients on same actual graph for true quiet target.
        y=torch.stack((wave,wave.roll(17,-1)*10**(-30/20)),1);x=y.sum(1)
        vals=direct_terms(head,x,y);loss=vals[0]+vals[1]+20*vals[2]
        grads=torch.autograd.grad(loss,tuple(head.parameters()))
        self.assertTrue(all(torch.isfinite(g).all() for g in grads));self.assertGreater(sum(float(g.norm()) for g in grads),0)

    def test_exact_global_resume_and_milestone_guard(self):
        torch.manual_seed(5);random.seed(5);head=Head(4,1,phase=True,signed=True,frequency_layout='ordered')
        opt=torch.optim.Adam(head.parameters(),lr=.001)
        y=torch.randn(4,2,2,SPAN)*.01;x=y.sum(1)
        update(head,opt,x,y)
        for s in opt.state.values():s['step'].fill_(720)
        update(head,opt,x,y);check_optimizer(head,opt,721)
        cfg={'parent_global_step':720,'updates':320,'evaluated_local_steps':[80,160,320]}
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d);path=folder/'current.pt'
            torch.save(fork_payload(head,opt,cfg,1,[{'step':1,'global_step':721}],[],0.),path)
            sha=digest(path.read_bytes());py=random.random();tr=torch.rand(1)
            resumed=copy.deepcopy(head);o=torch.optim.Adam(resumed.parameters(),lr=.001)
            restore_fork(path,sha,resumed,o,cfg)
            self.assertEqual(random.random(),py);torch.testing.assert_close(torch.rand(1),tr,rtol=0,atol=0)
            self.assertEqual(update(head,opt,x,y),update(resumed,o,x,y));check_optimizer(resumed,o,722)
            for a,b in zip(head.parameters(),resumed.parameters()):torch.testing.assert_close(a,b,rtol=0,atol=0)
            self.assertEqual(verify_snapshots(folder,80,sha),{'80':sha})
            self.assertEqual(snapshot(folder,80).name,'evaluated-local080-global0800.pt')
            snapshot(folder,80).write_bytes(b'tampered')
            with self.assertRaises(ValueError):verify_snapshots(folder,81,'other')


if __name__=='__main__':unittest.main()
