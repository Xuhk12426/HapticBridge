"""Small engineering fixtures: no semantic audio, model, or held-out reads."""
from dataclasses import replace
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import wave
import numpy as np

from on_demand_curriculum import Source, SourceBank, GeneratorConfig, digest
from train_source_qa import (
    AssetDecoder, FixedSourceView, full_interval_stats, window_stats,
    select_missing, initialize_db, aggregate, record_row, VerifiedNativeDecoder, read_verified_pcm,
)


class SourceQATests(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory();self.root=Path(self.t.name)
        self.cfg=GeneratorConfig(context_seconds=(.4,.4),score_seconds=(.5,.5))
        p=self.root/"fixture.wav"
        # Broadband deterministic numerical fixture, not authentic game/audio.
        pcm=np.random.default_rng(7).integers(-3000,3000,48000,dtype=np.int16)
        with wave.open(str(p),"wb") as f:
            f.setparams((1,2,48000,len(pcm),"NONE","not compressed"));f.writeframes(pcm.tobytes())
        sha=hashlib.sha256(p.read_bytes()).hexdigest()
        q=Source("one",p,"speech","train",("family",),sha,48000,48000,1,0,12000,False,
                 {"provenance":{"scope":"engineering fixture","collection":"fixture"}})
        self.rows=[q,replace(q,id="two",start=12000,end=26000),replace(q,id="three",start=26000,end=48000)]
        held=replace(q,id="held",split="dev",families=("held",),sha256="9"*64,path=self.root/"not-present.wav")
        self.bank=SourceBank([*self.rows,held],[],cache_bytes=0,max_file_bytes=2_000_000)
    def tearDown(self):self.t.cleanup()

    def test_exact_48k_native_asset_slice_matches_original_decode_every_interval(self):
        d=AssetDecoder(self.bank)
        rows=list(d.decode_group(self.rows))
        self.assertEqual(d.original_decode_calls,2)
        for r,a,meta in rows:
            expected=self.bank.decode(r)
            self.assertTrue(np.array_equal(a,expected))
            self.assertEqual(digest(a.tobytes()),digest(expected.tobytes()))
            self.assertEqual(meta["mode"],"native48k_verified_asset_slice")
            self.assertTrue(meta["verified_native48k_parity_sha256"])

    def test_identical_interval_reuse_and_no_heldout_decode(self):
        same=replace(self.rows[0],id="same")
        d=AssetDecoder(self.bank)
        a=list(d.decode_group([self.rows[0],same]))
        self.assertEqual(d.original_decode_calls,1)
        self.assertEqual(a[1][2]["mode"],"identical_verified_interval")
        self.assertTrue(np.array_equal(a[0][1],a[1][1]))
        with self.assertRaisesRegex(ValueError,"training rows"):
            list(d.decode_group([self.bank.by_id["held"]]))
        chosen=select_missing(self.bank,set(),7,2)
        self.assertEqual(sum(map(len,chosen)),2)
        self.assertTrue(all(r.split=="train" for group in chosen for r in group))
        self.assertEqual(select_missing(self.bank,set(),7,None,("music","effects")),[])

    def test_non48k_intervals_keep_crop_before_resample(self):
        p=self.root/"native16.wav"
        pcm=np.random.default_rng(8).integers(-1000,1000,16000,dtype=np.int16)
        with wave.open(str(p),"wb") as f:
            f.setparams((1,2,16000,len(pcm),"NONE","not compressed"));f.writeframes(pcm.tobytes())
        q=replace(self.rows[0],id="a16",path=p,sha256=digest(p.read_bytes()),
                  sample_rate=16000,samples=16000,start=1,end=4000)
        rows=[q,replace(q,id="b16",start=4000,end=10000),replace(q,id="c16",start=10000,end=16000)]
        bank=SourceBank(rows,[],cache_bytes=0,max_file_bytes=2_000_000)
        dec=AssetDecoder(bank)
        for r,a,meta in dec.decode_group(rows):
            self.assertEqual(meta["mode"],"direct")
            self.assertTrue(np.array_equal(a,bank.decode(r)))
        self.assertEqual(dec.original_decode_calls,3)

    def test_full_stats_and_deterministic_original_geometry(self):
        a=np.full((2,480),.1,np.float32)
        st=full_interval_stats(a,self.cfg)
        self.assertAlmostEqual(st["rms"],.1)
        self.assertAlmostEqual(st["peak"],.1)
        self.assertEqual(st["active_5ms_fraction"],1)
        r=self.rows[-1];w=self.bank.decode(r)
        first=window_stats(self.bank,r,w,17,3,self.cfg)
        second=window_stats(self.bank,r,w,17,3,self.cfg)
        self.assertEqual(first,second)
        self.assertEqual(len(first),3)
        self.assertTrue(all("error" not in x for x in first))
        self.assertTrue(all(-24<=x["source_gain_db"]<=0 for x in first))
        view=FixedSourceView(self.bank,r,w)
        with self.assertRaises(ValueError):view.decode(self.bank.by_id["held"])

    def test_fast_integer_pcm_parity_and_combo_reuse(self):
        try:import soundfile
        except ImportError:self.skipTest("optional soundfile absent")
        dec=VerifiedNativeDecoder(self.bank)
        for i,r in enumerate(self.rows):
            a,m=dec.decode(r)
            self.assertTrue(np.array_equal(a,self.bank.decode(r)))
            self.assertEqual(m["mode"],"native_first_combo_exact_parity" if i==0 else "native_verified_combo")
            self.assertEqual(m["original_ffmpeg_decode_calls"],1 if i==0 else 0)
        with self.assertRaisesRegex(ValueError,"train-only"):
            dec.decode(self.bank.by_id["held"])
        wrong=replace(self.rows[0],sha256="8"*64)
        with self.assertRaisesRegex(ValueError,"hash mismatch"):
            read_verified_pcm(wrong,2_000_000)

    def test_fast_mismatch_and_non_pcm_fallback(self):
        dec=VerifiedNativeDecoder(self.bank);r=self.rows[0]
        exact=self.bank.decode(r)
        altered=exact.copy();altered[0,0]+=.01
        with patch("train_source_qa.read_verified_pcm",return_value=(altered,("WAV","PCM_16",48000,1))):
            wave,m=dec.decode(r)
            self.assertEqual(m["mode"],"native_combo_mismatch_original_fallback")
            self.assertTrue(np.array_equal(wave,exact))
            wave,m=dec.decode(r)
            self.assertEqual(m["mode"],"native_combo_mismatch_original_fallback")
            self.assertTrue(np.array_equal(wave,exact))
        fake=replace(r,path=Path("protected-not-used.mp3"))
        with patch.object(self.bank,"decode",return_value=exact) as original, \
             patch("train_source_qa.read_verified_pcm") as fast:
            wave,m=dec.decode(fake)
            original.assert_called_once_with(fake);fast.assert_not_called()
            self.assertEqual(m["mode"],"original_non_pcm_fallback")

    def test_sqlite_resume_exact_binding_and_aggregate_coverage(self):
        path=self.root/"qa.sqlite"
        con=initialize_db(path,{"seed":1})
        con.execute("INSERT INTO results VALUES ('one','{}')");con.commit();con.close()
        con=initialize_db(path,{"seed":1})
        self.assertEqual(con.execute("SELECT COUNT(*) FROM results").fetchone()[0],1)
        con.close()
        with self.assertRaisesRegex(ValueError,"resume changed"):
            initialize_db(path,{"seed":2})
        d=AssetDecoder(self.bank)
        measured=[record_row(self.bank,r,a,m,3,2,self.cfg)
                  for r,a,m in d.decode_group(self.rows)]
        out=aggregate(self.bank,measured)
        self.assertEqual(out["all"]["eligible_source_intervals"],3)
        self.assertEqual(out["all"]["measured_intervals"],3)
        self.assertEqual(out["all"]["measured_unique_raw_assets"],1)
        self.assertEqual(out["all"]["measured_original_recordings"],1)
        self.assertEqual(out["all"]["windows_success"],6)
        self.assertEqual(sum(out["all"]["native_scored_rms_window_strata"].values()),6)
        self.assertEqual(out["cost"]["decode_calls"],2)


if __name__=="__main__":unittest.main()
