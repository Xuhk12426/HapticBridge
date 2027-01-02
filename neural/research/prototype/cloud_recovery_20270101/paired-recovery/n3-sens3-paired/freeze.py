import json,hashlib,collections,pathlib
W=pathlib.Path.cwd();D=pathlib.Path(__file__).resolve().parent
H=lambda x:hashlib.sha256(x).hexdigest(); canon=lambda x:(json.dumps(x,sort_keys=True,indent=2,allow_nan=False)+'\n').encode()
p=W/'n3-sens3-nc/prospective-tap-plan-v2.json';assert H(p.read_bytes())=='27ac3dcc9626c9b96f5fd46bfe5c2000c0f82c674a769db219a748a6f339a268'
by=collections.defaultdict(list)
for r in json.loads(p.read_bytes())['rows']:
 if r['split']=='train':by[r['category']].append(r)
assert sum(map(len,by.values()))==40
rows=[]
for c,rs in sorted(by.items()):
 rs.sort(key=lambda r:H(f'SENS3-N3-paired-material-v1:{c}:{r["material"]}'.encode()))
 nde=min(len(rs)-1,max(1,round(len(rs)/4)))
 for i,r in enumerate(rs):
  m=r['material'];part='dev' if i<nde and m!=32 else 'fit'
  for s in r['participant_groups']:
   f=W/f'n3-sens3-nc/receipts/train/Material{m}-{s}.json';assert f.is_file()
   rows.append(dict(material=m,category=c,participant=s,split=part,receipt_sha=H(f.read_bytes())))
plan=dict(scope='NC train-source internal material-disjoint paired tap research only; no sealed media',source_plan_sha=H(p.read_bytes()),clock_ratio=.91875,clock_offset=-.02853125,clock_sensitivity=[-.1,-.05,0,.05,.1],window_seconds=.25,rows=rows)
q=D/'plan.private.json';q.write_bytes(canon(plan));q.chmod(0o600);print(H(q.read_bytes()),collections.Counter(r['split'] for r in rows),{k:len(set(r['material'] for r in rows if r['split']==k)) for k in ('fit','dev')})
