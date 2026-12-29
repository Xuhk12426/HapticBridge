import copy,json,tempfile,unittest
from pathlib import Path
import numpy as np
import torch
from latent_geometry import DecoderGeometry,temporal_pool,reduce_aligned
from teacher_mvsep_latent import CENTERS,FEATS,FR,fit
from teacher_source_adapter import field,bounded,exact_renderer_target,evidence_with_prediction
from latent_cache_io import LatentWriter,ScaledView
from fixture_integrity import panel_sources,require_disjoint_sources,cross_role_assignment,zero_shift
from final_mixture_eval import render_frozen_panel,assess,verify_render_identity
from local_guard import atomic,digest,read
from semantic_render import run,PROFILE
from guard_audit import adversarial
from teacher_learning_gate import compare,credible_summary
from teacher_source_conditioned import candidate_pcm_diagnostics
from established_acquire import source_category
from speech_diversity_acquire import crema_plan,ROLE_EMOTIONS

class GeometryTests(unittest.TestCase):
    def test_exact_axis_coordinates(self):
        g=DecoderGeometry()
        np.testing.assert_allclose(g.freq_hz(3),np.array([1.5,5.5,9.5])*44100/4096)
        np.testing.assert_array_equal(g.freq_time(3),[512,1536,2560])
        np.testing.assert_array_equal(g.temporal_time(3),[1.5,5.5,9.5])
        # odd total padding uses floor, not an invented half sample.
        at=g.target_centers(382789,105840)
        self.assertAlmostEqual(float(at[0]),(382789-105840)//2+38400*44100/48000+110.25)
        self.assertAlmostEqual(float(at[1]-at[0]),220.5)

    def test_exact_temporal_intervals(self):
        g=DecoderGeometry();a=torch.arange(500,dtype=torch.float32).view(1,1,-1)
        centers=torch.tensor([220.5,441.,661.5],dtype=torch.float64)
        y=temporal_pool(a,centers,g)[0].numpy()
        loc=g.temporal_time(500).numpy()
        for j,c in enumerate(centers.numpy()):
            v=a.numpy().ravel()[(loc>=c-110.25)&(loc<c+110.25)]
            self.assertAlmostEqual(y[0,j],v.mean(),places=5)
            np.testing.assert_allclose(y[1,j],np.sqrt(np.mean(v.astype('d')**2)),rtol=1e-7,atol=1e-6)

    def test_small_exact_geometry(self):
        g=DecoderGeometry(sample_rate=48000,nfft=16,hop=4)
        f=torch.ones(1,48,2,120);t=torch.full((1,48,120),2.)
        q=reduce_aligned(f,t,480,480,CENTERS,g,center=0,frames=2)
        self.assertEqual(q.shape,(1,2,18,192))
        torch.testing.assert_close(q[...,96:],torch.full_like(q[...,96:],2.))
        with self.assertRaisesRegex(ValueError,'frequency'):
            reduce_aligned(f[...,:119],t,480,480,CENTERS,g,center=0,frames=2)

    def test_panel_family_leakage_cross_role_and_game(self):
        a=panel_sources(dict(cases=[dict(effect='e',effect_group='g1',speech='s',speech_group='g2')]))
        b=panel_sources(dict(cases=[dict(effect='j',effect_group='g2',speech='t',speech_group='g3')]))
        with self.assertRaisesRegex(ValueError,'source-family leakage'):require_disjoint_sources(a,b)
        with self.assertRaisesRegex(ValueError,'lacks source family'):
            panel_sources(dict(cases=[dict(effect='q')]))
        a=panel_sources(dict(cases=[dict(game='racer',capture='cap1')]))
        b=panel_sources(dict(cases=[dict(game='racer',capture='cap2')]))
        with self.assertRaisesRegex(ValueError,'source-family leakage'):require_disjoint_sources(a,b)

class FixtureTests(unittest.TestCase):
    def test_global_assignment_avoids_shared_source(self):
        row=dict(bandwidth_hz=11000)
        by={'physical':{'shared':[row],'exclusive':[row]},'dialogue':{'shared':[row]}}
        result=cross_role_assignment(by,('physical','dialogue'),set(),True,np.random.default_rng(1))
        self.assertEqual(result,{'dialogue':'shared','physical':'exclusive'})
        self.assertIsNone(cross_role_assignment(by,('physical','dialogue'),{'exclusive'},True))
    def test_source_category_preserves_specific_speech(self):
        tags={'Speech','Whispering','Human_voice'}
        self.assertEqual(source_category(tags,'dialogue','legacy'),'Speech')
        self.assertEqual(source_category(tags,'dialogue','specific-v1'),'Whispering')
        self.assertIsNone(source_category({'Human_voice'},'dialogue','specific-v1'))
        self.assertEqual(source_category({'Engine','Race_car_and_auto_racing'},'physical','specific-v1'),'Race_car_and_auto_racing')

    def test_crema_actor_split_balanced_and_disjoint(self):
        records=[]
        for i in range(1001,1006):
            for e in ROLE_EMOTIONS:
                records.append(dict(path=f'AudioWAV/{i}_DFA_{e}_XX.wav',type='blob',sha=str(i)+e))
        plan=crema_plan(dict(tree=records),{'CREMA-D:1001'},2,2)
        self.assertEqual(len(plan),24)
        a={r['group'] for r in plan if r['split']=='train'}
        b={r['group'] for r in plan if r['split']=='validation'}
        self.assertEqual(len(a),2);self.assertEqual(len(b),2);self.assertFalse(a&b)
        self.assertNotIn('CREMA-D:1001',a|b)

    def test_zero_shift_does_not_wrap(self):
        a=np.arange(6)
        np.testing.assert_array_equal(zero_shift(a,2),[0,0,0,1,2,3])
        np.testing.assert_array_equal(zero_shift(a,-2),[2,3,4,5,0,0])
        np.testing.assert_array_equal(zero_shift(a,6),np.zeros_like(a))

class CacheTests(unittest.TestCase):
    def test_cache_recovery_and_scale_view(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);identity={'mode':'early'};shape=(2,2,2,192)
            x=np.ones(shape,np.float16);s=np.array([[2,3],[4,5]],np.float32)
            w=LatentWriter(p,identity,shape,True);w.append(0,x[:1],s[:1]);del w
            w=LatentWriter(p,identity,shape,True);self.assertEqual(w.position,1)
            w.append(1,x[1:],s[1:]);del w
            # Simulated interrupted final rename.
            (p/'latent.partial.npy').replace(p/'latent.npy')
            w=LatentWriter(p,identity,shape,True);self.assertTrue(w.done)
            a=ScaledView(np.load(p/'latent.npy'),np.load(p/'scales.npy'))
            np.testing.assert_array_equal(a[0][...,:96],2);np.testing.assert_array_equal(a[1][...,96:],5)
            np.testing.assert_array_equal(a[:][...,0],np.broadcast_to(np.array([2,4])[:,None,None],(2,2,2)))
            with self.assertRaisesRegex(ValueError,'identity'):LatentWriter(p,{'mode':'late'},shape,True)
            with (p/'scales.npy').open('r+b') as f:f.seek(-1,2);f.write(bytes([218]))
            with self.assertRaisesRegex(ValueError,'scale identity'):LatentWriter(p,identity,shape,True)

    def test_gate_consistency_and_clip_diagnostics(self):
        a={'all':dict(n=10,strict=1,relaxed=1,attenuation_db=0),'quiet':dict(n=4,strict=0,relaxed=1)}
        b={'all':dict(n=10,strict=2,relaxed=2,attenuation_db=8),'quiet':dict(n=4,strict=1,relaxed=2)}
        self.assertFalse(credible_summary(a,b))
        b['all']['relaxed']=3
        self.assertTrue(credible_summary(a,b))
        x=np.zeros((1,38400,2),np.float32);x[0,0]=[1.2,-1.2]
        self.assertEqual(candidate_pcm_diagnostics(x)['clipped_samples'],2)
        x[0,0,0]=np.nan
        with self.assertRaisesRegex(ValueError,'invalid candidate'):candidate_pcm_diagnostics(x)

    def test_bounded_training_resume_exact(self):
        # Tiny synthetic research fixture; actual C# render path, no
        # production model or expensive training.
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            def panel(name,seed):
                p=root/name;p.mkdir();x=np.zeros((4,38400,2),'<i2')
                t=np.arange(38400)/48000
                for j,h in enumerate((70,400)):
                    x[2*j,:,j]=np.round(5000*np.sin(2*np.pi*h*t)*np.exp(-((t-.12)/.025)**2))
                x.tofile(p/'mixed.pcm');x.tofile(p/'clean.pcm')
                cases=[dict(side=j,level=.5 if j==0 else .1,band='varied',
                            effect=name+str(j),effect_group=name+'-e'+str(j),speech=name+'s'+str(j),speech_group=name+'-s'+str(j)) for j in range(2)]
                atomic(p/'cases.json',dict(cases=cases,mixed=digest(p/'mixed.pcm'),clean=digest(p/'clean.pcm')))
                render_frozen_panel(p)
                c=root/(name+'-cache');identity=dict(panel=digest(p/'cases.json'),weights='synthetic-fixture',features=FEATS)
                w=LatentWriter(c,identity,(4,FR,18,FEATS),False)
                rng=np.random.default_rng(seed);w.append(0,rng.normal(0,.05,(4,FR,18,FEATS)));w.finish()
                return p,c
            tr,tc=panel('tr',0);dv,dc=panel('dv',1)
            a=root/'continuous';b=root/'resumed'
            fit(tr,tc,dv,dc,a,3,1)
            fit(tr,tc,dv,dc,b,3,1,stop_after=1)
            self.assertFalse(read(b/'train.json')['completed'])
            fit(tr,tc,dv,dc,b,3,1,resume=True)
            self.assertTrue(read(b/'train.json')['completed'])
            one=torch.load(a/'step-0003.pt',weights_only=True,map_location='cpu')
            two=torch.load(b/'step-0003.pt',weights_only=True,map_location='cpu')
            for k in one['model']:torch.testing.assert_close(one['model'][k],two['model'][k],rtol=0,atol=0)
            for k in one['optimizer']['state']:
                for field,val in one['optimizer']['state'][k].items():
                    if isinstance(val,torch.Tensor):torch.testing.assert_close(val,two['optimizer']['state'][k][field],rtol=0,atol=0)
            with self.assertRaisesRegex(ValueError,'resume identity changed'):fit(tr,tc,dv,dc,b,4,1,resume=True)

class GuardTests(unittest.TestCase):
    def test_guard_budgets_and_locality(self):
        with tempfile.TemporaryDirectory() as d:
            r=adversarial(Path(d)/'run',300)
            self.assertAlmostEqual(r['bank']['adversarial_level'][0],.4)
            self.assertAlmostEqual(r['adjacent']['adversarial_level'][0],1e-6)
            self.assertAlmostEqual(r['adjacent']['adversarial_level'][1],.4)
            self.assertAlmostEqual(r['adjacent']['adversarial_level'][2],1e-6)
    def test_alias_fails(self):
        run('tactile-alias-check')

    def test_exact_target_respects_ambiguous_direction(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);p=np.zeros((2,160,128),'<f8');m=p.copy()
            p[...,0]=.4;p[...,2]=.1
            m[...,0]=m[...,1]=.5;m[...,5]=1.
            p.tofile(root/'clean.ev');m.tofile(root/'observed.ev')
            previous=bounded(field(root/'clean.ev'),field(root/'observed.ev'))
            self.assertGreater(float(previous.sum()),0)
            self.assertEqual(float(exact_renderer_target(root).sum()),0.)
            with self.assertRaisesRegex(ValueError,'prediction shape'):
                evidence_with_prediction(root,previous[:1])

    def test_pinned_reference_detects_changed_outputs(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);a=np.zeros((2,38400,2),'<i2')
            t=np.arange(38400)/48000
            a[0,:,0]=np.round(7000*np.sin(2*np.pi*70*t)*np.exp(-((t-.15)/.025)**2))
            a.tofile(p/'mixed.pcm');a.tofile(p/'clean.pcm')
            atomic(p/'cases.json',dict(cases=[dict(side=0,level=.5,band='varied')],
                    mixed=digest(p/'mixed.pcm'),clean=digest(p/'clean.pcm')))
            render_frozen_panel(p)
            self.assertTrue(verify_render_identity(p,required=True))
            report=read(p/'v2.json')
            self.assertEqual(report['render_identity'],digest(p/'render-identity.json'))
            changed=copy.deepcopy(report);changed['render_identity']='other'
            with self.assertRaisesRegex(ValueError,'renderer identity'):compare(report,changed)
            with self.assertRaisesRegex(ValueError,'already exist'):render_frozen_panel(p)
            f=p/'clean-reference.raw';v=bytearray(f.read_bytes());v[0]^=1;f.write_bytes(v)
            with self.assertRaisesRegex(ValueError,'renderer evidence changed'):assess(p,p/'v2.raw')

if __name__=='__main__':unittest.main()
