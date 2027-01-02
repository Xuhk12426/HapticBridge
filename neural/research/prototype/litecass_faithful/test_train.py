"""Numerical/helper tests only: no real DnR audio, optimizer or training."""
import copy,tempfile,unittest
from pathlib import Path
import torch
from train import paper_lr,epoch_indices,metrics,itd_us,atomic_pt,sha,atomic_json,load_speech_metrics,speech_scores,validation_due,validate_cadence_migration,LEGACY_TRAIN_SHA,FIRST_VALIDATED_SHA

class DriverTests(unittest.TestCase):
 def test_schedule_and_epoch_math(self):
  for steps in (11,660):
   warm=2*steps;last=200*steps-1
   self.assertAlmostEqual(paper_lr(0,steps),1e-4/warm)
   self.assertEqual(paper_lr(warm-1,steps),1e-4);self.assertEqual(paper_lr(warm,steps),1e-4)
   self.assertAlmostEqual(paper_lr(last,steps),1e-6)
   self.assertGreater(paper_lr(warm+100,steps),paper_lr(last,steps))
 def test_prospective_validation_cadence(self):
  self.assertEqual([i for i in range(331) if validation_due(i,330,100)],[0,100,200,330])
  self.assertEqual([i for i in range(101) if validation_due(i,330,25)],[0,25,50,75,100])
 def test_exact_cadence_migration_rejects_unrelated_changes(self):
  old={'config':{'validate_every':25,'seed':7,'code_pins':{'train.py':LEGACY_TRAIN_SHA,'data.py':'unchanged'}},'cursor':25,'pending_validation':False,'history':list(range(25)),'validation':[{'update':0},{'update':25}]}
  new=copy.deepcopy(old['config']);new['validate_every']=100;new['validation_policy']={'interval':100};new['code_pins']['train.py']='new'
  result=validate_cadence_migration(old,new,FIRST_VALIDATED_SHA);self.assertEqual(result['cursor'],25)
  with self.assertRaises(ValueError):validate_cadence_migration(old,new,'bad digest')
  for field,value in [('seed',8),('validate_every',50)]:
   invalid=copy.deepcopy(new);invalid[field]=value
   with self.assertRaises(ValueError):validate_cadence_migration(old,invalid,FIRST_VALIDATED_SHA)
  old['pending_validation']=True
  with self.assertRaises(ValueError):validate_cadence_migration(old,new,FIRST_VALIDATED_SHA)
 def test_deterministic_epoch_permutation(self):
  self.assertEqual(epoch_indices(660,7,0),epoch_indices(660,7,0));self.assertNotEqual(epoch_indices(660,7,0),epoch_indices(660,7,1));self.assertEqual(set(epoch_indices(660,7,1)),set(range(660)))
 def test_itd_range_and_undefined_silence(self):
  x=torch.zeros(1,3,2,2048,dtype=torch.float64);x[:,:,0,100]=1;x[:,:,1,580]=1
  self.assertTrue(torch.allclose(itd_us(x),torch.full((1,3),10000.,dtype=torch.float64)))
  y=x.clone();y[:,0,0,:]=0;v,m=metrics(y,x,x.sum(1));self.assertFalse(m['itd_absolute_error_us'][0,0]);self.assertTrue(m['sdr'][0,0]);self.assertTrue(m['itd_absolute_error_us'][0,1])
 def test_optional_speech_metric_numeric_identity(self):
  backend,status=load_speech_metrics('auto')
  if backend is None:self.skipTest('optional validated speech metric dependencies unavailable')
  g=torch.Generator().manual_seed(7);t=torch.arange(96000)/48000
  a=torch.randn(len(t),generator=g)*(.2+.8*torch.sin(2*torch.pi*3*t)**2)*.05;a=torch.stack((a,a))[None]
  q=speech_scores(a,a,backend);self.assertEqual(len(q['pesq']),2);self.assertTrue(min(q['pesq'])>4);self.assertTrue(min(q['stoi'])>.98)
 def test_atomic_pending_then_evaluated_ledger(self):
  # Model-free checkpoint format test: interruption leaves explicit pending flag.
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'current.pt';r=Path(d)/'receipt.json';s={'cursor':25,'pending_validation':True,'validation':[{'update':0}],'history':list(range(25))};atomic_pt(p,s);h=sha(p)
   q=torch.load(p,weights_only=True);self.assertTrue(q['pending_validation']);self.assertEqual(q['cursor'],25)
   s['pending_validation']=False;s['validation'].append({'update':25});atomic_pt(p,s);atomic_json(r,{'cursor':25,'checkpoint_sha256':sha(p),'pending_validation':False});self.assertNotEqual(h,sha(p));self.assertFalse(torch.load(p,weights_only=True)['pending_validation']);self.assertFalse(p.with_suffix('.partial').exists())
if __name__=='__main__':unittest.main()
