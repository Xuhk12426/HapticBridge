"""Generated fixtures; no actual model, data, or renderer execution."""
import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
import litecass_epoch6_fast_diagnostic as d
from test_litecass_dev_renderer import fixture,pass_pcm

class FastEpochTests(unittest.TestCase):
    def base(self,x,t,f,folder):
        row,clean,candidate=d.panel.observed_renderer(x,t,f,('dll','profile','dotnet'),folder,0)
        _,wt,_=d.original.fixed_window(x,t,f)
        row.update(index=0,scene='000001',segment=0,segment_start_sample=100,source_role_files={'sfx':{'sha256':'f'}},sources=[{'families':['scene']}],segment_hashes={'mix':d.original.tensor_hash(x),'targets':d.original.tensor_hash(t),'actual_sfx':d.original.tensor_hash(f)},actual_clean_rms_blocks=clean.tolist(),actual_candidate_rms_blocks=candidate.tolist(),actual_clean_control=d.panel.clean_support(wt,clean,row['renderer']))
        return row
    def test_reuse_only_exact_A_C_and_new_learned_render(self):
        x,t,f=fixture();stats={'modeled_bins':1}
        with tempfile.TemporaryDirectory() as td,patch.object(d.original.original_renderer.subprocess,'run',side_effect=pass_pcm):
            folder=Path(td);base=self.base(x,t,f,folder)
            prior=d.oracle.render_oracle(x,t,f,base,stats,('dll','profile','dotnet'),folder,d.REUSE_ARMS[0])
            with patch.object(d.oracle,'render_oracle',side_effect=AssertionError('exact A must not rerender')):
                reused=d.measure_arm(d.REUSE_ARMS[0],x,t,f,base,prior,stats,('dll','profile','dotnet'),folder)
            self.assertTrue(reused['renderer_reused_exact_candidate_bytes'])
            self.assertFalse(prior['renderer_reused_exact_candidate_bytes'])
            changed=f.copy();changed[0,100]=.4 # outside scored window but full hash differs
            with patch.object(d.oracle,'render_oracle',wraps=d.oracle.render_oracle) as run:
                result=d.measure_arm(d.REUSE_ARMS[0],x,t,changed,base,prior,stats,('dll','profile','dotnet'),folder)
                run.assert_called_once()
            self.assertFalse(result['renderer_reused_exact_candidate_bytes'])
            learned=d.measure_arm('learned_gpu1980',x,t,f,base,None,None,('dll','profile','dotnet'),folder)
            self.assertFalse(learned['renderer_reused_exact_candidate_bytes']);self.assertNotIn('spectral_mask_support',learned)
            self.assertEqual(learned['renderer']['candidate_strict_retained_active_blocks'],40)
    def test_scope_reject_pending_wrong_cursor_and_sha(self):
        old={'cursor':1980,'pending_validation':False,'validation':[{'update':1980}]}
        d.require_epoch6(old,'a'*64)
        for bad,sha in (({**old,'cursor':1900},'a'*64),({**old,'pending_validation':True},'a'*64),(old,'nope'),({**old,'validation':[{'update':1900}]},'a'*64)):
            with self.assertRaises(ValueError):d.require_epoch6(bad,sha)
if __name__=='__main__':unittest.main()
