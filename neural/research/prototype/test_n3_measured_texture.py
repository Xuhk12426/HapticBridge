import unittest
import numpy as np
import torch
from train_n3_measured_texture import (GROUPS,WINDOW,design_geometry,spectrum,model_for,
    attenuation,predicted_windows,projected_evidence,fine_energy)

class RelativeTextureTests(unittest.TestCase):
    def setUp(self):torch.set_num_threads(1)

    def test_measured_frequency_composition(self):
        # Numeric mechanics only, not actual source/perceptual evidence.
        t=np.arange(4000,dtype=np.int64)*125000
        x=np.zeros((len(t),3))
        x[:,0]=np.sin(2*np.pi*145*t/1e9)
        p=spectrum(t,x,0,250_000_000)
        self.assertGreater(p[1],.999)
        self.assertIsNone(spectrum(t[100:],x[100:],0,250_000_000))
        bad=np.r_[t[:500],t[520:]];xx=np.r_[x[:500],x[520:]]
        self.assertIsNone(spectrum(bad,xx,0,250_000_000))

    def test_geometry_rejects_alignment_conflict(self):
        obs=[.8,.15,.05];target=[.3,.3,.4]
        def records(targets):
            return [({'material':m,'target_windows':[{'input_shape':obs,'targets':targets}]},None,None) for m in (0,38,49,65)]
        good=design_geometry(records([target,target,target]))
        self.assertTrue(good['eligible']);self.assertEqual(good['resolvable_windows'],4)
        self.assertGreater(good['minimum_gain'],0);self.assertLess(good['minimum_gain'],1)
        bad=design_geometry(records([obs,target,obs]))
        self.assertFalse(bad['eligible']);self.assertEqual(bad['resolvable_windows'],0)

    def test_selected_gradient_and_direction_fields(self):
        x=torch.zeros((151,128));b=x[:,:126].reshape(-1,18,7)
        b[...,:2]=.1;b[...,4]=.3;b[...,5]=.5
        x[:,-1]=.5
        head=model_for(1.)
        g,state=attenuation(head,x[None]);self.assertTrue(torch.equal(g,torch.ones_like(g)))
        windows=[{'start_frame':100}]
        pred=predicted_windows(x,g[0],windows)
        loss=(pred-torch.tensor([[.1,.3,.6]])).square().mean();loss.backward()
        self.assertGreater(float(head.output.bias.grad.abs().sum()),0)
        opt=torch.optim.Adam(head.parameters(),lr=.001);opt.step()
        g,_=attenuation(head,x[None]);self.assertTrue(bool((g<=1).all()))
        chosen={i for q in GROUPS for i in q}
        self.assertTrue(torch.equal(g[..., [i for i in range(18) if i not in chosen]],torch.ones_like(g[..., [i for i in range(18) if i not in chosen]])))
        y=projected_evidence(x.numpy(),g[0].detach().numpy())
        np.testing.assert_array_equal(y[:,:126].reshape(-1,18,7)[...,4:6],b.numpy()[...,4:6])
        np.testing.assert_array_equal(y[:,-2:],x.numpy()[:,-2:])
        self.assertTrue((fine_energy(y)<=fine_energy(x.numpy())+1e-8).all())
        chunks=[];state=None
        with torch.no_grad():
            for i in range(0,len(x),37):z,state=attenuation(head,x[None,i:i+37],state);chunks.append(z)
            torch.testing.assert_close(torch.cat(chunks,1),g.detach(),atol=2e-6,rtol=0)
if __name__=='__main__':unittest.main()
