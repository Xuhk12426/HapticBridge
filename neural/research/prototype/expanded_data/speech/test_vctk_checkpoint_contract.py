"""Metadata contract tests only; no waveform/model scoring."""
import copy,json,sys,os
from pathlib import Path
import unittest
import evaluate_vctk_n1_extension as s
# Private inputs are never bundled with repository tests. Environment
# variables permit execution after authorized data recovery at any location.
HERE=Path(__file__).resolve().parent
repo_default=next((p for p in HERE.parents if (p/'neural/research/prototype').is_dir() and (p/'.git').exists()),HERE.parent/'HapticBridge')
REPO=Path(os.environ.get('HB_SPEECH_REPO',str(repo_default))).resolve()
R=Path(os.environ.get('HB_SPEECH_PRIVATE_ROOT',str(HERE))).resolve()
H=Path(os.environ.get('HB_SPEECH_HANDOFF_ROOT',str(R.parent/'handoff-input'))).resolve()
P=REPO/'neural/research/prototype'
B=Path(os.environ.get('HB_SPEECH_FIRST_INDEX_DIR',str(H/'expanded-first'))).resolve()
OLD=Path(os.environ.get('HB_SPEECH_ORIGINAL_RUN_DIR',str(H/'dot-results/expanded-phase1-n1'))).resolve()
F=[B/(n+'.json') for n in ('dnr-speech','effects','legacy','libri','music')]
D=R/'dnr_speech_index.train-delta-ordered.json';V=R/'vctk_speech_dev_index.json';PANEL=OLD/'dev-plan.json'
class Contract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        needed=[*F,D,V,PANEL,OLD/'config.json',P/'on_demand_curriculum.py']
        missing=[p.name for p in needed if not p.is_file()]
        if missing:
            raise unittest.SkipTest('Exact private speech contract inputs unavailable: '+', '.join(missing)+'. Set HB_SPEECH_PRIVATE_ROOT and HB_SPEECH_HANDOFF_ROOT; no test claim.')
        # A present but mismatched private input is a failure, not a skip.
        if [s.sha(x) for x in F]!=s.ORIGINAL_INDEX_SHAS or s.sha(V)!=s.INDEX_SHA or s.sha(PANEL)!=s.ORIGINAL_PANEL_SHA or s.sha(OLD/'config.json')!=s.ORIGINAL_CONFIG_SHA:
            raise ValueError('Private inputs present but exact frozen identity differs')
        if s.sha(D)!='97c55a91bf60a8878db1f769ed5cfa03397d2b176eabc13dc3a3e0c319410106':
            raise ValueError('Exact ordered private speech delta identity differs')
        sys.path.insert(0,str(P))
        from on_demand_curriculum import SourceBank
        cls.cfg=json.loads((OLD/'config.json').read_bytes());cls.panel=json.loads(PANEL.read_bytes());cls.bank=SourceBank.from_indexes(F);cls.ext=SourceBank.from_indexes(F+[D])
        fx={'supported_families':30,'quiet_supported_families':20,'strict_recall':.9,'family_macro_strict':.9,'quiet_recall':.9,'family_macro_quiet':.9,'unsupported_active_blocks':0,'onsets':[9,10],'direction_reversed':0,'directional_blocks':0,'direction_retained':0,'invalid':0}
        dx={'positive_baseline_components':30,'zero_candidate_with_positive_baseline':False,'digital_attenuation_db':15,'positive_baseline_family_median_attenuation_db':15,'silent_baseline_false_active_blocks':0,'invalid':0}
        cls.ev={'summary':{'effects':fx,'speech':dx,'music':{'invalid':0}},'rows':[{k:r[k] for k in ('role','family','index')} for r in cls.panel if 'unavailable' not in r],'unavailable':[r for r in cls.panel if 'unavailable' in r],'phase1_component_checks':dict.fromkeys(('independent_support','physical_retention','quiet_retention','nuisance_attenuation','no_invented_output','onsets','direction_if_supported','no_invalid_or_missing'),True),'phase1_component_pass':True}
        def hist(bank):
            r=next(x for x in bank.rows if x.split=='train')
            return [{'attempt':1,'step':1,'exposure':[{'role':r.role,'metadata':{'phase':1,'split':'train','sources':[{'id':r.id,'role':r.role,'source_sha256':r.sha256}]}}]}]
        cls.original={'step':1,'attempts':1,'config':cls.cfg,'panel_sha256':s.ORIGINAL_PANEL_SHA,'history':hist(cls.bank),'evaluations':[{'step':1,'evaluation':cls.ev}]}
        c={'schema':s.CONTINUATION_SCHEMA,'scope':'supplemental Phase-1 research continuation only','phase':1,'stage':'n1','selection_schema':'HB-PHASE1-ALTERNATING-RECORDING-DECK-1','renderer':s.EXPECTED_RENDERER,'source_files':s.CONTINUATION_FILES,'parent_panel_sha256':s.ORIGINAL_PANEL_SHA,'base_index_sha256':s.ORIGINAL_INDEX_SHAS,'parent_checkpoint_sha256':'a'*64,'parent_global_step':721,'original_parent_config':cls.cfg,'additional_update_budget':10,'additive_train_index_sha256':[s.sha(D)],'train_census':cls.ext.census()}
        c.update({k:cls.cfg[k] for k in ('roles','seed','dev_seed','loss','lr','threads','quiet_rms','music_replay_every')})
        cls.cont={'step':1,'attempts':1,'config':c,'panel_sha256':s.ORIGINAL_PANEL_SHA,'history':hist(cls.ext),'evaluations':[{'step':1,'global_step':722,'evaluation':cls.ev}]}
    def verify(self,z,base=F,additive=None,parent=None,ph=None):return s.validate_candidate(z,P,base,additive or [],PANEL,V,parent,ph)
    def test_original_data_contract(self):self.assertEqual(self.verify(self.original)['global_step'],721)
    def test_continuation_data_contract(self):self.assertEqual(self.verify(self.cont,additive=[D],parent=self.original,ph='a'*64)['global_step'],722)
    def test_order(self):
        with self.assertRaises(ValueError):self.verify(self.original,base=F[::-1])
    def test_wrong_parent(self):
        with self.assertRaises(ValueError):self.verify(self.cont,additive=[D],parent=self.original,ph='b'*64)
    def test_wrong_additive(self):
        with self.assertRaises(ValueError):self.verify(self.cont,additive=[V],parent=self.original,ph='a'*64)
    def test_gate(self):
        c=copy.deepcopy(self.cont);c['evaluations'][-1]['evaluation']['phase1_component_checks']['nuisance_attenuation']=False
        with self.assertRaises(ValueError):self.verify(c,additive=[D],parent=self.original,ph='a'*64)
    def test_exposure(self):
        c=copy.deepcopy(self.cont);c['history'][0]['exposure'][0]['metadata']['sources'][0]['id']=json.loads(V.read_bytes())['records'][0]['id']
        with self.assertRaises(ValueError):self.verify(c,additive=[D],parent=self.original,ph='a'*64)
if __name__=='__main__':unittest.main()
