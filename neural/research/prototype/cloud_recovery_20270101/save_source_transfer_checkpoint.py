from pathlib import Path
import argparse,torch,io,hashlib,tarfile,os,json
a=argparse.ArgumentParser();a.add_argument('arm',choices=['control','candidate']);a=a.parse_args()
d=Path(f'paired-recovery/source-transfer-{a.arm}');raw=(d/'current.pt').read_bytes();s=torch.load(io.BytesIO(raw),map_location='cpu',weights_only=True)
step=s['step'];assert step>=25 and len(s['history'])==s['attempts']
assert {int(x['step']) for x in s['optimizer']['state'].values()}=={920+step}
h=hashlib.sha256(raw).hexdigest();print('verified',a.arm,step,'Adam',920+step,'attempts',s['attempts'],'SHA',h)
temp=Path(f'paired-recovery/source-transfer-{a.arm}-{step:04}.private.pt');temp.write_bytes(raw);temp.chmod(0o600)
ev=any(v['step']==step for v in s['evaluations']);tag='evaluated' if ev else 'checkpoint'
f=Path(f'hb-source-transfer-{a.arm}-{tag}-{step:04}.private.tar.gz')
with tarfile.open(f,'w:gz',compresslevel=3) as t:
 t.add(temp,arcname=str(d/'current.pt'))
 for n in ('config.json','dev-plan.json','prior-exposures.json'):
  t.add(d/n,arcname=str(d/n))
 for i in range(s['attempts']):
  x=Path(f'paired-recovery/source-transfer-attempts/attempt-{i:04}.json');assert x.is_file();t.add(x,arcname=str(x))
 for n in ('paired-recovery/source-transfer-runtime.private.json','paired-recovery/save_source_transfer_checkpoint.py'):
  t.add(n,arcname=n)
 if ev:
  for n in ('metrics.json','result.json','exposure-summary.json'):
   if (d/n).is_file():t.add(d/n,arcname=str(d/n))
f.chmod(0o600);print('archive',f,hashlib.file_digest(f.open('rb'),'sha256').hexdigest(),f.stat().st_size)
