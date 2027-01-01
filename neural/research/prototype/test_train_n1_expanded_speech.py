import copy,unittest
from unittest.mock import Mock
from test_train_n1_paired_replacement import Tests as Fixtures
from paired_dx_replacement import PairedIntegrityError,_fingerprint
from train_n1_expanded_speech import expanded_attempt

class Tests(unittest.TestCase):
    def setUp(self):
        self.f=Fixtures();self.f.setUp()
        self.odd=copy.deepcopy(self.f.row);self.odd['attempt']=1
        self.odd['roles']=[dict(r,draw=1) for r in self.odd['roles'] if r['role']!='music']
    def test_even_old_odd_new(self):
        f=self.f;old=f.generator();new=f.generator(True)
        ex,bad,extra=expanded_attempt(0,f.row,old,new,f.roles)
        self.assertIsNone(extra);new.sample.assert_not_called()
        self.assertEqual(_fingerprint(ex[0][1]),_fingerprint(f.dx));self.assertEqual(bad,[])
        ex,bad,extra=expanded_attempt(1,self.odd,old,new,f.roles)
        self.assertEqual(extra['draw'],0);self.assertEqual(extra['sample'],_fingerprint(f.alt))
        self.assertEqual(_fingerprint(ex[1][1]),_fingerprint(f.fx));self.assertEqual(bad,[])
        new.sample.assert_called_once_with(1,'train',0,roles=('speech',))
    def test_intentional_geometry_fallback_and_drift(self):
        f=self.f;old=f.generator();new=f.generator(fail='speech')
        ex,bad,extra=expanded_attempt(1,self.odd,old,new,f.roles)
        self.assertIn('fallback',extra);self.assertEqual(_fingerprint(ex[0][1]),_fingerprint(f.dx))
        new.sample.side_effect=ValueError('hash unavailable')
        with self.assertRaises(ValueError):expanded_attempt(1,self.odd,old,new,f.roles)
        with self.assertRaises(PairedIntegrityError):expanded_attempt(1,self.odd,f.generator(drift=True),f.generator(True),f.roles)

if __name__=='__main__':unittest.main()
