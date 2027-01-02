"""One-way, explicitly authorized CPU -> CUDA migration for the pinned research driver.

No model/data/loss or scientific schedule changes. CPU driver train.py remains byte-identical.
CUDA cross-device numerical parity is measured, not presumed bit-identical.
"""
from __future__ import annotations
import copy, hashlib, io, json, os, platform, re, sys
from pathlib import Path

# cuBLAS deterministic workspace must be configured before CUDA is initialized.
if 'CUBLAS_WORKSPACE_CONFIG' not in os.environ:
    os.environ['CUBLAS_WORKSPACE_CONFIG'] = ':4096:8'
import torch
import numpy as np
import soundfile as sf
from model import LiteCASSK8, Estimates
from train import sha, config_digest, validation_due, load_speech_metrics, verify_batch, epoch_indices, paper_lr

BASE_COMMIT='91ed70202ea8147da03717a81209bc3ae8991421'
BASE_CODE_PINS={'train.py':'e3b9bd48f33425ad5ce8f116dc59802c38dbb5b79f03e0a03890210fc6a38709','model.py':'750bc659764f82a55a425fa6a5846b69d369b2dbccb9946d7995fc8ca2825003','data.py':'8f81a2f66d642dc252961951a181e326f37b9ee05c5e3b86e693bc190d44eaa4'}
DEVICE_SCHEMA='litecass-cuda-fp32-v1'
# Prospective diagnostic limits; failing parity blocks migration, not permission to reinterpret acceptance.
PARITY_LIMITS={'output_rel_l2':1e-3,'output_absmax':1e-3,'loss_abs_floor':1e-6,'loss_relative':1e-3,'gradient_rel_l2':5e-3,'gradient_cosine_min':.9999,'update_rel_l2':.03,'update_abs_floor':1e-7,'update_lr_fraction':.05,'moment_rel_l2':.01,'relative_norm_floor':1e-12}


def verify_base_code():
    here=Path(__file__).resolve().parent
    actual={n:sha(here/n) for n in BASE_CODE_PINS}
    if actual!=BASE_CODE_PINS:raise ValueError('pinned CPU model/data/driver changed; no migration')
    return actual


def migration_code_pins():
    here=Path(__file__).resolve().parent
    return {n:sha(here/n) for n in ('gpu_migration.py','train_cuda.py','gpu_parity.py')}


def configure_cuda(index=0):
    if os.environ.get('CUBLAS_WORKSPACE_CONFIG') not in (':4096:8',':16:8'):
        raise RuntimeError('incompatible cuBLAS deterministic workspace')
    if index!=0:raise ValueError('this scoped migration requires visible CUDA device 0')
    if not torch.cuda.is_available():raise RuntimeError('CUDA unavailable; no CPU fallback')
    if torch.version.cuda is None:raise RuntimeError('CUDA PyTorch build required')
    device=torch.device('cuda:0');torch.cuda.set_device(device)
    # Separate deterministic settings; no silent reduced-precision acceleration.
    torch.backends.cudnn.benchmark=False;torch.backends.cudnn.deterministic=True
    torch.set_float32_matmul_precision('highest')
    torch.backends.cuda.matmul.allow_tf32=False;torch.backends.cudnn.allow_tf32=False
    torch.backends.cuda.matmul.allow_fp16_reduced_precision_reduction=False
    torch.backends.cuda.matmul.allow_bf16_reduced_precision_reduction=False
    torch.use_deterministic_algorithms(True,warn_only=False)
    props=torch.cuda.get_device_properties(device)
    if (props.major,props.minor)!=(7,5) or '2080' not in props.name:
        raise RuntimeError(f'unapproved device for this RTX2080 migration: {props.name}, CC {props.major}.{props.minor}')
    return device,{'schema':DEVICE_SCHEMA,'device':'cuda:0','gpu_name':props.name,'compute_capability':[props.major,props.minor],'total_memory_bytes':props.total_memory,'torch_build':str(torch.__version__),'cuda_build':str(torch.version.cuda),'cudnn':torch.backends.cudnn.version(),'python':platform.python_version(),'os':platform.system(),'platform':platform.platform(),'float32_matmul_precision':'highest','amp':False,'tf32':False,'deterministic_algorithms':True,'cudnn_benchmark':False,'cudnn_deterministic':True,'cublas_workspace_config':os.environ['CUBLAS_WORKSPACE_CONFIG'],'adam_execution':'scalar_loop_nonforeach_nonfused','metric_execution':'CPU, same original metric functions and waveforms copied from CUDA inference'}


def read_checkpoint(path,expected_sha):
    path=Path(path)
    if not re.fullmatch(r'[a-f0-9]{64}',expected_sha or '') or not path.is_file():raise ValueError('exact authorized checkpoint SHA mismatch')
    blob=path.read_bytes()
    if hashlib.sha256(blob).hexdigest()!=expected_sha:raise ValueError('exact authorized checkpoint SHA mismatch')
    return torch.load(io.BytesIO(blob),map_location='cpu',weights_only=True)


def validate_cpu_source(old,source_sha):
    cfg=old['config'];cursor=old['cursor'];hist=old['history'];records=old['validation']
    if not re.fullmatch(r'[a-f0-9]{64}',source_sha or ''):raise ValueError('source SHA invalid')
    if cfg.get('code_pins')!=BASE_CODE_PINS or 'device_execution' in cfg or 'gpu_code_pins' in cfg:
        raise ValueError('source must be pinned original CPU driver, not already migrated')
    if cfg.get('actual_batch')!=2 or cfg.get('architecture')!='K8 independent masks joint' or cfg.get('gradient_accumulation') is not False:
        raise ValueError('only exact approved batch-2 K8 run may migrate')
    if type(cursor) is not int or cursor<=0 or len(hist)!=cursor or old.get('pending_validation') is not False:
        raise ValueError('migration requires durable completed validation checkpoint')
    if not records or records[-1].get('update')!=cursor:
        raise ValueError('exact source must be a validated checkpoint, not unvalidated update')
    if [r.get('update') for r in hist]!=list(range(1,cursor+1)):
        raise ValueError('training history cursor/order inconsistent')
    if len({r.get('update') for r in records})!=len(records) or sorted(r['update'] for r in records)!=[r['update'] for r in records]:
        raise ValueError('validation ledger inconsistent')
    if any(m.get('scope','').startswith('CPU to CUDA') for m in old.get('migrations',[])):
        raise ValueError('source already migrated')
    if not old['optimizer']['state'] or {int(s['step']) for s in old['optimizer']['state'].values()}!={cursor}:
        raise ValueError('source Adam cursor mismatch')
    if len(old['optimizer']['param_groups'])!=1:raise ValueError('unexpected optimizer parameter groups')
    g=old['optimizer']['param_groups'][0]
    steps=(cfg['train_segments_per_epoch']+cfg['actual_batch']-1)//cfg['actual_batch']
    if g.get('lr')!=paper_lr(cursor-1,steps) or g.get('betas')!=(.9,.999) or g.get('eps')!=1e-8 or g.get('weight_decay')!=0.:
        raise ValueError('source optimizer settings/schedule mismatch')
    if g.get('foreach') not in (None,False) or g.get('fused') not in (None,False) or g.get('capturable') is not False or g.get('amsgrad') is not False or g.get('maximize') is not False or g.get('differentiable') is not False or g.get('decoupled_weight_decay',False) is not False:
        raise ValueError('unexpected optimizer execution mode')
    if not isinstance(old.get('torch_rng'),torch.Tensor) or old['torch_rng'].dtype!=torch.uint8 or old['torch_rng'].device.type!='cpu':
        raise ValueError('source CPU RNG unavailable')
    for t in old['model'].values():
        if not isinstance(t,torch.Tensor) or t.device.type!='cpu' or (t.is_floating_point() and t.dtype!=torch.float32):raise ValueError('source model dtype/device mismatch')
    return cfg


def validate_migration_config(old_cfg,new_cfg):
    """Allowed deltas: torch build suffix, new device/environment declaration, supplementary GPU code pins; no other configuration changes."""
    expected=copy.deepcopy(old_cfg)
    previous=old_cfg['versions']['torch'];current=new_cfg['versions']['torch']
    if previous.split('+',1)[0]!=current.split('+',1)[0] or '+cpu' not in previous or '+cu' not in current:
        raise ValueError('same Torch release required with CPU→CUDA build suffix only')
    expected['versions']['torch']=current
    adjustment=new_cfg['device_execution'].get('scene_cache_adjustment')
    if adjustment is not None:
        if adjustment!={'old_mib':old_cfg.get('scene_cache_mib'),'new_mib':new_cfg.get('scene_cache_mib'),'scope':'operational memory bound; same exact source identities and prospective preprocessing parity verified'} or type(new_cfg.get('scene_cache_mib')) is not int or not 0<=new_cfg['scene_cache_mib']<=old_cfg['scene_cache_mib']:raise ValueError('invalid scene-cache-only migration')
        expected['scene_cache_mib']=new_cfg['scene_cache_mib']
    expected['device_execution']=new_cfg['device_execution']
    expected['gpu_code_pins']=new_cfg['gpu_code_pins']
    if expected!=new_cfg:raise ValueError('migration changes unrelated configuration')
    if new_cfg['code_pins']!=BASE_CODE_PINS or new_cfg['device_execution'].get('schema')!=DEVICE_SCHEMA:
        raise ValueError('unapproved core code or device configuration')
    return True


def restore_inputs(cfg,args,*,require_speech_metrics=True,cache_override=None):
    """CPU preprocessing and held-test hash-only gate, exactly the source configuration."""
    verify_base_code()
    for name,digest in cfg['input_pins'].items():
        if sha(getattr(args,name))!=digest:raise ValueError(f'input pin differs: {name}')
    if cfg['versions']['numpy']!=np.__version__ or cfg['versions']['soundfile']!=sf.__version__:
        raise ValueError('same NumPy and soundfile versions required to preserve data path')
    speech_backend=None
    if require_speech_metrics:
        mode='required' if cfg['speech_perceptual_metrics']['status']=='enabled' else 'off'
        speech_backend,speech_cfg=load_speech_metrics(mode)
        if speech_cfg!=cfg['speech_perceptual_metrics']:raise ValueError('speech metric backend/version differs')
    from data import PaperDNrDataset
    common=(args.root_flac,args.manifest,args.netflix_metadata,args.hf_metadata,args.review_evidence)
    kwargs={'epoch':0,'master_seed':cfg['seed'],'scene_cache_bytes':(cfg['scene_cache_mib'] if cache_override is None else cache_override)*1024*1024}
    train=PaperDNrDataset(*common,split='train',**kwargs);dev=PaperDNrDataset(*common,split='val',**kwargs)
    if train.gate_receipt!=cfg['role_gate'] or dev.gate_receipt!=cfg['role_gate'] or len(train)!=cfg['train_segments_per_epoch'] or len(dev)!=cfg['dev_segments']:
        raise ValueError('source data gate, split, or lengths differ')
    return train,dev,speech_backend


def exact_tree_equal(a,b,path='state'):
    """Roundtrip compare all tensors, scalar and container values, including dtype/shape."""
    if isinstance(a,torch.Tensor):
        if not isinstance(b,torch.Tensor) or a.dtype!=b.dtype or a.shape!=b.shape or not torch.equal(a.detach().cpu(),b.detach().cpu()):raise ValueError(f'tensor roundtrip mismatch: {path}')
    elif isinstance(a,dict):
        if not isinstance(b,dict) or a.keys()!=b.keys():raise ValueError(f'mapping mismatch: {path}')
        for k in a:exact_tree_equal(a[k],b[k],path+'.'+str(k))
    elif isinstance(a,(tuple,list)):
        if type(a)!=type(b) or len(a)!=len(b):raise ValueError(f'container mismatch: {path}')
        for i,(x,y) in enumerate(zip(a,b)):exact_tree_equal(x,y,path+f'[{i}]')
    elif type(a)!=type(b) or a!=b:raise ValueError(f'value mismatch: {path}')


def optimizer_copy_for_device(old):
    """Preserve all numerical state; pin scalar implementation previously implicit on CPU."""
    s=copy.deepcopy(old)
    for g in s['param_groups']:
        if g.get('foreach') not in (None,False) or g.get('fused') not in (None,False):raise ValueError('unexpected original Adam implementation')
        g['foreach']=False;g['fused']=False
    return s


def load_isolated_optimizer_state(opt,source):
    """Adam.load_state_dict may retain CPU tensor storage. Always clone the source.

    This protects the immutable checkpoint snapshot from disposable updates and
    same-device resume; optimizer state stays numerically identical at load.
    """
    cloned=copy.deepcopy(source)
    opt.load_state_dict(cloned)
    exact_tree_equal(source,opt.state_dict(),'optimizer loaded clone')


def restore_model_optimizer(old,device,*,migration=False):
    model=LiteCASSK8().to(device=device,dtype=torch.float32)
    opt=torch.optim.Adam(model.parameters(),lr=1e-4,betas=(.9,.999),eps=1e-8,weight_decay=0.,foreach=False,fused=False)
    model.load_state_dict(old['model'],strict=True)
    expected=optimizer_copy_for_device(old['optimizer']) if migration else old['optimizer']
    load_isolated_optimizer_state(opt,expected)
    exact_tree_equal(old['model'],model.state_dict(),'model')
    exact_tree_equal(expected,opt.state_dict(),'optimizer')
    # Noncapturable Adam leaves scalar step on CPU; moment tensors must follow parameter device.
    for param,state in opt.state.items():
        if state['step'].device.type!='cpu' or int(state['step'])!=old['cursor']:raise ValueError('Adam step state location or value differs')
        for k in ('exp_avg','exp_avg_sq'):
            if state[k].device!=param.device or state[k].dtype!=param.dtype:raise ValueError(f'Adam {k} device/dtype mismatch')
    return model,opt


def cpu_snapshot(tree):
    if isinstance(tree,torch.Tensor):return tree.detach().to('cpu',copy=True)
    if isinstance(tree,dict):return {k:cpu_snapshot(v) for k,v in tree.items()}
    if isinstance(tree,list):return [cpu_snapshot(x) for x in tree]
    if isinstance(tree,tuple):return tuple(cpu_snapshot(x) for x in tree)
    return copy.deepcopy(tree)


def cuda_seed(source_sha):return int(source_sha[:16],16)%(2**63-1)


def restore_rng(old,source_sha=None):
    # Existing CPU state is exact. There was no prior CUDA RNG state to restore.
    torch.set_rng_state(old['torch_rng'])
    if source_sha is not None:torch.cuda.manual_seed(cuda_seed(source_sha))
    else:torch.cuda.set_rng_state(old['cuda_rng'],device=0)


def batch_identity(train,cfg,cursor):
    steps=(len(train)+cfg['actual_batch']-1)//cfg['actual_batch'];epoch=cursor//steps;within=cursor%steps
    if epoch>=cfg['paper_epochs']:raise ValueError('source training already complete')
    train.set_epoch(epoch);order=epoch_indices(len(train),cfg['seed'],epoch);indices=order[within*cfg['actual_batch']:(within+1)*cfg['actual_batch']]
    pairs=[train[i] for i in indices];mix=torch.stack([x[0] for x in pairs]);stems=torch.stack([x[1] for x in pairs]);verify_batch(mix,stems)
    h=lambda t:hashlib.sha256(t.contiguous().numpy().tobytes()).hexdigest()
    from dataclasses import asdict
    from data import SEGMENTS_PER_SCENE, SEGMENT_SAMPLES, segment_starts, spatial_params
    segments=[]
    for index in indices:
        i,j=divmod(index,SEGMENTS_PER_SCENE);scene=train.scenes[i];start=segment_starts('train',scene['scene'],epoch,cfg['seed'])[j]
        segments.append({'index':index,'scene':scene['scene'],'segment_index':j,'start_sample':start,'end_sample':start+SEGMENT_SAMPLES,'source_role_files':{k:scene['files'][k] for k in ('speech','music','sfx')},'spatial_params':[asdict(x) for x in spatial_params('train',scene['scene'],epoch,cfg['seed'])]})
    return mix,stems,{'epoch':epoch,'within_epoch':within,'indices':indices,'mix_sha256':h(mix),'stems_sha256':h(stems),'next_lr':paper_lr(cursor,steps),'source_segments':segments}


class CpuOutputAdapter(torch.nn.Module):
    """Use original CPU validation driver unchanged; only model forward runs on CUDA."""
    def __init__(self,model,device):super().__init__();self.model=model;self.device=device
    def forward(self,x):
        est=self.model(x.to(self.device));return Estimates(*(getattr(est,k).cpu() for k in ('speech','music','sfx','non_speech')))


def verify_cloud_batch_receipt(path,expected_sha,source_sha,old,identity):
    p=Path(path)
    if not expected_sha or sha(p)!=expected_sha:raise ValueError('cloud batch receipt hash mismatch')
    r=json.loads(p.read_text())
    if r.get('checkpoint_sha256')!=source_sha or r.get('cursor')!=old['cursor'] or r.get('input_pins')!=old['config']['input_pins'] or r.get('code_pins')!=old['config']['code_pins'] or r.get('identity')!={k:v for k,v in identity.items() if k!='source_segments'} or ('source_segments' in identity and r.get('source_segments')!=identity['source_segments']):
        raise ValueError('local input differs from exact cloud first-batch identity; no migration')
    return r


def host_memory():
    """Windows physical RAM guard without a new dependency."""
    if platform.system()=='Windows':
        import ctypes
        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_=[('dwLength',ctypes.c_ulong),('dwMemoryLoad',ctypes.c_ulong),('ullTotalPhys',ctypes.c_ulonglong),('ullAvailPhys',ctypes.c_ulonglong),('ullTotalPageFile',ctypes.c_ulonglong),('ullAvailPageFile',ctypes.c_ulonglong),('ullTotalVirtual',ctypes.c_ulonglong),('ullAvailVirtual',ctypes.c_ulonglong),('ullAvailExtendedVirtual',ctypes.c_ulonglong)]
        st=MEMORYSTATUSEX();st.dwLength=ctypes.sizeof(st)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):raise OSError('GlobalMemoryStatusEx failed')
        return {'total_bytes':int(st.ullTotalPhys),'available_bytes':int(st.ullAvailPhys),'load_percent':int(st.dwMemoryLoad)}
    raise RuntimeError('this benchmark requires Windows physical memory monitoring')


class HostMemoryGuard:
    """Disposable benchmark guard; stop at update boundaries, never touch canonical files."""
    START_MIN=2*1024**3;DURING_MIN=1024**3;MAX_LOAD=92
    def __init__(self):
        import threading,time
        self.stop=threading.Event();self.failed=threading.Event();self.rows=[];self.error=None
        initial=host_memory();self.rows.append(initial)
        if initial['available_bytes']<self.START_MIN or initial['load_percent']>=self.MAX_LOAD:raise RuntimeError('insufficient responsive host memory before benchmark')
        def monitor():
            while not self.stop.wait(.5):
                try:r=host_memory();self.rows.append(r)
                except Exception as e:self.error=str(e);self.failed.set();return
                if r['available_bytes']<512*1024**2 or r['load_percent']>=96:
                    # Severe physical RAM pressure: this process is disposable; no checkpoint can be changed.
                    print('ABORT: severe host memory pressure during disposable benchmark',file=sys.stderr,flush=True);os._exit(3)
                if r['available_bytes']<self.DURING_MIN or r['load_percent']>=self.MAX_LOAD:
                    self.error='host memory crossed disposable benchmark guard';self.failed.set();return
        self.thread=threading.Thread(target=monitor,daemon=True);self.thread.start()
    def check(self):
        r=host_memory();self.rows.append(r)
        if self.failed.is_set() or r['available_bytes']<self.DURING_MIN or r['load_percent']>=self.MAX_LOAD:raise RuntimeError(self.error or 'host memory pressure: abort disposable benchmark')
    def finish(self):
        self.stop.set();self.thread.join(timeout=2);self.check();return {'start_min_bytes':self.START_MIN,'during_min_bytes':self.DURING_MIN,'max_load_percent':self.MAX_LOAD,'measurements':len(self.rows),'minimum_available_bytes':min(r['available_bytes'] for r in self.rows),'maximum_load_percent':max(r['load_percent'] for r in self.rows),'aborted':False}


PREPROCESS_LIMITS={'absmax':2e-6,'relative_l2':1e-6,'denominator_floor':1e-12}
def compare_cloud_batch(path,expected_sha,npz_path,npz_sha,source_sha,old,mix,stems,identity):
    p=Path(path)
    if not expected_sha or sha(p)!=expected_sha:raise ValueError('cloud batch receipt hash mismatch')
    r=json.loads(p.read_text());ci=r.get('identity',{})
    if r.get('checkpoint_sha256')!=source_sha or r.get('cursor')!=old['cursor'] or r.get('input_pins')!=old['config']['input_pins'] or r.get('code_pins')!=old['config']['code_pins'] or r.get('source_segments')!=identity.get('source_segments') or {k:v for k,v in ci.items() if k not in ('mix_sha256','stems_sha256')}!={k:v for k,v in identity.items() if k not in ('mix_sha256','stems_sha256','source_segments')}:
        raise ValueError('cross-host source files/segment identities or spatial parameters differ')
    if not npz_sha or npz_sha!=r.get('tensor_reference_npz_sha256') or sha(npz_path)!=npz_sha:raise ValueError('exact cloud tensor reference archive hash mismatch')
    exact=all(ci[k]==identity[k] for k in ('mix_sha256','stems_sha256'));errors={}
    if not exact:
        with np.load(npz_path,allow_pickle=False) as z:
            if set(z.files)!={'mix','stems'}:raise ValueError('unexpected cloud tensor archive keys')
            for key,x in (('mix',mix),('stems',stems)):
                y=z[key];a=x.contiguous().numpy()
                if y.dtype!=np.float32 or a.dtype!=np.float32 or y.shape!=a.shape or not np.isfinite(y).all() or not np.isfinite(a).all():raise ValueError('reference tensor shape/precision/finite mismatch')
                if hashlib.sha256(y.tobytes()).hexdigest()!=ci[key+'_sha256']:raise ValueError('cloud reference array hash mismatch')
                d=a.astype('float64')-y.astype('float64');rel=float(np.linalg.norm(d.ravel())/max(np.linalg.norm(y.astype('float64').ravel()),PREPROCESS_LIMITS['denominator_floor']));ab=float(np.abs(d).max());errors[key]={'relative_l2':rel,'absmax':ab}
                if rel>PREPROCESS_LIMITS['relative_l2'] or ab>PREPROCESS_LIMITS['absmax']:raise ValueError(f'cross-host preprocessing exceeds prospective bounds: {key} {errors[key]}')
    return {'pass':True,'exact':exact,'limits':PREPROCESS_LIMITS,'actual_errors':errors,'cloud_reference_sha256':expected_sha,'cloud_npz_sha256':npz_sha,'scope':'same exact source files, segments, parameters and local deterministic generation; no reference tensor substituted'}
