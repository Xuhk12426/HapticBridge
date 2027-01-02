"""Generated tiny original float32 fixtures; no real audio or training."""
import copy,hashlib,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
import data
import epoch_disk_cache as c

class Fixture:
    def __init__(self,root):
        self.root=root;self.split='train';self.master_seed=7;self.gate_receipt={'synthetic':True};self.scenes=[]
        for i in range(2):
            sid=f'{i:06d}';files={}
            for role in data.STEMS:
                official=f'flac/train/{sid}/{role}.flac';p=root/'train'/sid/(role+'.flac');p.parent.mkdir(parents=True,exist_ok=True)
                blob=f'{sid}-{role}'.encode()
                if role in data.ROLES:p.write_bytes(blob)
                files[role]={'path':official,'bytes':len(blob),'sha256':hashlib.sha256(blob).hexdigest()}
            self.scenes.append({'split':'train','scene':sid,'files':files})
    def __len__(self):return 2*11
    def set_epoch(self,epoch):self.epoch=epoch
    def decoded(self,root,scene):
        i=int(scene['scene']);x=np.arange(47,dtype=np.float32)/np.float32(50)
        return np.stack((x,np.sin(x*2+i).astype(np.float32),-x*np.float32(.3))),{'fixture':True}

def params(split,sid,epoch,seed):
    return tuple(data.Spatial(p,d,side,w) for p,d,side,w in ((.1,1,0,1.1),(-.2,2,1,1.4),(.7,3,0,.8)))

def starts(split,sid,epoch,seed):return tuple((epoch%3)+j*4 for j in range(11))

class CacheTests(unittest.TestCase):
    def test_exact_all11_epochs_reuse_corruption_and_safe_prune(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);original=Fixture(root/'flac');owner={'fixture':'owned'};cache=root/'cache'
            with patch.object(c,'MAX_SCENES',2),patch.object(c,'DISK_RESERVE_BYTES',0),patch.object(data,'SCENE_SAMPLES',47),patch.object(data,'SEGMENT_SAMPLES',4),patch.object(data,'SEGMENTS_PER_SCENE',11),patch.object(data,'spatial_params',params),patch.object(data,'segment_starts',starts),patch.object(data,'decode_scene',side_effect=original.decoded) as decode:
                with c.EpochCacheSession(cache,owner) as session:
                    k=c.ExactEpochTrain(original,session,4,False);k.set_epoch(4)
                    order=[21,1,0,12,5,6,7,8,9,10,11,2,3,4,13,14,15,16,17,18,19,20]
                    for ix in order:
                        i,j=divmod(ix,11);scene=original.scenes[i];mono,_=original.decoded(original.root,scene)
                        mix,stems,_=data.make_stereo(mono,params('train',scene['scene'],4,7));s=starts('train',scene['scene'],4,7)[j]
                        a,b=k[ix];self.assertEqual(a.numpy().tobytes(),mix[:,s:s+4].copy().tobytes());self.assertEqual(b.numpy().tobytes(),stems[:,:,s:s+4].copy().tobytes())
                    self.assertEqual(decode.call_count,2)
                    self.assertEqual(k.scene_cache_stats['current_bytes'],2*47*8*4)
                    reused=c.ExactEpochTrain(original,session,4,False)
                    for ix in order:reused[ix]
                    self.assertEqual(decode.call_count,2);self.assertEqual(reused.hits,22)
                    with self.assertRaises(ValueError):c.ExactEpochTrain(original,session,5,False)
                    k5=c.ExactEpochTrain(original,session,5,True);self.assertFalse((cache/'epoch-0004').exists())
                    for ix in order:
                        i,j=divmod(ix,11);scene=original.scenes[i];mono,_=original.decoded(original.root,scene)
                        mix,stems,_=data.make_stereo(mono,params('train',scene['scene'],5,7));s=starts('train',scene['scene'],5,7)[j]
                        a,b=k5[ix];self.assertEqual(a.numpy().tobytes(),mix[:,s:s+4].copy().tobytes());self.assertEqual(b.numpy().tobytes(),stems[:,:,s:s+4].copy().tobytes())
                    self.assertEqual(decode.call_count,4)
                    raw=cache/'epoch-0005'/'000000.raw'
                    with raw.open('r+b') as f:f.write(b'bad!')
                    with self.assertRaises(ValueError):k5[0]
                    with self.assertRaises(ValueError):c.ExactEpochTrain(original,session,5,False)[0]
                    unrelated=cache/'epoch-0005'/'do-not-delete.txt';unrelated.write_text('keep')
                    with self.assertRaises(ValueError):session.clear_owned_epochs()
                    self.assertTrue(unrelated.exists());unrelated.unlink();session.clear_owned_epochs()
                    self.assertFalse((cache/'epoch-0005').exists())
    def test_raw_source_change_and_ownership(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);original=Fixture(root/'flac');cache=root/'cache'
            with patch.object(c,'MAX_SCENES',2),patch.object(c,'DISK_RESERVE_BYTES',0),patch.object(data,'SCENE_SAMPLES',47),patch.object(data,'SEGMENT_SAMPLES',4),patch.object(data,'SEGMENTS_PER_SCENE',11),patch.object(data,'spatial_params',params),patch.object(data,'segment_starts',starts),patch.object(data,'decode_scene',side_effect=original.decoded):
                with c.EpochCacheSession(cache,{'fixture':'a'}) as session:
                    k=c.ExactEpochTrain(original,session,4,False);k[0]
                    p=original.root/'train'/'000000'/'speech.flac';p.write_bytes(b'changed')
                    with self.assertRaises(ValueError):k[0]
                    with self.assertRaises(ValueError):c.ExactEpochTrain(original,session,4,False)[0]
                with self.assertRaises(ValueError):
                    with c.EpochCacheSession(cache,{'fixture':'b'}):pass
if __name__=='__main__':unittest.main()
