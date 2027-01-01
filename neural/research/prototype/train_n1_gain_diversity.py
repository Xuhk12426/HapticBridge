"""Bounded N1-only isolated gain-diversity comparison, authorized local audio only.

Both arms use identical data selection, crop/attenuation schedules, initialization,
binary class objective and optimization. The intervention changes only training
input level: every other update matches attenuation to a shared batch minimum.
No N2, product route, final test audio, model qualification or production training.
"""
import argparse
import hashlib
import io
import sys
import subprocess
import json
import math
from pathlib import Path
import random
import time

import numpy as np
import torch

from causal_separator import FRAME, HOP, _analyse, _window
from subband import Head
from train_dnr_prototype import exact_bytes, unique_json
from train_preliminary import CONTEXT, SCORE, SPAN, ROLES, decode, families, rms, validate_manifest

SELECTION_SCHEMA = 'HB-N1-GAIN-SELECTION-1'
RUN_SCHEMA = 'HB-N1-GAIN-DIAGNOSTIC-1'
QUARANTINE_REASONS = {
    'fx-dnr-event-102695': 'Initial independent source eligibility review exclusion',
    'fx-dnr-event-103626': 'Initial independent source eligibility review exclusion',
    'fx-dnr-event-107640': 'Explicit reused/unknown constituent without carried license',
    'fx-dnr-event-113746': 'Explicit reused/unknown constituent without carried license',
    'fx-dnr-event-147375': 'Explicit reused/unknown constituent without carried license',
    'fx-dnr-event-136577': 'Spoken Spanish transit announcement; invalid FX supervision',
}
QUARANTINE = tuple(QUARANTINE_REASONS)
GAIN_DB = (-12, -6, 0)
MIN_RMS = 10 ** (-65 / 20)
SCORE_START = (CONTEXT + HOP - 1) // HOP
SCORE_STOP = (CONTEXT + SCORE - FRAME) // HOP + 1
SOURCE_FILES = ('train_n1_gain_diversity.py', 'subband.py', 'causal_separator.py',
                'train_preliminary.py', 'train_dnr_prototype.py')


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(value):
    return (json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + '\n').encode()


def exact_source_hash():
    root = Path(__file__).resolve().parent
    h = hashlib.sha256()
    for name in SOURCE_FILES:
        h.update(name.encode() + b'\0' + (root / name).read_bytes())
    return h.hexdigest()


def seeded(seed, key):
    return int.from_bytes(hashlib.sha256(f'{seed}/{key}'.encode()).digest()[:8], 'big')


def reviewed_selection(manifest_raw, selection_raw):
    """Validate full parent metadata including cross-split aliases, never open test files."""
    validate_manifest(manifest_raw)
    parent = unique_json(manifest_raw)
    selected = unique_json(selection_raw)
    if (selected.get('schema') != SELECTION_SCHEMA
            or selected.get('parent_manifest_sha256') != digest(manifest_raw)
            or not isinstance(selected.get('review_receipt'), str)
            or not selected['review_receipt'].strip()):
        raise ValueError('Missing exact parent/reviewed selection provenance')
    all_rows = {r['id']: r for r in parent['sources']}
    for id_ in QUARANTINE:
        if id_ in all_rows and (all_rows[id_]['split'], all_rows[id_]['role']) != ('train','fx'):
            raise ValueError('Quarantine source identity metadata conflict')
    rows = {}
    included = set()
    for split in ('train', 'val'):
        ids = selected.get(split + '_ids')
        if not isinstance(ids, list) or not ids or any(type(id_) is not str for id_ in ids):
            raise ValueError('Explicit selected IDs required for each development split')
        for id_ in ids:
            if (id_ in included or id_ in QUARANTINE or id_ not in all_rows
                    or all_rows[id_]['split'] != split):
                raise ValueError('Duplicate, quarantined, unknown or wrong-split ID: ' + id_)
            included.add(id_)
        for role in ROLES:
            rows[(split, role)] = [all_rows[id_] for id_ in ids if all_rows[id_]['role'] == role]
            if not rows[(split, role)]:
                raise ValueError(f'Empty reviewed {split}/{role} role')
    # A selected recording family cannot act as both positive and negative
    # supervision. Parent validation already rejects cross-split aliases.
    family_roles = {}
    for (split,role),group in rows.items():
        for row in group:
            for alias in families(row):
                key = (split,alias)
                if key in family_roles and family_roles[key]!=role:
                    raise ValueError('Selected family has conflicting semantic roles')
                family_roles[key]=role
    receipt = {
        'parent_manifest_sha256': digest(manifest_raw),
        'selection_sha256': digest(selection_raw),
        'review_receipt': selected['review_receipt'],
        'selected': {f'{s}/{r}': [v['id'] for v in group] for (s,r),group in rows.items()},
        'omitted_train_val_ids': sorted(r['id'] for r in all_rows.values()
            if r['split'] in ('train','val') and r['id'] not in included and r['id'] not in QUARANTINE),
        'quarantine': {'ids': list(QUARANTINE),
            'present_ids': [v for v in QUARANTINE if v in all_rows],
            'reasons': QUARANTINE_REASONS,
            'reason': 'Source eligibility flagged by independent review; excluded before any path access'},
        'test_metadata_rows': sum(r['split'] == 'test' for r in all_rows.values()),
        'test_files_accessed': 0,
        'family_limit': 'Declared recording-family alias closure; independent source-rights/near-duplicate review required',
    }
    return rows, receipt


def family_groups(rows):
    """Transitive family aliases count once, even when one row links many aliases."""
    parent = list(range(len(rows)))
    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    owners = {}
    for i,row in enumerate(rows):
        for alias in families(row):
            if alias in owners:
                parent[find(i)] = find(owners[alias])
            else:
                owners[alias] = i
    groups = {}
    for i,row in enumerate(rows):
        groups.setdefault(find(i), []).append(row)
    # Case IDs, not aliases duplicated on the same recording, determine component identity.
    return sorted((sorted(group, key=lambda r:r['id']) for group in groups.values()),
                  key=lambda group: group[0]['id'])


class FamilyDeck:
    def __init__(self, groups, rng):
        self.groups = groups
        self.rng = rng
        self.deck = []

    def choose(self, used):
        available = [i for i in range(len(self.groups)) if i not in used]
        if not available:
            raise ValueError('No distinct recording family for within-batch selection')
        if not self.deck:
            self.deck = list(range(len(self.groups)))
            self.rng.shuffle(self.deck)
        for n,i in enumerate(self.deck):
            if i not in used:
                self.deck.pop(n)
                break
        else:
            # Keep a deferred previously used family in the deck for next update.
            i = self.rng.choice(available)
        used.add(i)
        return self.rng.choice(self.groups[i]), self.groups[i][0]['id']


def build_plan(rows, updates, seed):
    rng = random.Random(seed)
    groups = {key: family_groups(group) for key,group in rows.items()}
    if len(groups['train','dx']) < 2 or len(groups['train','fx']) < 2:
        raise ValueError('Need two independent declared train DX and FX components each')
    decks = {role: FamilyDeck(groups['train',role],rng) for role in ROLES}
    plan = []
    for step in range(1,updates+1):
        # One MX negative in each eight-update block, alternating the replay
        # parity across blocks so MX is not always in only the matched mode.
        block, offset = divmod(step-1,8)
        mx = offset == (7 if block%2 == 0 else 6)
        roles = ('dx','fx','dx','mx' if mx else 'fx')
        used = {role:set() for role in ROLES}
        batch = []
        for slot,role in enumerate(roles):
            row,component = decks[role].choose(used[role])
            batch.append({'id':row['id'], 'role':role, 'component':component,
                          'crop_seed':rng.randrange(1<<63),
                          'gain_db':GAIN_DB[(step-1+slot)%len(GAIN_DB)]})
        plan.append({'step':step,'matched':step%2==0,'batch':batch})
    # Frozen model-independent evaluation subsets. Validation uses ALL selected
    # rows. Fixed training diagnostic uses one row from up to 12 families/role.
    diagnostics = {}
    training_reference = []
    for key,group in sorted(groups.items()):
        split, role = key
        cases = []
        order = list(group)
        chooser = random.Random(seeded(seed, f'eval/{split}/{role}'))
        if split == 'train':
            chooser.shuffle(order)
            order = order[:12]
        for component in order:
            picks = [chooser.choice(component)] if split=='train' else component
            for row in picks:
                cases.append({'id':row['id'],'role':role,'component':component[0]['id'],
                              'crop_seed':seeded(seed, 'eval-crop/'+row['id'])})
        diagnostics[f'{split}/{role}'] = cases
        if split == 'train':
            # Gain boundaries use all declared independent train components,
            # exactly one predetermined source per component to avoid weighting duplicates.
            for component in group:
                row = random.Random(seeded(seed, 'reference/'+component[0]['id'])).choice(component)
                training_reference.append({'id':row['id'],'role':role,'component':component[0]['id'],
                    'crop_seed':seeded(seed,'reference-crop/'+row['id'])})
    return {'updates':plan, 'diagnostics':diagnostics, 'training_reference':training_reference,
            'components': {f'{s}/{r}':len(group) for (s,r),group in groups.items()}}


def bank_from_selection(root, selected_rows):
    """No testing, hashing, opening or decoding any omitted/quarantined/test path."""
    bank = {}
    receipts = {}
    decoded = set()
    for key, group in selected_rows.items():
        if key[0] not in ('train','val'):
            raise ValueError('Only selected development audio is permitted')
        for row in group:
            if row['id'] in QUARANTINE:
                raise ValueError('Quarantine access denied')
            samples, receipt = decode(root, row)
            if receipt['decoded_sha256'] in decoded:
                raise ValueError('Duplicate decoded source PCM across development selection')
            decoded.add(receipt['decoded_sha256'])
            bank[row['id']] = (row,samples)
            receipts[row['id']] = receipt
    return bank,receipts


def select_crop(row,samples,seed):
    rng = random.Random(seed)
    last = samples.shape[-1]-SPAN
    if last < 0:
        raise ValueError('Source too short: '+row['id'])
    if row['split']=='train' and row.get('scored_valid_starts') is not None:
        valid = row['scored_valid_starts']
        if (not isinstance(valid,list) or not valid or len(valid)>4096
                or any(type(v) is not int or not 0<=v<=last for v in valid)):
            raise ValueError('Invalid declared train crop windows: '+row['id'])
        candidates = list(valid)
        rng.shuffle(candidates)
        candidates = candidates[:64]
    else:
        candidates = [rng.randrange(last+1) for _ in range(64)]
    for start in candidates:
        native = samples[:,start:start+SPAN]
        # Match channel conditions so a mono/stereo shortcut cannot distinguish roles.
        mono = np.repeat(native.mean(axis=0,keepdims=True),2,axis=0)
        cap = min(1.,.95/max(float(np.abs(mono).max()),1e-30))
        native = np.asarray(mono*cap,dtype=np.float32)
        level = rms(native[:,CONTEXT:CONTEXT+SCORE])
        if level >= MIN_RMS:
            return native, {'crop_start':start,'native_rms':level,'headroom_gain':cap}
    raise ValueError('No eligible measured crop in fixed input-only search: '+row['id'])


def analysis(wave):
    """Real, unpadded STFT lattice; score only fully supported central frames."""
    if wave.shape != (2,SPAN) or not np.isfinite(wave).all():
        raise ValueError('Invalid real stereo crop')
    x = torch.from_numpy(wave[None])
    frames = x.unfold(-1,FRAME,HOP).transpose(1,2)
    z = _analyse(frames,_window(x))
    if not bool(torch.isfinite(z).all()) or not bool(z[:,SCORE_START:SCORE_STOP].abs().square().sum()>0):
        raise ValueError('Nonfinite or empty scored spectrum')
    return z


def crop_case(bank,case):
    row,samples = bank[case['id']]
    wave, meta = select_crop(row,samples,case['crop_seed'])
    return {'z':analysis(wave), **case, **meta}


def training_gain_plan(cases, matched):
    if len(cases)!=4 or [c['role']=='dx' for c in cases]!=[True,False,True,False]:
        raise ValueError('Expected two role-balanced microbatches')
    level = [c['native_rms'] for c in cases]
    if any(not math.isfinite(v) or v<=0 for v in level):
        raise ValueError('Invalid training source level')
    reference = min(level)
    out = []
    for row in cases:
        base = reference/row['native_rms'] if matched else 1.
        scalar = base*10**(row['gain_db']/20)
        if not 0<scalar<=1:
            raise ValueError('Attenuation-only training gain violated')
        out.append({k:v for k,v in row.items() if k!='z'} | {
            'applied_gain':scalar,'matched_reference_rms':reference if matched else None,
            'input_rms':row['native_rms']*scalar})
    z = torch.cat([r['z']*v['applied_gain'] for r,v in zip(cases,out)],0)
    return z,[c['role']=='dx' for c in cases],out


def scored_objective(head,z,labels):
    _,_,mask=head(z,None,return_mask=True)
    z, mask = z[:,SCORE_START:SCORE_STOP], mask[:,SCORE_START:SCORE_STOP]
    target=torch.tensor(labels,dtype=z.real.dtype,device=z.device)[:,None,None,None,None]
    weight=z.abs().square().unsqueeze(2)
    denominator=weight.sum(dim=(1,2,3,4))
    if bool((denominator<=0).any()):
        raise ValueError('Unmeasurable central example')
    error=(weight*(mask-target).abs().square()).sum(dim=(1,2,3,4))/denominator
    flags=torch.as_tensor(labels,device=z.device,dtype=torch.bool)
    if not bool(flags.any()) or not bool((~flags).any()):
        raise ValueError('Binary objective requires both classes')
    return .5*error[flags].mean()+.5*error[~flags].mean()


def accumulate_gradients(head,z,labels,microbatch=2):
    if len(labels)!=4 or tuple(bool(v) for v in labels)!=(True,False,True,False):
        raise ValueError('Expected paired binary batch')
    if microbatch not in (2,4):
        raise ValueError('Unsupported accumulation batch')
    loss=0.
    for i in range(0,len(labels),microbatch):
        part=scored_objective(head,z[i:i+microbatch],labels[i:i+microbatch])*(microbatch/len(labels))
        if not bool(torch.isfinite(part)):
            raise ValueError('Nonfinite training loss')
        part.backward()
        loss+=float(part.detach())
    return loss


def train_update(head,opt,z,labels):
    head.train()
    opt.zero_grad(set_to_none=True)
    loss=accumulate_gradients(head,z,labels)
    norm=torch.nn.utils.clip_grad_norm_(head.parameters(),5,error_if_nonfinite=True)
    opt.step()
    return loss,float(norm)


def level_boundaries(bank,plan):
    levels=[]
    for case in plan['training_reference']:
        row,samples=bank[case['id']]
        _,meta=select_crop(row,samples,case['crop_seed'])
        levels.append(meta['native_rms'])
    q=np.quantile(levels,[.1,.5,.9]).tolist()
    return {'train_component_count':len(levels),'q10':q[0],'q50':q[1],'q90':q[2]}


def stratum(value,bounds):
    for name in ('q10','q50','q90'):
        if value<=bounds[name]:
            return 'at_or_below_'+name
    return 'above_q90'


def evaluate(head,cases,bounds,batch_size=2):
    head.eval()
    evaluated=[]
    for case in cases:
        variants=[('native_'+str(db)+'dB',10**(db/20)) for db in GAIN_DB]
        variants.append(('train_q10_absolute',min(1.,bounds['q10']/case['native_rms'])))
        for name,gain in variants:
            evaluated.append((case,name,gain))
    rows=[]
    with torch.inference_mode():
        for start in range(0,len(evaluated),batch_size):
            batch=evaluated[start:start+batch_size]
            z=torch.cat([case['z']*gain for case,_,gain in batch],0)
            _,_,mask=head(z,None,return_mask=True)
            mask=mask[:,SCORE_START:SCORE_STOP,0]
            z=z[:,SCORE_START:SCORE_STOP]
            for i,(case,mode,gain) in enumerate(batch):
                label=int(case['role']=='dx')
                weight=z[i].abs().square()
                denom=weight.sum()
                if not bool(denom>0):
                    raise ValueError('Unmeasurable scored evaluation row')
                ratio=float((weight*mask[i].abs().square()).sum()/denom)
                residual=float((weight*(1-mask[i]).abs().square()).sum()/denom)
                level=case['native_rms']*gain
                rows.append({k:v for k,v in case.items() if k!='z'} | {
                    'mode':mode, 'gain':gain,'input_rms':level,'level_stratum':stratum(level,bounds),
                    'absolute_target_reached':(case['native_rms']>=bounds['q10']) if mode=='train_q10_absolute' else None,
                    'complex_output_error':float((weight*(mask[i]-label).abs().square()).sum()/denom),
                    'dialogue_energy_ratio':ratio,'residual_energy_ratio':residual,
                    'role_dominance_correct':float((ratio>residual)==bool(label)) if ratio!=residual else 0.,
                    'energy_weighted_bin_accuracy':float((weight*((mask[i].real>=.5)==bool(label))).sum()/denom)})
    return {'rows':rows,'family_macro':family_macro(rows)}


def family_macro(rows):
    fields=('complex_output_error','dialogue_energy_ratio','residual_energy_ratio',
            'role_dominance_correct','energy_weighted_bin_accuracy')
    panels={}
    for row in rows:
        # Report actual strata separately; equal votes for source components,
        # not pooled loudness or duplicated alias names.
        for key in (row['role']+'/'+row['mode'],
                    row['role']+'/'+row['mode']+'/'+row['level_stratum']):
            panels.setdefault(key,{}).setdefault(row['component'],[]).append(row)
    out={}
    for key,groups in sorted(panels.items()):
        per_family=[{field:float(np.mean([r[field] for r in group])) for field in fields}
                    for group in groups.values()]
        out[key]={'components':len(groups),'cases':sum(map(len,groups.values())),
                  **{field:float(np.mean([r[field] for r in per_family])) for field in fields}}
    return out


def model_hash(head):
    h=hashlib.sha256()
    for name,tensor in head.state_dict().items():
        h.update(name.encode()+b'\0'+tensor.detach().cpu().contiguous().numpy().tobytes())
    return h.hexdigest()


def checkpoint_payload(head,opt,config,cursor,history,initial_metrics,elapsed,interim_metrics=None):
    return {'config':config,'cursor':cursor,'model':head.state_dict(),'optimizer':opt.state_dict(),
            'history':history,'initial_metrics':initial_metrics,'interim_metrics':interim_metrics or [],'elapsed_seconds':elapsed,
            'python_rng_state':random.getstate(),'torch_rng_state':torch.get_rng_state()}


def restore_checkpoint(path,head,opt,config,expected_sha):
    state=torch.load(io.BytesIO(exact_bytes(path,expected_sha=expected_sha,cap=128*1024**2)),map_location='cpu',weights_only=True)
    cursor=state.get('cursor')
    if (state.get('config')!=config or type(cursor) is not int or not 0<=cursor<=config['updates']
            or [row.get('step') for row in state.get('history',[])]!=list(range(1,cursor+1))):
        raise ValueError('Exact run checkpoint mismatch')
    cadence=config.get('evaluation_every',0)
    expected_interim=[i for i in range(cadence,cursor+1,cadence) if i<config['updates']] if cadence else []
    if [r.get('step') for r in state.get('interim_metrics',[])]!=expected_interim:
        raise ValueError('Checkpoint interim evaluation sequence mismatch')
    expected=head.state_dict(); observed=state['model']
    if set(observed)!=set(expected) or any(observed[k].shape!=expected[k].shape or observed[k].dtype!=expected[k].dtype or not torch.isfinite(observed[k]).all() for k in expected):
        raise ValueError('Invalid saved model tensors')
    head.load_state_dict(observed,strict=True)
    opt.load_state_dict(state['optimizer'])
    if len(opt.state)!=(len(list(head.parameters())) if cursor else 0):
        raise ValueError('Incomplete optimizer state')
    for param, moments in opt.state.items():
        if int(moments['step'])!=cursor or any(moments[name].shape!=param.shape or moments[name].dtype!=param.dtype or not torch.isfinite(moments[name]).all() for name in ('exp_avg','exp_avg_sq')):
            raise ValueError('Invalid saved optimizer state')
    random.setstate(state['python_rng_state'])
    torch.set_rng_state(state['torch_rng_state'])
    return state


def write_checkpoint(out,payload):
    tmp=out/'current.pt.partial'
    torch.save(payload,tmp)
    tmp.replace(out/'current.pt')
    return digest((out/'current.pt').read_bytes())


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('root','manifest','selection','output'):
        p.add_argument('--'+key,type=Path,required=True)
    p.add_argument('--manifest-sha256',required=True)
    p.add_argument('--selection-sha256',required=True)
    p.add_argument('--arm',choices=('native','matched'),required=True)
    p.add_argument('--seed',type=int,required=True)
    p.add_argument('--updates',type=int,default=120)
    p.add_argument('--threads',type=int,default=4)
    p.add_argument('--evaluation-every',type=int,default=0,help='Predeclared validation checkpoint cadence, 0=initial/final only')
    p.add_argument('--resume',action='store_true')
    p.add_argument('--resume-checkpoint-sha256')
    a=p.parse_args()
    if a.resume != bool(a.resume_checkpoint_sha256):raise ValueError('Resume requires trusted exact checkpoint SHA')
    if not 1<=a.updates<=2000 or not 1<=a.threads<=16 or not 0<=a.evaluation_every<=a.updates:
        raise ValueError('Finite research budget, threads and evaluation cadence required')
    manifest_raw=exact_bytes(a.manifest,expected_sha=a.manifest_sha256)
    selection_raw=exact_bytes(a.selection,expected_sha=a.selection_sha256)
    selected,receipt=reviewed_selection(manifest_raw,selection_raw)
    family_budget=max(200,12*max(len(family_groups(selected['train',r])) for r in ('dx','fx')))
    if a.updates>family_budget:raise ValueError('Budget exceeds bounded source-family exposure research limit; justify a new stage')
    plan=build_plan(selected,a.updates,a.seed)
    torch.set_num_threads(a.threads)
    torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True)
    bank,decoded=bank_from_selection(a.root,selected)
    bounds=level_boundaries(bank,plan)
    metrics_cases={split:[crop_case(bank,r) for role in ROLES for r in plan['diagnostics'][f'{split}/{role}']]
                   for split in ('train','val')}
    # Only the matched arm's every-other-update attenuation differs.
    random.seed(a.seed);torch.manual_seed(a.seed)
    head=Head(48,1,phase=True,signed=True,frequency_layout='ordered')
    opt=torch.optim.Adam(head.parameters(),lr=.001)
    config={'schema':RUN_SCHEMA,'arm':a.arm,'seed':a.seed,'updates':a.updates,'threads':a.threads,
            'manifest_sha256':digest(manifest_raw),'selection_sha256':digest(selection_raw),
            'evaluation_every':a.evaluation_every,'source_family_update_budget':family_budget,
            'source_sha256':exact_source_hash(),'plan_sha256':digest(canonical(plan)),
            'selected_decode_sha256':digest(canonical(decoded)),
            'initial_model_sha256':model_hash(head),'parameters':sum(v.numel() for v in head.parameters()),
            'runtime':{'python':sys.version.split()[0],'torch':str(torch.__version__),'numpy':np.__version__,'ffmpeg':subprocess.check_output(['ffmpeg','-version'],text=True).splitlines()[0]},
            'lr':.001,'batch':4,'microbatch':2,'gain_db':list(GAIN_DB),
            'score_stft_frames':{'start':SCORE_START,'stop_exclusive':SCORE_STOP,'frame':FRAME,
                                 'hop':HOP,'context':CONTEXT,'score':SCORE,'span':SPAN},
            'train_level_boundaries':bounds,
            'loss':'per-example central complex STFT normalized squared error, binary class-balanced'}
    out=a.output
    runfile=out/'run.json'
    if a.resume:
        if ((out/'result.json').exists() or unique_json(exact_bytes(runfile))!=config
                or exact_bytes(out/'plan.json')!=canonical(plan)
                or exact_bytes(out/'selection_receipt.json')!=canonical(receipt)
                or exact_bytes(out/'decoded_receipts.json')!=canonical(decoded)):
            raise ValueError('Existing run/config/plan/receipt mismatch or already complete')
        cp=restore_checkpoint(out/'current.pt',head,opt,config,a.resume_checkpoint_sha256)
        cursor,history,initial,elapsed=cp['cursor'],cp['history'],cp['initial_metrics'],cp['elapsed_seconds']
        interim=cp.get('interim_metrics',[])
    else:
        if out.exists():
            raise ValueError('Fresh run requires a new output directory')
        out.mkdir(parents=True)
        for name,value in (('run',config),('plan',plan),('selection_receipt',receipt),('decoded_receipts',decoded)):
            (out/(name+'.json')).write_bytes(canonical(value))
        cursor,history,elapsed,interim=0,[],0.,[]
        initial={split:evaluate(head,cases,bounds) for split,cases in metrics_cases.items()}
        write_checkpoint(out,checkpoint_payload(head,opt,config,0,history,initial,elapsed))
    started=time.perf_counter()
    for item in plan['updates'][cursor:]:
        cases=[crop_case(bank,r) for r in item['batch']]
        matched=a.arm=='matched' and item['matched']
        z,labels,applied=training_gain_plan(cases,matched)
        loss,norm=train_update(head,opt,z,labels)
        step=item['step']
        history.append({'step':step,'matched':matched,'loss':loss,'gradient_norm':norm,'cases':applied})
        if a.evaluation_every and step%a.evaluation_every==0 and step<a.updates:
            evaluation_start=time.perf_counter()
            metrics={split:evaluate(head,cases,bounds) for split,cases in metrics_cases.items()}
            interim.append({'step':step,'evaluations':metrics,'evaluation_seconds':time.perf_counter()-evaluation_start})
            # Compact actual validation progress; raw rows remain private.
            key_metrics={role:metrics['val']['family_macro'][role+'/native_0dB']['complex_output_error'] for role in ROLES}
            print(json.dumps({'step':step,'arm':a.arm,'validation_native_complex_error':key_metrics}),flush=True)
        if step%25==0 or step==a.updates or (a.evaluation_every and step%a.evaluation_every==0):
            cp_hash=write_checkpoint(out,checkpoint_payload(head,opt,config,step,history,initial,elapsed+time.perf_counter()-started,interim))
            print(json.dumps({'step':step,'arm':a.arm,'loss':loss,'checkpoint_sha256':cp_hash,
                              'elapsed_training_seconds':elapsed+time.perf_counter()-started}),flush=True)
    training_elapsed=elapsed+time.perf_counter()-started
    evaluation_started=time.perf_counter()
    final={split:evaluate(head,cases,bounds) for split,cases in metrics_cases.items()}
    result={'scope':'isolated N1 diagnostic; no DnR representative/renderer/production GO',
            'config':config,'checkpoint_sha256':digest((out/'current.pt').read_bytes()),
            'elapsed_training_seconds':training_elapsed,'interim_evaluation_seconds':sum(v['evaluation_seconds'] for v in interim),
            'elapsed_scope':'optimizer loop including checkpoint writes and scheduled interim evaluation; excludes initial/final evaluation and decode',
            'final_evaluation_seconds':time.perf_counter()-evaluation_started,
            'initial':initial,'interim':interim,'final':final,
            'training_draw_counts':{role:sum(c['role']==role for row in history for c in row['cases'])
                                    for role in ROLES},
            'training_unique_components':{role:len({c['component'] for row in history for c in row['cases'] if c['role']==role})
                                          for role in ROLES},
            'test_files_accessed':0}
    with (out/'result.json').open('xb') as f:
        f.write(canonical(result))
    print(json.dumps({'scope':result['scope'],'checkpoint_sha256':result['checkpoint_sha256'],
                      'final_family_macro':{split:v['family_macro'] for split,v in final.items()}},allow_nan=False))


if __name__=='__main__':
    main()
