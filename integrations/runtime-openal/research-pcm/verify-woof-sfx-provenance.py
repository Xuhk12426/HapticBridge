#!/usr/bin/env python3
"""Metadata-only proof of exact selected stock Woof/Freedoom SFX buffer provenance.
Reads local authorized game WAD directory and DS sound effect headers. Only
matching-shape DS candidates are read in memory for hashing. No music lumps
or PCM files output, and no gameplay labels are inferred solely from a name.
Woof 15.2.0: src/i_sound.c I_GetSfxLumpNum; src/i_oalsound.c
I_OAL_CacheSound + FadeInOutMono8; src/i_sndfile.h FADETIME=1000.
"""
import collections, hashlib,json,pathlib,re,struct,sys,zipfile
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def truncdiv(a,b):
    return abs(a)//b if a>=0 else -(abs(a)//b)
def main(wad,pk,preflight):
    rows=json.loads(preflight.read_text())['rows']
    targets={}
    for r in rows:
        id=r['identity']
        if id in targets and targets[id]!=r:raise ValueError('identity has conflicting full digest/shape')
        targets[id]=r
    if not 1<=len(targets)<=4 or len(rows)>2*len(targets):
        raise ValueError('unbounded selected set')
    with zipfile.ZipFile(pk) as z:
      pk3_ds=[x for x in z.namelist() if pathlib.PurePosixPath(x).name.lower().startswith('ds') and not x.endswith('/')]
    with wad.open('rb') as f:
      magic,n,off=struct.unpack('<4sii',f.read(12))
      if not(magic==b'IWAD' and 0<n<100000 and 0<off<=wad.stat().st_size-n*16):raise ValueError('invalid WAD directory')
      f.seek(off); directory=[struct.unpack('<ii8s',f.read(16)) for _ in range(n)]
      names=collections.Counter();matches=collections.defaultdict(list);shapehits=[]
      for start,length,name in directory:
        name=name.rstrip(b'\0').decode('ascii','replace').upper()
        if not re.fullmatch(r'DS[A-Z0-9_]{1,6}',name):continue
        names[name]+=1
        if not(0<start<wad.stat().st_size and 8<=length<=wad.stat().st_size-start):raise ValueError('malformed DS')
        f.seek(start);fmt,rate,num=struct.unpack('<HHI',f.read(8))
        if fmt!=3 or num<=32 or num>length-8:continue
        possible=[r for r in targets.values() if (r['rate'],r['channels'],r['frames'],r['format'],r['bytes'])==(rate,1,num-32,0,num-32)]
        if not possible:continue
        f.seek(start+8+16);data=bytearray(f.read(num-32))
        if len(data)!=num-32:raise ValueError('candidate truncated')
        fade=rate*1000//1000000
        if len(data)>=fade and fade:
          if data[0]!=128:
            for i in range(fade):data[i]=truncdiv((data[i]-128)*i,fade)+128
          if data[-1]!=128:
            for i in range(fade):data[-1-i]=truncdiv((data[-1-i]-128)*i,fade)+128
        digest=hashlib.sha256(data).hexdigest();del data
        shapehits.append(dict(name=name,rate=rate,frames=num-32))
        for r in possible:
          if digest==r['sha256']:matches[r['identity']].append(dict(lump=name,sha256=digest,rate=rate,frames=num-32))
    if any(len(matches[id])!=1 for id in targets):raise ValueError('not unique exact matching')
    if any(names[match[0]['lump']]!=1 for match in matches.values()):raise ValueError('duplicate authored name')
    override_names={pathlib.PurePosixPath(x).stem.upper() for x in pk3_ds}
    if any(match[0]['lump'] in override_names for match in matches.values()):raise ValueError('PK3 override possible')
    return dict(wadSha256=sha(wad),pk3Sha256=sha(pk),preflightSha256=sha(preflight),dsEntries=sum(names.values()),distinctDS=len(names),pk3DSNames=pk3_ds,shapeCandidates=shapehits,matched=dict(matches),rawOutput=False,playbackRoleQualified=False)
if __name__=='__main__':
    print(json.dumps(main(*map(pathlib.Path,sys.argv[1:])),indent=2,sort_keys=True))
