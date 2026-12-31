#!/usr/bin/env python3
"""Controlled in-memory signal/decoder fixtures only; no actual media or model."""
import hashlib, importlib.util, io, pathlib, unittest, wave
import numpy as np
SCRIPT=pathlib.Path(__file__).with_name("asset-relevance-private-feed.py")
spec=importlib.util.spec_from_file_location("feed",SCRIPT);f=importlib.util.module_from_spec(spec);spec.loader.exec_module(f)
class Tests(unittest.TestCase):
    def test_native_decode_and_semantic_shape(self):
        for rate in (8000,16000,22050,44100,48000,96000,192000):
            for ch in (1,2):
                n=rate//10; pulse=np.zeros((n,ch),dtype="<i2");pulse[n//4,0]=12345
                if ch==2:pulse[n//4,1]=-12345
                mem=io.BytesIO()
                with wave.open(mem,"wb") as w:
                    w.setparams((ch,2,rate,n,"NONE",""));w.writeframes(pulse.tobytes())
                raw=f.ffmpeg(mem.getvalue(),"-map","0:a:0","-fs",str(128*1024*1024),"-f","f32le","-acodec","pcm_f32le")
                actual=np.frombuffer(raw,dtype="<f4").reshape(-1,ch)
                self.assertEqual(actual.shape,(n,ch));self.assertTrue(np.array_equal(actual,pulse.astype(np.float32)/32768))
                m=f.measures(actual,rate)
                self.assertEqual(m["nativeSpectrumBandEdgesHz"][-1],max(16001,rate//2+1))
                self.assertAlmostEqual(sum(m["nativeSpectrumBandPowerFractions"]),1,places=5)
                for edge,power in zip(m["nativeSpectrumBandEdgesHz"],m["nativeSpectrumBandPowerFractions"]):
                    if edge>rate/2:self.assertEqual(power,0)
                sem=f.semantic(actual,rate)
                self.assertEqual(hashlib.sha256(sem).digest(),hashlib.sha256(f.semantic(actual,rate)).digest())
                with wave.open(io.BytesIO(sem),"rb") as w:
                    self.assertEqual((w.getframerate(),w.getnchannels(),w.getsampwidth(),w.getnframes()),(16000,1,2,n*16000//rate))
                    # Opposed stereo must not cancel an actual source.
                    self.assertTrue(np.any(np.frombuffer(w.readframes(w.getnframes()),dtype="<i2")!=0))
    def test_bounds(self):
        with self.assertRaises(ValueError):f.semantic(np.zeros((1,1),dtype=np.float32),192000)
        with self.assertRaises(ValueError):f.semantic(np.zeros((480001,1),dtype=np.float32),16000)
if __name__=="__main__":unittest.main()
