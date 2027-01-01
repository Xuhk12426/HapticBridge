"""Read-only actual FX score adapter for a SINGLE exact evaluated continuation.

Preserves the first source-only freeze script and receipt. The continuation
checkpoint is bound through its exact original evaluated parent, original
frozen development plan, ordered base/additive index hashes, current code,
renderer, and a matching actual continuation evaluation summary receipt.
Validation-only mode loads no audio and performs no model forward, no score.
"""
import argparse,json,io
from pathlib import Path
import torch
import continue_expanded_curriculum as cont
import score_independent_commons_fx as fx
from on_demand_curriculum import SourceBank
from subband import Head


def verify_continuation(state,parent,panel_bytes,base_hashes,additive_hashes,renderer_pin,metrics,expected_sha):
    cfg=state['config'];stage=cfg.get('stage')
    if stage not in ('n1','n2') or cfg.get('schema')!=cont.SCHEMA_VERSION or cfg.get('phase')!=1 or cfg.get('selection_schema')!=cont.SCHEMA:
        raise ValueError('Expected exact Phase1 mixed-deck continuation schema')
    source_hashes=cont.source_hashes()
    original,old_panel,parent_eval=cont.contract_parent(parent,stage,panel_bytes,base_hashes,source_hashes,renderer_pin)
    if cfg.get('original_parent_config')!=original or cfg.get('source_files')!=source_hashes or cfg.get('renderer')!=renderer_pin:
        raise ValueError('Continuation source, original parent config, or renderer drift')
    if cfg.get('base_index_sha256')!=base_hashes or cfg.get('additive_train_index_sha256')!=additive_hashes or cfg.get('parent_panel_sha256')!=fx.digest(panel_bytes) or state.get('panel_sha256')!=fx.digest(panel_bytes):
        raise ValueError('Continuation exact parent dev/original source index drift')
    for key in ('roles','seed','dev_seed','loss','lr','threads','quiet_rms','music_replay_every'):
        if cfg.get(key)!=original.get(key):raise ValueError('Continuation original semantic/training contract drift: '+key)
    parent_global=original['parent_step']+parent['step'];step=state['step'];attempts=state['attempts']
    if cfg.get('parent_global_step')!=parent_global or type(step) is not int or step<=0 or not cont.evaluated_due(step,cfg['additional_update_budget'],cfg['check_every']):
        raise ValueError('Require exact positive evaluated continuation boundary')
    cont.history_check(state['history'],attempts,step)
    evaluations=state['evaluations'];last=evaluations[-1]
    if evaluations[0]['step']!=0 or evaluations[0]['global_step']!=parent_global or evaluations[0]['evaluation']!=parent_eval:
        raise ValueError('Original parent evaluation receipt drift')
    if last['step']!=step or last['global_step']!=parent_global+step or sum(v['step']==step for v in evaluations)!=1:
        raise ValueError('Latest actual evaluated continuation receipt missing')
    evaluation=last['evaluation'];checks=evaluation['phase1_component_checks']
    if set(checks)!=set(parent_eval['phase1_component_checks']) or any(type(x) is not bool for x in checks.values()) or evaluation['phase1_component_pass']!=all(checks.values()):
        raise ValueError('Existing exact acceptance gate receipt inconsistent')
    key=lambda r:(r['role'],r['family'],r['index'])
    if [key(r) for r in evaluation['rows']]!=[key(r) for r in old_panel if 'unavailable' not in r] or evaluation['unavailable']!=[r for r in old_panel if 'unavailable' in r]:
        raise ValueError('Continuation evaluation did not cover original frozen development plan')
    expected={'config':cfg,'verified_updates':step,'global_step':parent_global+step,'attempts':attempts,
        'evaluations':[{'step':v['step'],'global_step':v['global_step'],'summary':v['evaluation']['summary'],
        'unavailable':len(v['evaluation']['unavailable']),'phase1_component_checks':v['evaluation']['phase1_component_checks'],
        'phase1_component_pass':v['evaluation']['phase1_component_pass']} for v in evaluations],
        'checkpoint_sha256':expected_sha}
    if metrics!=expected:raise ValueError('Externally pinned actual evaluation metrics do not match selected state')
    return parent_global+step


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('index','metadata','review','receipt','renderer-dll','renderer-profile','panel','checkpoint','parent','parent-dev-plan','metrics'):
        p.add_argument('--'+name,type=Path,required=True)
    for name in ('panel-sha256','checkpoint-sha256','parent-sha256','metrics-sha256','dotnet'):
        p.add_argument('--'+name,required=True)
    p.add_argument('--base-index',type=Path,action='append',required=True)
    p.add_argument('--train-index',type=Path,action='append',default=[])
    p.add_argument('--validate-only',action='store_true')
    p.add_argument('--selection-plan',type=Path);p.add_argument('--selection-plan-sha256')
    a=p.parse_args()
    if a.receipt.exists():raise ValueError('Fresh immutable selected-checkpoint receipt required')
    torch.set_num_threads(1);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    renderer=(a.renderer_dll.resolve(strict=True),a.renderer_profile.resolve(strict=True),a.dotnet)
    pin=fx.renderer_identity(renderer)
    bank,_,_=fx.bank_and_rows(a.index,a.metadata,a.review)
    panel=json.loads(fx.checked_read(a.panel,a.panel_sha256))
    binding={'schema':fx.SCHEMA,'index_sha256':fx.sha(a.index),'metadata_sha256':fx.FROZEN_SHA,'review_sha256':fx.sha(a.review),
        'renderer':pin,'source_files':{n:fx.sha(Path(fx.__file__).with_name(n)) for n in ('score_independent_commons_fx.py','on_demand_curriculum.py','train_expanded_curriculum.py','causal_separator.py','subband.py')}}
    if any(panel[k]!=v for k,v in binding.items()):raise ValueError('FX support freeze index/code or clean renderer changed')
    state=torch.load(io.BytesIO(fx.checked_read(a.checkpoint,a.checkpoint_sha256)),map_location='cpu',weights_only=True)
    cfg=state['config']
    if cfg['parent_checkpoint_sha256']!=a.parent_sha256:raise ValueError('Original checkpoint SHA mismatch')
    parent=torch.load(io.BytesIO(fx.checked_read(a.parent,a.parent_sha256)),map_location='cpu',weights_only=True)
    metrics=json.loads(fx.checked_read(a.metrics,a.metrics_sha256))
    base_hashes=[fx.sha(i) for i in a.base_index];additive_hashes=cont.validate_expansions(a.train_index)
    global_step=verify_continuation(state,parent,a.parent_dev_plan.read_bytes(),base_hashes,additive_hashes,pin,metrics,a.checkpoint_sha256)
    # Merge metadata-only for exact identity/raw hash split-closure checks against
    # the selected training bank; also prohibit any same-split old-dev duplicate.
    old=SourceBank.from_indexes([*a.base_index,*a.train_index])
    old_sha={r.sha256 for r in old.rows};old_families={f for r in old.rows for f in r.families}
    if set(old.by_id)&set(bank.by_id) or old_sha&{r.sha256 for r in bank.rows} or old_families&{f for r in bank.rows for f in r.families}:
        raise ValueError('New corpus contains old evaluated or training identity')
    stage=cfg['stage'];head=Head(48,1,phase=True,signed=True,frequency_layout='ordered')
    head.load_state_dict(state['model'],strict=True)
    out=binding|{'scope':'metadata-only continuation contract; no forward or model score' if a.validate_only else 'one selected evaluated continuation FX-only score',
        'stage':stage,'global_step':global_step,'checkpoint_sha256':a.checkpoint_sha256,'original_parent_sha256':a.parent_sha256,
        'evaluation_metrics_sha256':a.metrics_sha256,'frozen_panel_receipt_sha256':a.panel_sha256,
        'continuation_source_files':cfg['source_files'],'extension_adapter_sha256':fx.sha(Path(__file__)),'support':panel['support']}
    if not a.validate_only:
        if not a.selection_plan or not a.selection_plan_sha256:raise ValueError('Predeclared single selected checkpoint plan required')
        selected=json.loads(fx.checked_read(a.selection_plan,a.selection_plan_sha256))
        if selected!={'stage':stage,'checkpoint_sha256':a.checkpoint_sha256,
                      'evaluation_metrics_sha256':a.metrics_sha256,'panel_sha256':a.panel_sha256,
                      'purpose':'independent FX diagnostic; no tuning or checkpoint selection using these outcomes'}:
            raise ValueError('Single selected checkpoint declaration differs')
        out['selection_plan_sha256']=a.selection_plan_sha256
        out['evaluation']=fx.score(bank,panel['rows'],head.eval(),stage,renderer)
    with a.receipt.open('xb') as f:f.write(fx.canonical(out))
    a.receipt.chmod(0o600)
    print('receipt',fx.sha(a.receipt),'global',global_step,'validated',a.validate_only)
if __name__=='__main__':main()
