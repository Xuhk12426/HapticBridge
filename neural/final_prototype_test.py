import unittest, numpy as np, torch
from final_compare import paired
from fine_mixed import Fine, encode,relative_event_loss,BASE
import mixed as m

class FinalPrototypeTests(unittest.TestCase):
    def test_fine_causal_features_and_model(self):
        rng=np.random.default_rng(5)
        x=rng.normal(0,.05,m.N).astype('float32')
        y=x.copy();y[80*m.HOP:]=rng.normal(0,.05,80*m.HOP)
        a=rng.random((160,36),dtype=np.float32)/10
        b=a.copy();b[80:]=rng.random((80,36),dtype=np.float32)/10
        l,r=encode(x,a),encode(y,b)
        self.assertEqual(l.shape,(160,179))
        self.assertTrue(np.isfinite(l).all())
        np.testing.assert_array_equal(l[:80],r[:80])
        torch.set_num_threads(1)
        net=Fine().eval()
        self.assertLessEqual(sum(p.numel() for p in net.parameters()),sum(p.numel() for p in m.Predictor().parameters()))
        with torch.inference_mode():
            q,z=net(torch.tensor(np.stack([l,r])),torch.tensor(np.stack([a,b])))
        torch.testing.assert_close(q[0,:80],q[1,:80],rtol=0,atol=1e-6)
        torch.testing.assert_close(z[0,:80],z[1,:80],rtol=0,atol=1e-6)
        self.assertTrue((z>=0).all())
        self.assertTrue((z[...,:18]<=torch.tensor(np.stack([a,b]))[...,:18]).all())
    def test_event_relative_weighting(self):
        a=torch.ones(2,5,36)*torch.tensor([.1,.001]).view(2,1,1)
        e=relative_event_loss(a*.5,a)
        torch.testing.assert_close(e,torch.tensor([.5,.5]))
    def test_paired_reference_fail_closed(self):
        def doc():
            return {'scale':1,'ids':['a','b','c'],'reports':{'hard':{'rows':[dict(index=i,role=i,retained=i==0,ref_energy=10,energy=5) for i in range(3)]}}}
        a,b=doc(),doc();self.assertEqual(paired(a,b)['physical']['old']['kept'],1)
        b['reports']['hard']['rows'][0]['ref_energy']=11
        with self.assertRaises(ValueError):paired(a,b)

    def test_cloud_gate_rejects_quiet_failure(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from local_guard import digest
        from final_training_gate import evaluate
        with TemporaryDirectory() as d:
            cp=Path(d)/'checkpoint';cp.write_bytes(b'checkpoint')
            h=digest(cp)
            prev=dict(inputs='x',ids=['id'],reports={'hard':{'summary':{'physical':dict(n=10,excluded=0,kept=10),'dialogue':dict(attenuation_db=1),'music':dict(attenuation_db=1)}}})
            cur=dict(inputs='x',meta=[{'sha':'id'}],reports={'direct':{'summary':{'physical':dict(n=10,excluded=0,kept=10),'dialogue':dict(attenuation_db=6),'music':dict(attenuation_db=6)}}})
            c=dict(checkpoint=h,normal=cur,quiet=cur)
            i=dict(checkpoint=h,cases='same',summary={'0.1/common':dict(retained=0,measurable=20)})
            self.assertFalse(evaluate(c,prev,prev,i,i,cp)['credible_learnability'])
            i['cases']='changed'
            with self.assertRaises(ValueError):evaluate(c,prev,prev,i,dict(cases='same'),cp)

if __name__=='__main__':unittest.main()
