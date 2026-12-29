import unittest
from pathlib import Path
import tempfile,json,zipfile,io
import numpy as np
import torch
from teacher_source_adapter import bounded,SourceAdapter,key,loss
from teacher_source_conditioned import candidates,CLIP
from established_acquire import PHYSICAL,SPEECH,MUSIC_RE

class SourceTests(unittest.TestCase):
    def test_bounds_and_no_fabricated_activity(self):
        torch.manual_seed(1)
        o=torch.rand(2,2,6,18,2);o[...,1]=torch.minimum(o[...,0],o[...,1])
        p=torch.rand_like(o)*4
        v=bounded(p,o)
        self.assertTrue(torch.all(v[...,0]<=o[...,0]))
        self.assertTrue(torch.all(v[...,1]<=v[...,0]))
        c=torch.stack((o,v,v,v,torch.zeros_like(o)),-2)
        m=SourceAdapter(8)
        output=m(torch.randn(2,2,6,18,8),c)
        self.assertTrue(torch.all(output[...,0]<=o[...,0]+1e-6))
        self.assertTrue(torch.all(output[...,1]<=output[...,0]))
        self.assertEqual(float(m(torch.randn(2,2,6,18,8),torch.zeros_like(c)).abs().sum()),0)
        self.assertTrue(torch.isfinite(loss(output,o,2)))

    def test_positive_negative_and_hybrid_use_only_mix_and_roles(self):
        rng=np.random.default_rng(2);s=rng.normal(0,.001,(2,3,CLIP,2)).astype('f')
        x=s.sum(1);y=candidates(x,s)
        np.testing.assert_allclose(y['positive'],s[:,0],atol=1e-6)
        np.testing.assert_allclose(y['negative'],s[:,0],atol=1e-6)
        self.assertEqual(y['hybrid'].shape,x.shape)
        self.assertTrue(np.isfinite(y['hybrid']).all())

    def test_selection_gate_does_not_reward_silence(self):
        v={'all':dict(strict=4,relaxed=6,attenuation_db=0),'quiet':dict(strict=0)}
        c={'all':dict(strict=0,relaxed=0,attenuation_db=100),'quiet':dict(strict=0)}
        self.assertEqual(key(c,v)[0],0)

    def test_fsd_categories_exclude_musical_or_mixed_voice_labels(self):
        self.assertTrue({'Walk_and_footsteps','Thump_and_thud'}<=PHYSICAL)
        self.assertFalse({'Walk_and_footsteps','Speech'}<=PHYSICAL)
        self.assertFalse({'Speech','Music'}<=SPEECH)
        self.assertTrue(MUSIC_RE.search('game soundtrack'))
        self.assertFalse(MUSIC_RE.search('racing engine revving'))

if __name__=='__main__':unittest.main()
