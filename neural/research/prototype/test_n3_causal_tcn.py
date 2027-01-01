import unittest

import torch

from n3_causal_tcn import N3CausalTCN


def evidence(batch=1, frames=257):
    x=torch.zeros(batch,frames,N3CausalTCN.INPUT_DIM)
    bands=x[...,:126].reshape(batch,frames,18,7)
    t=torch.arange(frames,dtype=x.dtype).view(1,frames,1)
    bands[...,0]=.25+.03*torch.sin(t*.04)
    bands[...,1]=.19+.02*torch.cos(t*.03)
    bands[...,2]=.07
    bands[...,3]=.05
    bands[...,4]=.2
    bands[...,5]=.6
    bands[...,6]=.08
    x[...,-2]=3
    x[...,-1]=.8
    return x


class N3CausalTests(unittest.TestCase):
    def setUp(self):
        torch.set_num_threads(1)

    def test_selected_budget_and_context(self):
        model=N3CausalTCN(width=20,max_log_gain=[.1]*18)
        self.assertEqual(sum(p.numel() for p in model.parameters()),10918)
        self.assertEqual(model.past_context_frames,126)
        production=N3CausalTCN(width=34,max_log_gain=[.1]*18)
        self.assertEqual(sum(p.numel() for p in production.parameters()),27116)

    def test_identity_initialization_and_spatial_preservation(self):
        model=N3CausalTCN(width=20,max_log_gain=[.1]*18).eval()
        x=evidence()
        y,state,details=model(x,return_details=True)
        torch.testing.assert_close(y,x,atol=0,rtol=0)
        self.assertEqual(len(state),6)
        self.assertTrue(bool(((details['gain']>=torch.exp(torch.tensor(-.1))) &
                              (details['gain']<=torch.exp(torch.tensor(.1)))).all()))
        model.output.bias.data.fill_(1.)
        y,_,details=model(x,return_details=True)
        torch.testing.assert_close(y[...,4:6],x[...,4:6],atol=0,rtol=0)
        torch.testing.assert_close(y[...,-2:],x[...,-2:],atol=0,rtol=0)
        self.assertTrue(bool((details['gain']>1).all()))

    def test_stateful_parity_and_past_only_dependency(self):
        model=N3CausalTCN(width=20,max_log_gain=[.1]*18).eval()
        x=evidence(frames=311)
        with torch.no_grad():
            full,_=model(x)
            outputs=[];state=None;start=0
            for size in (1,7,31,5,128,3,19,64,53):
                if start>=x.shape[1]:break
                y,state=model(x[:,start:start+size],state)
                outputs.append(y);start+=size
            if start<x.shape[1]:
                y,state=model(x[:,start:],state);outputs.append(y)
            streamed=torch.cat(outputs,dim=1)
            torch.testing.assert_close(streamed,full,atol=2e-6,rtol=0)
            changed=x.clone();cut=143
            changed[:,cut:,0:2]=.75
            perturbed,_=model(changed)
            torch.testing.assert_close(full[:,:cut],perturbed[:,:cut],atol=2e-6,rtol=0)

    def test_cap_bounds_near_field_limit(self):
        model=N3CausalTCN(width=20,max_log_gain=[.2]*18).eval()
        x=evidence(frames=2)
        bands=x[...,:126].reshape(1,2,18,7)
        bands[...,0]=1.95;bands[...,1]=1.9;bands[...,2]=1.8;bands[...,3]=1.7;bands[...,6]=2.7
        model.output.bias.data.fill_(10.)
        y,_,details=model(x,return_details=True)
        self.assertLessEqual(float(y[...,0].max().detach()),2.)
        self.assertLessEqual(float(y[...,1].max().detach()),2.)
        self.assertLessEqual(float(y[...,6].max().detach()),3.)
        self.assertLess(float(details['gain'].max().detach()),1.1)

    def test_rejects_invalid_tactile_ranges(self):
        model=N3CausalTCN(width=20,max_log_gain=[.1]*18)
        x=evidence(frames=1);x[..., -2]=3.5
        with self.assertRaises(ValueError):model(x)


if __name__=='__main__':
    unittest.main()
