import json, tempfile, unittest, wave
from pathlib import Path
import numpy as np
import torch
from train_preliminary import *


class PreliminaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        torch.set_num_threads(1)
        cls.temp=tempfile.TemporaryDirectory()
        cls.root=Path(cls.temp.name)
        rows=[]
        n=SPAN*2
        t=np.arange(n)/RATE
        for i,split in enumerate(SPLITS):
            for j,role in enumerate(ROLES):
                # Deliberately nonsemantic controlled test signals.
                f=111+37*i+73*j
                l=.13*np.sin(2*np.pi*f*t);r=.08*np.cos(2*np.pi*(f+3)*t)
                a=np.round(np.stack((l,r),axis=1)*32767).astype('<i2')
                path=cls.root/f'{split}-{role}.wav'
                with wave.open(str(path),'wb') as w:
                    w.setnchannels(2);w.setsampwidth(2);w.setframerate(RATE);w.writeframes(a.tobytes())
                ident=f'{split}-{role}'
                rows.append({'id':ident,'role':role,'split':split,'family':ident,
                    'provenance':'Original nonsemantic controlled test signal','path':path.name,'sha256':sha(path.read_bytes())})
        cls.manifest={'schema':SCHEMA,'sources':rows};cls.bank,_=load_bank(cls.root,canonical(cls.manifest))

    @classmethod
    def tearDownClass(cls):cls.temp.cleanup()

    def test_reject_family_alias_and_hash(self):
        import copy
        bad=copy.deepcopy(self.manifest);bad['sources'][3]['family']=bad['sources'][0]['family']
        with self.assertRaises(ValueError):validate_manifest(canonical(bad))
        bad=copy.deepcopy(self.manifest);bad['sources'][0]['sha256']='0'*64
        with self.assertRaises(ValueError):load_bank(self.root,canonical(bad))

    def test_holdout_decode_deferred(self):
        bank,receipts=load_bank(self.root,canonical(self.manifest),decode_splits=('train','val'))
        self.assertEqual(bank['test','dx'],[])
        self.assertTrue(receipts['test-dx']['decode_deferred'])
        self.assertIn('verified_sha256',receipts['test-dx'])
        self.assertNotIn('decoded_sha256',receipts['test-dx'])

    def test_exact_mixture_reproducibility_and_stereo(self):
        for stage in STAGES:
            a=mixture(self.bank,'train',stage,3,71);b=mixture(self.bank,'train',stage,3,71)
            np.testing.assert_array_equal(a[0],a[1].sum(0));np.testing.assert_array_equal(a[0],b[0]);self.assertEqual(a[2],b[2])
            self.assertGreater(rms(a[0][0]-a[0][1]),.005)
        self.assertTrue(any(pattern('full',i)!=(0,1,2) for i in range(15)))
        self.assertTrue(any(pattern('pairs',i)==(0,2) for i in range(12)))
        self.assertTrue(any(pattern('pairs',i)==(1,2) for i in range(12)))

    def test_gradient_trained_causal_resume(self):
        for kind in ('cascade','direct','complex','cascade_asinh','cascade_asinh_magnitude'):
            torch.manual_seed(17);m=make_model(kind,4);opt=torch.optim.Adam(m.parameters(),lr=.001)
            ex=[mixture(self.bank,'train','full',1,73)]
            row=update(m,opt,ex);self.assertTrue(all(v>0 for v in row['grad'].values()))
            self.assertTrue(all(v>0 for v in row['update'].values()))
            self.assertTrue(resume_equivalence(m,opt,ex,{'model':kind,'hidden':4,'lr':.001},1,[row])['same_next_optimizer_state'])
            self.assertLessEqual(parity(m,ex[0])['stream_chunk_max_abs'],2e-6)

    def test_isolated_constant_role_allocation_bias(self):
        x=torch.full((3,2,SPAN),.05);y=torch.zeros((3,3,2,SPAN))
        for i in range(3):y[i,i]=x[i]
        def loss(fractions,balanced):
            p=x[:,None]*torch.tensor(fractions)[None,:,None,None]
            return float(objective(p,y,balanced)[0])
        # A constant all-FX prediction and constant all-DX prediction have
        # equal balanced isolated loss. Legacy FX weighting favored all-DX.
        self.assertAlmostEqual(loss([1,0,0],True),loss([0,0,1],True),places=5)
        self.assertLess(loss([1,0,0],False),loss([0,0,1],False))

    def test_fixed_fx_nuisance_only_snr(self):
        from preliminary_tactile_active_pairs import fixed_fx_pair
        first,reason=fixed_fx_pair(self.bank,0,-6.)
        second,reason2=fixed_fx_pair(self.bank,0,-12.)
        self.assertIsNone(reason);self.assertIsNone(reason2)
        self.assertAlmostEqual(first[2]['actual_snr'],-6.,places=4)
        self.assertAlmostEqual(second[2]['actual_snr'],-12.,places=4)
        np.testing.assert_allclose(first[1][2]/first[2]['shared_headroom_scale'],
            second[1][2]/second[2]['shared_headroom_scale'],rtol=1e-6,atol=1e-8)
        self.assertFalse(first[2]['quiet_requested'])
        self.assertFalse(second[2]['quiet_requested'])

    def test_quiet_renderer_regression_requires_rollback(self):
        from preliminary_dialogue_overlap import summary_guard,SNR_LEVELS
        def report(count,wave):
            iso={r:{'strict_retained_bins':80,'eligible_bins':120,'mean_output_ratios':[0.,0.,.05]} for r in ROLES}
            return {'isolated':iso,'pairs':{'strata':{str(level):{
                'fx_relative_wave_error_mean':wave,'actual_renderer':{
                    'clean_threshold_active_blocks':10,'quiet_clean_active_blocks':4,
                    'candidate_strict_retained_active_blocks':10,'candidate_strict_retained_quiet_blocks':count}}
                for level in SNR_LEVELS}}}
        self.assertTrue(summary_guard(report(4,2.),report(0,1.5))['rollback_exploratory_arm'])
        self.assertFalse(summary_guard(report(4,2.),report(4,1.5))['rollback_exploratory_arm'])

    def test_dialogue_only_pair_exact_references(self):
        from preliminary_dialogue_overlap import dialogue_pair,pair_loss,SNR_LEVELS
        for level in SNR_LEVELS:
            ex=dialogue_pair(self.bank,'train',5,level)
            self.assertEqual(ex[2]['active'],['dx','fx'])
            self.assertAlmostEqual(ex[2]['actual_snr'],level,places=4)
            np.testing.assert_array_equal(ex[0],ex[1].sum(0))
            self.assertTrue(np.all(ex[1][1]==0))
            x,y=tensors([ex]);loss,_,n1=pair_loss(y,y)
            self.assertEqual(float(loss),0.)
            self.assertEqual(float(n1),0.)
            bad=y.clone();bad[:,0]+=bad[:,2];bad[:,2]=0
            loss,_,n1=pair_loss(bad,y)
            self.assertGreater(float(loss),0.)
            self.assertGreater(float(n1),0.)

    def test_explicit_train_activity_window(self):
        bank=dict(self.bank)
        row,a=bank['train','fx'][0]
        bank['train','fx']=[(dict(row,scored_valid_starts=[13]),a)]
        ex=mixture(bank,'train','isolated',2,71)
        self.assertEqual(ex[2]['sources'][0]['source_start'],13)
        bank['train','fx']=[(dict(row,scored_valid_starts=[a.shape[-1]]),a)]
        with self.assertRaises(ValueError):mixture(bank,'train','isolated',2,71)
        row,a=bank['val','fx'][0]
        bank['val','fx']=[(dict(row,scored_valid_starts=[13]),a)]
        with self.assertRaises(ValueError):mixture(bank,'val','isolated',2,71)

    def test_common_training_level_augmentation(self):
        from preliminary_isolated_diagnostic import augment_isolated
        ex=mixture(self.bank,'train','isolated',2,71)
        self.assertIs(augment_isolated(ex,4,2),ex)
        x,y,meta=augment_isolated(ex,5,2);g=meta['training_only_augmentation_gain']
        self.assertGreater(g,0)
        np.testing.assert_array_equal(x,y.sum(0))
        np.testing.assert_allclose(x,ex[0]*g,rtol=1e-7,atol=1e-8)
        self.assertLessEqual(float(np.max(np.abs(x))),.95+1e-7)
        np.testing.assert_array_equal(x,augment_isolated(ex,5,2)[0])

    def test_isolated_spectral_role_ce(self):
        from preliminary_isolated_diagnostic import isolated_ce
        m=make_model('cascade_asinh_magnitude',4)
        ex=[mixture(self.bank,'train','isolated',i,71) for i in range(3)]
        x,y=tensors(ex);loss=isolated_ce(m,x,y);self.assertTrue(torch.isfinite(loss))
        loss.backward()
        self.assertTrue(all(p.grad is not None and torch.isfinite(p.grad).all() for p in m.parameters()))
        mix=mixture(self.bank,'train','full',1,71)
        with self.assertRaises(ValueError):isolated_ce(m,*tensors([mix]))

    def test_real_suffix_and_absent_loss(self):
        self.assertGreater(RIGHT,MAX_LOOKAHEAD_SAMPLES)
        ex=mixture(self.bank,'train','isolated',2,71);x,y=tensors([ex])
        # Clean oracle yields zero loss; score does not include padded tail.
        p=y.clone();p[...,CONTEXT+SCORE:]=1e4
        loss,_=objective(p,y);self.assertEqual(float(loss),0.)
        p=y.clone();p[:,0]=.01
        loss,_=objective(p,y);self.assertGreater(float(loss),0.)



    def test_pair_levels(self):
        for i in range(8):
            x,y,meta=mixture(self.bank,'train','pairs',i,81,replay=False,
                             channel_mode='controlled_stereo',comparable=True)
            levels=[rms(a[:,CONTEXT:CONTEXT+SCORE]) for a in y if a.any()]
            self.assertEqual(len(levels),2)
            self.assertLessEqual(20*math.log10(max(levels)/min(levels)),3.001)
            np.testing.assert_array_equal(x,y.sum(0))
            self.assertFalse(meta['quiet_requested'])


if __name__=='__main__':unittest.main()
