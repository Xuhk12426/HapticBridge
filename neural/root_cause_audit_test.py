import unittest
import numpy as np
from fixture_integrity import snr_db, eligible_groups, feasible_tiers
from root_cause_audit import strict, estimator_error, alignment

class RootCauseAudit(unittest.TestCase):
    def test_scored_center_not_whole_context_and_int16(self):
        p=np.zeros((24,2),dtype=np.int16);n=np.full_like(p,10000)
        p[8:16,0]=20000
        self.assertAlmostEqual(snr_db(p[8:16],n[8:16]),10*np.log10(2))
        self.assertAlmostEqual(snr_db(p,n),10*np.log10(2/3))
        self.assertIsNone(snr_db(p,np.zeros_like(p)))
        with self.assertRaises(ValueError):snr_db(p,n[:5])

    def test_unused_tiers_fail_closed(self):
        narrow={'bandwidth_hz':4000}; wide={'bandwidth_hz':12000}
        by={'physical':{'p1':[narrow], 'p2':[wide]}, 'dialogue':{'d1':[narrow], 'd2':[wide]}}
        self.assertEqual(feasible_tiers(by,('physical','dialogue'),{}),[False,True])
        used={'physical':{'p1'},'dialogue':{'d1'}}
        self.assertEqual(feasible_tiers(by,('physical','dialogue'),used),[True])
        self.assertEqual(set(eligible_groups(by['physical'],used['physical'],True)),{'p2'})
        self.assertEqual(feasible_tiers(by,('physical','dialogue'),{'physical':{'p1','p2'}}),[])

    def test_unique_panel_reports_actual_pcm_snr(self):
        import hashlib, json, tempfile, wave
        from pathlib import Path
        from root_cause_audit import LAB, CLIP
        if not (LAB/'bin/Release/net10.0/NeuralLab.dll').exists():self.skipTest('requires built NeuralLab')
        try:from teacher_source_conditioned import panel
        except ImportError as e:self.skipTest(str(e))
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);cases=[];t=np.arange(115200)/48000
            # Synthetic regression signals only. The role tags exercise
            # fixture construction, not acoustic recognition/qualification.
            for j,role in enumerate(('physical','dialogue')):
                for k in range(8):
                    p=root/f'{role}-{k}.wav';hz=(1000+j*200+k*100) if k<4 else (9000+j*500+k*200)
                    x=np.rint(4000*np.sin(2*np.pi*hz*t)*(0.7+0.3*np.cos(2*np.pi*3*t))).astype('<i2')
                    with wave.open(str(p),'wb') as w:w.setparams((1,2,48000,len(x),'NONE','not compressed'));w.writeframes(x.tobytes())
                    sha=hashlib.sha256(p.read_bytes()).hexdigest();cases.append(dict(path=str(p),sha256=sha,fingerprint=sha,group=f'{role}-{k}',eligible=True,split='validation',label=role,credit='synthetic regression',license='CC0-1.0',confidence=1.,bandwidth_hz=hz))
            (root/'manifest.jsonl').write_text(''.join(json.dumps(x)+'\n' for x in cases))
            out=root/'panel';panel(root,out,8,'validation',77,matched_bandwidth=True,nuisance_role='dialogue',unique_families=True)
            r=json.loads((out/'cases.json').read_text());self.assertTrue(r['unique_families']);rows=r['cases']
            self.assertEqual(len({x['effect_group'] for x in rows}),8);self.assertEqual(len({x['speech_group'] for x in rows}),8)
            x=np.fromfile(out/'mixed.pcm','<i2').reshape(-1,CLIP,2);y=np.fromfile(out/'clean.pcm','<i2').reshape(x.shape)
            for i,c in enumerate(rows):
                self.assertAlmostEqual(c['snr_db'],snr_db(y[i*2],x[i*2+1]),places=10)
                self.assertIn('context_snr_db',c)
                self.assertEqual(c['original_bandwidth_hz'][0]>8000,c['original_bandwidth_hz'][1]>8000)

    def test_exact_and_late_and_wrong_grip(self):
        ref=np.zeros((160,2));ref[10:20,0]=20;zero=np.zeros_like(ref)
        self.assertTrue(strict(ref,ref,zero,0)['kept'])
        late=np.roll(ref,3,axis=0);self.assertFalse(strict(ref,late,zero,0)['checks']['timing'])
        wrong=ref.copy();wrong[:,1]=ref[:,0]
        got=strict(ref,wrong,zero,0)
        self.assertTrue(got['kept']) # same historic gate; additional non-gating diagnostic
        self.assertAlmostEqual(got['opposite_grip_error_relative'],1)

    def test_known_contamination_and_stereo_alignment(self):
        rng=np.random.default_rng(3);f=rng.normal(size=(800,2));n=rng.normal(size=(800,2))
        m=estimator_error(n+.5*f,n,f,n)
        self.assertAlmostEqual(m['contamination_projection'],.5)
        self.assertAlmostEqual(m['contamination_relative'],.5)
        self.assertAlmostEqual(m['nuisance_control_error_relative_to_effect'],0)
        n[:,1]=-n[:,0];r=alignment(n,n)
        self.assertEqual([x['lag_samples'] for x in r],[0,0]);self.assertAlmostEqual(r[1]['cosine'],1)

if __name__=='__main__':unittest.main()
