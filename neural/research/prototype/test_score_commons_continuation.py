"""Synthetic metadata-contract fixtures only; no model, audio or optimization."""
import copy,unittest
import continue_expanded_curriculum as cont
import train_expanded_curriculum as old
from score_commons_continuation import verify_continuation

class ContractTests(unittest.TestCase):
 def fixture(self):
    stage='n1';pin={'core':'c','dll':'d','profile':'p'};base=['b'*64];add=['a'*64];sha='1'*64
    files=cont.source_hashes()
    parent_cfg={'stage':stage,'phase':1,'scope':cont.PARENT_SCOPE,'loss':cont.PARENT_LOSS,'quiet_rms':old.QUIET_RMS,
      'seed':old.SEED,'dev_seed':old.SEED+79,'music_replay_every':4,'parent_checkpoint_sha256':old.PARENT_N1,
      'parent_step':720,'index_sha256':base,'source_files':{f:files[f] for f in cont.PARENT_FILES},'renderer':pin,
      'roles':['speech','effects','music'],'lr':.001,'threads':1}
    row={'role':'effects','family':'fixture','index':0}
    panel=old.canonical([row]);panel_hash=old.digest(panel)
    keys={'independent_support','physical_retention','quiet_retention','nuisance_attenuation','no_invented_output','onsets','direction_if_supported','no_invalid_or_missing'}
    ev={'summary':{'effects':{'strict':[0,1]}},'rows':[row],'unavailable':[],
       'phase1_component_checks':dict.fromkeys(keys,False),'phase1_component_pass':False}
    history=[{'attempt':1,'step':1,'exposure':['metadata-only-fixture']}]
    parent={'config':parent_cfg,'panel_sha256':panel_hash,'step':1,'attempts':1,'history':history,
       'evaluations':[{'step':1,'evaluation':ev}], 'torch_rng':'fixture','python_rng':'fixture'}
    cfg={'schema':cont.SCHEMA_VERSION,'stage':stage,'phase':1,'selection_schema':cont.SCHEMA,
      'original_parent_config':parent_cfg,'source_files':files,'renderer':pin,'base_index_sha256':base,
      'additive_train_index_sha256':add,'parent_panel_sha256':panel_hash,'parent_global_step':721,
      'additional_update_budget':1,'check_every':200}
    for key in ('roles','seed','dev_seed','loss','lr','threads','quiet_rms','music_replay_every'):cfg[key]=parent_cfg[key]
    evaluations=[{'step':0,'global_step':721,'evaluation':ev},{'step':1,'global_step':722,'evaluation':ev}]
    state={'config':cfg,'panel_sha256':panel_hash,'step':1,'attempts':1,'history':history,'evaluations':evaluations}
    metrics={'config':copy.deepcopy(cfg),'verified_updates':1,'global_step':722,'attempts':1,
       'evaluations':[{'step':v['step'],'global_step':v['global_step'],'summary':copy.deepcopy(v['evaluation']['summary']),
        'unavailable':len(v['evaluation']['unavailable']),'phase1_component_checks':copy.deepcopy(v['evaluation']['phase1_component_checks']),
        'phase1_component_pass':v['evaluation']['phase1_component_pass']} for v in evaluations],'checkpoint_sha256':sha}
    return state,parent,panel,base,add,pin,metrics,sha
 def test_evaluated_nonmultiple_final_boundary(self):
    self.assertEqual(verify_continuation(*self.fixture()),722)
 def test_renderer_and_original_config_mutations(self):
    for field in ('renderer','original_parent_config','selection_schema','source_files','base_index_sha256'):
      args=self.fixture();args[0]['config'][field]=None
      with self.subTest(field=field),self.assertRaises(ValueError):verify_continuation(*args)
 def test_receipt_and_missing_evaluation_rejected(self):
    args=self.fixture();args[-2]['checkpoint_sha256']='x'*64
    with self.assertRaises(ValueError):verify_continuation(*args)
    args=self.fixture();args[0]['evaluations'].pop()
    with self.assertRaises(ValueError):verify_continuation(*args)
    args=self.fixture();args[0]['step']=2
    with self.assertRaises(ValueError):verify_continuation(*args)
 def test_parent_panel_and_additive_index_rejected(self):
    args=list(self.fixture());args[2]=old.canonical([])
    with self.assertRaises(ValueError):verify_continuation(*args)
    args=list(self.fixture());args[4]=[]
    with self.assertRaises(ValueError):verify_continuation(*args)
if __name__=='__main__':unittest.main()
