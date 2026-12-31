#!/usr/bin/env python3
"""Metadata-only regression for the pinned outer retention helper.
No game launch, grant issuer, PCM, source data, or capture occurs.
"""
import hashlib,json,os,pathlib,subprocess,sys,tempfile,time

helper=pathlib.Path(__file__).with_name("openal123-outer-retention.py")
def private_file(path,data=b"synthetic metadata\n"):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,"wb") as f:f.write(data)
def call(mode,root,expected):
    p=subprocess.run([sys.executable,str(helper),mode,str(root)],capture_output=True,text=True,timeout=5)
    assert p.returncode==expected,(mode,p.returncode,p.stdout,p.stderr)
    return p

def main():
    with tempfile.TemporaryDirectory(prefix="hb-outer-metadata-") as tmp:
        root=pathlib.Path(tmp)/"run";root.mkdir(mode=0o700)
        scope=root/"private-scope";scope.mkdir(mode=0o700)
        profile=root/"profile";profile.mkdir(mode=0o700)
        cache=profile/"cache";cache.mkdir(mode=0o700)
        ordinary=cache/"ordinary.txt";private_file(ordinary)
        grant=scope/"grant.txt";private_file(grant)
        marker=profile/"liquid-research-root.json";private_file(marker)
        private_file(root/"collector.json")
        outer={"kind":"HB-LEGACY-OUTER-RETENTION-1","root":str(root),"retainUntil":time.time()+30,
               "grantSha":hashlib.sha256(grant.read_bytes()).hexdigest()}
        private_file(root/"outer-retention.json",json.dumps(outer).encode())
        watcher=subprocess.Popen([sys.executable,str(helper),"watch",str(root)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        try:
            private_file(scope/"revoke")
            out,err=watcher.communicate(timeout=5)
            assert watcher.returncode==0,(out,err)
        finally:
            if watcher.poll() is None:watcher.terminate();watcher.wait(timeout=5)
        assert not marker.exists() and not (root/"collector.json").exists() and ordinary.exists()
        # A separate synthetic metadata producer may finish a write after the
        # watcher's first purge. The owning host joins that process before a
        # final explicit bounded purge, never killing an arbitrary PID.
        producer=subprocess.Popen([sys.executable,"-c","import os,sys; fd=os.open(sys.argv[1],os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600); os.write(fd,b'late metadata'); os.close(fd)",str(root/"decoder.json")])
        try:assert producer.wait(timeout=5)==0
        finally:
            if producer.poll() is None:producer.terminate();producer.wait(timeout=5)
        assert (root/"decoder.json").exists()
        call("purge",root,0);assert not (root/"decoder.json").exists() and ordinary.exists()
        call("purge",root,0) # idempotence
        external=pathlib.Path(tmp)/"unrelated.txt";private_file(external)
        link=root/"decoder.json";link.symlink_to(external)
        call("purge",root,1);assert link.is_symlink() and external.read_bytes()==b"synthetic metadata\n" and ordinary.exists()
        link.unlink();call("purge",root,0)
        print("PASS metadata-only outer retention: revoke, joined late producer + bounded repeat purge, cache preservation, symlink isolation")

if __name__=="__main__":main()
