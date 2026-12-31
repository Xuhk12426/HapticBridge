"""Adversarial development evidence for the preliminary trainer, no device I/O."""
import copy
from pathlib import Path
import tempfile
import unittest
from curriculum import current, decision, stage_decision
from train_preliminary import renderer_identity


def row(*roles):
    fx = 'fx' in roles
    return dict(active=list(roles), fx_output_rms=.1, mix_rms=1., fx_relative_error=.1,
                physical=dict(count=10, strict_retained_bins=9),
                actual_renderer=dict(scored_blocks=40, clean_threshold_active_blocks=10 if fx else 0,
                                     candidate_strict_retained_active_blocks=7 if fx else 0,
                                     clean_energy=100. if fx else 0., baseline_energy=100.,
                                     candidate_energy=100. if fx else 4.))


class TactileGateTests(unittest.TestCase):
    def setUp(self):
        self.dev = dict(isolated=dict(rows=[row('dx'),row('mx'),row('fx')]),
                        pairs=dict(rows=[row('dx','fx'),row('mx','fx')]))

    def test_acoustics_alone_never_authorize(self):
        del self.dev['isolated']['rows'][0]['actual_renderer']
        self.assertIsNone(decision('isolated',self.dev)['advance'])
        with self.assertRaisesRegex(ValueError,'Missing actual renderer'):
            stage_decision('isolated',self.dev)

    def test_recheck_isolation_at_pairs(self):
        self.assertEqual(stage_decision('isolated',self.dev)['advance'],'pairs')
        self.assertFalse(stage_decision('pairs',self.dev)['failed'])
        self.dev['isolated']['rows'][2]['actual_renderer']['candidate_strict_retained_active_blocks']=6
        self.assertIsNone(stage_decision('isolated',self.dev)['advance'])
        self.assertIn('isolated/tactile_retention',stage_decision('pairs',self.dev)['failed'])

    def test_each_pair_requires_own_support(self):
        self.dev['pairs']['rows'][0]['actual_renderer']['candidate_strict_retained_active_blocks']=4
        self.assertEqual(stage_decision('pairs',self.dev)['failed'],['pairs/dx_tactile_retention'])
        self.dev['pairs']['rows'][1]['actual_renderer'].update(
            candidate_strict_retained_active_blocks=0,clean_threshold_active_blocks=0)
        self.assertIn('pairs/mx_tactile_retention',stage_decision('pairs',self.dev)['failed'])

    def test_each_nuisance_and_raw_silence(self):
        for i,role in enumerate(('dx','mx')):
            dev=copy.deepcopy(self.dev)
            r=dev['isolated']['rows'][i]['actual_renderer']
            r['candidate_energy']=4.1
            label='isolated/'+role+'_tactile_leak'
            self.assertEqual(stage_decision('isolated',dev)['failed'],[label])
            r.update(candidate_energy=0,baseline_energy=0)
            self.assertIn(label,stage_decision('isolated',dev)['failed'])
            dev['isolated']['rows'].append(row(role))
            r['candidate_energy']=.001
            self.assertIn(label+'_silent_raw_energy',stage_decision('isolated',dev)['failed'])

    def test_nonfinite_and_impossible_data(self):
        r=self.dev['isolated']['rows'][2]['actual_renderer']
        for key,value in [('candidate_energy',float('nan')),('clean_energy',-1),
                          ('candidate_strict_retained_active_blocks',11),
                          ('scored_blocks',39),('candidate_energy',0)]:
            old=r[key]
            r[key]=value
            with self.assertRaises(ValueError):
                stage_decision('isolated',self.dev)
            r[key]=old

    def test_stale_verdict_and_after_failure(self):
        verdict=stage_decision('isolated',self.dev)
        history=[dict(stage='isolated',step=1,decision=verdict,development=self.dev)]
        self.assertEqual(current(history,1),'pairs')
        self.dev['isolated']['rows'][0]['actual_renderer']['candidate_energy']=100
        with self.assertRaisesRegex(ValueError,'verdict mismatch'):
            current(history,1)
        history[0]['decision']=stage_decision('isolated',self.dev)
        self.assertIsNone(current(history,1))
        with self.assertRaisesRegex(ValueError,'Invalid progression'):
            current(history+[dict(stage='pairs',step=2)],1)

    def test_core_assembly_is_part_of_provenance(self):
        with tempfile.TemporaryDirectory() as d:
            dll,profile,core=[Path(d)/name for name in ('NeuralLab.dll','profile.json','HapticBridge.Core.dll')]
            for p in (dll,profile,core):
                p.write_bytes(b'a')
            before=renderer_identity((dll,profile,'dotnet'))
            core.write_bytes(b'b')
            self.assertNotEqual(before,renderer_identity((dll,profile,'dotnet')))
