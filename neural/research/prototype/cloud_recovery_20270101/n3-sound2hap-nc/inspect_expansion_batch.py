#!/usr/bin/env python3
"""Validate actual NC-only train batch, exact publisher bytes, nominal formats and rater metadata; no model/renderer."""
import pathlib,json,hashlib,wave,numpy as np,openpyxl,csv,statistics,collections,sys
P=pathlib.Path('metadata'); planpath=P/'prospective-expansion-train.json'; assert hashlib.sha256(planpath.read_bytes()).hexdigest()=='7b79d8a07f66acc106cbb28cbfe47659faf9cb51356c902f7d0fd44a8acaa8c3'
plan=json.loads(planpath.read_text()); batch=int(sys.argv[1]); assert 1<=batch<=7
chosen=[r for r in plan['rows'] if r['acquisition_batch']==batch]
receipt=json.loads((P/f'expansion-train-batch-{batch:02d}-acquisition.json').read_text())
expected={p:(r,k) for r in chosen for k,p in r['paths'].items()}
assert len(receipt['results'])==len(expected)==len(chosen)*5
assert {r['hf_path'] for r in receipt['results']}==set(expected)
assert all('actual_sha256' in x and 'error' not in x for x in receipt['results'])
base=pathlib.Path(f'private-payload/expansion-train/batch-{batch:02d}')
rows=[]
for q in receipt['results']:
 p=base/q['hf_path']; b=p.read_bytes()
 assert len(b)==q['size'] and hashlib.sha256(b).hexdigest()==q['actual_sha256']==q['publisher_sha256']
 row,role=expected[q['hf_path']]; assert row['id']==q['row'] and role==q['role']
 if role=='file_name': assert q['esc_byte_identical'] and q['esc_git_blob']==q['actual_git_blob']
 with wave.open(str(p),'rb') as w:
  frames=w.getnframes(); fs=w.getframerate(); ch=w.getnchannels();sw=w.getsampwidth()
  assert sw==2 and ch==1 and fs==(44100 if role=='file_name' else 8000) and frames==fs*5
  b=w.readframes(frames); assert len(b)==frames*ch*sw
 a=np.frombuffer(b,'<i2');v=a.astype('float64')/32768
 rows.append({'id':row['id'],'role':role,'frames':frames,'sample_rate':fs,'channels':ch,'encoding':'PCM16','duration_s':frames/fs,'native_rms':float(np.sqrt(np.mean(v*v))),'native_peak':float(np.max(np.abs(v))),'fullscale_samples':int(np.sum((a==-32768)|(a==32767))),'source_sha256':q['actual_sha256']})
# Exact official rating data; training IDs only. All original rating workbooks kept outside train artifact.
methods=['freqshift','hapticgen','percept','pitchmatch']
def load(path,key):
 assert hashlib.sha256(path.read_bytes()).hexdigest()==plan['metadata_sha256'][path.name]
 w=openpyxl.load_workbook(path,read_only=True,data_only=True);it=w.active.values;h=next(it)
 allowed={r['id'] for r in chosen};return {r[h.index(key)]:dict(zip(h,r)) for r in it if r[h.index(key)] in allowed}
final=load(P/'HF-Final_ratings_1000_clips.xlsx','audio');raw=load(P/'HF-Initial_ratings_1000_clips.xlsx','AudioID')
assert len(final)==len(raw)==len(chosen)
labels=[];winners=collections.Counter();top_overlap=ties=0
for r in chosen:
 id=r['id']; f=final[id]; a=raw[id]; mrows=[]
 for m in methods:
  q={'audio_id':id,'category':r['category'],'source_id':r['freesound_id'],'uploader':r['source_author'],'algorithm':m,'rating_1':a['rating_'+m+'1'],'rating_2':a['rating_'+m+'2'],'rating_mean':f['rating_'+m],'candidate_path':r['paths'][m]}
  assert all(isinstance(q[k],(int,float)) and 0<=q[k]<=100 for k in ('rating_1','rating_2','rating_mean')) and q['rating_mean']==(q['rating_1']+q['rating_2'])/2
  mrows.append(q);labels.append(q)
 best=[q['algorithm'] for q in mrows if q['rating_mean']==max(v['rating_mean'] for v in mrows)]
 if len(best)==1:winners[best[0]]+=1
 else:ties+=1
 a1={q['algorithm'] for q in mrows if q['rating_1']==max(v['rating_1'] for v in mrows)}
 a2={q['algorithm'] for q in mrows if q['rating_2']==max(v['rating_2'] for v in mrows)}
 top_overlap+=bool(a1&a2)
D=pathlib.Path(f'private-labels/expansion-train/batch-{batch:02d}');D.mkdir(parents=True,exist_ok=True)
p=D/'ratings.csv'
with p.open('w',newline='') as f:w=csv.DictWriter(f,fieldnames=list(labels[0]));w.writeheader();w.writerows(labels)
summary={}
for role in ['file_name','freqshift','hapticgen','percept','pitchmatch']:
 a=[r for r in rows if r['role']==role]
 summary[role]={'rows':len(a),'rms_min_max':[min(x['native_rms'] for x in a),max(x['native_rms'] for x in a)],'peak_min_max':[min(x['native_peak'] for x in a),max(x['native_peak'] for x in a)],'rows_with_fullscale_samples':sum(x['fullscale_samples']>0 for x in a),'total_fullscale_samples':sum(x['fullscale_samples'] for x in a)}
out={'scope':'Expansion training source integrity, format and rating metadata only; no model, no renderer, not controller/accel ground truth. Nominal 5 second lengths only, author normalization/algorithm timing; no hardware sync or absolute intensity.', 'batch':batch,'verified_rows':len(chosen),'verified_files':len(rows),'verified_bytes':sum(r['size'] for r in receipt['results']),'acquisition_elapsed_s':receipt['elapsed_s'],'ratings_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'rating_pairs':len(labels),'individual_ratings':len(labels)*2,'median_abs_disagreement':statistics.median(abs(r['rating_1']-r['rating_2']) for r in labels),'top_overlap_two_raters':top_overlap,'strict_mean_winners':dict(winners),'mean_ties':ties,'geometry':summary,'rows':rows}
p=P/f'expansion-train-batch-{batch:02d}-inspection.json';p.write_text(json.dumps(out,indent=2)+'\n');print(json.dumps({k:v for k,v in out.items() if k not in ('rows','geometry')},indent=2));print('inspection sha256',hashlib.sha256(p.read_bytes()).hexdigest())
