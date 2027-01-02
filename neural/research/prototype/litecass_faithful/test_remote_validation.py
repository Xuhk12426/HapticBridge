"""Model-free external CPU validation handoff tests. No real DnR, model forwards, or optimizer updates."""
import copy,tempfile,unittest
from pathlib import Path
import torch
from train_cuda_remote import *

class RemoteValidationTests(unittest.TestCase):
    def setUp(self):
        cfg={'code_pins':BASE_CODE_PINS,'gpu_code_pins':migration_code_pins(),'actual_batch':2,'train_segments_per_epoch':660,'dev_segments':132,'validate_every':100,'role_gate':{'split_counts':{'train':60,'val':12,'test':33}},'speech_perceptual_metrics':{'status':'enabled','versions':{'pesq':'0.0.4','pystoi':'0.4.1'}},'versions':{'torch':'2.14.1+cu130','numpy':'2.3.5','soundfile':'0.14.0'},'input_pins':{'manifest':'a'*64}}
        self.c={'config':cfg,'cursor':800,'history':[{'update':i} for i in range(1,801)],'validation':[{'update':660},{'update':700}],'pending_validation':True,'model':{'a':torch.tensor([1.,2.]),'bn':torch.tensor(800,dtype=torch.int64)},'optimizer':{'state':{i:{'step':torch.tensor(800.),'exp_avg':torch.tensor([.1]),'exp_avg_sq':torch.tensor([.01])} for i in range(208)},'param_groups':[{'lr':paper_lr(799,330)}]},'torch_rng':torch.tensor([1,2],dtype=torch.uint8),'cuda_rng':torch.tensor([3,4],dtype=torch.uint8),'migrations':[{'scope':'migration'}],'device_migration':{'source_checkpoint_sha256':'c'*64},'remote_validation':{'backend':BACKEND,'driver_sha256':remote_pin(),'required_original_metric_configuration':cfg['speech_perceptual_metrics']},'remote_validation_receipts':[]}
        self.source='b'*64;keys=('sdr','si_sdr','si_sdr_i','ild_absolute_error_db','icc_absolute_error','itd_absolute_error_us');metric={'segments':132,'scenes':12,'seconds':1.,'itd_undefined_including_silent':[0.,1.,2.],'waveform_loss':.1,'role_metrics':{k:[1.,2.,3.] for k in keys},'scene_macro_role_metrics':{k:[1.,2.,3.] for k in keys},'role_metric_support':{k:[132.,131.,130.] for k in keys},'speech_perceptual':{'status':'computed','score':{'pesq':2.,'stoi':.8},'scored_channels':{'pesq':200,'stoi':200},'silent_reference_channels':60,'pesq_unavailable_channels':4,'stoi_unavailable_channels':4}}
        self.r={'scope':'read-only exact CPU validation, no optimizer or held test','binding':validation_binding(self.c,self.source),'validation_device':'cpu','test_sealed':True,'optimizer_instantiated':False,'validated':True,'runtime':{'torch':'2.14.1+cpu','numpy':'2.3.5','soundfile':'0.14.0'},'metric_configuration':cfg['speech_perceptual_metrics'],'validation_record':{'update':800,'epoch':800/330,'metrics':metric}}
    def test_exact_import_only_appends_record(self):
        pending=protected_state_digests(self.c);new=apply_validation_receipt(self.c,self.source,self.r)
        self.assertEqual(protected_state_digests(new),pending);self.assertTrue(self.c['pending_validation']);self.assertFalse(new['pending_validation']);self.assertEqual(len(new['validation']),len(self.c['validation'])+1);self.assertEqual(new['validation'][-1],self.r['validation_record']);self.assertEqual(new['remote_validation_receipts'][-1]['pending_checkpoint_sha256'],self.source)
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'current.pt';atomic_pt(p,new);q=read_checkpoint(p,sha(p));exact_tree_equal(new,q);self.assertEqual(protected_state_digests(q),pending)
    def test_wrong_bindings_or_duplicate_rejected(self):
        for field,value in [('checkpoint_sha256','d'*64),('cursor',801),('config_sha256','e'*64),('protected_state_digests',{}),('prior_validation_sha256','f'*64)]:
            r=copy.deepcopy(self.r);r['binding'][field]=value
            with self.subTest(field=field),self.assertRaises(ValueError):apply_validation_receipt(self.c,self.source,r)
        a=apply_validation_receipt(self.c,self.source,self.r)
        with self.assertRaises(ValueError):apply_validation_receipt(a,self.source,self.r)
        changed=copy.deepcopy(self.c);changed['optimizer']['state'][0]['exp_avg'][0]=99
        with self.assertRaises(ValueError):apply_validation_receipt(changed,self.source,self.r)
    def test_no_metric_substitution(self):
        for edit in ('pesq','stoi','segments','device'):
            r=copy.deepcopy(self.r)
            if edit in ('pesq','stoi'):del r['validation_record']['metrics']['speech_perceptual']['score'][edit]
            elif edit=='segments':r['validation_record']['metrics']['segments']=2
            else:r['validation_device']='cuda'
            with self.subTest(edit=edit),self.assertRaises(ValueError):apply_validation_receipt(self.c,self.source,r)
    def test_required_due_checkpoint_and_pending_ledger(self):
        c=copy.deepcopy(self.c);c['pending_validation']=False
        with self.assertRaises(ValueError):check_remote_state(c)
        c=copy.deepcopy(self.c);c['validation'].append({'update':800})
        with self.assertRaises(ValueError):check_remote_state(c)
    def test_state_digest_tensor_dtype_and_shape(self):
        self.assertNotEqual(state_digest(torch.tensor([1.,2.])),state_digest(torch.tensor([1.,2.],dtype=torch.float64)));self.assertNotEqual(state_digest(torch.tensor([1.,2.])),state_digest(torch.tensor([[1.,2.]])))

if __name__=='__main__':unittest.main()
