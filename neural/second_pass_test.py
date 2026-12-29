import copy,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
from evaluate import add_pcm_checked,campaign
from final_mixture_eval import directional_metrics
from mix import training_role,semantic_role,valid_confidence,Scenes
from semantic_train import corpus
from teacher_learning_gate import compare
from train import run

class SecondPass(unittest.TestCase):
    def test_direction_distinguishes_mute_and_wrong_grip(self):
        ref=np.array([[0.,0.],[10.,0.],[8.,1.],[0.,0.]])
        z=np.zeros_like(ref)
        a=directional_metrics(ref,ref,z)
        self.assertEqual((a['direction_frames'],a['direction_correct']),(2,2))
        self.assertEqual(a['opposite_grip_error_relative'],0.)
        for out in (z,ref[:,::-1]):
            self.assertEqual(directional_metrics(ref,out,z)['direction_correct'],0)
        self.assertGreater(directional_metrics(ref,ref[:,::-1],z)['opposite_grip_error_relative'],.5)

    def test_pcm_overflow(self):
        for a,b in [(32767,1),(-32768,-1)]:
            with self.assertRaisesRegex(ValueError,'clip'):
                add_pcm_checked(np.array([a],dtype='int16'),np.array([b],dtype='int16'))
        self.assertEqual(add_pcm_checked(np.array([32767,-32768]),np.array([-1,1])).tolist(),[32766,-32767])

    def test_role_compatibility(self):
        self.assertEqual(training_role('physical'),'effect')
        self.assertEqual(training_role('environment'),'environment')
        self.assertEqual(semantic_role('effect'),'physical')
        self.assertEqual(semantic_role('environment'),'physical')
        for v in ('1',True,float('nan'),float('inf'),1.1,.79,None):
            self.assertFalse(valid_confidence(v))
        self.assertTrue(valid_confidence(.8))
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);rows=[dict(label=k,eligible=True,split='train',channels=2,confidence=1.,license='CC0-1.0',group=k) for k in ('physical','dialogue','environment')]
            (p/'manifest.jsonl').write_text('\n'.join(map(json.dumps,rows)))
            self.assertEqual(set(Scenes(p,'train').groups),{'effect','dialogue','environment'})

    def test_semantic_eligibility_and_finite_confidence(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);m=root/'manifest.jsonl'
            row=dict(label='effect',split='train',eligible='false',license='CC0-1.0',credit='fixture',confidence=1.,group='a',sha256='a',fingerprint='a',path='unused')
            m.write_text(json.dumps(row))
            with self.assertRaisesRegex(ValueError,'no eligible'):corpus(root,required_splits=(),required_roles=())
            row.update(eligible=True,confidence=float('nan'));m.write_text(json.dumps(row))
            with self.assertRaisesRegex(ValueError,'attribution'):corpus(root,required_splits=(),required_roles=())

    def test_semantic_locked_test_partition_metadata_leakage(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);m=root/'manifest.jsonl'
            row=dict(label='physical',split='train',eligible=True,license='CC0-1.0',
                credit='fixture',confidence=1.,group='overlap',sha256='a',fingerprint='a',path='never-open')
            held=dict(row,split='test',sha256='b',fingerprint='b',path='locked-test-never-open')
            m.write_text('\n'.join(map(json.dumps,(row,held))))
            with patch('semantic_train.digest') as read_audio:
                with self.assertRaisesRegex(ValueError,'cross-partition group'):
                    corpus(root,required_splits=(),required_roles=())
                read_audio.assert_not_called()

    def test_campaign_cannot_start_legacy_production(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            with self.assertRaisesRegex(ValueError,'Production training blocked'):campaign(root,{},None,None,None)
            with patch('train.Guard'),patch('train.verify') as verify:
                with self.assertRaisesRegex(ValueError,'Production training blocked'):run(root,True)
                verify.assert_not_called()
            (root/'holdout.used').touch()
            with self.assertRaisesRegex(ValueError,'holdout already opened'):campaign(root,{},None,None,None)

    @staticmethod
    def row(i,quality=False,relaxed=False):
        return dict(id=i,level=.1,amp=1.0,cosine=.9 if quality else .7 if relaxed else .2,lag_ms=0,off_ratio=0.,kept=quality,background_energy=1.,baseline_background_energy=10.)

    def test_gate_requires_matched_rows_and_strict_quiet_improvement(self):
        old=dict(cases='x',rows=[self.row(i,quality=i==0) for i in range(10)])
        new=dict(cases='x',rows=[self.row(i,quality=i<4) for i in range(10)])
        self.assertTrue(compare(old,new)['credible_learnability'])
        relaxed=dict(cases='x',rows=[self.row(i,quality=i==0,relaxed=True) for i in range(10)])
        self.assertFalse(compare(old,relaxed)['credible_learnability'])
        for key,value in [('id',99),('amp',float('nan')),('kept',False),('baseline_background_energy',9),('lag_ms',1)]:
            invalid=copy.deepcopy(new);invalid['rows'][0][key]=value
            with self.assertRaises(ValueError):compare(old,invalid)
        with self.assertRaises(ValueError):compare(old,dict(new,rows=sorted(new['rows'],key=lambda r:-r['id'])))

if __name__=='__main__':unittest.main()
