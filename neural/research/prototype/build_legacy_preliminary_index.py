"""Re-index exact previously reviewed source records, preserving historical roles/splits.

No new media retrieval, no test or historical validation waveform decoding.
Historical validation stays reserve, not a new independent development panel.
"""
import argparse,hashlib,json
from pathlib import Path
import soundfile as sf
from train_n1_gain_diversity import reviewed_selection

def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def main():
    p=argparse.ArgumentParser()
    for n in ('manifest','selection','root','output'):p.add_argument('--'+n,type=Path,required=True)
    a=p.parse_args()
    if a.output.exists():raise ValueError('Fresh index required')
    groups,receipt=reviewed_selection(a.manifest.read_bytes(),a.selection.read_bytes())
    paths={}
    for f in a.root.rglob('*.wav'):
        paths.setdefault(f.name,[]).append(f)
    rows=[];roles={'dx':'speech','mx':'music','fx':'effects'}
    for (split,role),rs in groups.items():
        for r in rs:
            options=[f for f in paths.get(Path(r['path']).name,[]) if f.is_file() and not f.is_symlink() and sha(f)==r['sha256']]
            if not options:raise ValueError('Missing exact eligible old recording '+r['id'])
            f=sorted(options)[0].resolve();info=sf.info(f)
            if info.frames<=0 or info.channels not in (1,2):raise ValueError('Bad source header')
            family=r['family'];aliases=set(r.get('families',[]))|{family}
            if 'librispeech' in family.lower():
                speaker=family.rsplit(':',1)[-1];aliases.add('librispeech-speaker:'+speaker)
            try:prov=json.loads(r['provenance'])
            except (TypeError,ValueError):prov=r['provenance']
            rows.append({'id':'old:'+r['id'],'role':roles[role],'family':family,'families':sorted(aliases),
                         'split':'train' if split=='train' else 'reserve',
                         'path':str(f),'sha256':r['sha256'],'sample_rate':info.samplerate,'samples':info.frames,'channels':info.channels,
                         'rights':{'scope':'exact previously reviewed authorized source','receipt':receipt['selection_sha256']},
                         'provenance':prov})
    a.output.parent.mkdir(parents=True,exist_ok=True)
    with a.output.open('x') as f:json.dump({'schema':'HB-LEGACY-BANK-1','scope':'verified existing sources only','records':rows},f,indent=2)
    for k in ('train','reserve'):
        rr=[x for x in rows if x['split']==k];print(k,len(rr),len({a['family'] for a in rr}),sum(a['samples']/a['sample_rate'] for a in rr))
if __name__=='__main__':main()
