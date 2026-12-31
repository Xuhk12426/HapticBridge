#!/usr/bin/env python3
"""Exact prior synthetic numeric loopback only; preserves scalar diagnostics, not PCM."""
import argparse,hashlib,json,os,pathlib,re,subprocess,tempfile,time

def digest(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def main():
    p=argparse.ArgumentParser();p.add_argument('--candidate',required=True,type=pathlib.Path);p.add_argument('--fixture',required=True,type=pathlib.Path);a=p.parse_args()
    c=a.candidate.resolve(strict=True);f=a.fixture.resolve(strict=True)
    if digest(c)!='3d8b1b2a4c15038b370b957162c72bd47a1c2292d798421eeed292b654752197' or digest(f)!='ebfee895ca01b2e52262e375f967afb5db2ea298608e4f081fb6ea22a488c760':raise SystemExit('exact prior synthetic fixture and binary required')
    with tempfile.TemporaryDirectory(prefix='hb-oal123-numeric-') as temp:
        root=pathlib.Path(temp);(root/'libopenal.so.1').symlink_to(c);feed=root/'feed.jsonl';pcm=root/'numeric.pcm'
        env={k:v for k,v in os.environ.items() if not k.startswith(('LD_','HB_OPENAL_'))}
        env.update(LD_LIBRARY_PATH=str(root),ALSOFT_DRIVERS='null',HB_OPENAL_RUNTIME_FEED=str(feed))
        t=time.monotonic();r=subprocess.run([str(f),str(pcm)],env=env,capture_output=True,text=True,timeout=90);wall=time.monotonic()-t
        rows=[json.loads(x) for x in feed.read_text().splitlines()] if feed.exists() else []
        packets=[x for x in rows if 'Instance' in x];starts={x['Instance'] for x in packets if x['Phase']=='Start'};stops={x['Instance'] for x in packets if x['Phase']=='Stop'}
        stats=re.findall(r'blocks=(\d+) published=(\d+) dropped=(\d+) unsupported=(\d+) overflow=(\d+) contention=(\d+) partial-coverage-only',r.stderr)
        # Synthetic local instance ordinals only: no PCM, private identities,
        # or source filenames are returned. Sequence spans show which short
        # event or terminal barrier was missed instead of hiding it in counts.
        instances=[]
        for number in sorted({x['Instance'] for x in packets}):
            events=[x for x in packets if x['Instance']==number];instances.append(dict(localInstance=number,firstSequence=events[0].get('Sequence'),lastSequence=events[-1].get('Sequence'),
                starts=sum(x['Phase']=='Start' for x in events),stops=sum(x['Phase']=='Stop' for x in events),positive=sum(x.get('Level',0)>0 and 'Spectrum' in x for x in events)))
        report=dict(exitCode=r.returncode,elapsedSeconds=wall,packets=len(packets),ids=len({x['Id'] for x in packets}),starts=len(starts),stops=len(stops),instanceSequenceSpans=instances,
          startsWithoutStop=len(starts-stops),stopsWithoutStart=len(stops-starts),startPackets=sum(x['Phase']=='Start' for x in packets),stopPackets=sum(x['Phase']=='Stop' for x in packets),
          contiguousSequence=all(x.get('Sequence')==i for i,x in enumerate(packets,1)),ownershipMarkers=sum('HapticBridgeEffectsAlive' in x for x in rows),
          numericListeningSha256=digest(pcm) if pcm.exists() else None,priorNumericListeningHashMatches=pcm.exists() and digest(pcm)=='22561313ba2d39888b10eafa1c0d029f251b38b8b18fab636053b96b6fb68ec6',observerCounters=[dict(zip(('blocks','published','dropped','unsupported','overflow','contention'),map(int,s))) for s in stats],
          lifecycleGate=r.returncode==0 and len(starts)>=6 and starts==stops)
        print(json.dumps(report,indent=2));return 0 if report['lifecycleGate'] else 1
if __name__=='__main__':raise SystemExit(main())
