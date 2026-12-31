#!/usr/bin/env python3
"""Research-only outer receipt cleanup; raw/WAV cleanup stays in verified scope.py.
No source names, digest details or audio are read. Compact observations remain
separate private metadata; remove the model-ready marker when grant ends.
"""
import argparse, hashlib, json, os, pathlib, stat, subprocess, sys, time
p=argparse.ArgumentParser();p.add_argument('mode',choices=('arm','watch','purge'));p.add_argument('run',type=pathlib.Path);a=p.parse_args()
root=a.run.absolute();scope=root/'private-scope';marker=root/'outer-retention.json'
def require(ok,msg):
    if not ok:raise SystemExit(msg)
def directory(path):
    st=path.lstat();require(stat.S_ISDIR(st.st_mode) and st.st_uid==os.getuid() and stat.S_IMODE(st.st_mode)==0o700,'owner-private existing directory required')
def regular(path):
    st=path.lstat();require(stat.S_ISREG(st.st_mode) and st.st_uid==os.getuid() and stat.S_IMODE(st.st_mode)==0o600 and st.st_nlink==1,'owner-private ordinary file required')
    return st
def read(path,maximum=4096):
    st=regular(path);require(0<st.st_size<=maximum,'outer retention metadata bound');data=path.read_bytes();require(len(data)==st.st_size,'retention metadata changed');return data
def write(path,obj):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,'w') as f:json.dump(obj,f,sort_keys=True);f.write('\n');f.flush();os.fsync(f.fileno())
def revoked():
    try:(scope/'revoke').lstat();return True
    except FileNotFoundError:return False
    except OSError:return True

def purge(ob):
    directory(root);require(ob.get('kind')=='HB-LEGACY-OUTER-RETENTION-1' and ob.get('root')==str(root),'outer ownership marker mismatch')
    leftovers=0
    # Only this isolated fresh run's named derived receipts. Never recurse,
    # touch raw scope, or delete a linked/unowned path. Ordinary compact cache
    # remains private metadata; invalidate its research model-ready marker.
    for path in [root/n for n in ('collector.json','decoder.json','issuer-sha-private.txt','independent-decode.json','collector.log','scope-negatives.log')]+[root/'profile'/'liquid-research-root.json']:
        try:
            directory(path.parent);regular(path);path.unlink()
        except FileNotFoundError:pass
        except (SystemExit,OSError):leftovers+=1
    if leftovers:print(f'Outer research retention cleanup left {leftovers} unexpected entries',file=sys.stderr)
    return leftovers

directory(root)
if a.mode=='arm':
    directory(scope);h=json.loads(read(scope/'host-scope.json'));grant=read(scope/'grant.txt')
    require(h['mode']=='raw' and not revoked() and time.time()<h['captureUntil']<h['retainUntil']<=time.time()+86400,'fresh bounded raw grant required')
    ob={'kind':'HB-LEGACY-OUTER-RETENTION-1','root':str(root),'retainUntil':h['retainUntil'],'grantSha':hashlib.sha256(grant).hexdigest()};write(marker,ob)
    watcher=subprocess.Popen([sys.executable,__file__,'watch',str(root)],start_new_session=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    require(watcher.poll() is None,'outer retention watcher unavailable');print('Outer private receipt retention armed');sys.exit(0)
ob=json.loads(read(marker));require(ob.get('kind')=='HB-LEGACY-OUTER-RETENTION-1' and ob.get('root')==str(root),'outer ownership marker mismatch')
if a.mode=='purge':sys.exit(1 if purge(ob) else 0)
while True:
    if time.time()>=ob['retainUntil'] or revoked():sys.exit(1 if purge(ob) else 0)
    try:invalid=hashlib.sha256(read(scope/'grant.txt')).hexdigest()!=ob['grantSha']
    except (SystemExit,OSError):invalid=True
    if invalid:sys.exit(1 if purge(ob) else 0)
    time.sleep(1)
