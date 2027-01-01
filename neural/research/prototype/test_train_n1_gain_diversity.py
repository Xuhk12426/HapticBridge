"""Selection, source schedule, lattice, accumulation and resume mechanics only."""
import copy
import json
import random
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import torch

from causal_separator import FRAME,HOP
from subband import Head
from train_preliminary import CONTEXT,SCORE,SPAN
from train_n1_gain_diversity import (
    QUARANTINE, SCORE_START,SCORE_STOP, SELECTION_SCHEMA,
    accumulate_gradients, analysis, bank_from_selection, build_plan,
    canonical, checkpoint_payload, digest, family_groups, family_macro,
    restore_checkpoint, reviewed_selection, train_update, training_gain_plan)


def metadata():
    rows=[]
    for split,count in (('train',3),('val',2),('test',1)):
        for role in ('dx','fx','mx'):
            for i in range(1 if role=='mx' else count):
                id_=f'{split}-{role}-{i}'
                rows.append({'id':id_,'split':split,'role':role,'family':id_,
                             'path':'never/'+id_+'.wav','sha256':digest(id_.encode()),'provenance':'fixture'})
    for id_ in QUARANTINE:
        rows.append({'id':id_,'split':'train','role':'fx','family':id_,
                     'path':'never/'+id_+'.wav','sha256':digest(id_.encode()),'provenance':'quarantined'})
    raw=canonical({'schema':'HB-PRELIMINARY-CURRICULUM-1','sources':rows})
    selection={'schema':SELECTION_SCHEMA,'parent_manifest_sha256':digest(raw),
               'review_receipt':'fixture only',
               'train_ids':[r['id'] for r in rows if r['split']=='train' and r['id'] not in QUARANTINE],
               'val_ids':[r['id'] for r in rows if r['split']=='val']}
    return raw,selection


class PlanningTests(unittest.TestCase):
    def test_reviewed_bounded_selection_and_no_omitted_test_access(self):
        raw,selection=metadata()
        selection['train_ids'].remove('train-dx-2')
        rows,receipt=reviewed_selection(raw,canonical(selection))
        self.assertEqual(receipt['omitted_train_val_ids'],['train-dx-2'])
        self.assertEqual(receipt['quarantine']['present_ids'],list(QUARANTINE))
        self.assertEqual(receipt['test_metadata_rows'],3)
        calls=[]
        def fake_decode(root,row):
            self.assertNotIn(row['id'],QUARANTINE)
            self.assertNotEqual(row['split'],'test')
            calls.append(row['id'])
            return None,{'decoded_sha256':row['sha256']}
        with patch('train_n1_gain_diversity.decode',side_effect=fake_decode):
            bank,_=bank_from_selection(Path('unused'),rows)
        self.assertEqual(set(calls),set(selection['train_ids']+selection['val_ids']))
        self.assertEqual(set(bank),set(calls))
        for bad in ('test-fx-0','not-present',*QUARANTINE,selection['train_ids'][0]):
            invalid=copy.deepcopy(selection)
            invalid['train_ids'].append(bad)
            with self.assertRaises(ValueError):
                reviewed_selection(raw,canonical(invalid))
        with self.assertRaises(ValueError):
            reviewed_selection(raw,canonical({**selection,'parent_manifest_sha256':'0'*64}))

    def test_transitive_family_components(self):
        rows=[{'id':'a','families':['1','2']},{'id':'b','families':['2','3']},
              {'id':'c','families':['3']},{'id':'d','families':['4']}]
        self.assertEqual([[r['id'] for r in g] for g in family_groups(rows)],
                         [['a','b','c'],['d']])

    def test_family_macro_does_not_overweight_repeated_cases(self):
        def row(component,value):
            return {'role':'fx','mode':'native_0dB','level_stratum':'at_or_below_q10',
                    'component':component,'complex_output_error':value,
                    'dialogue_energy_ratio':value,'residual_energy_ratio':value,
                    'role_dominance_correct':value,'energy_weighted_bin_accuracy':value}
        v=family_macro([row('long',1.) for _ in range(4)]+[row('short',0.)])['fx/native_0dB']
        self.assertEqual(v['components'],2)
        self.assertEqual(v['cases'],5)
        self.assertEqual(v['complex_output_error'],.5)

    def test_deterministic_role_balanced_capped_mx_plan(self):
        raw,sel=metadata()
        rows,_=reviewed_selection(raw,canonical(sel))
        plan=build_plan(rows,32,91)
        self.assertEqual(plan,build_plan(rows,32,91))
        self.assertNotEqual(plan,build_plan(rows,32,92))
        mx_modes=[]
        for item in plan['updates']:
            cases=item['batch']
            self.assertEqual([c['role']=='dx' for c in cases],[True,False,True,False])
            self.assertEqual(len({c['component'] for c in cases}),4)
            self.assertNotIn('test', ''.join(c['id'] for c in cases))
            if cases[-1]['role']=='mx':
                mx_modes.append(item['matched'])
        self.assertEqual(mx_modes,[True,False,True,False])
        self.assertEqual(len(plan['diagnostics']['val/dx']),2)

    def test_gain_match_and_native_replay_are_attenuation_only(self):
        cases=[{'z':torch.ones(1,2,2,3,dtype=torch.complex64),'id':str(i),
                'role':role,'native_rms':level,'gain_db':db}
               for i,(role,level,db) in enumerate(zip(('dx','fx','dx','mx'),
                                                     (.1,.05,.2,.4),(-12,-6,0,-12)))]
        _,_,native=training_gain_plan(cases,False)
        _,_,matched=training_gain_plan(cases,True)
        for a,b,c in zip(native,matched,cases):
            expected=10**(c['gain_db']/20)
            self.assertAlmostEqual(a['applied_gain'],expected)
            self.assertAlmostEqual(b['input_rms'],.05*expected)
            self.assertLessEqual(b['applied_gain'],a['applied_gain'])


class NumericalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        torch.set_num_threads(1)

    def test_central_stft_lattice_uses_only_fully_supported_frames(self):
        self.assertEqual(SCORE_STOP-SCORE_START,71)
        self.assertGreaterEqual(SCORE_START*HOP,CONTEXT)
        self.assertLessEqual((SCORE_STOP-1)*HOP+FRAME,CONTEXT+SCORE)
        self.assertLess((SCORE_START-1)*HOP,CONTEXT)
        self.assertGreater(SCORE_STOP*HOP+FRAME,CONTEXT+SCORE)
        x=np.random.default_rng(73).normal(0,.01,(2,SPAN)).astype(np.float32)
        y=x.copy(); y[:,:CONTEXT]=0; y[:,CONTEXT+SCORE:]=0
        a,b=analysis(x),analysis(y)
        torch.testing.assert_close(a[:,SCORE_START:SCORE_STOP],b[:,SCORE_START:SCORE_STOP],
                                   atol=0,rtol=0)
        self.assertGreater(float((a[:,0]-b[:,0]).abs().max()),0)

    def test_microbatch_gradient_and_exact_optimizer_resume(self):
        torch.manual_seed(903); random.seed(903)
        model=Head(4,1,phase=True,signed=True,frequency_layout='ordered')
        accumulated=copy.deepcopy(model)
        z=torch.randn(4,SCORE_STOP+1,2,257,dtype=torch.complex64)*.01
        labels=[True,False,True,False]
        full=accumulate_gradients(model,z,labels,4)
        micro=accumulate_gradients(accumulated,z,labels,2)
        self.assertAlmostEqual(full,micro,places=6)
        grads1=torch.cat([p.grad.flatten() for p in model.parameters()])
        grads2=torch.cat([p.grad.flatten() for p in accumulated.parameters()])
        relative=float((grads1-grads2).norm()/grads1.norm())
        self.assertLess(relative,1e-4)
        # Controlled math/optimizer fixture only; no actual training audio.
        opt=torch.optim.Adam(accumulated.parameters(),lr=.001)
        loss,_=train_update(accumulated,opt,z,labels)
        config={'updates':2}
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'current.pt'
            torch.save(checkpoint_payload(accumulated,opt,config,1,[{'step':1,'loss':loss}],{},1.),path)
            expected_py=random.random(); expected_torch=torch.rand(1)
            resumed=copy.deepcopy(model)
            resumed_opt=torch.optim.Adam(resumed.parameters(),lr=.001)
            state=restore_checkpoint(path,resumed,resumed_opt,config,__import__('hashlib').sha256(path.read_bytes()).hexdigest())
            self.assertEqual(state['cursor'],1)
            # A resumed periodic-validation run must carry exactly the already
            # completed evaluation sequence; otherwise it is not exact replay.
            config2={'updates':2,'evaluation_every':1}
            badpath=Path(directory)/'bad-interim.pt'
            torch.save(checkpoint_payload(accumulated,opt,config2,1,[{'step':1,'loss':loss}],{},1.),badpath)
            with self.assertRaises(ValueError):
                restore_checkpoint(badpath,resumed,resumed_opt,config2,__import__('hashlib').sha256(badpath.read_bytes()).hexdigest())
            self.assertEqual(random.random(),expected_py)
            torch.testing.assert_close(torch.rand(1),expected_torch,atol=0,rtol=0)
            train_update(accumulated,opt,z,labels)
            train_update(resumed,resumed_opt,z,labels)
            for a,b in zip(accumulated.parameters(),resumed.parameters()):
                torch.testing.assert_close(a,b,atol=0,rtol=0)


if __name__=='__main__':
    unittest.main()
