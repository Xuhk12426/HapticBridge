#!/usr/bin/env python3
"""Bounded real 1.23.1 loopback verification, controlled nonmusical waveform only."""
import hashlib,json,os,pathlib,re,struct,subprocess,sys,tempfile
if len(sys.argv)!=7:raise SystemExit('verify.py verified-research-dir fixture stock-lib reference-lib ordinary-lib research-lib')
verified,exe,stock,reference,ordinary,research=map(lambda x:pathlib.Path(x).resolve(strict=True),sys.argv[1:])
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(verified/'scope.py')=='f501f9b33997be81aea7a819e54db8b07f42485c28edef44e16bdf980256830b'
assert sha(stock)=='8f284ef74e7f2dce92d35401d90c4f69b94753e5f88fc3613cc4fb790731ef83'
assert sha(ordinary)=='a12031c9f55d4f2881f78f49f3a73ef74a6ef16a494e47b6a23a4ee6e6d67935'
def elf(lib):
    text=subprocess.check_output(['readelf','-W','-h','-d','--dyn-syms',str(lib)],text=True)
    assert 'ELF64' in text and 'Advanced Micro Devices X86-64' in text and 'libopenal.so.1' in text
    assert not re.search(r'\((RPATH|RUNPATH)\)',text)
    syms=set()
    for line in text.splitlines():
        fields=line.split()
        if len(fields)>=8 and fields[0].endswith(':') and fields[3] in ('FUNC','OBJECT') and fields[4] in ('GLOBAL','WEAK') and fields[6]!='UND':
            name=fields[7].split('@',1)[0]
            if re.match(r'^(al|alc)[A-Z]',name):syms.add(name)
    assert 'alBufferData' in syms and 'alcOpenDevice' in syms
    return syms
exports={n:elf(x) for n,x in [('stock',stock),('reference',reference),('ordinary',ordinary),('research',research)]}
assert exports['stock']<=exports['research'] and exports['reference']==exports['ordinary']==exports['research']
print('PUBLIC_EXPORTS',{n:len(x) for n,x in exports.items()})
base={k:v for k,v in os.environ.items() if not k.startswith(('HB_OPENAL_','LD_'))};base['ALSOFT_DRIVERS']='null'
scope=[sys.executable,str(verified/'scope.py')]
samples=b''.join(struct.pack('<h',(i%31-15)*500) for i in range(144000))
digest=hashlib.sha256(samples).hexdigest()
def run(args,env=None,ok=True):
    r=subprocess.run([str(x) for x in args],env=env,capture_output=True,text=True)
    if ok and r.returncode:raise RuntimeError(f'failed {args[0]} {r.returncode}: {r.stderr[-1200:]} {r.stdout[-1200:]}')
    return r
def fnv(data):
    h=14695981039346656037
    def add(b):
        nonlocal h;h=((h^b)*1099511628211)&((1<<64)-1)
    for b in b'HB-ALSOFT-1.23.1-owned-pcm-v1\0':add(b)
    for n in (48000,1,144000,1,2,len(data)):
        for b in n.to_bytes(8,'little'):add(b)
    for i in range(65536):add(data[i*(len(data)-1)//65535])
    return f'{h:016x}'
id='openal.buffer.'+fnv(samples)
with tempfile.TemporaryDirectory(prefix='hb-openal123-controlled-') as directory:
    d=pathlib.Path(directory)
    def direct(label,lib):
        output=d/(label+'.pcm');feed=d/(label+'.jsonl')
        # Stock basename is soft_oal.so, so use a private SONAME symlink.
        libdir=d/(label+'-lib');libdir.mkdir();(libdir/'libopenal.so.1').symlink_to(lib)
        p=run([exe,output],dict(base,LD_LIBRARY_PATH=str(libdir),HB_OPENAL_RUNTIME_FEED=str(feed)))
        print(label,'listeningSHA256',sha(output),p.stderr.strip().splitlines()[-1:] or ['no observer'])
        return (sha(output),p.stdout),feed
    stockHash,_=direct('stock',stock);referenceHash,_=direct('reference',reference)
    baseline,ordinaryFeed=direct('ordinary',ordinary);disabled,researchFeed=direct('research-no-grant',research)
    assert stockHash==referenceHash==baseline==disabled,'listening bytes or AL metadata changed'
    assert baseline[1].startswith('1.1 ALSOFT 1.23.1')
    print('AL metadata SHA256',hashlib.sha256(baseline[1].encode()).hexdigest())
    def grant(kind,path,sha256=digest,frames=144000):
        cmd=[*scope,kind,path,'--game-executable',exe,'--game-sha256',sha(exe),'--build-fingerprint','1'*64,
             '--runtime-library',research,'--runtime-sha256',sha(research)]
        if kind=='grant-hash':cmd+=['--identity',id,'--authorized-selected-source-hash']
        else:cmd+=['--source',f'{id}:{sha256}:48000:1:{frames}:1:{len(samples)}','--authorized-selected-source-pcm']
        run(cmd,base)
    def scoped(label,kind,sha256=digest,frames=144000,expect=True,mutation=None):
        path=d/label;grant(kind,path,sha256,frames);output=d/(label+'.pcm')
        args=[*scope,'run','--authorized-offline-launch',path,'--',output]
        if mutation:args+=[mutation]
        p=run(args,base);print(label,p.stderr.strip().splitlines()[-1:]);assert (sha(output),p.stdout)==baseline
        r=run([*scope,'finalize',path],base,ok=False)
        assert (r.returncode==0)==expect,(label,r.returncode,r.stderr,r.stdout)
        if not expect:assert not list(path.glob('window-*')) and not (path/'capture-integrity.json').exists()
        print(label,'finalize',r.returncode,r.stdout.strip() if expect else 'rejected as expected; no raw retained')
        return path
    h=scoped('hash','grant-hash');assert not list(h.glob('window-*'))
    rows=json.loads((h/'hash-preflight.json').read_text())['rows']
    assert rows and all(r['sha256']==digest and r['identity']==id[14:] and r['rate']==48000 and r['channels']==1 and
                         r['frames']==144000 and r['format']==1 and r['bytes']==len(samples) for r in rows)
    raw=scoped('raw','grant');receipt=json.loads((raw/'capture-integrity.json').read_text());assert len(receipt['entries'])==1
    entry=receipt['entries'][0];m=entry['metadata'];assert m['identity']==id[14:] and m['completeClip'] and m['frames']==144000 and m['channels']==1
    expected=b''.join(struct.pack('<f',v[0]/32768) for v in struct.iter_unpack('<h',samples))
    assert (raw/entry['file']).read_bytes()==expected,'isolated source bytes differ'
    def identities(feed):return sorted({r['Id'] for r in map(json.loads,feed.read_text().splitlines()) if 'Id'in r})
    assert identities(ordinaryFeed)==identities(researchFeed)==identities(raw/'ordinary-feed.jsonl')
    bad=scoped('wrong-digest','grant',sha256='0'*64,expect=False)
    shape=scoped('wrong-shape','grant',frames=143999,expect=False)
    mutate=scoped('mutation','grant',expect=False,mutation='mutate')
    mapped=scoped('mapped-write','grant',expect=False,mutation='mapped-write')
    run([*scope,'revoke',raw],base);run([*scope,'revoke',h],base)
    assert not list(raw.glob('window-*')) and not (raw/'capture-integrity.json').exists()
    print('PASS: exact old runtime ABI/listening fixture parity, selected 3s isolated PCM/full digest, ordinary join, no-grant/hash-only/wrong-digest/shape/SubData/mapped-write, plus purge')
