import copy
from types import SimpleNamespace
import unittest
from on_demand_curriculum import canonical,digest
from train_n2_recovered_levels import reporting_history
from recover_n2_index_serialization import OLD_PLAN
NEW_PLAN="a"*64

def history(plan):
    return [{"attempt":1,"step":1,"exposure":[{"metadata":{"selection_deck":{"shared_plan_sha256":plan}}}]}]
def receipt(orig):
    return dict(historical_history_length=len(orig),historical_history_sha256=digest(canonical(orig)),
                migrated_level_plan_sha256=NEW_PLAN)
def test_exact_historical_only_translation_and_preserved_future():
    orig=history(OLD_PLAN);future=history(NEW_PLAN);src=orig+future
    before=copy.deepcopy(src)
    report=reporting_history(src,orig,receipt(orig),SimpleNamespace(plan_sha256=NEW_PLAN))
    assert src==before and report[0]==future[0] and report[1] is src[1]
def test_historic_bad_id_or_prefix_fails_closed():
    orig=history(OLD_PLAN);bad=history("b"*64)
    with unittest.TestCase().assertRaises(ValueError): reporting_history(bad,orig,receipt(orig),SimpleNamespace(plan_sha256=NEW_PLAN))
    with unittest.TestCase().assertRaises(ValueError): reporting_history(bad,bad,receipt(bad),SimpleNamespace(plan_sha256=NEW_PLAN))
    with unittest.TestCase().assertRaises(ValueError): reporting_history(orig,orig,receipt(orig),SimpleNamespace(plan_sha256="c"*64))
def test_future_old_plan_not_aliased():
    orig=history(OLD_PLAN);future=history(OLD_PLAN)
    report=reporting_history(orig+future,orig,receipt(orig),SimpleNamespace(plan_sha256=NEW_PLAN))
    assert report[1]["exposure"][0]["metadata"]["selection_deck"]["shared_plan_sha256"]==OLD_PLAN

if __name__=="__main__":
    for test in (test_exact_historical_only_translation_and_preserved_future,test_historic_bad_id_or_prefix_fails_closed,test_future_old_plan_not_aliased):test()
    print("3 recovery adapter tests passed")
