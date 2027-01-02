"""Adversarial direct recomputation of source hashes and paired target data, no model retune."""
import pathlib,json,hashlib,wave,numpy as np
W=pathlib.Path.cwd();D=pathlib.Path(__file__).resolve().parent;H=lambda x:hashlib.sha256(x).hexdigest();P=D/'plan.private.json';p=json.loads(P.read_bytes());assert H(P.read_bytes())=='ab7bb05bbfad20cc2b31f629bc69c96498f8e626a0868d6cfb80f7ce27ebc21b'
# Four independently fixed receipt rows, two material families per internal arm. Recompute exact arrays independently without invoking extraction function.
chosen=[]
for split in ('fit','dev'):
 rows=sorted([r for r in p['rows'] if r['split']==split and r['participant']=='Participant1'],key=lambda r:H(f'audit:{r["material"]}'.encode()))[:2];chosen.extend(rows)
checks=[]
for q in chosen:
 m,s=q['material'],q['participant'];d=W/'n3-sens3-nc/source'/f'Material{m}'/'Tapping_Hardness'/s;key=f'Material{m}-{s}';j=json.loads((D/'evidence'/f'{key}.json').read_bytes());npz=D/'evidence'/f'{key}.npz';assert H(npz.read_bytes())==j['npz_sha'];v=np.load(npz,allow_pickle=False)
 for name,h in j['raw_sha'].items():assert H((d/name).read_bytes())==h
 acc=np.loadtxt(d/'accelerations.csv',delimiter=',');force=np.loadtxt(d/'forces.csv',delimiter=',');before=H(acc.tobytes());measured=[];forces=[]
 for end in v['ends']:
  b=[];f=[]
  for off in p['clock_sensitivity']:
   lo=round((((int(end)-50)/200+off-p['clock_offset'])/p['clock_ratio'])*10000);hi=round(((int(end)/200+off-p['clock_offset'])/p['clock_ratio'])*10000)
   z=acc[lo:hi].copy();N=len(z);win=np.hanning(N);spectrum=np.fft.rfft((z-z.mean(0))*win[:,None],axis=0);psd=(np.abs(spectrum)**2).sum(1)*2/(N*np.sum(win*win)*3);fr=np.arange(len(psd))*10000/N
   b.append([float(psd[(fr>=l)&(fr<h)].sum()) for l,h in ((20,80),(80,150),(150,240))]);f.append(float(np.sqrt(np.sum(force[lo:hi,:3]**2,axis=1)).max()))
  measured.append(b);forces.append(f)
 assert H(acc.tobytes())==before;assert np.allclose(measured,v['bands'],rtol=1e-12,atol=1e-16);assert np.allclose(forces,v['force'],rtol=1e-12,atol=1e-16)
 checks.append(dict(material=m,participant=q['participant'],split=q['split'],verified_windows=len(v['ends']),max_abs_band=float(np.max(abs(np.array(measured)-v['bands']))),max_abs_force=float(np.max(abs(np.array(forces)-v['force'])))))
res=dict(scope='Independent source byte and measured target recomputation; no waveform output or training changes',checks=checks,all_pass=True);(D/'audit.sanitized.json').write_text(json.dumps(res,indent=2)+'\n');print(res)
