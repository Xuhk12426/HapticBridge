#!/usr/bin/env python3
"""Original controlled nonmusic loopback: force distinct live device identities."""
import argparse, hashlib, json, os, pathlib, re, subprocess, tempfile

p=argparse.ArgumentParser()
for name in ('stock','reference','candidate','fixture'):
    p.add_argument('--'+name,required=True,type=pathlib.Path)
p.add_argument('--trials',type=int,default=3,choices=range(1,6))
a=p.parse_args()
expected='22561313ba2d39888b10eafa1c0d029f251b38b8b18fab636053b96b6fb68ec6'
def require(ok,why):
    if not ok:raise RuntimeError(why)
def digest(f):return hashlib.sha256(f.read_bytes()).hexdigest()
with tempfile.TemporaryDirectory(prefix='hb-oal123-reopen-') as tmp:
    root=pathlib.Path(tmp); controls={}
    for name in ('stock','reference','candidate'):
        lib=getattr(a,name).resolve(strict=True)
        for trial in range(a.trials if name=='candidate' else 1):
            d=root/f'{name}-{trial}';d.mkdir(mode=0o700);(d/'libopenal.so.1').symlink_to(lib)
            env={k:v for k,v in os.environ.items() if not k.startswith(('LD_','HB_OPENAL_'))}
            env.update(LD_LIBRARY_PATH=str(d),ALSOFT_DRIVERS='null')
            feed=d/'feed.jsonl';pcm=d/'numeric.pcm'
            if name=='candidate':env['HB_OPENAL_RUNTIME_FEED']=str(feed)
            run=subprocess.run([str(a.fixture.resolve(strict=True)),str(pcm),'--distinct-devices'],env=env,text=True,capture_output=True,timeout=90)
            h=digest(pcm) if pcm.exists() else None
            require(run.returncode==0 and h==expected,f'{name} exit/listening parity failed: {run.returncode}, {h}')
            if name!='candidate':controls[name]=run.stdout;continue
            require(run.stdout==controls['stock']==controls['reference'],'extension parity failed')
            stats=re.findall(r'blocks=(\d+) published=(\d+) dropped=(\d+) unsupported=(\d+) overflow=(\d+) contention=(\d+) partial-coverage-only',run.stderr)
            rows=[json.loads(x) for x in feed.read_text().splitlines()]
            require(rows and set(rows[0])=={'HapticBridgeEpoch'},'missing epoch header')
            rows=rows[1:]
            instances={}
            for i,row in enumerate(rows,1):
                require(row.get('Sequence')==i and 'Instance' in row and 'HapticBridgeEffectsAlive' not in row,'sequence/ownership failure')
                require(row['Category']=='Unknown' and row['Adapter']=='OpenAL' and row['Id'].startswith('openal.buffer.'),'identity/category changed')
                instances.setdefault(row['Instance'],[]).append(row)
            result={'trial':trial+1,'binarySha256':digest(lib),'fixtureSha256':digest(a.fixture),'listeningSha256':h,'records':len(rows),'instances':len(instances),'observerCounters':stats}
            print(json.dumps(result),flush=True)
            require(len(instances)==10 and len({x['Id'] for x in rows})==2,'missing or extra logical playback generations')
            require(len(stats)==1 and int(stats[0][0])==296 and int(stats[0][2])==0 and int(stats[0][3])==122 and int(stats[0][4])==int(stats[0][5])==0,'mixer blocks, unsupported count or loss changed')
            for events in instances.values():
                require(events[0]['Phase']=='Start' and events[-1]['Phase']=='Stop' and sum(x['Phase']=='Stop' for x in events)==1 and len({x['Id'] for x in events})==1,'unstable or incomplete playback lifecycle')
                require(all(x['Phase'] in ('Start','Update') for x in events[:-1]),'unexpected lifecycle phase or post-stop event')
                require(any(x.get('Spectrum') and x.get('Level',0)>0 for x in events[:-1]),'generation lacks actual measured signal')
    print('PASS distinct preallocated reopen, unrelated device close, complete generations, zero loss, listening and extension parity')
