import copy,unittest
from unittest.mock import Mock
import numpy as np
from on_demand_curriculum import Sample,digest
from paired_dx_replacement import PairedIntegrityError,_fingerprint
from train_n1_paired_replacement import frozen_attempt,validate_history_prefix,compare_histories

def sample(role,value):
    x=np.full((2,960),value,np.float32);t=np.zeros((3,2,960),np.float32)
    t[('speech','music','effects').index(role)]=x
    m={'role':role,'context_samples':240,'score_samples':480,'mixture_sha256':digest(x.tobytes()),'target_sha256':digest(t.tobytes())}
    return Sample(x,t,240,720,m)

def exposure(role,s):
    return {'role':role,'score_seconds':.01,'metadata':copy.deepcopy(s.metadata)}

class Tests(unittest.TestCase):
    def setUp(self):
        self.roles=['speech','effects','music'];self.dx=sample('speech',.1);self.alt=sample('speech',.11)
        self.fx=sample('effects',.2);self.mx=sample('music',.15)
        self.samples={'speech':self.dx,'effects':self.fx,'music':self.mx}
        self.row={'attempt':0,'roles':[{'role':r,'draw':0,'hashes':_fingerprint(self.samples[r])} for r in self.roles],'failed':[]}
        self.slots={0:{'index':0,'control':_fingerprint(self.dx),'replacement':{'sample':_fingerprint(self.alt)}}}
    def generator(self,replace=False,fail=None,drift=False):
        gen=Mock()
        def draw(phase,split,index,roles):
            r=roles[0]
            if r==fail:raise ValueError('Frozen source selection failed test')
            if replace and r=='speech':return self.alt
            if drift and r=='effects':return sample(r,.3)
            return self.samples[r]
        gen.sample.side_effect=draw;return gen
    def history(self,arm):
        samples=dict(self.samples)
        if arm=='candidate':samples['speech']=self.alt
        return [{'attempt':1,'step':1,'exposure':[exposure(r,samples[r]) for r in self.roles]}]
    def test_paired_success_only_dx_changes(self):
        for arm,replace in [('control',False),('candidate',True)]:
            gen=self.generator(replace);original=self.generator()
            ex,bad=frozen_attempt(0,self.row,self.slots,original,gen,self.roles,arm)
            self.assertEqual(bad,[]);self.assertEqual([r for r,s in ex],self.roles)
            self.assertEqual(_fingerprint(ex[0][1]),_fingerprint(self.alt if replace else self.dx))
            self.assertEqual(_fingerprint(ex[1][1]),_fingerprint(self.fx));self.assertEqual(_fingerprint(ex[2][1]),_fingerprint(self.mx))
            original.sample.assert_not_called()
    def test_frozen_failure_uses_old_both_arms(self):
        row=copy.deepcopy(self.row);row['roles']=[x for x in row['roles'] if x['role']!='effects']
        row['failed']=[{'role':'effects','error':'Frozen source selection failed test'}]
        for arm in ('control','candidate'):
            paired=self.generator(True);orig=self.generator(fail='effects')
            ex,bad=frozen_attempt(0,row,{},orig,paired,self.roles,arm)
            self.assertEqual(bad,row['failed']);self.assertEqual(_fingerprint(ex[0][1]),_fingerprint(self.dx))
            paired.sample.assert_not_called()
    def test_unexpected_failure_or_hash_drift_is_fatal(self):
        for gen in (self.generator(fail='effects'),self.generator(drift=True)):
            with self.assertRaises(PairedIntegrityError):frozen_attempt(0,self.row,self.slots,self.generator(),gen,self.roles,'control')
    def test_history_and_pair_boundary(self):
        states=[]
        for arm in ('control','candidate'):
            h=self.history(arm);validate_history_prefix(h,[self.row],self.slots,arm)
            states.append({'config':{'arm':arm,'same':'pinned'},'attempts':1,'step':1,'history':h})
        self.assertTrue(compare_histories(*states,[self.row],self.slots)['paired'])
        bad=copy.deepcopy(states[1]);bad['history'][0]['exposure'][1]['metadata']['target_sha256']='invalid'
        with self.assertRaises(PairedIntegrityError):compare_histories(states[0],bad,[self.row],self.slots)
        bad=copy.deepcopy(states[1]);bad['config']['same']='changed'
        with self.assertRaises(PairedIntegrityError):compare_histories(states[0],bad,[self.row],self.slots)
if __name__=='__main__':unittest.main()
