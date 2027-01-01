import unittest
import hashlib
import json
import numpy as np
import torch
from poc4_residual_diagnostic import measure, connected_groups, actual_and_clean, prepare_panel, decode_validation, macro, paired_delta
from train_n1_n2_binary import bounded_panel
from n1_n2_poc import TwoStageCascade, SoloStage
from causal_separator import full_sequence
from train_preliminary import SPAN, CONTEXT, SCORE

class ResidualDiagnosticTests(unittest.TestCase):
    def test_silent_quiet_blocks_are_not_omitted(self):
        y = np.zeros((2, SPAN), np.float32); p = y.copy(); x = y.copy()
        y[:, CONTEXT:CONTEXT+240] = 1e-5
        p[:, CONTEXT:CONTEXT+480] = 1e-4
        result = measure(p,y,x)
        self.assertEqual(result['strata']['quiet']['blocks'], 1)
        self.assertEqual(result['strata']['zero']['blocks'], SCORE//240-1)
        self.assertGreater(result['strata']['zero']['output_energy'],0)
        self.assertGreater(result['strata']['quiet']['relative_error_power'],0)
        self.assertEqual(result['all']['blocks'],SCORE//240)

    def test_transitive_families_not_alias_votes(self):
        rows=[{'sources':[{'families':a,'role':'fx'}]} for a in (['a','b'],['b','c'],['c'],['d'])]
        self.assertEqual(sorted(map(len,connected_groups(rows))),[1,3])

    def test_family_macro_not_dominated_by_loud_case_and_absence_not_dropped(self):
        def example(ref, err):
            return dict(blocks=1,target_energy=ref,output_energy=err,error_energy=err,mixture_energy=ref+10,
                        relative_error_power=err/ref if ref else None,error_mixture_power_ratio=err/(ref+10))
        rows=[]
        for ref,err in [(1,1),(10000,0)]:
            allv=example(ref,err); zero=example(0,2)
            metrics={'m':{'all':allv,'strata':{'zero':zero,'quiet':dict(zero,blocks=0),'ordinary':allv}}}
            rows.append({'sources':[{'families':['same'],'role':'fx'}],'metrics':metrics})
        r=macro(rows,['m'])['m']
        self.assertAlmostEqual(r['all']['macro_relative_error_power'],.5)
        self.assertLess(r['all']['groups'][0]['pooled_relative_error_power'],.001)
        self.assertIsNone(r['zero']['macro_relative_error_power'])
        self.assertAlmostEqual(r['zero']['macro_error_mixture_power_ratio'],.2)
        self.assertEqual(r['quiet']['components_with_blocks'],0)
        delta=paired_delta(rows[0]['metrics']['m'],rows[0]['metrics']['m'])
        self.assertEqual(delta['strata']['zero']['error_mixture_power_ratio_delta'],0)
        self.assertIsNone(delta['strata']['zero']['relative_error_power_delta'])
        silent=np.zeros((2,SPAN),np.float32); output=silent.copy(); output[:,CONTEXT:CONTEXT+240]=.1
        delta=paired_delta(measure(output,silent,silent),measure(silent,silent,silent))
        self.assertGreater(delta['all']['output_energy_delta'],0)
        self.assertGreater(delta['all']['error_energy_delta'],0)
        self.assertIsNone(delta['all']['error_mixture_power_ratio_delta'])

    def test_exact_panel_and_validation_only(self):
        sources=[]
        for i,(split,role) in enumerate((s,r) for s in ('train','val','test') for r in ('dx','mx','fx')):
            sources.append(dict(id=f's{i}',split=split,role=role,families=[f'f{i}'],sha256=hashlib.sha256(str(i).encode()).hexdigest(),provenance='numeric metadata fixture only'))
        manifest=json.dumps({'schema':'HB-PRELIMINARY-CURRICULUM-1','sources':sources}).encode()
        panel,_=bounded_panel(manifest)
        run=dict(schema='HB-N1N2-BINARY-POC-4',updates=200,manifest_sha256=hashlib.sha256(manifest).hexdigest(),training_panel_sha256=hashlib.sha256(panel).hexdigest())
        buckets=prepare_panel(manifest,panel,run)
        self.assertEqual(set(buckets),{('val','dx'),('val','mx'),('val','fx')})
        with self.assertRaises(ValueError):prepare_panel(manifest,panel+b' ',run)
        with self.assertRaises(ValueError):prepare_panel(manifest,panel,dict(run,updates=199))
        with self.assertRaises(ValueError):decode_validation(None,{('test','fx'):[]})

    def test_actual_cascade_uses_single_wola_and_common_gain(self):
        torch.set_num_threads(1); torch.manual_seed(2)
        model=TwoStageCascade(4).eval()
        target=np.zeros((3,2,SPAN),np.float32)
        target[1]=.2;target[2]=.3;target[0]=-.1
        x=target.sum(0)
        gx,gy,actual,clean,gain=actual_and_clean(model,x,target)
        self.assertEqual(gain,1.)
        with torch.no_grad():
            expected=full_sequence(model,torch.from_numpy(gx[None]))[0].numpy()
            clean_expected=full_sequence(SoloStage(model.n2,'n2'),torch.from_numpy((gy[1]+gy[2])[None]))[0].numpy()
        np.testing.assert_array_equal(actual,expected)
        np.testing.assert_array_equal(clean,clean_expected)
        np.testing.assert_allclose(actual.sum(0),gx,atol=2e-6)
        # Clean residual exceeds unity despite cancellation in the mixture.
        target[1]=.8;target[2]=.7;target[0]=-.7
        x=target.sum(0)
        gx,gy,_,_,gain=actual_and_clean(model,x,target)
        self.assertLess(gain,1.)
        np.testing.assert_allclose(gx,gy.sum(0),atol=1e-6)
        self.assertLessEqual(float(np.max(np.abs(gy[1]+gy[2]))),1.)

if __name__=='__main__': unittest.main()
