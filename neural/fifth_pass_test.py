"""Regression checks for duration diversity, bandwidth diagnostics and paired statistics."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
import soundfile as sf
import torch
from teacher_source_adapter import bounded_gain_output,aggregate_flux,evidence_with_prediction,aggregate_policy_for,paired_recovery_contrast,contrast_policy_for
from data import analyze
from established_acquire import reserved_plan
from fixture_integrity import fade_discontinuous_splice
from teacher_source_conditioned import physical_placement,short_dialogue,normalize_activity,CLIP,CONTEXT,CENTER
from teacher_statistics import clusters,paired,planned_coverage,dataset_bandwidth,strict_failure_breakdown

class FifthPass(unittest.TestCase):
    def test_nonexclusive_failure_breakdown(self):
        rows=[dict(amp=.1,cosine=.5,lag_ms=None,off_ratio=.8),
              dict(amp=1.2,cosine=.9,lag_ms=-10,off_ratio=.2)]
        r=strict_failure_breakdown(rows)
        self.assertEqual(r['n'],2)
        self.assertEqual(r['under_amplitude'],1)
        self.assertEqual(r['over_amplitude'],1)
        self.assertEqual(r['shape'],1)
        self.assertEqual(r['missing_onset'],1)
        self.assertEqual(r['early_or_late_onset'],1)
        self.assertEqual(r['off_event_leak'],1)
    def test_reserve_dev_speech_does_not_leak_uploader_or_partition(self):
        def pick(root,count,role,ids,partition,groups,**kwargs):
            if role=='dialogue':
                self.assertEqual(partition,'dev')
                return [{'id':'new-speech','group':'shared','split':'train'}]
            self.assertEqual(partition,'eval')
            self.assertIn('shared',groups);self.assertIn('new-speech',ids)
            return [{'id':'new-effect','group':'physical','split':'validation'}]
        with patch('established_acquire.candidates',side_effect=pick):
            plan=reserved_plan(Path('.'),32,{'old-id'},{'old-group'},'dev')
        self.assertEqual(len(plan),2)
        self.assertEqual(plan[0]['split'],'validation')
        self.assertIn('project reserve only',plan[0]['upstream_partition'])
        self.assertIn('official eval',plan[1]['upstream_partition'])
    def test_negative_contrast_has_recovery_gradient(self):
        pos=torch.tensor([.1,.6],requires_grad=True);null=torch.tensor([.2,.1],requires_grad=True);truth=torch.tensor([.3,.3])
        old=paired_recovery_contrast(pos,null,'legacy-clamped')
        ((old-truth)**2).sum().backward()
        self.assertEqual(float(pos.grad[0]),0.);self.assertEqual(float(null.grad[0]),0.)
        pos.grad.zero_();null.grad.zero_()
        new=paired_recovery_contrast(pos,null,'signed-v1')
        ((new-truth)**2).sum().backward()
        self.assertLess(float(pos.grad[0]),0.);self.assertGreater(float(null.grad[0]),0.)
        self.assertAlmostEqual(float(new[1]),float(old[1]))
        self.assertEqual(contrast_policy_for('observed-rise-legacy'),'legacy-clamped')
        self.assertEqual(contrast_policy_for('predicted-level-v1'),'signed-v1')
    def test_splice_fade_only_touch_detected_edge(self):
        x=np.ones(4000,'f')*.2
        y,f=fade_discontinuous_splice(x)
        self.assertEqual(f,(True,True))
        self.assertEqual(float(y[0]),0);self.assertEqual(float(y[-1]),0)
        np.testing.assert_array_equal(x[48:-48],y[48:-48])
        quiet=np.sin(2*np.pi*50*np.arange(4801)/48000).astype('f')
        y,f=fade_discontinuous_splice(quiet)
        self.assertEqual(f,(False,False));np.testing.assert_array_equal(quiet,y)
    def test_aggregate_policy_is_bound_to_new_vs_legacy_runs(self):
        self.assertEqual(aggregate_policy_for('observed-rise-legacy'),'per-grip-legacy')
        self.assertEqual(aggregate_policy_for('predicted-level-v1'),'level-history-v1')
        self.assertEqual(aggregate_policy_for('predicted-level-v1','per-grip-legacy'),'per-grip-legacy')
        with self.assertRaises(ValueError):aggregate_policy_for('predicted-level-v1','unknown')
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            np.zeros((1,160,128),'<f8').tofile(root/'observed.ev')
            p=torch.zeros(1,2,160,18,2)
            p[0,0,:80,0,0]=.2;p[0,1,80:,0,0]=.2
            p[0,0,0,0,1]=.2;p[0,1,80,0,1]=.2
            a=evidence_with_prediction(root,p,'level-history-v1')
            b=evidence_with_prediction(root,p,'per-grip-legacy')
            self.assertLess(float(a[0,80,6]),.0001)
            self.assertAlmostEqual(float(b[0,80,6]),.2,places=6)
            np.testing.assert_array_equal(a[...,:6],b[...,:6])
    def test_stereo_aggregate_does_not_invent_impact_for_pan(self):
        level=np.zeros((2,24,1,2))
        level[0,:12,0,0]=.2;level[0,12:,0,1]=.2
        level[1,:12,0,1]=.2;level[1,12:,0,0]=.2
        r=aggregate_flux(level)
        self.assertAlmostEqual(r[0,0,0],.2)
        self.assertAlmostEqual(r[1,0,0],.2)
        self.assertLess(r[0,12,0],.0001)
        self.assertLess(r[1,12,0],.0001)
        with self.assertRaises(ValueError):aggregate_flux(np.ones((2,24,1,3)))
    def test_transient_cap_matches_guard_not_observed_rise(self):
        # Loud steady masker, bounded physical impact onset; exact legacy
        # checkpoint reproduction must remain possible.
        o=torch.tensor([[.2,0.],[.1,.04],[0.,0.]])
        z=torch.tensor([[0.,0.],[0.,0.],[0.,0.]],requires_grad=True)
        y=bounded_gain_output(z,o)
        torch.testing.assert_close(y,torch.tensor([[.1,.05],[.05,.025],[0.,0.]]))
        legacy=bounded_gain_output(z,o,'observed-rise-legacy')
        torch.testing.assert_close(legacy,torch.tensor([[.1,0.],[.05,.02],[0.,0.]]))
        y[0,1].backward()
        self.assertGreater(float(z.grad[0,1]),0)
        self.assertTrue(torch.all(y[...,1]<=y[...,0]))
        self.assertTrue(torch.all(y[...,0]<=o[...,0]))
    def test_legacy_rng(self):
        a,b=np.random.default_rng(14),np.random.default_rng(14)
        n=int(a.integers(9000,18000));onset=int(a.integers(3000,CLIP-n-1200))
        self.assertEqual(physical_placement({'duration':3},b,1,'legacy-short'),(n,onset,'legacy-short'))
        self.assertEqual(a.integers(1000),b.integers(1000))
    def test_balanced_placement(self):
        rng=np.random.default_rng(24)
        bins=set()
        for i in range(600):
            n,start,b=physical_placement({'duration':3},rng,i,'balanced-v1')
            bins.add(b)
            self.assertGreaterEqual(start,-CENTER)
            self.assertLessEqual(CENTER+start+n,CONTEXT)
            self.assertGreaterEqual(min(CLIP,start+n)-max(0,start),min(n//2,CLIP//2))
        self.assertEqual(bins,{'short','medium','sustained'})
        n,_,_=physical_placement({'duration':.05},rng,2,'balanced-v1')
        self.assertLessEqual(n,2400)
    def test_short_dialogue_has_no_wrapping_or_padding(self):
        rng=np.random.default_rng(5)
        with patch('teacher_source_conditioned.crop48',side_effect=lambda row,n,rng:np.ones(n,'f')):
            x,n,start=short_dialogue({'duration':.1},rng,-1000,4000)
        self.assertLessEqual(n,4800)
        self.assertEqual(int(np.count_nonzero(x)),n)
        self.assertGreater(min(start+n,3000)-max(start,0),0)
        self.assertTrue(np.all(x[CENTER+start:CENTER+start+n]==1))
    def test_duration_level_independence(self):
        for length in (2400,24000):
            x=np.zeros(CONTEXT,'f')
            x[CENTER:CENTER+length]=.1
            y=normalize_activity(x,.005,0,length)
            self.assertAlmostEqual(float(y[CENTER]),.005,places=7)
            self.assertAlmostEqual(float(np.sqrt(np.mean(y[CENTER:CENTER+CLIP]**2))),.005*np.sqrt(length/CLIP),places=7)
    def test_bandwidth_percentile_distinguishes_faint_harmonic(self):
        t=np.arange(48000)/48000
        x=.5*np.sin(2*np.pi*500*t)+.015*np.sin(2*np.pi*15000*t)
        with tempfile.TemporaryDirectory() as p:
            f=Path(p)/'test.wav';sf.write(f,x,48000,subtype='FLOAT')
            r=analyze(f)
        self.assertGreater(r['bandwidth_hz'],14000)
        self.assertLess(r['energy_bandwidth95_hz'],800)
        self.assertLess(r['energy_bandwidth99_hz'],800)
    def test_bandwidth_excludes_quarantine_and_checks_digest(self):
        import hashlib,json
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);f=p/'tone.wav';sf.write(f,.1*np.sin(2*np.pi*500*np.arange(8000)/8000),8000)
            row=dict(path=str(f),sha256=hashlib.sha256(f.read_bytes()).hexdigest(),label='physical',
                     group='FSD50K:test',split='train',eligible=True,reasons=[])
            q=dict(row,split='quarantine',reasons=['historical identity'],sha256='bad')
            m=p/'manifest.jsonl';m.write_text(json.dumps(row)+'\n'+json.dumps(q)+'\n')
            r=dataset_bandwidth([m])
            self.assertEqual((r['accepted'],r['excluded_quarantine_or_reasons']),(1,1))
            row['sha256']='bad';m.write_text(json.dumps(row)+'\n')
            with self.assertRaisesRegex(ValueError,'digest'):dataset_bandwidth([m])
    def test_reference_exclusions_reported(self):
        scores={'summary':{'0.1/common':{'total':3,'measurable':2,'retained':1}},
                'rows':[{'level':.1,'kept':True},{'level':.1,'kept':False}]}
        r=planned_coverage(scores)['quiet']
        self.assertEqual(r['excluded'],1)
        self.assertEqual(r['conditional_rate'],.5)
        self.assertAlmostEqual(r['all_planned_lower_bound'],1/3)
        scores['summary']['0.1/common']['measurable']=3
        with self.assertRaises(ValueError):planned_coverage(scores)
    def test_independent_pairs_and_shared_family(self):
        a=[{'effect_group':str(i),'kept':i%2==0} for i in range(8)]
        b=[dict(r,kept=i%3==0) for i,r in enumerate(a)]
        r=paired(a,b)
        self.assertEqual((r['gained'],r['lost'],r['both_pass']),(1,2,2))
        self.assertEqual(r['clusters'],8)
        self.assertIsNotNone(r['interval'])
        zero=[dict(z,kept=False) for z in a]
        self.assertGreater(paired(zero,zero)['independent_marginal_95pct']['candidate'][1],0.0)
        a[1]['speech_group']='0';a[3]['effect_group']='0'
        self.assertEqual(len(clusters(a)),6)
        self.assertIsNone(paired(a,b)['independent_pair_mcnemar_p'])
        self.assertEqual(len(clusters([{'game':'g'},{'game':'g'}])),1)
        self.assertIsNone(paired(a[:3],b[:3])['interval'])

if __name__=='__main__':unittest.main()
