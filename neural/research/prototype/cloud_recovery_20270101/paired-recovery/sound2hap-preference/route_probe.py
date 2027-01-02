"""Single bounded correction to fixed Sound2Hap catalog: actual renderer route control, not labels/tuning."""
from pathlib import Path
import copy,json,hashlib,sys
import probe as p
W=Path.cwd();O=W/'paired-recovery/sound2hap-preference/route-aware';O.mkdir(exist_ok=True,mode=0o700)
assert p.sha(p.planpath.read_bytes())=='2dc5c0c61db13d9b44b6dc71f89958fe287c087f0386d02ea73a3008ee729de3'
plan=copy.deepcopy(p.plan);plan['scope']+=' Single prospective methodological correction: exact fixed same clips, guard and policy factors; no target tuning. Actual Low(0), Body(1), and high SpectralDetail(10..17) evidence. No low fine-only controls for mono.';plan['parent_plan_sha256']=p.sha(p.planpath.read_bytes());plan['gain_groups']=[[0],[1],list(range(10,18))];plan['route_source_sha256']={n:p.sha((W/'HapticBridge/src/HapticBridge.Core/Spatial'/n).read_bytes()) for n in ('Routing.cs','SpectralDetail.cs','TactileEvidence.cs')};plan['correction_runner_sha256']=p.sha(Path(__file__).read_bytes());plan['base_runner_sha256']=p.sha(Path(p.__file__).read_bytes());plan['correction_reason']='Routing.cs TrySplit() requires opposing directional fine cues (mono input cannot supply those); normal Low/Body routes use coarse 0/1; SpectralDetail.cs First=6 of fine bank=global10 and Count=8. Fixed catalog exactly as initial selected except group mapping.'
f=O/'plan.private.json';b=p.canon(plan)
if f.exists():assert f.read_bytes()==b
else:f.write_bytes(b);f.chmod(0o600)
print('corrected plan SHA',p.sha(b),flush=True)
p.plan=plan;p.planpath=f;p.O=O
# Baseline is re-rendered in this run and must match initial actual receipts, checked independently after.
p.main()
