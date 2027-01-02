"""Generated analytical and original-metric tests, no model/data/real renderer."""
import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
import torch
import litecass_privileged_mask_diagnostic as d
from test_litecass_dev_renderer import fixture,pass_pcm

class PrivilegedMaskTests(unittest.TestCase):
    def test_real_phase_sensitive_mask_bounds_floor_nyquist(self):
        x=torch.ones((1,2,1025,1),dtype=torch.complex64);y=torch.zeros_like(x)
        y[0,0,0,0]=.5;y[0,0,1,0]=-.2;y[0,0,2,0]=2;y[0,0,3,0]=1j
        x[0,0,4,0]=0;y[0,0,4,0]=1
        x[0,0,5,0]=1e-11;y[0,0,5,0]=1
        x[0,0,6,0]=1j;y[0,0,6,0]=.25j
        y[0,0,-1,0]=1
        out,m,stats=d.phase_sensitive_mask(x,y)
        self.assertEqual(m[0,0,:7,0].tolist(),[.5,0.,1.,0.,0.,0.,.25])
        self.assertTrue(torch.equal(m[:,:,-1],torch.zeros_like(m[:,:,-1])))
        self.assertTrue(torch.all(out.abs()<=x.abs()))
        self.assertEqual(stats[0]['exact_zero_power_bins'],1);self.assertEqual(stats[0]['near_zero_nonzero_bins'],1)
        self.assertEqual(stats[0]['nyquist_target_spectral_energy'],1.)
    def test_actual_original_candidate_arithmetic_identity_fixture(self):
        x,t,f=fixture();f[:,d.original.SCORE_START:d.original.SCORE_START+240]=0
        with tempfile.TemporaryDirectory() as td,patch.object(d.original.original_renderer.subprocess,'run',side_effect=pass_pcm):
            r,clean,y=d.panel.observed_renderer(x,t,f,('dll','profile','dotnet'),Path(td),0)
            wx,wt,wf=d.original.fixed_window(x,t,f)
            r.update(actual_clean_rms_blocks=clean.tolist(),actual_candidate_rms_blocks=y.tolist(),actual_clean_control=d.panel.clean_support(wt,clean,r['renderer']))
            d.verify_actual_control(r,wt)
            self.assertEqual(d.exact_candidate_metrics(clean,y,wt),{k:v for k,v in r['renderer'].items() if k.startswith('candidate_')})
            r['renderer']['candidate_energy']+=1
            with self.assertRaises(ValueError):d.verify_actual_control(r,wt)
    def test_mask_origin_is_phase_sensitive_not_magnitude_ratio(self):
        x=torch.full((1,2,1025,1),1+1j,dtype=torch.complex64)
        y=torch.full_like(x,1-1j)
        out,m,_=d.phase_sensitive_mask(x,y)
        self.assertTrue(torch.equal(m,torch.zeros_like(m)))
        self.assertTrue(torch.equal(out,torch.zeros_like(out)))
if __name__=='__main__':unittest.main()
