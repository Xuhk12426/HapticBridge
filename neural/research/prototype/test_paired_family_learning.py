"""Model-free metadata-only regression checks for paired frozen diagnostics."""
import copy
import unittest
import numpy as np
from paired_family_learning import paired,metric_values,nuisance_values,cluster_stats,compare


def row(role="effects", family="f", index=0, active=10, strict=5, invalid=False, direction=4, retained=2, energy=10.):
    d={"role":role,"family":family,"leakage_family":family,"index":index}
    d["digital"]={"active":active,"quiet":active,"onsets":active,"baseline_energy":100.,
                  "clean_energy":10.,"strict":strict if not invalid else 0,
                  "quiet_retained":strict if not invalid else 0,"onsets_retained":strict if not invalid else 0,
                  "invalid":invalid,"candidate_energy":energy if not invalid else None}
    if not invalid:
        d["digital"].update(directional_blocks=direction,direction_retained=retained)
    return d


class PairedTests(unittest.TestCase):
    def test_family_not_block_weighted(self):
        a=[row(family="f",active=10,strict=5),row(family="g",active=1000,strict=900)]
        b=[row(family="f",active=10,strict=10),row(family="g",active=1000,strict=900)]
        v=metric_values(paired(a,b),"effects","strict","active")
        self.assertTrue(np.allclose(v,[[.5,1.],[.9,.9]]))
        self.assertAlmostEqual(cluster_stats(v,reps=100)["delta"],.25)

    def test_invalid_directions_known_reference_or_excluded(self):
        a=[row(family="f"),row(family="g",invalid=True)]
        b=[row(family="f",invalid=True),row(family="g",invalid=True)]
        z=paired(a,b)
        self.assertTrue(np.allclose(metric_values(z,"effects","direction_retained","directional_blocks"),[[.5,0.]]))
        self.assertEqual(len(metric_values(z,"effects","strict","active")),2)
        self.assertIsNone(z[("effects","g")][0][0]["directional_blocks"])

    def test_nuisance_invalid_excluded_and_floor(self):
        a=[row(role="speech",family="f",energy=10.),row(role="speech",family="g",invalid=True)]
        b=[row(role="speech",family="f",energy=0.),row(role="speech",family="g")]
        v=nuisance_values(paired(a,b),"speech")
        self.assertTrue(np.allclose(v,[[10.,220.]]))
        self.assertIsNone(cluster_stats(v,median=True)["confidence95"])

    def test_duplicate_reference_and_missing_panel_fail_closed(self):
        x=row()
        with self.assertRaisesRegex(ValueError,"Duplicate"):
            paired([x,x],[x,x])
        y=copy.deepcopy(x);y["digital"]["active"]=9
        with self.assertRaisesRegex(ValueError,"Frozen reference"):
            paired([x],[y])
        with self.assertRaisesRegex(ValueError,"unavailable"):
            compare({"rows":[x],"unavailable":[]},{"rows":[x],"unavailable":[{"family":"g"}]},"n1")

if __name__=="__main__":unittest.main()
