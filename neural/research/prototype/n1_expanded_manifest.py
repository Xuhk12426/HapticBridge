"""Rebuild independently reviewed 40-source metadata; no waveform decoding."""
import argparse
import hashlib
import json
from pathlib import Path
import tarfile

ROWS_SHA='405a0d6f300589fa247023a5ec366f6af57275310bf9ae14e87c358dd7f99ffe'
def canonical(x):return json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def digest(b):return hashlib.sha256(b).hexdigest()

def review(root):
    j=lambda p:json.loads((root/p).read_bytes())
    tr=j('TRAIN_DECODE_RECEIPT.json')['records'];lr=j('LIBRISPEECH_TRAIN_DECODE_RECEIPT.json')['records']
    dec={(x.get('group','librispeech-train'),x['name']):x for x in tr+lr}
    with tarfile.open(root/'dev-other.tar.gz') as t:
        m=next(m for m in t if m.name.endswith('CHAPTERS.TXT'))
        ch={a[0]:a for l in t.extractfile(m).read().decode().splitlines() if not l.startswith(';') and '|' in l
            for a in [[v.strip() for v in l.split('|')]]}
    dd={'2506','3663','3660','4515'};df={'29561','7057','48413','37806'};rows=[]
    def add(group,id,role,path,family,families,sha,split,publisher,reserve=False):
        d=dec[group,Path(path).name]
        if (d['exact_decoded_duplicate'] is not None or d['usable_source_window_count']<=0 or
            digest((root/path).read_bytes())!=sha):raise ValueError('Reviewed source integrity mismatch')
        rows.append({'id':id,'role':role,'path':path,'family':family,'families':families,'sha256':sha,
            'expected_decoded_sha256':d['decoded']['decoded_sha256'],'split':split,'publisher':publisher,'reserve':reserve})
    for x in j('LIBRISPEECH_SELECTED_RECEIPT.json')['files']:
        if x['split']!='train':continue
        a=ch[x['chapter']];speaker=x['speaker'];fam=x['family'];reserve=speaker=='1701'
        add('librispeech-train','exp-libri-'+speaker,'dx','librispeech-train/'+x['name'],fam,
            [fam,'librispeech-project:'+a[4],'gutenberg-book:'+a[5]],x['sha256'],'dev' if speaker in dd or reserve else 'train',
            {'corpus':'LibriSpeech dev-other','license':'CC BY 4.0','url':'https://openslr.org/12/','member':x['member'],
             'speaker':speaker,'chapter':x['chapter'],'project':a[4],'book':a[5]},reserve)
    for x in j('esc10-train/TRAIN_CANDIDATES_RECEIPT.json')['files']:
        fid=x['original_freesound_id'];fam='fsd-uploader:'+x['attribution']
        add('esc10-train','exp-esc-'+fid,'fx','esc10-train/'+x['name'],fam,[fam,'fsd-recording:'+fid],x['sha256'],
            'dev' if fid in df else 'train',{'corpus':'ESC-10','dataset_license':x['dataset_license'],
             'original_license':x['original_license'],'attribution':x['attribution'],'url':x['source_url'],
             'git_blob_sha1':x['git_blob_sha1'],'category_code':int(x['name'].split('-')[-1].split('.')[0]),
             'original_freesound_id':fid})
    for x in j('dnr-train-speech/crops/CROP_RECEIPT.json')['files']:
        fam='dnr-speaker:'+x['family']
        add('dnr-train-speech','exp-dnr-'+x['scene'],'dx','dnr-train-speech/crops/'+x['crop_path'],fam,[fam],
            x['crop_sha256'],'train',{'corpus':'official DnR v3 train speech-only crop','license':x['upstream_license'],
             'upstream_corpus':x['upstream_corpus'],'url':x['url'],'publisher_sha256':x['publisher_sha256'],
             'exclusive_samples_48k':x['exclusive_samples_48k']})
    rows.sort(key=lambda x:x['id'])
    if digest(canonical(rows))!=ROWS_SHA:raise ValueError('Independent reviewed rows changed')
    return {'schema':'HB-N1-EXPANDED-SOURCE-1','rows':rows,'rows_sha256':ROWS_SHA,
        'scope':'31 supplemental train, 8 fresh diagnostic dev, 1 correlated reserve; source family metadata and exact hash verification; no near-duplicate acoustic proof'}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('root',type=Path);p.add_argument('output',type=Path)
    a=p.parse_args();b=canonical(review(a.root))
    with a.output.open('xb') as f:f.write(b)
    print(digest(b))
