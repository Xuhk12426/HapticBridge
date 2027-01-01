import argparse, requests, io, py7zr, hashlib, json, pathlib, zlib, os
import numpy as np
import soundfile as sf
U='https://zenodo.org/api/records/11221063/files/Active%20Vibration%20Reduction%20via%20Current%20Injection%20in%20Electric%20Motors%20-%20Experimental_data.7z/content'
SIZE=821375634
BLOCK=4*1024*1024
class R(io.RawIOBase):
 def __init__(self):self.pos=0;self.size=SIZE;self.session=requests.Session();self.cache={};self.name='motor.7z';self.bytes=0;self.ranges=[]
 def seekable(self):return True
 def readable(self):return True
 def tell(self):return self.pos
 def seek(self,n,w=0):self.pos=(0,self.pos,self.size)[w]+n;return self.pos
 def read(self,n=-1):
  if n<0:n=self.size-self.pos
  n=min(self.size-self.pos,n)
  if n==0:return b''
  assert n<=32*1024*1024,n
  e=self.pos+n-1;d=b''
  while self.pos<=e:
   k=self.pos//BLOCK
   if k not in self.cache:
    start=k*BLOCK;end=min(start+BLOCK-1,self.size-1)
    assert self.bytes+end-start+1<128*1024*1024,'Bounded acquisition cap exceeded'
    r=self.session.get(U,headers={'Range':f'bytes={start}-{end}'},timeout=45,stream=True)
    assert r.status_code==206 and r.headers['Content-Range']==f'bytes {start}-{end}/{self.size}',(r.status_code,r.headers)
    self.cache[k]=r.content;self.bytes+=len(self.cache[k]);self.ranges.append([start,end,hashlib.sha256(self.cache[k]).hexdigest()])
    print('official range',start,end,'total',self.bytes,flush=True)
   b=self.cache[k][self.pos%BLOCK:self.pos%BLOCK+e-self.pos+1];d+=b;self.pos+=len(b)
  return d

def main():
    parser = argparse.ArgumentParser(description="Acquire and verify two pinned CC-BY-4.0 motor sensor recordings")
    parser.add_argument("--output", type=pathlib.Path, required=True, help="Private external source-bank directory (not Git)")
    parser.add_argument("--verify-only", action="store_true", help="Check already acquired files without network access")
    args = parser.parse_args()
    root = args.output.resolve()
    repository = pathlib.Path(__file__).resolve().parents[4]
    if root == repository or repository in root.parents:
        raise SystemExit("Refusing to store raw source data inside the repository")
    pinned = json.loads(pathlib.Path(__file__).with_name("motor-acquisition.json").read_text())
    targets = [m["path"] for m in pinned["members"]]
    ranges = []
    byte_count = 0
    if not args.verify_only:
        root.mkdir(parents=True, exist_ok=True)
        r = R()
        with py7zr.SevenZipFile(r) as z:
            info = {x.filename: x for x in z.list()}
            for m in pinned["members"]:
                x = info[m["path"]]
                if x.uncompressed != m["bytes"] or x.crc32 != int(m["crc32"], 16):
                    raise ValueError("Publisher archive member metadata changed: " + m["path"])
            z.extract(path=root / "pairs", targets=targets)
        ranges, byte_count = r.ranges, r.bytes
        if ranges != pinned["range_hashes"]:
            raise ValueError("Publisher archive ranges do not match the pinned receipt")
    measured = []
    for m in pinned["members"]:
        path = root / "pairs" / m["path"]
        raw = path.read_bytes()
        if len(raw) != m["bytes"] or hashlib.sha256(raw).hexdigest() != m["sha256"] or zlib.crc32(raw) != int(m["crc32"], 16):
            raise ValueError("Member size, SHA256 or CRC mismatch: " + m["path"])
        if not args.verify_only:
            os.chmod(path, 0o600)
        if path.suffix.lower() != ".wav":
            continue
        x, rate = sf.read(path, dtype="float32", always_2d=True)
        sfi = sf.info(path)
        if rate != 48000 or x.shape != (m["frames"], 7) or sfi.subtype != "FLOAT" or not np.isfinite(x).all():
            raise ValueError("Unexpected sample format, shape or nonfinite data: " + m["path"])
        clip_counts = np.sum(np.abs(x) >= .99999, axis=0).tolist()
        if any(clip_counts):
            raise ValueError("Unexpected full-scale clipping: " + m["path"])
        measured.append(dict(path=m["path"], frames=x.shape[0], sample_rate_hz=rate,
                             channels=x.shape[1], seconds=x.shape[0]/rate,
                             rms=np.sqrt(np.mean(x*x,axis=0)).tolist(),
                             peak=np.max(np.abs(x),axis=0).tolist(),
                             clip_counts=clip_counts,
                             first_second_non_dc_peak_hz=[float(np.argmax(np.abs(np.fft.rfft(x[:rate,c]-np.mean(x[:rate,c]))))) for c in range(4)]))
    result = dict(doi=pinned["doi"], license=pinned["license"], scope=pinned["scope"],
                  verified_only=args.verify_only, range_bytes=byte_count, range_hashes=ranges,
                  members=pinned["members"], measured=measured)
    if not args.verify_only:
        (root / "receipt.json").write_text(json.dumps(result, indent=2) + "\n")
        os.chmod(root / "receipt.json", 0o600)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
