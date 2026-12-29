"""Production Router feature-boundary adversarial smoke, no recordings needed."""
import os, tempfile, unittest
from pathlib import Path
import numpy as np
from foundation import observed, run, render, PROFILE, FIELDS, acoustic_context

class Foundation(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.p=Path(self.temp.name)
        t=np.arange(24000)/48000
        self.pcm=np.zeros((4,24000,2),dtype='<i2')
        for i,h in enumerate((70,900,4500,19000)):
            self.pcm[i,:,i%2]=np.round(6000*np.sin(2*np.pi*h*t)*np.exp(-((t-.1)/.035)**2)).astype('<i2')
    def obs(self,pcm,name):
        p=self.p/(name+'.pcm');q=self.p/(name+'.ev');pcm.tofile(p);observed(p,q);return p,q
    def test_router_identity(self):
        p,q=self.obs(self.pcm,'source')
        dest=self.p/'ordinary.raw';run('reference-clips',p,dest,PROFILE)
        out=self.p/'direct.raw';render(q,'-',out)
        a,b=[np.fromfile(z,'<i2').astype(int) for z in (dest,out)]
        self.assertLessEqual(abs(a-b).max(),1)
        self.assertGreater(abs(a).max(),0)
    def test_silent_mixture_rejects_predicted_effect(self):
        _,q=self.obs(self.pcm,'source')
        _,z=self.obs(np.zeros_like(self.pcm),'silence')
        out=self.p/'bounded.raw';render(q,z,out)
        self.assertFalse(np.fromfile(out,'<i2').any())
    def test_centered_observation_cannot_create_direction(self):
        _,q=self.obs(self.pcm,'source')
        centered=np.repeat(np.max(abs(self.pcm),axis=-1,keepdims=True),2,axis=-1)
        _,z=self.obs(centered,'center')
        out=self.p/'centered.raw';render(q,z,out)
        a=np.fromfile(out,'<i2').reshape(-1,2)
        np.testing.assert_array_equal(a[:,0],a[:,1])
    def test_nonfinite_prediction_rejected(self):
        _,q=self.obs(self.pcm,'source');a=np.fromfile(q,'<f8')
        a[0]=np.nan;a.tofile(q)
        with self.assertRaises(Exception):render(q,'-',self.p/'invalid.raw')
    def test_static_profile_routes_preserved(self):
        p,q=self.obs(self.pcm,'source')
        ref=self.p/'static-reference.raw';out=self.p/'static-direct.raw'
        run('reference-profile-clips',p,ref,PROFILE)
        run('tactile-render-profile',q,'-',out,PROFILE)
        a,b=[np.fromfile(z,'<i2').astype(int) for z in (ref,out)]
        self.assertLessEqual(abs(a-b).max(),1)
    def test_redistribution_silence(self):
        _,q=self.obs(self.pcm,'source')
        _,z=self.obs(np.zeros_like(self.pcm),'silence')
        out=self.p/'redistributed.raw';render(q,z,out,True)
        self.assertFalse(np.fromfile(out,'<i2').any())
    def test_acoustic_context_no_future(self):
        a=self.p/'audio.pcm';b=self.p/'changed.pcm'
        self.pcm.tofile(a)
        changed=self.pcm.copy();changed[:,240*50:]=0;changed.tofile(b)
        x,y=acoustic_context(a),acoustic_context(b)
        self.assertEqual(x.shape,(4,100,64))
        np.testing.assert_array_equal(x[:,:50],y[:,:50])
        self.assertTrue(np.isfinite(x).all())
    def test_provider_ceiling(self):
        _,q=self.obs(self.pcm,'source')
        out=self.p/'output.raw';render(q,'-',out)
        self.assertLessEqual(abs(np.fromfile(out,'<i2').astype(int)).max(),5600)
if __name__=='__main__':unittest.main()
