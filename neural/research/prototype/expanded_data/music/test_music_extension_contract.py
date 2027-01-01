"""Metadata-only candidate selection and nuisance acceptance contract checks."""
import unittest
from score_n2_music_extension import validate_selection,checks,SCHEMA,PANEL_SHA,BASE_HASHES
class Contract(unittest.TestCase):
 def setUp(self):
  self.s=dict(schema=SCHEMA,stage='n2',checkpoint_sha256='a'*64,selected_global_step=400,base_index_sha256=BASE_HASHES,additive_train_index_sha256=[],supplemental_panel_sha256=PANEL_SHA,supplemental_candidate_scores_accessed_before_selection=False,selection_basis='Selected using first frozen development only')
 def test_exact_selection(self):validate_selection(self.s,'a'*64,400,BASE_HASHES,[])
 def test_reject_changed_candidate(self):
  with self.assertRaises(ValueError):validate_selection(self.s,'b'*64,400,BASE_HASHES,[])
 def test_reject_prior_supplemental_scores(self):
  self.s['supplemental_candidate_scores_accessed_before_selection']=True
  with self.assertRaises(ValueError):validate_selection(self.s,'a'*64,400,BASE_HASHES,[])
 def test_reject_delta_change(self):
  with self.assertRaises(ValueError):validate_selection(self.s,'a'*64,400,BASE_HASHES,['c'*64])
 def test_gate_support_not_superficial(self):
  a=dict(positive_baseline_components=33,zero_candidate_with_positive_baseline=False,digital_attenuation_db=14.99,positive_baseline_family_median_attenuation_db=16,silent_baseline_false_active_blocks=1,invalid=0)
  z=checks(a,47,47);self.assertTrue(z['positive_support_30']);self.assertFalse(z['nuisance_attenuation']);self.assertFalse(z['silent_baseline_no_false_activation'])
if __name__=='__main__':unittest.main()
