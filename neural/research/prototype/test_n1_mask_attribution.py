import unittest
import copy
import numpy as np
import torch
from subband import Head
from n1_mask_attribution import (rolling_max_at,crop_metrics,source_census,feature_record,frozen_case,
    audit_census,choose_cases,CENSUS_V1_SHA,SCOPE,PARENT_SHA,PEAK,CREST_DB)
from train_preliminary import CONTEXT,SCORE,SPAN


class Tests(unittest.TestCase):
    def test_rolling_max_exact_arbitrary_starts(self):
        g=np.random.default_rng(17);x=g.random(997,dtype=np.float32);starts=np.array([0,2,28,29,30,70,968])
        np.testing.assert_array_equal(rolling_max_at(x,starts,29),[x[i:i+29].max() for i in starts])

    def test_natural_crop_census_and_cap(self):
        x=np.zeros((2,SPAN+500),np.float32);x[:,CONTEXT+800:CONTEXT+810]=.9
        x[:,CONTEXT+10:CONTEXT+15]=.002
        r={'id':'controlled','role':'fx','scored_valid_starts':[0,200,500]}
        info,w=source_census(r,x)
        self.assertEqual(info['near_rail_high_crest_windows'],3)
        self.assertTrue(info['selected_is_high'])
        self.assertEqual(info['cap'],1)
        self.assertAlmostEqual(float(np.abs(w).max()),.9,6)
        f=feature_record(w)
        self.assertGreater(f['log1p_mag'][-1],0)

    def test_frozen_census_rejects_drift(self):
        train={('train',role):[{'id':role,'role':role,'families':[role]}] for role in ('dx','mx','fx')}
        rows=[{'id':role,'role':role,'component':role,'selected_is_high':False,
               'selected_is_near':False,'score_peak':.2,'crest_db':9.,'score_rms':.01,
               'start':0,'cap':1.} for role in ('dx','mx','fx')]
        run={'manifest_sha256':'a','selection_sha256':'b','parent_checkpoint_sha256':PARENT_SHA}
        f={'scope':SCOPE,'mode':'census','script_sha256':CENSUS_V1_SHA,
           'checkpoint_sha256':PARENT_SHA,'manifest_sha256':'a','selection_sha256':'b',
           'decoded_train_sources':3,'peak_threshold':PEAK,'crest_db_threshold':CREST_DB,
           'validation_files_accessed':0,'test_files_accessed':0,'census':rows,
           'attribution_cases':choose_cases(rows,{r['id']:r['component'] for r in rows},2)}
        self.assertEqual(audit_census(f,run,train),{'dx','fx'})
        for mutate in (lambda x:x.update(script_sha256='forged'),
                       lambda x:x['census'][0].update(component='fx'),
                       lambda x:x['attribution_cases'][0].update(start=2),
                       lambda x:x['census'].append(copy.deepcopy(x['census'][0])),
                       lambda x:x.update(checkpoint_sha256='forged'),
                       lambda x:x.update(test_files_accessed=1)):
            bad=copy.deepcopy(f);mutate(bad)
            with self.assertRaises(ValueError):audit_census(bad,run,train)

    def test_exact_frozen_mask_and_wola_streaming(self):
        torch.manual_seed(22);torch.set_num_threads(1)
        # Tiny numeric fixture checks actual code mechanics, no training or quality claims.
        head=Head(4,1,phase=True,signed=True,frequency_layout='ordered').eval()
        t=np.arange(SPAN,dtype=np.float32);w=np.stack([.9*np.sin(t*.09),.64*np.cos(t*.12)]).astype(np.float32)
        with torch.inference_mode():r=frozen_case(head,w,'fx')
        self.assertLess(r['identity_max_abs_error'],3e-6)
        self.assertLess(r['actual_max_abs_error'],3e-6)
        self.assertLess(r['stream_max_abs_error'],5e-6)
        self.assertEqual(set(r['actual_excursion_attribution']),{'context','score','suffix'})


if __name__=='__main__':unittest.main()
