"""Model/data-free independent learner protocol regressions."""
import copy,json,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import train_cuda_learner as l

CFG={'train_segments_per_epoch':660,'actual_batch':2,'validate_every':100}
class LearnerTests(unittest.TestCase):
    def test_original_schedule_and_cap(self):
        cursor=l.START;bounds=[]
        while cursor<l.STOP:
            cursor=l.next_boundary(cursor,CFG);bounds.append(cursor)
        self.assertEqual(bounds,[1400,1500,1650,1700,1800,1900,1980,2000,2100,2200,2310])
        with self.assertRaises(ValueError):l.next_boundary(l.STOP,CFG)
    def test_exact_authorization(self):
        a={**l.PROTOCOL,'cloud_first_batch_receipt_sha256':'a'*64,'cloud_first_batch_npz_sha256':'b'*64,'user_approved_provisional_only':True}
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'auth.json'
            def run(x):
                p.write_text(json.dumps(x));return l.authorization(SimpleNamespace(authorization=p,authorization_sha256=l.sha(p)))
            self.assertEqual(run(a),a)
            for k,v in [('stop_cursor',2640),('source_checkpoint_sha256','0'*64),('parent_review_before_each_interval',False),('canonical_adoption_authorized',True),('matched_120_gate_reclassified',True)]:
                b=copy.deepcopy(a);b[k]=v
                with self.assertRaises(ValueError):run(b)
    def test_review_exact_start_resume_and_refuse_unapproved(self):
        old={'cursor':l.START,'pending_validation':False,'config':CFG,'history':list(range(l.START)),'validation':[{'update':l.START,'metrics':{'waveform_loss':.1}}]}
        binding=l.review_binding(old,'a'*64,'b'*64)
        r={**binding,'parent_reviewed':True,'decision':'continue','technical_failure':False,'catastrophic_or_persistent_regression':False,'two_epoch_stop_condition':False,'review_notes':'independent example review','quiet_renderer_evidence':'unavailable; no qualification claim','per_scene_inspection_status':'baseline source','canonical_adoption_authorized':False}
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);p=root/'review.json';out=root/'learner';out.mkdir()
            def args(v,cursor=l.START,sha='a'*64):
                p.write_text(json.dumps(v));return SimpleNamespace(review=p,review_sha256=l.sha(p),authorization_sha256='b'*64,resume_sha256=sha,max_additional_updates=1400-cursor,output=out)
            first=args(r);self.assertEqual(l.review_interval(first,old),r)
            recovered=copy.deepcopy(old);recovered['cursor']=1350;recovered['history']+=list(range(l.START,1350))
            self.assertEqual(l.review_interval(args(r,1350,'c'*64),recovered),r)
            bad=copy.deepcopy(r);bad['decision']='stop'
            with self.assertRaises(ValueError):l.review_interval(args(bad),old)
            bad=copy.deepcopy(r);bad['review_notes']='new unarchived review'
            with self.assertRaises(ValueError):l.review_interval(args(bad,1350,'c'*64),recovered)
            bad=copy.deepcopy(recovered);bad['history'][1]=-1
            with self.assertRaises(ValueError):l.review_interval(args(r,1350,'c'*64),bad)
            bad=copy.deepcopy(r);bad['next_cursor']=1500
            with self.assertRaises(ValueError):l.review_interval(args(bad),old)
    def test_off_schedule_validated_stop_cannot_restart(self):
        old={'cursor':1350,'pending_validation':False,'config':CFG,'history':list(range(1350)),'validation':[{'update':1350}]}
        with self.assertRaises(ValueError):l.review_binding(old,'a'*64,'b'*64)
        r={'schema':l.REVIEW_SCHEMA,'authorization_sha256':'b'*64,'checkpoint_sha256':'a'*64,'start_cursor':1350,'next_cursor':1400,'whole_epoch_boundary':False,'history_sha256':l.remote.state_digest(old['history']),'validation_ledger_sha256':l.remote.state_digest(old['validation']),'parent_reviewed':True,'decision':'continue','technical_failure':False,'catastrophic_or_persistent_regression':False,'two_epoch_stop_condition':False,'review_notes':'example','quiet_renderer_evidence':'unavailable','per_scene_inspection_status':'not epoch','canonical_adoption_authorized':False}
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'review.json';p.write_text(json.dumps(r));args=SimpleNamespace(review=p,review_sha256=l.sha(p),authorization_sha256='b'*64,resume_sha256='a'*64,max_additional_updates=50,output=Path(td))
            with self.assertRaisesRegex(ValueError,'off-schedule'):l.review_interval(args,old)
    def test_missing_original_cadence_rejected(self):
        a={'cloud_first_batch_receipt_sha256':'a'*64,'cloud_first_batch_npz_sha256':'b'*64};cfg=CFG.copy();hist=list(range(1500));prior=[{'update':1320}]
        m={'scope':'CPU to CUDA independent provisional learner; no canonical adoption','protocol':l.PROTOCOL,'authorization_sha256':'c'*64,'source_checkpoint_sha256':l.SOURCE_SHA,'source_cursor':l.START,'destination_config_sha256':l.config_digest(cfg),'learner_driver_sha256':l.sha(Path(l.__file__)),'cloud_first_batch_receipt_sha256':a['cloud_first_batch_receipt_sha256'],'cloud_first_batch_npz_sha256':a['cloud_first_batch_npz_sha256'],'original_validation_ledger_sha256':l.remote.state_digest(prior),'original_history_sha256':l.remote.state_digest(hist[:1320])}
        old={'cursor':1500,'pending_validation':True,'config':cfg,'history':hist,'validation':prior+[{'update':1400}],'migrations':[m],'device_migration':m,'remote_validation_receipts':[{'cursor':1400}]}
        with patch.object(l.remote,'check_remote_state'):
            self.assertEqual(l.check_learner(old,a,'c'*64),m)
            bad=copy.deepcopy(old);bad['validation']=prior;bad['remote_validation_receipts']=[]
            with self.assertRaises(ValueError):l.check_learner(bad,a,'c'*64)
            bad=copy.deepcopy(old);bad['remote_validation_receipts']=[]
            with self.assertRaises(ValueError):l.check_learner(bad,a,'c'*64)
if __name__=='__main__':unittest.main()
