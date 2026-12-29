"""Semantic qualification invariants without media, weights, or network."""
import unittest
import numpy as np
import torch
from semantic_train import features, sample, Semantic, group_gate, nuisance_strata, N, FRAMES, HOP, SEED

class SemanticTests(unittest.TestCase):
    def test_hard_negative_onset_does_not_penalize_overlapping_physics(self):
        from semantic_train import hard_negative_weights
        y=torch.tensor([[[0,0,0],[0,1,0],[0,1,1],[0,1,1],[1,1,1],[0,1,0],[0,0,0]]],dtype=torch.float32)
        self.assertEqual(hard_negative_weights(y).tolist(),[[0.,2.,2.,1.,0.,2.,0.]])
    def test_texture_feature_independent_causality_and_silence(self):
        from semantic_alternative import checks
        checks()
    def test_feature_future_independence(self):
        rng=np.random.default_rng(4); x=rng.normal(0,.05,N).astype('float32')
        y=x.copy();y[HOP*80:]=rng.normal(0,.1,N-HOP*80)
        a,b=features(x),features(y)
        self.assertEqual(a.shape,(FRAMES,43))
        self.assertTrue(np.isfinite(a).all())
        np.testing.assert_array_equal(a[:80],b[:80])
    def test_model_future_independence(self):
        torch.manual_seed(5);torch.set_num_threads(1)
        a=torch.randn(2,FRAMES,43);b=a.clone();b[:,80:]=torch.randn_like(b[:,80:])
        model=Semantic().eval()
        with torch.no_grad(): x,y=model(a),model(b)
        self.assertEqual(tuple(x.shape),(2,FRAMES,3))
        torch.testing.assert_close(x[:,:80],y[:,:80],rtol=0,atol=1e-6)
    def test_matched_panel_and_labels(self):
        y=np.random.default_rng(2).normal(0,.01,6400).astype('float32')
        a,l,e,cut=sample(y,np.random.default_rng(8),'matched')
        self.assertEqual(cut,3500);self.assertEqual(len(a),N)
        self.assertTrue(l.any()); self.assertFalse(l.all())
        np.testing.assert_array_equal(l,e>max(.001,.025*e.max()))
        self.assertLessEqual(abs(a).max(),1)
    def test_deterministic_inputs(self):
        y=np.random.default_rng(3).normal(0,.03,6400).astype('float32')
        a=sample(y,np.random.default_rng(SEED),'varied')
        b=sample(y,np.random.default_rng(SEED),'varied')
        for x,z in zip(a,b):np.testing.assert_array_equal(x,z)
    def test_nuisance_common_support(self):
        meta=[dict(panel='matched',cutoff=3500,active_frames=35,rms=.04,
                   role=k,group=str(k)) for k in range(3)]
        meta.append(dict(panel='matched',cutoff=3500,active_frames=3,rms=.04,
                         role=0,group='short'))
        strata=nuisance_strata(meta)
        self.assertEqual(len(strata),1)
        self.assertEqual(set(next(iter(strata.values()))),{0,1,2})
        self.assertEqual(nuisance_strata(meta[:2]),{})
    def test_diverse_crop_reproducible(self):
        y=np.random.default_rng(3).normal(0,.03,12800).astype('float32')
        a=sample(y,np.random.default_rng(SEED),'varied',True)
        b=sample(y,np.random.default_rng(SEED),'varied',True)
        for x,z in zip(a,b):np.testing.assert_array_equal(x,z)
    def test_renderer_gate_fail_closed_and_same_checkpoint(self):
        from semantic_gate import check
        from copy import deepcopy
        role_frames={role:dict(precision=.95,recall=.95) for role in ('physical','dialogue','music')}
        metric=dict(recall=[.95]*3,family_balanced=[.95]*3,physical_frame_recall=.95,
            physical_frame_precision=.95,onset_within_5ms=.95,role_frames=role_frames)
        base=dict(manifest='a',step=1500,checkpoint='b')
        assessment=dict(base,metrics=dict(matched=metric,varied=metric))
        p=dict(n=10,kept=9,excluded=0,mean_retention=.95,attenuation_db=0)
        d=dict(p,attenuation_db=15);m=dict(d)
        s=dict(summary=dict(physical=p,dialogue=d,music=m))
        normal=dict(base,ids=['x'],roles=[0],scale=1,reports=dict(hard=s,soft=s))
        quiet=deepcopy(normal);quiet['scale']=.1
        self.assertTrue(check(assessment,normal,quiet)['isolated_gate'])
        quiet['reports']['hard']['summary']['physical']['kept']=8
        quiet['reports']['soft']['summary']['physical']['kept']=8
        self.assertFalse(check(assessment,normal,quiet)['isolated_gate'])
        quiet['checkpoint']='other'
        with self.assertRaises(ValueError):check(assessment,normal,quiet)
    def test_gate_requires_every_panel_and_role(self):
        def good():return dict(recall=[.95]*3,family_balanced=[.95]*3,
            physical_frame_recall=.95,physical_frame_precision=.95,onset_within_5ms=.95,
            role_frames={role:dict(precision=.95,recall=.95) for role in ('physical','dialogue','music')})
        r=dict(matched=good(),varied=good());self.assertTrue(group_gate(r))
        r['matched']['recall'][1]=.89;self.assertFalse(group_gate(r))
        r['matched']=good();r['varied']['onset_within_5ms']=.89;self.assertFalse(group_gate(r))
        r['varied']=good();r['varied']['physical_frame_precision']=.89;self.assertFalse(group_gate(r))
        r['varied']=good();r['varied']['family_balanced'][0]=.89;self.assertFalse(group_gate(r))
if __name__=='__main__':unittest.main()
