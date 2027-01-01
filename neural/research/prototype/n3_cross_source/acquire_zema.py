import io,urllib.request,hashlib,os,h5py,numpy as np,json,pathlib,sys
base=pathlib.Path(os.environ['HB_N3_DATA_ROOT']).resolve()/'n3-zema';base.mkdir(mode=0o700,exist_ok=True)
meta={3:(6292,1107393400,'b6dfa97265e5c1101da5d0eb0aa78ed5','train'),5:(6083,1070609400,'9a19cead620765112703d7e7ff104c1d','dev'),7:(5732,1008833400,'5bee3964038ff31b86955cea5f8b93dd','sealed-test')}
def fetch(url,start,end,size):
 r=urllib.request.urlopen(urllib.request.Request(url,headers={'Range':f'bytes={start}-{end}','Accept-Encoding':'identity'}),timeout=90)
 assert r.status==206 and r.headers['Content-Range']==f'bytes {start}-{end}/{size}',(r.status,r.headers['Content-Range'])
 return r
class HeaderReader(io.RawIOBase):
 def __init__(self,data,size):self.data=data;self.size=size;self.p=0
 def readable(self):return True
 def seekable(self):return True
 def tell(self):return self.p
 def seek(self,o,w=0):self.p=o if w==0 else self.p+o if w==1 else self.size+o;return self.p
 def readinto(self,b):
  n=min(len(b),self.size-self.p)
  if self.p+n>len(self.data):raise IOError('header outside retrieved range')
  b[:n]=self.data[self.p:self.p+n];self.p+=n;return n
for axis in map(int,sys.argv[1:]):
 n,size,md5,split=meta[axis];url=f'https://zenodo.org/records/3929385/files/axis{axis}_2kHz.h5?download=1';p=base/split;p.mkdir(exist_ok=True,mode=0o700)
 with fetch(url,0,65535,size) as r:header=r.read(); assert len(header)==65536
 with h5py.File(HeaderReader(header,size),'r') as f:
  d=f['Sensor_Data'];assert d.shape==(11,2000,n) and d.dtype.kind=='f' and d.dtype.itemsize==8 and d.chunks is None;offset=d.id.get_offset();dtype=d.dtype.str
 start=offset;end=start+4*2000*n*8-1
 print(axis,split,'dtype',dtype,'range',start,end,flush=True)
 target=p/f'axis{axis}.raw';part=target.with_suffix('.partial');receipt=p/f'axis{axis}.json'
 if target.exists(): raise RuntimeError('Refusing to overwrite existing raw data')
 h=hashlib.sha256();num=0
 with fetch(url,start,end,size) as r,open(part,'xb') as out:
  os.chmod(part,0o600)
  while True:
   b=r.read(1024*1024)
   if not b:break
   out.write(b);h.update(b);num+=len(b)
   if num//(32*1024**2)!=(num-len(b))//(32*1024**2):print(axis,num,flush=True)
 assert num==end-start+1
 os.rename(part,target)
 report={'doi':'10.5281/zenodo.3929385','license':'CC-BY-4.0','url':url,'full_publisher_md5_unverified':md5,'full_size':size,'header_sha256':hashlib.sha256(header).hexdigest(),'range':[start,end],'raw_sha256':h.hexdigest(),'raw_bytes':num,'shape':[4,2000,n],'dtype':dtype,'sample_rate':2000,'split':split,'calibration_document_md5':'a7b654478e41e4dfc707d2fb0732231f','calibration_scales':[1.34e-6,5.25816e-8,5.25816e-7,5.25816e-7],'unit':['Pa','m/s2','m/s2','m/s2'],'channels':['microphone','plain-bearing acceleration','piston-rod acceleration','ball-bearing acceleration']}
 if axis!=7:
  a=np.memmap(target,dtype=dtype,mode='r',shape=tuple(report['shape']))
  ids=np.linspace(0,n-1,8,dtype=int);subset=np.array(a[:,:,ids])*np.array(report['calibration_scales'])[:,None,None]
  assert np.isfinite(subset).all() and (subset.std(axis=(1,2))>0).all()
  report['verified_cycle_indices']=ids.tolist();report['calibrated_mean_std']=[subset.mean(axis=(1,2)).tolist(),subset.std(axis=(1,2)).tolist()]
 with open(receipt,'x') as out:os.chmod(receipt,0o600);json.dump(report,out,indent=2)
 print(json.dumps(report),flush=True)
