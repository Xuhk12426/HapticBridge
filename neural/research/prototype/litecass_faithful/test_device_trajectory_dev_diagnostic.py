"""Metadata-only failure-preservation tests; no real data or training."""
import copy,unittest
from dataclasses import asdict
from types import SimpleNamespace
from device_trajectory_dev_diagnostic import *
from train import epoch_indices,paper_lr,config_digest

class DiagnosticTests(unittest.TestCase):
    def fixture(self):
        cfg={'train_segments_per_epoch':660,'actual_batch':2,'paper_epochs':200,'seed':20270101}
        train=SimpleNamespace(scenes=[{'scene':f'{i:06d}','files':{role:{'path':f'flac/train/{i:06d}/{role}.flac','bytes':1,'sha256':'a'*64} for role in ('speech','music','sfx')}} for i in range(60)])
        old={'cursor':SOURCE_CURSOR,'config':cfg};rows=[]
        for i in range(UPDATES):
            cursor=SOURCE_CURSOR+i;epoch,within=divmod(cursor,330);indices=epoch_indices(660,cfg['seed'],epoch)[2*within:2*(within+1)];lr=paper_lr(cursor,330)
            src=[]
            for index in indices:
                j,k=divmod(index,SEGMENTS_PER_SCENE);scene=train.scenes[j];start=segment_starts('train',scene['scene'],epoch,cfg['seed'])[k]
                src.append({'index':index,'scene':scene['scene'],'segment_index':k,'start_sample':start,'end_sample':start+SEGMENT_SAMPLES,'source_role_files':scene['files'],'spatial_params':[asdict(q) for q in spatial_params('train',scene['scene'],epoch,cfg['seed'])]})
            ident={'epoch':epoch,'within_epoch':within,'indices':indices,'mix_sha256':'a'*64,'stems_sha256':'b'*64,'next_lr':lr,'source_segments':src}
            cmp={'rel_l2':0.,'absmax':0.,'cosine':1.,'cpu_norm':1.,'gpu_norm':1.};roles=('speech','music','sfx','non_speech');stages=('all','stage1','stage2')
            losses={k:{'cpu':.1,'gpu':.1,'absolute_error':0.,'limit':.0001} for k in (*roles,'joint')}
            orig={'pass':False,'step':cursor+1,'lr':lr,'checks':{k:True for k in ('outputs','losses','moments','bn_counters_and_adam_step','bn_running_buffers')},'outputs':{k:dict(cmp) for k in roles},'losses':losses,'gradients':{k:{**cmp,'rel_l2':.006,'cosine':.99998 if i==0 else .9998} for k in stages},'parameter_updates':{k:{**cmp,'rel_l2':.006,'absmax':.0001} for k in stages},'moments':{k:dict(cmp) for k in ('exp_avg','exp_avg_sq')},'batchnorm_running_buffers':cmp}
            orig['checks'].update({'gradients':False,'updates':False})
            checks=trajectory_step_checks(orig)
            rows.append({'batch':ident,'original_strict_result':orig,'original_strict_pass':False,'prospective_checks':checks,'prospective_step_pass':all(checks.values())})
        r={'all_rows':rows,'test_sealed':True,'canonical_migration_authorized':False,'dev_equivalence_limits':DEV_LIMITS,'cpu_default_vs_scalar_exact':True,'cuda_first_repeat_exact':True,'shared':{'batch_sequence_sha256':config_digest([x['batch'] for x in rows])},'all_step_prospective_pass':False,'all_original_strict_pass':False,'trajectory_prospective_pass':False,'cumulative_parameters':{'pass':True}}
        return r,old,train
    def test_real_metadata_and_failed_steps_bound(self):
        r,o,t=self.fixture();result=verify_failed_sequence(r,o,t)
        self.assertEqual(result['steps'],25);self.assertEqual(len(result['prospective_failed_steps']),24)
        for mutate in (lambda x:x['all_rows'].pop(),lambda x:x.update(trajectory_prospective_pass=True),lambda x:x.update(all_step_prospective_pass=True),lambda x:x['all_rows'][0]['batch']['source_segments'][0].update(start_sample=-1),lambda x:x['all_rows'][0]['original_strict_result']['checks'].update(gradients=True)):
            bad=copy.deepcopy(r);mutate(bad)
            with self.assertRaises(ValueError):verify_failed_sequence(bad,o,t)
    def test_cumulative_failure_is_preserved(self):
        stage={'rel_l2':.04,'absmax':.001,'cosine':.999,'cpu_norm':1.,'gpu_norm':1.}
        actual={'pass':False,'relative_limit':.03,'stages':{k:dict(stage) for k in ('all','stage1','stage2')}}
        verify_cumulative(actual,actual)
        bad=copy.deepcopy(actual);bad['pass']=True
        with self.assertRaises(ValueError):verify_cumulative(bad,actual)
    def test_within_dev_margins_never_authorizes(self):
        args=SimpleNamespace(source_sha256=SOURCE_SHA,trajectory_receipt_sha256='a'*64,cpu_final_sha256='b'*64,cuda_final_sha256='c'*64)
        r=diagnostic_receipt(args,{'speech_perceptual_metrics':{}},{},{'pass':True},{'trajectory_prospective_pass':False},1.)
        self.assertTrue(r['diagnostic_only']);self.assertTrue(r['diagnostic_dev_margins_met'])
        self.assertFalse(r['prospective_trajectory_and_dev_pass']);self.assertFalse(r['original_strict_gate_reclassified']);self.assertFalse(r['canonical_migration_authorized'])
if __name__=='__main__':unittest.main()
