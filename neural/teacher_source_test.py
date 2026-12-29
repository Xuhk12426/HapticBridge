import unittest
from pathlib import Path
import tempfile,json,zipfile,io
import numpy as np
import torch
from teacher_source_adapter import bounded,SourceAdapter,key,loss,balanced_loss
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


    def test_active_balanced_loss_rewards_quiet_event_not_silence(self):
        t=torch.zeros(2,2,8,18,2)
        t[0,0,3,4]=torch.tensor([.003,.001])
        good=t.clone();silent=torch.zeros_like(t);wrong=t.clone()
        wrong[0,0,3,4]*=4;wrong[1]=.003
        for phase in (0,1,2):
            self.assertLess(float(balanced_loss(good,t,phase)),float(balanced_loss(silent,t,phase)))
            self.assertLess(float(balanced_loss(good,t,phase)),float(balanced_loss(wrong,t,phase)))

    def test_role_dictionary_nonnegative_normalized(self):
        from teacher_dictionary import role_power,BINS
        basis=torch.zeros(3,3*BINS)
        for i in range(3):
            basis[i,10+i*20]=1
            basis[i,BINS+10+i*20]=1
            basis[i,2*BINS+10+i*20]=1
        basis/=3
        p=torch.zeros(1,BINS,10);p[:,10]=1
        result=role_power(p,basis,torch.arange(3),steps=12)
        self.assertEqual(result.shape,(1,3,BINS,10))
        self.assertTrue(torch.isfinite(result).all())
        self.assertGreater(float(result[:,0,10].mean()),.98)

    def test_positive_negative_and_hybrid_use_only_mix_and_roles(self):
        rng=np.random.default_rng(2);s=rng.normal(0,.001,(2,3,CLIP,2)).astype('f')
        x=s.sum(1);y=candidates(x,s)
        np.testing.assert_allclose(y['positive'],s[:,0],atol=1e-6)
        np.testing.assert_allclose(y['negative'],s[:,0],atol=1e-6)
        self.assertEqual(y['hybrid'].shape,x.shape)
        self.assertTrue(np.isfinite(y['hybrid']).all())


    def test_direct_latent_head_preserves_observed_bounds(self):
        from teacher_mvsep_latent import Head,FEATS
        z=torch.rand(1,160,18,FEATS);o=torch.rand(1,2,160,18,2)
        o[...,1]=torch.minimum(o[...,1],o[...,0])
        m=Head();r=m(z,o,torch.zeros(FEATS),torch.ones(FEATS))
        self.assertTrue(torch.isfinite(r).all())
        self.assertTrue(torch.all(r[...,0]<=o[...,0]))
        self.assertTrue(torch.all(r[...,1]<=r[...,0]))
        self.assertEqual(float(m(z,torch.zeros_like(o),torch.zeros(FEATS),torch.ones(FEATS)).sum()),0)

    def test_latent_feature_pooling_preserves_axes(self):
        from teacher_mvsep_latent import reduce_hidden,FEATS
        freq=torch.ones(1,48,32,32)
        temporal=torch.ones(1,48,4096)*2
        z=reduce_hidden(freq,temporal,88200,88200)
        self.assertEqual(z.shape,(1,160,18,FEATS))
        self.assertTrue(torch.allclose(z[...,:96],torch.ones_like(z[...,:96]),atol=1e-5))
        self.assertTrue(torch.allclose(z[...,96:],torch.full_like(z[...,96:],2.),atol=1e-5))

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

    def test_reserved_eval_excludes_training_uploaders_and_music(self):
        from unittest.mock import patch
        from established_acquire import candidates
        with tempfile.TemporaryDirectory() as directory:
            p=Path(directory)
            def meta(u):return dict(title='recorded sound',tags=[],license='http://creativecommons.org/publicdomain/zero/1.0/',uploader=u)
            with zipfile.ZipFile(p/'fsd-metadata.zip','w') as z:
                z.writestr('FSD50K.metadata/eval_clips_info_FSD50K.json',json.dumps({'1':meta('old'),'2':meta('new'),'3':meta('music')}))
            with zipfile.ZipFile(p/'fsd-ground.zip','w') as z:
                z.writestr('FSD50K.ground_truth/eval.csv','fname,labels,mids\n1,Engine,x\n2,Engine,x\n3,Music,x\n')
            with patch('established_acquire.metadata'):
                rows=candidates(p,10,'physical',partition='eval',exclude_groups={'FSD50K:old'})
            self.assertEqual([r['id'] for r in rows],['fsd-2'])
            self.assertEqual(rows[0]['split'],'validation')
            self.assertIn('/clips/eval/',rows[0]['url'])

if __name__=='__main__':unittest.main()
