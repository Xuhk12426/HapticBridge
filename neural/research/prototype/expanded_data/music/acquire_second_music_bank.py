"""Reproduce only the specifically reviewed original public-domain music plans.

No implicit acquisition, model scoring, or training. Historical and modern
plans are exact immutable source metadata; --fetch must be explicit. Modern
publisher returned HTTP 429, so a later authorized fetch additionally requires
--modern-cooldown-cleared. No retries or alternate hosts after 429/403.
"""
import argparse, hashlib, json, os, pathlib, re, subprocess, urllib.parse
BASE=pathlib.Path(__file__).resolve().parent
PLANS={
    'historical':('RAGTIME_SECOND_PLAN.json','1889b12a06e74f18176e6c19817c6adc573bb68abec1eaf447f0580f9aa61f68'),
    'modern':('COMMONS_SECOND_PLAN.json','285730fac290bb0c1e5d17e723a8c24b4d4f8acbef7f16d9444541c96a7df61b'),
}

def sha(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def read_plan(which):
    filename, expected=PLANS[which];p=BASE/filename
    if sha(p)!=expected:raise ValueError('Exact reviewed source plan changed')
    d=json.loads(p.read_text());seen=set();ids=set()
    for r in d['records']:
        url=urllib.parse.urlsplit(r['url']);pr=r['provenance']
        if r['role']!='music' or r['split'] not in ('train','dev') or not re.fullmatch(r'[a-z]+[:\-][0-9]+',r['id']):raise ValueError('Unexpected plan row')
        if r['id'] in ids or set(r['families'])&seen:raise ValueError('Unexpected known family collision')
        ids.add(r['id']);seen.update(r['families'])
        if url.scheme!='https':raise ValueError('Expected HTTPS publisher')
        if which=='historical':
            if url.netloc!='data.labs.loc.gov' or not url.path.startswith('/jukebox/audio/') or not re.fullmatch('[0-9a-f]{32}',pr['publisher_md5']) or int(pr['date'][:4])>1922 or not pr['score_publication_source'] or pr['score_publication_year']>int(pr['date'][:4]):raise ValueError('Historical rights evidence mismatch')
        else:
            if url.netloc!='upload.wikimedia.org' or not url.path.startswith('/wikipedia/commons/') or not re.fullmatch('[0-9a-f]{40}',pr['publisher_sha1']) or 'CC0 creator-dedicated original work' not in r['rights'] or not pr['creator'] or not pr['uploader'] or 'own work' not in pr['source'].lower():raise ValueError('Creator dedication evidence mismatch')
    return d,expected

def validate_raw(p,pr,which):
    if p.is_symlink() or not p.is_file() or p.stat().st_size!=pr['publisher_bytes']:raise ValueError('Publisher size mismatch')
    with p.open('rb') as f: actual=hashlib.file_digest(f,'md5' if which=='historical' else 'sha1').hexdigest()
    if actual!=pr['publisher_md5' if which=='historical' else 'publisher_sha1']:raise ValueError('Publisher digest mismatch')

def restore_one(r,args,folder):
    pr=r['provenance'];p=folder/(r['id'].replace(':','-')+('.mp3' if args.plan=='historical' else '.ogg'))
    if not p.exists():
        if not args.fetch:raise FileNotFoundError(p.name)
        t=p.with_suffix('.partial')
        if t.exists():raise ValueError('Partial file already present; inspect it before a new request')
        url=r['url'];q=subprocess.run(['curl','-fsSL','--max-time','75','--max-filesize',str(pr['publisher_bytes']+1024),url,'-o',str(t)],capture_output=True)
        if q.returncode:raise RuntimeError('Publisher retrieval failed: '+q.stderr.decode(errors='replace')[-200:].strip())
        validate_raw(t,pr,args.plan);t.replace(p)
    validate_raw(p,pr,args.plan)
    info=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_entries','stream=codec_type,sample_rate,channels','-of','json',str(p)]))['streams']
    if len(info)!=1 or info[0]['codec_type']!='audio':raise ValueError('Expected audio-only publisher asset')
    rate,ch=int(info[0]['sample_rate']),int(info[0]['channels'])
    if ch not in (1,2) or rate<=0:raise ValueError('Invalid decoded geometry')
    dec=subprocess.run(['ffmpeg','-v','error','-xerror','-threads','1','-i','pipe:0','-map','0:a:0','-f','f32le','pipe:1'],input=p.read_bytes(),capture_output=True)
    if dec.returncode or dec.stderr or not dec.stdout or len(dec.stdout)%(4*ch):raise ValueError('Strict complete native decode failed')
    return dict(r,path='audio/'+p.name,sha256=sha(p),sample_rate=rate,channels=ch,samples=len(dec.stdout)//(4*ch))

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--plan',choices=PLANS,required=True);ap.add_argument('--split',choices=('train','dev'),required=True);ap.add_argument('--output',type=pathlib.Path,required=True);ap.add_argument('--fetch',action='store_true');ap.add_argument('--modern-cooldown-cleared',action='store_true');args=ap.parse_args()
    if args.plan=='modern' and args.fetch and not args.modern_cooldown_cleared:raise ValueError('Modern host cooldown not confirmed')
    d,h=read_plan(args.plan);selected=[r for r in d['records'] if r['split']==args.split]
    if not selected:raise ValueError('No rows in requested partition')
    dest=args.output.resolve();os.umask(0o077);dest.mkdir(parents=True,exist_ok=True,mode=0o700);folder=dest/'audio';folder.mkdir(exist_ok=True,mode=0o700)
    records=[];rejected=[]
    for r in selected:
        try:records.append(restore_one(r,args,folder))
        except (ValueError, RuntimeError, FileNotFoundError, subprocess.CalledProcessError) as e:
            rejected.append({'id':r['id'],'reason':str(e)})
            if '429' in str(e) or '403' in str(e):break
    result={'scope':'supplementary reviewed music only, separate '+args.split+'; not representative DnR','plan_sha256':h,'records':records,'rejected':rejected,'planned':len(selected),'unattempted':len(selected)-len(records)-len(rejected)}
    out=dest/'index.json'
    if out.exists():raise ValueError('Fresh output index required; do not overwrite previous receipt')
    with out.open('x') as f:json.dump(result,f,indent=2,sort_keys=True)
    print('Verified',len(records),'of',len(selected),'index SHA',sha(out))
    if len(records)!=len(selected):raise SystemExit(1)
if __name__=='__main__':main()
