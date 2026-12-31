#!/usr/bin/env python3
"""Stage exact predeclared stock DFu ordinary UI actions, never launch a game.
Operator must visually confirm the preceding screen before staging each phase.
The same immutable workload arrays are used for ordinary and SPSC. A game's
actual simulation/scheduling may diverge; document it, do not conceal it.
"""
import argparse, hashlib, json, os, pathlib
p=argparse.ArgumentParser(description=__doc__);p.add_argument('run',type=pathlib.Path);p.add_argument('phase',choices=['intro','load-menu','workload','return-menu','exit','inspect']);a=p.parse_args();r=a.run.resolve()
assert r.is_dir() and not (r/'game-exit').exists() and not (r/'enable').exists() and not (r/'isolated-pcm').exists(), 'Expected fresh authorized observation-only running session'
phases={
'intro':[['focus','Daggerfall Unity'],['key','Escape'],['sleep','0.8'],['screenshot','menu']],
'load-menu':[['click','441','142'],['sleep','0.8'],['screenshot','load-menu']],
'workload':[['click','448','468'],['sleep','5.5'],['screenshot','hud1'],['sleep','1'],['hold','s','0.7'],['hold','a','0.6'],['hold','space','0.3'],['sleep','0.5'],['hold','d','0.6'],['hold','space','0.3'],['screenshot','hud2'],['sleep','0.5'],['hold','w','0.7'],['hold','s','0.7'],['screenshot','hud3']],
'return-menu':[['key','Escape'],['sleep','0.8'],['screenshot','exit-menu']],
'exit':[['click','446','414'],['sleep','1']],
'inspect':[['screenshot','current']]
}
# The fixed matched load and movement sequence cannot be edited or replayed.
plan=json.dumps(phases,sort_keys=True,separators=(',',':')).encode('utf-8');manifest=r/'pair-plan.json'
if manifest.exists():assert manifest.read_bytes()==plan,'Unexpected changed action plan'
else:manifest.write_bytes(plan)
command=r/'ui-command.json';assert not command.exists(),'Pending command';marker=r/('queued-'+a.phase)
if a.phase!='inspect':
 with marker.open('x') as f:f.write(hashlib.sha256(plan).hexdigest()+'\n')
(r/'ui-command.done').unlink(missing_ok=True);tmp=r/'ui-command.next';tmp.write_text(json.dumps(phases[a.phase]));os.replace(tmp,command)
print('Queued',a.phase,'plan SHA256',hashlib.sha256(plan).hexdigest())
