"""Numerical mechanics and exact schedule guards only; no authorized corpus training."""
import copy
from pathlib import Path
import random
import tempfile
import unittest
import torch
from subband import Head
from train_n1_gain_diversity import analysis,build_plan,digest
from train_n1_waveform_fork import update_fork,check_optimizer,fork_payload,restore_fork,fork_source_sha256,SPAN
from train_n1_projection_fork import (new_plan,projected_gradients,update,update_projected,WEIGHTS,
    verify_snapshots,snapshot_path,projection_source_sha256,PARENT_SHA,CENSUS_SHA,SCHEMA,TELEMETRY_CADENCE,telemetry_step)
from n1_gain_renderer_diagnostic import verify_completed_lineage


class Plan(unittest.TestCase):
    def test_exact_override_budget_and_both_prefix_guards(self):
        selected={(s,r):[{'id':f'{s}-{r}-{i}','family':f'{s}-{r}-{i}'}
                  for i in range(1 if r=='mx' else 40)]
                  for s in ('train','val') for r in ('dx','mx','fx')}
        full=build_plan(selected,720,17)
        old={**full,'updates':full['updates'][:400]}
        prev={**full,'updates':[{**v,'global_step':v['step'],'step':v['step']-400} for v in full['updates'][400:560]]}
        census={'census':[{'role':'fx','selected_is_near':True,'id':f'train-fx-{i}',
          'component':f'train-fx-{i}','start':i,'cap':.9,'score_peak':.9,
          'score_rms':.1,'crest_db':19.} for i in range(34)]}
        got=new_plan(selected,old,prev,17,census)
        touched=set()
        for r,ref in zip(got['updates'],full['updates'][560:]):
            self.assertEqual(r['global_step'],ref['step'])
            for a,b in zip(r['batch'],ref['batch']):
                if b['role']=='fx' and b['component'] in {v['component'] for v in census['census']} and b['component'] not in touched:
                    touched.add(b['component'])
                    self.assertIn('natural_override',a);self.assertEqual(a['gain_db'],0)
                    self.assertEqual(a['natural_override']['original_gain_db'],b['gain_db'])
                else:self.assertEqual(a,b)
        self.assertEqual(len(touched),34)
        for plan in (old,prev):
            broken=copy.deepcopy(plan);broken['updates'][3]['batch'][0]['gain_db']=-99
            with self.assertRaises(ValueError):new_plan(selected,broken if plan is old else old,
                broken if plan is prev else prev,17,census)

    def test_new_renderer_lineage_and_immutable_snapshot(self):
        sha='a'*64
        run={'schema':SCHEMA,'arm':'projected','projection_source_sha256':projection_source_sha256(),
             'parent_fork_source_sha256':fork_source_sha256(),'parent_checkpoint_sha256':PARENT_SHA,
             'census_sha256':CENSUS_SHA,'weight_decision':{'weights':WEIGHTS},'telemetry_cadence':TELEMETRY_CADENCE,
             'parent_global_step':560,'updates':160,'natural_fx_overrides':34}
        ev=[{'step':80,'global_step':640,'evaluations':{'a':1}},{'step':160,'global_step':720,'evaluations':{'a':2}}]
        result={'config':run,'checkpoint_sha256':sha,'natural_override_count':34,
            'training_draw_counts':{'dx':320,'fx':300,'mx':20},
            'evaluated_checkpoint_sha256':{'80':'b'*64,'160':sha},'final':ev[-1]['evaluations'],'interim':ev[:-1]}
        state={'config':run,'cursor':160,'global_step':720,'evaluations':ev,
               'history':[{'step':i+1,'projection':{},'cases':[{'natural_override':{}}] if i<34 else []} for i in range(160)]}
        result['matched_telemetry_local_steps']=[r['step'] for r in state['history'] if telemetry_step({'step':r['step'],'batch':r['cases']})]
        self.assertTrue(verify_completed_lineage(run,result,state,sha))
        for k,v in [('projection_source_sha256','forged'),('census_sha256','forged'),('parent_checkpoint_sha256','forged')]:
            bad={**run,k:v}
            with self.assertRaises(ValueError):verify_completed_lineage(bad,{**result,'config':bad},{**state,'config':bad},sha)
        with self.assertRaises(ValueError):verify_completed_lineage(run,result,{**state,'global_step':719},sha)
        with tempfile.TemporaryDirectory() as d:
            out=Path(d);(out/'current.pt').write_bytes(b'exact')
            h=digest(b'exact');self.assertEqual(verify_snapshots(out,80,h),{'80':h})
            self.assertEqual(snapshot_path(out,80).name,'evaluated-local080-global640.pt')
            snapshot_path(out,80).write_bytes(b'bad')
            with self.assertRaises(ValueError):verify_snapshots(out,81,'other')


class Numerical(unittest.TestCase):
    @classmethod
    def setUpClass(cls):torch.set_num_threads(1)

    def test_symmetric_projection_known_conflict_no_conflict_zero_and_cancel(self):
        x=(torch.tensor([2.,0.]),);y=(torch.tensor([-1.,1.]),)
        g,s=projected_gradients(x,y);torch.testing.assert_close(g[0],torch.tensor([.5,1.]))
        self.assertTrue(s['conflict']);self.assertLessEqual(s['raw_dx_derivative_along_negative_projected'],0)
        self.assertLessEqual(s['raw_neg_derivative_along_negative_projected'],0)
        for y in ((torch.tensor([0.,3.]),),(torch.zeros(2),)):
            g,s=projected_gradients(x,y);torch.testing.assert_close(g[0],.5*(x[0]+y[0]),rtol=0,atol=0)
            self.assertFalse(s['projection_applied'])
        g,s=projected_gradients(x,(-x[0],));self.assertEqual(float(g[0].norm()),0.)
        self.assertTrue(s['projected_cancellation'])
        with self.assertRaises(ValueError):projected_gradients(x,(torch.tensor([float('nan'),0]),))

    def test_exact_A_and_actual_B_global_resume(self):
        torch.manual_seed(19);random.seed(19)
        h=Head(4,1,phase=True,signed=True,frequency_layout='ordered');o=torch.optim.Adam(h.parameters(),lr=.001)
        wave=torch.randn(4,2,SPAN)*.03;z=torch.cat([analysis(a.numpy()) for a in wave],0);lab=[True,False,True,False]
        update_fork(h,o,z,wave,lab,'waveform-pcm',WEIGHTS)
        for s in o.state.values():s['step'].fill_(560)
        alt=copy.deepcopy(h);altopt=torch.optim.Adam(alt.parameters(),lr=.001);altopt.load_state_dict(copy.deepcopy(o.state_dict()))
        reference=copy.deepcopy(h);refopt=torch.optim.Adam(reference.parameters(),lr=.001);refopt.load_state_dict(copy.deepcopy(o.state_dict()))
        a,n,measured=update(h,o,z,wave,lab,'ordinary',telemetry=True);b,m=update_fork(reference,refopt,z,wave,lab,'waveform-pcm',WEIGHTS)
        self.assertFalse(measured['projection_applied']);self.assertGreater(measured['extra_read_only_telemetry_seconds'],0.)
        self.assertIn('raw_dx_dot_actual_adam_delta',measured)
        self.assertEqual((a,n),(b,m))
        for x,y in zip(h.parameters(),reference.parameters()):torch.testing.assert_close(x,y,rtol=0,atol=0)
        for p,q in zip(h.parameters(),reference.parameters()):
            for k in o.state[p]:torch.testing.assert_close(o.state[p][k],refopt.state[q][k],rtol=0,atol=0)
        _,_,metrics=update_projected(alt,altopt,z,wave,lab)
        self.assertTrue('raw_dx_dot_actual_adam_delta' in metrics)
        check_optimizer(alt,altopt,561)
        cfg={'parent_global_step':560,'updates':2,'evaluated_local_steps':[]}
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'current.pt'
            torch.save(fork_payload(alt,altopt,cfg,1,[{'step':1,'global_step':561}],[],0.),path)
            sha=digest(path.read_bytes());expected_py=random.random();expected_t=torch.rand(1)
            resumed=copy.deepcopy(alt);resopt=torch.optim.Adam(resumed.parameters(),lr=.001)
            restore_fork(path,sha,resumed,resopt,cfg)
            self.assertEqual(random.random(),expected_py);torch.testing.assert_close(torch.rand(1),expected_t,rtol=0,atol=0)
            a=update_projected(alt,altopt,z,wave,lab);b=update_projected(resumed,resopt,z,wave,lab)
            self.assertEqual(a,b)
            for x,y in zip(alt.parameters(),resumed.parameters()):torch.testing.assert_close(x,y,rtol=0,atol=0)
            check_optimizer(resumed,resopt,562)


if __name__=='__main__':unittest.main()
