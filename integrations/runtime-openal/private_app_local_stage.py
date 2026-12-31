#!/usr/bin/env python3
"""Opt-in Linux research provisioning; no game launch, activation, raw capture or system install."""
import argparse,ctypes,hashlib,json,os,pathlib,re,shutil,stat,subprocess,tempfile

CATALOG=pathlib.Path(__file__).with_name('private_app_local_catalog.json')
MAX_FILES=4096; MAX_BYTES=2_000_000_000

def require(ok,reason):
    if not ok:raise ValueError(reason)
def json_bytes(obj):return json.dumps(obj,sort_keys=True,separators=(',',':')).encode()
def tree_hash(rows):return hashlib.sha256(json_bytes(rows)).hexdigest()
def canonical(p):
    p=pathlib.Path(p).absolute();require(p.resolve(strict=True)==p,'linked/noncanonical path');return p
def private_dir(p):
    p=canonical(p);s=p.lstat();require(stat.S_ISDIR(s.st_mode) and s.st_uid==os.getuid() and stat.S_IMODE(s.st_mode)==0o700,'owner-private existing directory required');return p
def safe_relative(text):
    p=pathlib.PurePosixPath(text);require(not p.is_absolute() and bool(p.parts) and all(x not in ('.','..') and '\\' not in x for x in p.parts) and str(p)==text,'unsafe relative path');return p

def read_regular(root,relative,write_to=None):
    rel=safe_relative(relative);fd=os.open(root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        for piece in rel.parts[:-1]:
            child=os.open(piece,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=fd);os.close(fd);fd=child
        with os.fdopen(os.open(rel.name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=fd),'rb') as source:
            before=os.fstat(source.fileno());mode=stat.S_IMODE(before.st_mode)
            require(stat.S_ISREG(before.st_mode) and before.st_nlink==1 and not(mode&0o7022) and before.st_size<=MAX_BYTES,'unexpected source file type, link, mode or size')
            h=hashlib.sha256();size=0
            out=None
            try:
                if write_to is not None:
                    write_to.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
                    out=os.fdopen(os.open(write_to,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600),'wb')
                while chunk:=source.read(1<<20):
                    size+=len(chunk);require(size<=before.st_size,'source changed while copying');h.update(chunk)
                    if out:out.write(chunk)
                after=os.fstat(source.fileno());require(size==before.st_size and (before.st_ino,before.st_dev,before.st_size,before.st_mode,before.st_mtime_ns)==(after.st_ino,after.st_dev,after.st_size,after.st_mode,after.st_mtime_ns),'source changed while copying')
                if out:out.flush();os.fchmod(out.fileno(),mode);os.fsync(out.fileno())
            finally:
                if out:out.close()
            return dict(path=relative,kind='file',size=size,mode=mode,sha256=h.hexdigest())
    finally:os.close(fd)

def inventory(root,omissions=None):
    root=canonical(root);require(root.is_dir(),'distribution root required');omissions=omissions or {};rows=[];total=0
    for folder,dirs,files in os.walk(root,topdown=True,followlinks=False):
        base=pathlib.Path(folder)
        for name in sorted(dirs+files):
            p=base/name;relative=p.relative_to(root).as_posix();safe_relative(relative);s=p.lstat()
            require(len(rows)<MAX_FILES and len(pathlib.PurePosixPath(relative).parts)<=16,'distribution count/depth bound')
            if stat.S_ISLNK(s.st_mode):
                require(relative in omissions and os.readlink(p)==omissions[relative],'unexpected distribution link')
                # Exact catalog exception is omitted, never traversed or copied.
                target=safe_relative(omissions[relative]);require(len(target.parts)==1,'omitted decoration target must be sibling leaf')
                direct=base/target.name;targetStat=direct.lstat();require(stat.S_ISREG(targetStat.st_mode) and targetStat.st_nlink==1,'omitted decoration target not ordinary')
                rows.append(dict(path=relative,kind='omitted-decoration',target=str(target)))
                if name in dirs:dirs.remove(name)
            elif stat.S_ISDIR(s.st_mode):rows.append(dict(path=relative,kind='directory'))
            else:
                item=read_regular(root,relative);total+=item['size'];require(total<=MAX_BYTES,'distribution size bound');rows.append(item)
    require({x['path'] for x in rows if x['kind']=='omitted-decoration'}==set(omissions),'catalog omission mismatch')
    return sorted(rows,key=lambda x:x['path'])

def elf(path,library):
    p=canonical(path);out=subprocess.run(['readelf','-h','-d',str(p)],capture_output=True,text=True,check=True,timeout=15).stdout
    require('ELF64' in out and 'Advanced Micro Devices X86-64' in out,'ELF x64 required')
    if not library:return
    require('(SONAME)' in out and '[libopenal.so.1]' in out and not re.search(r'\((RPATH|RUNPATH)\)',out),'unexpected OpenAL SONAME/runtime search path')
    syms=subprocess.run(['readelf','--dyn-syms','--wide',str(p)],capture_output=True,text=True,check=True,timeout=15).stdout
    exports=set()
    for line in syms.splitlines():
        a=line.split()
        if len(a)>=8 and a[3]=='FUNC' and a[4] in ('GLOBAL','WEAK') and a[5] in ('DEFAULT','PROTECTED') and a[6]!='UND':exports.add(a[7].split('@')[0])
    require('alBufferData' in exports and 'alcOpenDevice' in exports,'OpenAL public exports missing');return exports

def no_replace(src,dst):
    # Linux no-clobber atomic rename; never substitute os.rename if unsupported.
    libc=ctypes.CDLL(None,use_errno=True);rename=libc.renameat2;rename.argtypes=[ctypes.c_int,ctypes.c_char_p,ctypes.c_int,ctypes.c_char_p,ctypes.c_uint];rename.restype=ctypes.c_int
    if rename(-100,os.fsencode(src),-100,os.fsencode(dst),1):raise OSError(ctypes.get_errno(),'atomic no-replace stage publish failed')

def select(source,executable,catalog):
    source=canonical(source);executable=canonical(executable);relative=executable.relative_to(source).as_posix();choices=[x for x in catalog if x['executable']==relative]
    require(len(choices)==1,'unqualified or ambiguous selected executable');entry=choices[0]
    rows=inventory(source,entry.get('omissions',{}));require(tree_hash(rows)==entry['sourceTreeSha256'],'unrecognized distribution or changed/mutable files');return entry,rows

def stage(source,executable,candidate,destination,catalog,authorized):
    require(authorized,'explicit private offline research stage authorization required');require(shutil.rmtree.avoids_symlink_attacks,'safe temporary tree cleanup unavailable');source=canonical(source);candidate=canonical(candidate);destination=pathlib.Path(destination).absolute();parent=private_dir(destination.parent)
    require(not destination.exists() and not destination.is_symlink() and source not in destination.parents and destination not in source.parents,'fresh separate destination required')
    entry,rows=select(source,executable,catalog);pin=entry.get('approvedCandidateSha256');require(pin is not None,'no independently qualified fresh observer candidate; staging disabled')
    runtime=entry['runtime'];relative=safe_relative(runtime);exeRel=safe_relative(entry['executable']);require(relative.parent==exeRel.parent and relative.name=='soft_oal.so','exact app-local runtime required')
    stock=next(r for r in rows if r['path']==runtime);require(stock['kind']=='file' and stock['sha256']==entry['stockRuntimeSha256'] and stock['size']==entry['stockRuntimeSize'] and stock['mode']==entry['stockRuntimeMode'],'unknown stock runtime')
    cand=read_regular(candidate.parent,candidate.name);require(cand['sha256']==pin,'unapproved observer binary')
    elf(source/exeRel,False);require(elf(source/relative,True)==elf(candidate,True),'public export mismatch')
    temp=pathlib.Path(tempfile.mkdtemp(prefix='.hb-private-stage-',dir=parent));published=False
    try:
        game=temp/'game';game.mkdir(mode=0o700)
        for item in rows:
            if item['kind']=='directory':(game/item['path']).mkdir(parents=True,exist_ok=True,mode=0o700)
            elif item['kind']=='file' and item['path']!=runtime:require(read_regular(source,item['path'],game/item['path'])==item,'source changed during stage')
        replacement=game/runtime;verified=read_regular(candidate.parent,candidate.name,replacement);require(verified==cand,'candidate changed during stage');os.chmod(replacement,stock['mode'])
        staged=inventory(game);expected=[(dict(stock,sha256=cand['sha256'],size=cand['size']) if x['path']==runtime else x) for x in rows if x['kind']!='omitted-decoration']
        require(staged==expected and inventory(source,entry.get('omissions',{}))==rows,'private stage/source integrity mismatch')
        receipt=dict(kind='HB-OPENAL-PRIVATE-STAGE-1',catalogId=entry['id'],destination=str(destination),sourceTreeSha256=tree_hash(rows),stageTreeSha256=tree_hash(staged),
            stockRuntimeSha256=stock['sha256'],candidateSha256=pin,version=entry['version'],runtime=runtime,executable=entry['executable'],omissions=entry.get('omissions',{}),activationAllowed=False,researchOnly=True)
        fd=os.open(temp/'receipt.json',os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
        with os.fdopen(fd,'wb') as f:f.write(json_bytes(receipt));f.flush();os.fsync(f.fileno())
        no_replace(temp,destination);published=True;return receipt
    finally:
        # Only this call's freshly created owner-private temporary copy, never source.
        if not published and temp.exists():shutil.rmtree(temp)

def verify_staged(destination,catalog):
    destination=private_dir(destination)
    require({x.name for x in destination.iterdir()}=={'receipt.json','game'},'unexpected staged root entries')
    receiptPath=destination/'receipt.json';receiptFile=read_regular(destination,'receipt.json')
    require(receiptFile['mode']==0o600 and 0<receiptFile['size']<=4096,'unsafe stage receipt')
    fd=os.open(receiptPath,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,'rb') as f:
        data=f.read(4097);require(hashlib.sha256(data).hexdigest()==receiptFile['sha256'],'stage receipt changed')
    def unique(pairs):
        result={}
        for k,v in pairs:
            require(k not in result,'duplicate stage receipt property');result[k]=v
        return result
    receipt=json.loads(data,object_pairs_hook=unique)
    require(isinstance(receipt,dict) and set(receipt)=={'kind','catalogId','destination','sourceTreeSha256','stageTreeSha256','stockRuntimeSha256','candidateSha256','version','runtime','executable','omissions','activationAllowed','researchOnly'},'unexpected stage receipt fields')
    require(receipt.get('kind')=='HB-OPENAL-PRIVATE-STAGE-1'  and receipt.get('destination')==str(destination) and
        receipt.get('activationAllowed') is False and receipt.get('researchOnly') is True,'stage receipt identity mismatch')
    matches=[x for x in catalog if x['id']==receipt.get('catalogId')];require(len(matches)==1,'unknown stage catalog')
    entry=matches[0];pin=entry.get('approvedCandidateSha256')
    require(pin is not None and receipt.get('candidateSha256')==pin and receipt.get('stockRuntimeSha256')==entry['stockRuntimeSha256'] and
        receipt.get('sourceTreeSha256')==entry['sourceTreeSha256'] and receipt.get('runtime')==entry['runtime'] and receipt.get('executable')==entry['executable'] and
        receipt.get('version')==entry['version'] and receipt.get('omissions')==entry.get('omissions',{}),'stage receipt no longer matches trusted catalog')
    game=private_dir(destination/'game');rows=inventory(game);require(tree_hash(rows)==receipt.get('stageTreeSha256'),'staged distribution changed')
    require(sum(x['path']==entry['runtime'] and x['kind']=='file' and x['sha256']==pin and x['mode']==entry['stockRuntimeMode'] for x in rows)==1,'staged runtime tampered')
    # Reverse only the catalog-selected private replacement and known omitted
    # decoration. A forged receipt cannot authorize deletion of other files.
    original=[dict(x,sha256=entry['stockRuntimeSha256'],size=entry['stockRuntimeSize']) if x['path']==entry['runtime'] else x for x in rows]
    original.extend(dict(path=path,kind='omitted-decoration',target=target) for path,target in entry.get('omissions',{}).items())
    require(tree_hash(sorted(original,key=lambda x:x['path']))==entry['sourceTreeSha256'],'stage cannot be traced to exact original distribution');return receipt

def purge(destination,catalog,authorized):
    require(authorized,'explicit private stage purge authorization required');destination=private_dir(destination);receipt=verify_staged(destination,catalog)
    require(shutil.rmtree.avoids_symlink_attacks,'safe scoped tree deletion unavailable');shutil.rmtree(destination);return receipt

def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='action',required=True)
    s=sub.add_parser('stage');s.add_argument('--source',type=pathlib.Path,required=True);s.add_argument('--executable',type=pathlib.Path,required=True)
    s.add_argument('--candidate',type=pathlib.Path,required=True);s.add_argument('--destination',type=pathlib.Path,required=True);s.add_argument('--authorized-offline-private-stage',action='store_true',required=True)
    r=sub.add_parser('purge');r.add_argument('--destination',type=pathlib.Path,required=True);r.add_argument('--authorized-purge-private-stage',action='store_true',required=True)
    a=p.parse_args();catalog=json.loads(CATALOG.read_text())
    receipt=stage(a.source,a.executable,a.candidate,a.destination,catalog,a.authorized_offline_private_stage) if a.action=='stage' else purge(a.destination,catalog,a.authorized_purge_private_stage)
    print(json.dumps(receipt,indent=2))
if __name__=='__main__':main()
