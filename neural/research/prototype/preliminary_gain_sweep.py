"""Reproduction of the private 240-step checkpoint's read-only dev FX gain sweep.

Requires the exact authorized local preliminary manifest, checkpoint and
sanitized prior dev report; no downloading, training, test decode or audio
output. It reports only numerical diagnostics. Set OMP/MKL/OPENBLAS threads
to 1 when running alongside CPU-sensitive research.
"""
import argparse
import pathlib, sys, json, hashlib, io, statistics, time
import numpy as np
import torch


def run(args):
    sys.path.insert(0, str(args.prototype_dir.resolve()))
    from train_preliminary import validate_manifest, decode, mixture, tensors, make_model, rms, CONTEXT, SCORE, ROLES
    from causal_separator import full_sequence

    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    t0 = time.perf_counter()
    manifest = args.manifest.read_bytes()
    mh = hashlib.sha256(manifest).hexdigest()
    assert mh == "2a5e4ab9c96d6bf6435a7a27b81e44062781c051b23a90c77ca1bbb890d1dfad"
    cp = args.checkpoint.read_bytes()
    ch = hashlib.sha256(cp).hexdigest()
    assert ch == "824313ca1c93e3228b47ddcc7b501cf9916dc82aeba0f72d5d183242d96c4218"
    state = torch.load(io.BytesIO(cp), map_location="cpu", weights_only=True)
    assert state["manifest_sha256"] == mh and state["steps"] == 240
    model = make_model(state["kind"], 16)
    model.load_state_dict(state["model"])
    model.eval()
    # The manifest's structure is checked, but only these 12 val FX rows are decoded.
    rows = validate_manifest(manifest)[("val", "fx")]
    bank = {("val", "fx"): [(r, decode(args.root, r)[0]) for r in rows]}
    expected = [r for r in json.loads(args.prior_dev_rows.read_text()) if r["role"] == "fx"]
    assert len(expected) == len(rows) == 12
    levels = (-12, -6, 0, 6, 12)
    out = []
    with torch.no_grad():
        for n, ref in enumerate(expected):
            ex = mixture(bank, "val", "isolated", 2 + 3*n, 17021, False, channel_mode="matched_mono")
            x, y = tensors([ex])
            source = ex[2]["sources"][0]["source"]
            assert source == ref["source"]
            src_rms = rms(x[0, ..., CONTEXT:CONTEXT+SCORE].numpy())
            assert abs(src_rms-ref["source_rms"]) < 1e-8
            cases = {}
            for db in levels:
                scale = 10**(db/20)
                xx, yy = x*scale, y*scale
                peak = float(xx.abs().max())
                if peak > .95:
                    cases[db] = {"valid":False, "peak":peak}
                    continue
                pp = full_sequence(model, xx)[0, ..., CONTEXT:CONTEXT+SCORE].numpy()
                target = yy[0, 2, ..., CONTEXT:CONTEXT+SCORE].numpy()
                opp = rms(target)
                ratios = [rms(p)/max(opp, 1e-12) for p in pp]
                dominant = ROLES[int(np.argmax(ratios))]
                rel = rms(pp[2]-target)/max(opp, 1e-12)
                def env(v):
                    return np.sqrt(np.mean(v.reshape(2,-1,960).astype(np.float64)**2, axis=(0,2)))
                clean, cand = env(target), env(pp[2])
                active = clean >= 10**(-70/20)
                strict = int(np.sum(np.abs(cand[active]-clean[active]) <= .1*clean[active]))
                cases[db] = {"valid":True, "peak":peak, "rms":opp, "ratio":ratios[2], "dominant":dominant,
                             "relative_wave_error":rel, "strict":strict, "eligible":int(active.sum())}
                if db == 0:
                    assert abs(ratios[2]-ref["desired_ratio"]) < 1e-6
            out.append({"source":source,"category":ref.get("category"),"baseline_rms":src_rms,"cases":cases})
    per_gain=[]
    common=[row for row in out if all(row["cases"][db]["valid"] for db in levels)]
    paired=[]
    for db in levels:
        valid=[row["cases"][db] for row in out if row["cases"][db]["valid"]]
        per_gain.append({"gain_db":db,"valid":len(valid),"fx_dominant":sum(v["dominant"]=="fx" for v in valid),
          "median_fx_ratio":statistics.median(v["ratio"] for v in valid),"strict":sum(v["strict"] for v in valid),
          "eligible":sum(v["eligible"] for v in valid),"median_relative_wave_error":statistics.median(v["relative_wave_error"] for v in valid)})
        paired.append({"gain_db":db,"fx_dominant":sum(r["cases"][db]["dominant"]=="fx" for r in common),
          "median_fx_ratio":statistics.median(r["cases"][db]["ratio"] for r in common)})
    diff=[r["cases"][12]["ratio"]-r["cases"][-12]["ratio"] for r in common]
    print(json.dumps({"checkpoint":ch,"manifest":mh,"dev_fx_only":True,"examples":out,"per_gain":per_gain,
       "paired_all_valid":{"count":len(common),"levels":paired,"median_delta_plus12_minus12":statistics.median(diff),
       "improved":sum(d>0 for d in diff)},"elapsed_seconds":time.perf_counter()-t0,
       "torch_threads":torch.get_num_threads()},indent=2,allow_nan=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for path in ("root", "manifest", "checkpoint", "prior-dev-rows", "prototype-dir"):
        parser.add_argument("--"+path, type=pathlib.Path, required=True)
    run(parser.parse_args())
