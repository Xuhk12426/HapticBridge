"""Summary arithmetic only; actual renderer verification is a separate run."""
import unittest

from poc4_renderer_diagnostic import summarize


def row(family,clean,active,valid,baseline_strict,candidate_strict):
    data={'clean_energy':clean,'clean_threshold_active_blocks':active,
          'quiet_clean_active_blocks':0,'quiet_clean_energy':0,'visible_onsets':0,
          'baseline_energy':clean+1,'baseline_strict_retained_active_blocks':baseline_strict,
          'baseline_strict_retained_quiet_blocks':0,'baseline_quiet_energy':0,
          'baseline_onset_within_5ms':0}
    if valid:
        data.update(candidate_energy=clean/2+1,candidate_strict_retained_active_blocks=candidate_strict,
                    candidate_strict_retained_quiet_blocks=0,candidate_quiet_energy=0,
                    candidate_onset_within_5ms=0)
    return {'sources':[{'families':[family]}],'candidate_valid':valid,'renderer':data}


class SummaryTests(unittest.TestCase):
    def test_invalid_candidate_not_credited_and_family_macro(self):
        rows=[row('a',10,10,True,10,10),row('a',10,10,True,10,10),
              row('b',20,20,True,20,0),row('c',30,30,False,30,30)]
        result=summarize(rows)
        self.assertEqual(result['clean_active_blocks'],70)
        self.assertEqual(result['invalid_candidate_cases'],1)
        self.assertEqual(result['baseline']['clean_active_blocks_scored'],70)
        self.assertEqual(result['candidate']['clean_active_blocks_scored'],40)
        self.assertEqual(result['candidate']['strict_retained_active_blocks'],20)
        self.assertEqual(result['candidate']['family_macro_strict_retention'],.5)
        self.assertEqual(result['candidate']['family_macro_strict_retention_components'],2)
        self.assertEqual(result['candidate']['all_case_strict_reference_blocks'],70)
        self.assertEqual(result['candidate']['all_case_strict_retained_blocks'],20)
        self.assertAlmostEqual(result['candidate']['all_case_strict_retention_lower_bound'],20/70)
        self.assertAlmostEqual(result['candidate']['all_case_family_macro_strict_retention_lower_bound'],1/3)
        self.assertEqual(result['candidate']['all_case_family_macro_strict_components'],3)

    def test_reference_silent_is_not_retention(self):
        result=summarize([row('nuisance',0,0,True,0,0)])
        self.assertEqual(result['candidate']['clean_silent_cases_with_output'],1)
        self.assertEqual(result['candidate']['clean_silent_total_unwanted_energy'],1)
        self.assertIsNone(result['candidate']['family_macro_strict_retention'])


if __name__=='__main__':
    unittest.main()
