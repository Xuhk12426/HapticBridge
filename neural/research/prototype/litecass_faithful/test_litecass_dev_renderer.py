"""Synthetic alignment and existing metric arithmetic only; no actual renderer/model run."""
import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
import litecass_dev_renderer as d

def fixture():
    n=d.data.SEGMENT_SAMPLES
    t=np.zeros((3,2,n),dtype=np.float32);t[0]=.01;t[1]=.02
    t[2,0]=.001;t[2,1]=.002
    x=t.sum(0,dtype=np.float32)
    return x,t,t[2].copy()

def pass_pcm(cmd,**kwargs):
    # Numeric identity fixture only. Actual unchanged metric Python executes;
    # no claim that the real digital renderer behaves as an identity.
    Path(cmd[4]).write_bytes(Path(cmd[3]).read_bytes())

class DevRendererTests(unittest.TestCase):
    def test_fixed_center_grid_and_actual_sfx_alignment(self):
        x,t,f=fixture();f[0,d.SCORE_START]=.123
        wx,wt,wf=d.fixed_window(x,t,f)
        self.assertEqual(d.SCORE_START,126000);self.assertEqual(d.WINDOW_START,121200);self.assertEqual(d.WINDOW_END,136240)
        self.assertEqual(wf.shape,(2,15040));self.assertEqual(wf[0,4800],np.float32(.123))
        self.assertEqual(wt[2,0,4800],np.float32(.001));self.assertEqual(wx[0,4800],x[0,d.SCORE_START])
        with self.assertRaises(ValueError):d.fixed_window(x+np.float32(.01),t,f)
    def test_unchanged_metric_reuse_identity_and_invalid_lower_bound(self):
        x,t,f=fixture()
        with tempfile.TemporaryDirectory() as td,patch.object(d.original_renderer.subprocess,'run',side_effect=pass_pcm):
            path=Path(td);r=d.measure_case(x,t,f,('dll','profile','dotnet'),path,0)
            self.assertTrue(r['reference_valid']);self.assertTrue(r['candidate_valid'])
            self.assertEqual(r['renderer']['clean_threshold_active_blocks'],40)
            self.assertEqual(r['renderer']['candidate_strict_retained_active_blocks'],40)
            self.assertEqual(r['renderer']['candidate_strict_retained_quiet_blocks'],40)
            self.assertEqual(r['renderer']['candidate_strict_retained_directional_blocks'],40)
            self.assertEqual(r['window_hashes']['actual_candidate_sfx'],d.tensor_hash(f[:,d.WINDOW_START:d.WINDOW_END]))
            f[0,d.SCORE_START]=1.;bad=d.measure_case(x,t,f,('dll','profile','dotnet'),path,1)
            self.assertFalse(bad['candidate_valid']);self.assertTrue(bad['reference_valid'])
            self.assertEqual(bad['pcm_issues']['candidate_sfx']['routed_invalid_samples'],1)
            self.assertFalse(any(k.startswith('candidate_') for k in bad['renderer']))
            for i,row in enumerate((r,bad)):row.update(index=i,sources=[{'families':['same scene']}])
            s=d.summarize_cases([r,bad]);self.assertEqual(s['original_renderer_metrics']['candidate']['all_case_strict_retention_lower_bound'],.5)
            self.assertEqual(s['direction_and_timing_all_reference']['candidate']['directional_retention_lower_bound'],.5)
    def test_nuisance_only_and_invalid_reference(self):
        x,t,f=fixture();t[2,:,d.SCORE_START:d.SCORE_START+240]=0;x=t.sum(0,dtype=np.float32)
        with tempfile.TemporaryDirectory() as td,patch.object(d.original_renderer.subprocess,'run',side_effect=pass_pcm) as run:
            r=d.measure_case(x,t,f,('dll','profile','dotnet'),Path(td),0)
            self.assertEqual(r['nuisance']['clean_silent_nuisance_blocks'],1)
            self.assertEqual(r['nuisance']['candidate_nuisance_positive_blocks'],1)
            t[2,0,d.SCORE_START]=1.;x=t.sum(0,dtype=np.float32);count=run.call_count
            bad=d.measure_case(x,t,f,('dll','profile','dotnet'),Path(td),1)
            self.assertFalse(bad['reference_valid']);self.assertIsNone(bad['renderer']);self.assertEqual(run.call_count,count)
if __name__=='__main__':unittest.main()
