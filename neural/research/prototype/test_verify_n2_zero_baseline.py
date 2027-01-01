"""Metadata/state-only fixtures for the separate zero-baseline rollback contract."""
import copy
from pathlib import Path
import unittest
from unittest.mock import patch

import torch
import train_expanded_curriculum as old
import verify_n2_zero_baseline as check
from continue_expanded_curriculum import contract_parent, PARENT_FILES, PARENT_SCOPE, PARENT_LOSS


class ZeroBaselineContractTests(unittest.TestCase):
    def setUp(self):
        self.panel=old.canonical([{"role":"music","family":"f","index":0},
                                  {"role":"effects","family":"g","index":0,"unavailable":"fixture"}])
        self.files={f:f+"-sha" for f in PARENT_FILES}
        cfg={"stage":"n2","phase":1,"scope":PARENT_SCOPE,"loss":PARENT_LOSS,
             "quiet_rms":old.QUIET_RMS,"seed":old.SEED,"dev_seed":old.SEED+79,
             "music_replay_every":1,"roles":["music","effects"],
             "parent_checkpoint_sha256":check.ANCESTOR_SHA,"parent_step":200,
             "index_sha256":list(check.BASE_HASHES),"source_files":dict(self.files),
             "renderer":dict(check.RENDERER_PIN),"lr":.001}
        model={"w":torch.tensor([0.,-.0,1.])}
        opt={"param_groups":[{"params":[0],"lr":.001}],
             "state":{0:{"step":torch.tensor(200.),"exp_avg":torch.tensor([.1,.2,.3]),
                         "exp_avg_sq":torch.tensor([.01,.04,.09])}}}
        ev={"summary":{"music":{"fixture":True}},"rows":[{"role":"music","family":"f","index":0}],
            "unavailable":[{"role":"effects","family":"g","index":0,"unavailable":"fixture"}],
            "phase1_component_checks":{k:False for k in check.GATE_KEYS},"phase1_component_pass":False}
        self.state={"config":cfg,"step":0,"attempts":0,"history":[],"evaluations":[{"step":0,"evaluation":ev}],
                    "panel_sha256":old.digest(self.panel),"model":model,"optimizer":opt,
                    "torch_rng":torch.tensor([1],dtype=torch.uint8),"python_rng":("fixture",)}
        self.ancestor={"cursor":200,"model":{"n2.w":model["w"].clone(),"n1.w":torch.tensor([9.])},
                       "optimizers":{"n2":copy.deepcopy(opt)}}
    def validate(self,state=None,ancestor=None,panel=None,hashes=None,files=None,pin=None):
        with patch.object(check,"PANEL_SHA",old.digest(self.panel)):
            return check.contract_zero_baseline(
                self.state if state is None else state,self.ancestor if ancestor is None else ancestor,
                self.panel if panel is None else panel,check.BASE_HASHES if hashes is None else hashes,
                self.files if files is None else files,check.RENDERER_PIN if pin is None else pin)
    def test_exact_zero_actual_evaluation_and_ancestor(self):
        cfg,panel,ev,counts=self.validate()
        self.assertFalse(ev["phase1_component_pass"])
        self.assertEqual(counts,{"model_tensor_count":1,"optimizer_tensor_count":3,
                                 "adam_parameter_states":1,"adam_global_step":200})
        self.assertEqual(panel[1]["unavailable"],"fixture")
        # Existing positive-parent validator must continue to reject this state.
        with self.assertRaisesRegex(ValueError,"positive evaluated parent"):
            contract_parent(self.state,"n2",self.panel,check.BASE_HASHES,self.files,check.RENDERER_PIN)
    def test_reject_nonzero_or_fake_eval(self):
        for field in ("step","attempts"):
            s=copy.deepcopy(self.state);s[field]=1
            with self.assertRaisesRegex(ValueError,"zero-local-step"):self.validate(state=s)
        s=copy.deepcopy(self.state);s["evaluations"]=[]
        with self.assertRaisesRegex(ValueError,"stored zero-step"):self.validate(state=s)
        s=copy.deepcopy(self.state);s["evaluations"][0]["evaluation"]["phase1_component_pass"]=True
        with self.assertRaisesRegex(ValueError,"failed gate"):self.validate(state=s)
        s=copy.deepcopy(self.state);s["evaluations"][0]["evaluation"]["rows"]=[]
        with self.assertRaisesRegex(ValueError,"row coverage"):self.validate(state=s)
    def test_exact_bytes_for_parent_model_and_adam(self):
        s=copy.deepcopy(self.state);s["model"]["w"][1]=0.0 # signed-zero change, numerical equality
        with self.assertRaisesRegex(ValueError,"Tensor bytes differ"):self.validate(state=s)
        s=copy.deepcopy(self.state);s["optimizer"]["state"][0]["exp_avg"][1]+=.0001
        with self.assertRaisesRegex(ValueError,"Tensor bytes differ"):self.validate(state=s)
        s=copy.deepcopy(self.state);s["optimizer"]["param_groups"][0]["lr"]+=.0001
        with self.assertRaisesRegex(ValueError,"Scalar float bytes differ"):self.validate(state=s)
        a=copy.deepcopy(self.ancestor);a["cursor"]=199
        with self.assertRaisesRegex(ValueError,"Adam200 step"):self.validate(ancestor=a)
        a=copy.deepcopy(self.ancestor);a["optimizers"]["n2"]["state"][0]["step"]=torch.tensor(199.)
        with self.assertRaisesRegex(ValueError,"Tensor bytes differ"):self.validate(ancestor=a)
    def test_exact_metadata_bindings(self):
        with self.assertRaisesRegex(ValueError,"five ordered"):
            self.validate(hashes=list(reversed(check.BASE_HASHES)))
        with self.assertRaisesRegex(ValueError,"source bytes drift"):
            self.validate(files={**self.files,PARENT_FILES[0]:"changed"})
        with self.assertRaisesRegex(ValueError,"renderer/profile"):
            self.validate(pin={**check.RENDERER_PIN,"core":"changed"})
        with self.assertRaisesRegex(ValueError,"dev-plan bytes"):
            self.validate(panel=self.panel+b" ")
        s=copy.deepcopy(self.state);s["config"]["parent_step"]=0
        with self.assertRaisesRegex(ValueError,"ancestor lineage"):
            self.validate(state=s)
    def test_explicit_pinned_acknowledgement_fail_before_file_open(self):
        kwargs=dict(baseline=Path("/not-used"),baseline_sha=check.BASELINE_SHA,
                    ancestor=Path("/not-used"),ancestor_sha=check.ANCESTOR_SHA,
                    panel_path=Path("/not-used"),base_indexes=[],train_indexes=[],
                    renderer=(None,None,None))
        with self.assertRaisesRegex(ValueError,"Explicit"):
            check.verify_rollback(**kwargs,allow_zero_baseline=False)
        with self.assertRaisesRegex(ValueError,"pinned verified"):
            check.verify_rollback(**(kwargs|{"baseline_sha":"0"*64}),allow_zero_baseline=True)
    def test_exact_tree_rejects_dtype_sequence_nonfinite(self):
        with self.assertRaisesRegex(ValueError,"dtype"):
            check.exact_tree_equal(torch.tensor([1.]),torch.tensor([1.],dtype=torch.float64))
        with self.assertRaisesRegex(ValueError,"Sequence"):
            check.exact_tree_equal([1,2],(1,2))
        with self.assertRaisesRegex(ValueError,"Nonfinite"):
            check.exact_tree_equal(torch.tensor([float("nan")]),torch.tensor([float("nan")]))

if __name__=="__main__":unittest.main()
