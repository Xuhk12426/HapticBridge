import unittest
import numpy as np
from n1_mixture_renderer import score_outputs,summarize_mixed,valid_pcm,acoustic_metrics,SPAN,CONTEXT,SCORE

class MixedRendererMetricTests(unittest.TestCase):
    def setUp(self):
        self.dx=np.zeros((2,SPAN),dtype=np.float32);self.fx=self.dx.copy()
        self.dx[:,CONTEXT:CONTEXT+SCORE]=.03
        self.fx[:,CONTEXT+240:CONTEXT+480]=.003
        self.fx[:,CONTEXT+3*240:CONTEXT+4*240]=.05
        self.ref=np.zeros((40,2),dtype=np.float64);self.ref[1]=100;self.ref[3]=200

    def test_quiet_and_nuisance_denominators(self):
        candidate=self.ref.copy();candidate[0]=5
        m=score_outputs({'clean':self.ref,'candidate':candidate,'baseline':candidate},self.dx,self.fx)
        self.assertEqual(m['clean_threshold_active_blocks'],2)
        self.assertEqual(m['quiet_clean_active_blocks'],1)
        self.assertEqual(m['candidate_strict_retained_active_blocks'],2)
        self.assertEqual(m['candidate_strict_retained_quiet_blocks'],1)
        self.assertEqual(m['nuisance_only_blocks'],38)
        self.assertEqual(m['candidate_nuisance_only_positive_blocks'],1)
        self.assertEqual(m['candidate_nuisance_only_energy'],50.)

    def test_invalid_candidate_retains_reference_denominator(self):
        m=score_outputs({'clean':self.ref,'baseline':self.ref},self.dx,self.fx)
        row={'candidate_valid':False,'sources':[{'families':['speech-family']},{'families':['fx-family']}], 'renderer':m}
        s=summarize_mixed([row]);self.assertEqual(s['candidate']['all_case_strict_reference_blocks'],2)
        self.assertEqual(s['candidate']['all_case_strict_retained_blocks'],0)
        self.assertEqual(s['candidate']['all_case_quiet_reference_blocks'],1)
        self.assertEqual(s['nuisance_only_candidate_unscored_blocks'],38)

    def test_exact_target_and_rail(self):
        v=acoustic_metrics(self.fx,self.dx,self.dx,self.fx)
        self.assertEqual(v['fx_error_power_ratio'],0.)
        self.assertEqual(v['residual_fx_power_ratio'],1.)
        self.assertEqual(v['dx_error_power_ratio'],0.)
        self.assertTrue(valid_pcm(self.fx));x=self.fx.copy();x[0,0]=1.;self.assertFalse(valid_pcm(x))
