"""Lightweight fail-closed and exact tensor tree tests; no model forwards or training."""
import copy,json,tempfile,unittest
from pathlib import Path
from gpu_migration import *
from train_cuda import verify_parity_receipt, verify_batch_schedule
import torch

class MigrationTests(unittest.TestCase):
    def setUp(self):
        self.old={'code_pins':copy.deepcopy(BASE_CODE_PINS),'versions':{'torch':'2.14.1+cpu','numpy':'2.3.5','soundfile':'0.14.0'},'actual_batch':2,'seed':20270101,'architecture':'K8 independent masks joint','gradient_accumulation':False,'paper_epochs':200,'train_segments_per_epoch':660,'dev_segments':132,'input_pins':{'manifest':'a'},'role_gate':{'ready':True,'all_splits_verified':True},'validate_every':100,'scene_cache_mib':512,'loss':'unchanged'}
        self.new=copy.deepcopy(self.old);self.new['versions']['torch']='2.14.1+cu128';self.new['device_execution']={'schema':DEVICE_SCHEMA,'device':'cuda:0'};self.new['gpu_code_pins']={'entry':'pinned'}
    def test_pinned_cpu_code_unchanged(self):self.assertEqual(verify_base_code(),BASE_CODE_PINS)
    def test_exact_config_allowed_and_rejected(self):
        self.assertTrue(validate_migration_config(self.old,self.new))
        for field,value in [('actual_batch',4),('seed',7),('loss','changed'),('input_pins',{'manifest':'b'}),('role_gate',{}),('validate_every',25),('architecture','new architecture')]:
            x=copy.deepcopy(self.new);x[field]=value
            with self.subTest(field=field),self.assertRaises(ValueError):validate_migration_config(self.old,x)
        for field,value in [('torch','2.15.0+cu128'),('numpy','2.4'),('soundfile','0.13')]:
            x=copy.deepcopy(self.new);x['versions'][field]=value
            with self.subTest(field=field),self.assertRaises(ValueError):validate_migration_config(self.old,x)
    def test_tensor_and_optimizer_roundtrip(self):
        a={'state':{'x':torch.tensor([1.,2.]),'step':torch.tensor(7.)},'param_groups':[{'lr':1e-4,'foreach':None,'fused':None,'betas':(.9,.999)}]};b=cpu_snapshot(a);exact_tree_equal(a,b);self.assertTrue(a['state']['x'] is not b['state']['x'])
        c=optimizer_copy_for_device(a);self.assertIsNone(a['param_groups'][0]['foreach']);self.assertFalse(c['param_groups'][0]['foreach']);exact_tree_equal(a['state'],c['state']);self.assertEqual(c['param_groups'][0]['lr'],a['param_groups'][0]['lr'])
        for bad in [torch.tensor([1.,2.],dtype=torch.float64),torch.tensor([1.,3.]),torch.tensor([[1.,2.]])]:
            b=cpu_snapshot(a);b['state']['x']=bad
            with self.assertRaises(ValueError):exact_tree_equal(a,b)
    def test_adam_clone_does_not_alias_immutable_cpu_checkpoint(self):
        # Actual tiny Adam step; plain same-device load_state_dict aliases state
        # tensors on the pinned Torch CPU release. Source must not be modified.
        p=torch.nn.Parameter(torch.tensor([.5,-.25]));opt=torch.optim.Adam([p],lr=1e-4)
        p.grad=torch.tensor([.1,-.2]);opt.step();source_model=p.detach().clone();source_opt=cpu_snapshot(opt.state_dict());frozen=cpu_snapshot(source_opt)
        clones=[]
        for explicit in (False,True):
            q=torch.nn.Parameter(source_model.clone());kwargs={'foreach':False,'fused':False} if explicit else {};o=torch.optim.Adam([q],lr=1e-4,**kwargs)
            state=optimizer_copy_for_device(source_opt) if explicit else source_opt
            load_isolated_optimizer_state(o,state)
            for k in ('step','exp_avg','exp_avg_sq'):
                self.assertNotEqual(o.state[q][k].data_ptr(),source_opt['state'][0][k].data_ptr())
            q.grad=torch.tensor([.2,-.1]);o.step();exact_tree_equal(frozen,source_opt);self.assertTrue(torch.equal(source_model,p.detach()));self.assertEqual(int(o.state[q]['step']),2);self.assertEqual(int(source_opt['state'][0]['step']),1)
            clones.append((q.detach().clone(),optimizer_copy_for_device(o.state_dict())))
        exact_tree_equal(clones[0],clones[1])
    def test_read_checkpoint_integrity(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'p.pt';torch.save({'x':torch.tensor([1.])},p);x=read_checkpoint(p,sha(p));self.assertEqual(float(x['x']),1.)
            with self.assertRaises(ValueError):read_checkpoint(p,'0'*64)
    def test_parity_receipt_bindings(self):
        o={'config':self.old,'cursor':660};s='a'*64
        v={'rel_l2':0.,'absmax':0.,'cosine':1.,'cpu_norm':1.,'gpu_norm':1.};lr=.0001;roles=('speech','music','sfx','non_speech');stages=('all','stage1','stage2');lv={'cpu':.1,'gpu':.1,'absolute_error':0.,'limit':.0001}
        row={'lr':lr,'pass':True,'checks':{k:True for k in ('outputs','losses','gradients','updates','moments','bn_counters_and_adam_step','bn_running_buffers')},'outputs':{k:v for k in roles},'losses':{k:lv for k in (*roles,'joint')},'gradients':{k:v for k in stages},'parameter_updates':{k:v for k in stages},'moments':{k:v for k in ('exp_avg','exp_avg_sq')},'batchnorm_running_buffers':v}
        r={'source_checkpoint_sha256':s,'source_cursor':660,'source_config_sha256':config_digest(self.old),'candidate_config_sha256':config_digest(self.new),'code_pins':self.new['gpu_code_pins'],'device_execution':self.new['device_execution'],'limits':PARITY_LIMITS,'base_commit':BASE_COMMIT,'pass':True,'cpu_default_vs_scalar_exact':True,'cuda_repeat_exact':True,'state_roundtrip_exact':True,'immutable_source_model_optimizer_after_updates':True,'test_sealed':True,'cross_host_first_batch_exact':True,'cross_host_preprocessing':{'pass':True,'exact':True,'limits':PREPROCESS_LIMITS,'actual_errors':{}},'cloud_batch_reference_sha256':'f'*64,'host_memory_guard':{'aborted':False},'scene_cache_mib':512,'rows':[{**row,'step':i+661,'lr':paper_lr(660+i,330),'batch':{'epoch':2,'within_epoch':i,'indices':epoch_indices(660,self.old['seed'],2)[2*i:2*(i+1)],'mix_sha256':'a'*64,'stems_sha256':'b'*64,'next_lr':paper_lr(660+i,330),'source_segments':[{'index':j} for j in epoch_indices(660,self.old['seed'],2)[2*i:2*(i+1)]]}} for i in range(3)]}
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'r.json';p.write_text(json.dumps(r));self.assertEqual(verify_parity_receipt(p,sha(p),s,o,self.new),r)
            for k,v in [('source_checkpoint_sha256','b'*64),('source_cursor',661),('test_sealed',False),('immutable_source_model_optimizer_after_updates',False),('pass',False),('rows',r['rows'][:1]),('limits',{})]:
                b=copy.deepcopy(r);b[k]=v;p.write_text(json.dumps(b))
                with self.subTest(field=k),self.assertRaises(ValueError):verify_parity_receipt(p,sha(p),s,o,self.new)
            b=copy.deepcopy(r);b['rows'][0]['outputs']['speech']={'rel_l2':.7,'absmax':.7,'cosine':.5,'cpu_norm':1.,'gpu_norm':1.};p.write_text(json.dumps(b))
            with self.assertRaises(ValueError):verify_parity_receipt(p,sha(p),s,o,self.new)
            for key,newval in [('lr',.0002),('batch',r['rows'][0]['batch'])]:
                b=copy.deepcopy(r);b['rows'][1][key]=newval;p.write_text(json.dumps(b))
                with self.assertRaises(ValueError):verify_parity_receipt(p,sha(p),s,o,self.new)
    def test_scene_cache_only_with_explicit_proof_context(self):
        x=copy.deepcopy(self.new);x['scene_cache_mib']=128
        with self.assertRaises(ValueError):validate_migration_config(self.old,x)
        x['device_execution']['scene_cache_adjustment']={'old_mib':512,'new_mib':128,'scope':'operational memory bound; same exact source identities and prospective preprocessing parity verified'};self.assertTrue(validate_migration_config(self.old,x))
        x['scene_cache_mib']=1024;x['device_execution']['scene_cache_adjustment']['new_mib']=1024
        with self.assertRaises(ValueError):validate_migration_config(self.old,x)
    def test_cloud_batch_identity_required(self):
        old={'cursor':660,'config':self.old};identity={'indices':[400,647],'mix_sha256':'a','stems_sha256':'b'};rec={'checkpoint_sha256':'a'*64,'cursor':660,'input_pins':self.old['input_pins'],'code_pins':BASE_CODE_PINS,'identity':identity}
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'batch.json';p.write_text(json.dumps(rec));self.assertEqual(verify_cloud_batch_receipt(p,sha(p),'a'*64,old,identity),rec)
            with self.assertRaises(ValueError):verify_cloud_batch_receipt(p,sha(p),'a'*64,old,{**identity,'indices':[647,400]})
    def test_cross_host_preprocessing_bounded_not_substituted(self):
        old={'cursor':660,'config':self.old};mix=torch.ones(1,2,4);stems=torch.ones(1,3,2,4);dig=lambda x:hashlib.sha256(x.contiguous().numpy().tobytes()).hexdigest()
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'cloud.json';q=Path(d)/'cloud.npz';np.savez(q,mix=mix.numpy(),stems=stems.numpy());i={'indices':[400],'mix_sha256':dig(mix),'stems_sha256':dig(stems),'source_segments':[{'scene':'003225'}]};rec={'checkpoint_sha256':'a'*64,'cursor':660,'input_pins':self.old['input_pins'],'code_pins':BASE_CODE_PINS,'identity':{k:v for k,v in i.items() if k!='source_segments'},'source_segments':i['source_segments'],'tensor_reference_npz_sha256':sha(q)};p.write_text(json.dumps(rec));self.assertTrue(compare_cloud_batch(p,sha(p),q,sha(q),'a'*64,old,mix,stems,i)['exact'])
            small=mix+1e-7;smallid={**i,'mix_sha256':dig(small)};result=compare_cloud_batch(p,sha(p),q,sha(q),'a'*64,old,small,stems,smallid);self.assertFalse(result['exact']);self.assertEqual(float(small[0,0,0]),1+2**-23)
            large=mix+.01;largeid={**i,'mix_sha256':dig(large)}
            with self.assertRaises(ValueError):compare_cloud_batch(p,sha(p),q,sha(q),'a'*64,old,large,stems,largeid)
    def test_gpu_seed_stable(self):self.assertEqual(cuda_seed('a'*64),cuda_seed('a'*64));self.assertNotEqual(cuda_seed('a'*64),cuda_seed('b'*64))

if __name__=='__main__':unittest.main()
