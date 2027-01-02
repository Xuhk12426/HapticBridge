#!/usr/bin/env python3
import urllib.request,json,pathlib,hashlib,sys,os,time
from concurrent.futures import ThreadPoolExecutor,as_completed
P=pathlib.Path('metadata'); PLAN=P/'prospective-expansion-train.json'
assert hashlib.sha256(PLAN.read_bytes()).hexdigest()=='7b79d8a07f66acc106cbb28cbfe47659faf9cb51356c902f7d0fd44a8acaa8c3'
assert hashlib.sha256((P/'expansion-hf-expected.json').read_bytes()).hexdigest()=='c4e78498447e8b0ed6865dba7168051b27bf2bc1459db459f56d38e54aba2373'
assert hashlib.sha256((P/'expansion-esc-git-tree.json').read_bytes()).hexdigest()=='eb7b357275728a3df84bbb1e4768fc3a28848040fbc0eaf0418e47131cf2f1b2'
plan=json.loads(PLAN.read_text()); hf={r['path']:r for r in json.loads((P/'expansion-hf-expected.json').read_text())}
esc={r['path']:r for r in json.loads((P/'expansion-esc-git-tree.json').read_text())}
R=plan['hf_repo']; S=plan['hf_revision']; assert len(hf)==495 and len(esc)==99
oldplan=P/'prospective-panel.json'
assert hashlib.sha256(oldplan.read_bytes()).hexdigest()==plan['initial_plan_sha256']=='f34c96856f3c54b559c2f1a2d06e0852e7c92f93d1a3c95101450ed1f8602d50'
base=json.loads(oldplan.read_text())['rows']
combined=base+plan['rows']
assert len({r['source_author'].casefold() for r in combined})==len(combined)==123 and len({r['freesound_id'] for r in combined})==123
assert all(r['split']=='expansion-train' and 1<=r['esc_fold']<=3 for r in plan['rows'])
batch=int(sys.argv[1]);assert 1<=batch<=7
split='expansion-train';rows=[r for r in plan['rows'] if r['acquisition_batch']==batch]
assert 0<len(rows)<=16
jobs=[(r,k,p) for r in rows for k,p in r['paths'].items()]
D=pathlib.Path('private-payload')/split/f'batch-{batch:02d}'
D.mkdir(parents=True,exist_ok=True);os.chmod(D,0o700)
def acquire(job):
 row,role,path=job; meta=hf[path]; assert meta['type']=='file' and meta['size']==meta['lfs']['size']
 dest=D/path;dest.parent.mkdir(parents=True,exist_ok=True)
 u=f'https://huggingface.co/datasets/{R}/resolve/{S}/{path}'
 expected=meta['lfs']['oid']; size=meta['size']
 start=time.monotonic()
 try:
  if dest.exists(): b=dest.read_bytes(); status='existing'
  else:
   with urllib.request.urlopen(u,timeout=45) as resp:
    b=resp.read(size+1);status=resp.status
   assert status==200
  assert len(b)==size and hashlib.sha256(b).hexdigest()==expected
  r={'row':row['id'],'split':split,'role':role,'hf_path':path,'url':u,'status':status,'size':len(b),'publisher_sha256':expected,'actual_sha256':hashlib.sha256(b).hexdigest()}
  if role=='file_name':
   e=esc['audio/'+row['id']+'.wav']; sha=hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
   r.update(esc_git_blob=e['sha'],esc_size=e['size'],actual_git_blob=sha,esc_byte_identical=(sha==e['sha'] and len(b)==e['size']))
   if not r['esc_byte_identical']:raise ValueError('HF source differs from exact ESC blob; stop eligibility pending investigation')
  if status!='existing':dest.write_bytes(b);os.chmod(dest,0o600)
  r['elapsed_s']=time.monotonic()-start
  return r
 except Exception as e:
  return {'row':row['id'],'role':role,'hf_path':path,'url':u,'error':repr(e),'elapsed_s':time.monotonic()-start}
receipt=P/f'expansion-train-batch-{batch:02d}-acquisition.json'
start=time.monotonic()
out=[]
with ThreadPoolExecutor(max_workers=8) as ex:
 for f in as_completed([ex.submit(acquire,j) for j in jobs]):
  r=f.result();out.append(r);print(r['row'],r['role'],r.get('size','FAILED'),r.get('error',''),flush=True)
  p=receipt.with_suffix('.tmp');p.write_text(json.dumps({'results':out,'expected_count':len(jobs),'elapsed_s':time.monotonic()-start},indent=2)+'\n');p.replace(receipt)
print('verified',sum('actual_sha256' in r for r in out),'/',len(jobs),'bytes',sum(r.get('size',0) for r in out),'elapsed',time.monotonic()-start,flush=True)
