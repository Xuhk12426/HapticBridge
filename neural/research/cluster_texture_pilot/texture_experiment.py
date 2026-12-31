"""Coarse causal texture learning. No 5ms timing or stereo sensor targets."""
import argparse, json, os, pathlib, subprocess
os.environ.update(OPENBLAS_NUM_THREADS="1",OMP_NUM_THREADS="1",MKL_NUM_THREADS="1")
import numpy as np
import pyarrow.parquet as pq
import torch
from prepare_texture_subset import prepare
RATE=44100; WINDOW=11025; NS=250_000_000
BANDS=[(40,150),(150,400),(400,1000),(1000,2500),(2500,6000),(6000,12000),(12000,22051)]
SHIFTS=(-100_000_000,0,100_000_000)
def log(x): return np.log(np.maximum(x,1e-10))
def decode(path,rate):
    return np.frombuffer(subprocess.check_output(["ffmpeg","-v","error","-threads","1","-i",str(path),"-ar",str(rate),"-ac","1","-f","f32le","-"]),dtype="<f4").astype(float)
def audio_features(x):
    freq=np.fft.rfftfreq(WINDOW,1/RATE)
    power=np.abs(np.fft.rfft(x*np.hanning(WINDOW)))**2/WINDOW**2
    return np.r_[log(np.mean(x*x)),[log(np.sum(power[(freq>=lo)&(freq<hi)])) for lo,hi in BANDS]]
def sensor_target(t,a,start,end):
    # Integrate piecewise constant samples with actual timestamps, subtract
    # window-local DC/gravity. Reject incomplete support and clock gaps.
    l=np.searchsorted(t,start,side="right")-1;r=np.searchsorted(t,end,side="left")
    if l<0 or r>=len(t) or r-l<4:return np.nan
    dt=np.diff(np.r_[start,t[l+1:r],end]).astype(float)
    values=a[l:r]
    if len(dt)!=len(values) or np.max(dt)>2_000_000 or np.any(dt<0):return np.nan
    mean=np.average(values,axis=0,weights=dt)
    return log(np.average(np.sum((values-mean)**2,axis=1),weights=dt))
def collect(root,doc):
    trials=[]
    for row in doc["scenes"]:
        path=root/row["files"]["audio"]
        native=json.loads(subprocess.check_output(["ffprobe","-v","error","-select_streams","a:0","-show_entries","stream=sample_rate,channels","-of","json",str(path)]))["streams"]
        if len(native)!=1 or native[0]["channels"]!=1 or int(native[0]["sample_rate"])!=RATE:raise ValueError("unexpected native audio")
        x=decode(path,RATE)
        tab=pq.read_table(root/row["files"]["accel"],use_threads=False)
        if tab.schema.names!=["time_ns","X","Y","Z"]:raise ValueError("wrong sensor schema")
        t=tab["time_ns"].to_numpy();a=np.column_stack([tab[c].to_numpy() for c in ("X","Y","Z")])
        if t.dtype!=np.int64 or np.any(np.diff(t)<=0) or not np.isfinite(a).all() or not np.isfinite(x).all():raise ValueError("invalid recording")
        n=len(x)//WINDOW
        # At block i's start, only block i-1 was observed.
        feat=np.array([audio_features(x[i*WINDOW:(i+1)*WINDOW]) for i in range(n-1)])
        labels=np.array([[sensor_target(t,a,i*NS+s,(i+1)*NS+s) for s in SHIFTS] for i in range(1,n)])
        trials.append((row,feat,labels))
    return trials
def metric(p,y,aligned_units=True):
    valid=np.isfinite(p)&np.isfinite(y);p=p[valid];y=y[valid]
    result={"n":len(y),"corr":float(np.corrcoef(p,y)[0,1]) if len(p)>2 and np.ptp(p)>1e-12 and np.ptp(y)>1e-12 else None}
    if aligned_units:result["rmse"]=float(np.sqrt(np.mean((p-y)**2))) if len(p) else None
    return result
def main():
    p=argparse.ArgumentParser();p.add_argument("--data",type=pathlib.Path,required=True);p.add_argument("--output",type=pathlib.Path,required=True)
    p.add_argument("--renderer",type=pathlib.Path,required=True);p.add_argument("--profile",type=pathlib.Path,required=True);p.add_argument("--dotnet",required=True)
    args=p.parse_args()
    torch.set_num_threads(1);torch.set_num_interop_threads(1);torch.manual_seed(41);torch.use_deterministic_algorithms(True)
    trials=collect(args.data,prepare(args.data))
    dev=[(x,y) for row,x,y in trials if row["split"]=="development"]
    xx=np.concatenate([x[np.isfinite(y[:,1])] for x,y in dev]);yy=np.concatenate([y[np.isfinite(y[:,1]),1] for x,y in dev])
    center=xx.mean(0);scale=np.maximum(xx.std(0),1e-6);yc=yy.mean();ys=max(yy.std(),1e-6)
    tx=torch.tensor((xx-center)/scale,dtype=torch.float32);ty=torch.tensor((yy-yc)/ys,dtype=torch.float32)
    coef=np.linalg.lstsq(np.c_[np.ones(len(xx)),xx[:,0]],yy,rcond=None)[0]
    model=torch.nn.Sequential(torch.nn.Linear(tx.shape[1],16),torch.nn.Tanh(),torch.nn.Linear(16,1))
    opt=torch.optim.Adam(model.parameters(),lr=.005)
    before=[p.detach().clone() for p in model.parameters()];losses=[]
    for _ in range(100):
        opt.zero_grad();loss=(model(tx).squeeze(1)-ty).square().mean();loss.backward()
        if not all(p.grad is not None and torch.isfinite(p.grad).all() for p in model.parameters()):raise ValueError("invalid gradient")
        grad=float(sum(p.grad.square().sum() for p in model.parameters()).sqrt());opt.step();losses.append(float(loss.detach()))
    if not all(not torch.equal(a,b) for a,b in zip(before,model.parameters())):raise ValueError("unchanged parameter")
    args.output.mkdir(parents=True,exist_ok=False)
    receipt={"scope":"coarse next-window texture prediction; no exact timing, stereo, or controller ground truth",
             "torch_version":torch.__version__,"train_windows":len(xx),"loss_first":losses[0],"loss_last":losses[-1],"last_grad_norm":grad,"trials":[]}
    for row,x,labels in trials:
        if row["split"]!="holdout":continue
        with torch.no_grad():pred=model(torch.tensor((x-center)/scale,dtype=torch.float32)).squeeze(1).numpy()*ys+yc
        base=np.c_[np.ones(len(x)),x[:,0]]@coef
        # Only isolated source evidence. Linked amplitude ratio from the
        # predicted/measured-sensor energy models. Never amplified.
        gain=np.exp(np.minimum(0,.5*(pred-base)))
        raw=decode(args.data/row["files"]["audio"],48000)
        raw=raw[:len(raw)//240*240];candidate=raw.copy()
        previous=1.0
        for i,g in enumerate(gain,1):
            block=candidate[i*12000:(i+1)*12000]
            # Causal 20ms ramp avoids a new sharp block-boundary gain step.
            ramp=min(960,len(block))
            if ramp:
                block[:ramp]*=np.linspace(previous,g,ramp,endpoint=True)
                block[ramp:]*=g
            previous=g
        def render(signal,name):
            q=np.rint(signal*32768)
            if np.any(q>32767) or np.any(q<-32768):raise ValueError("PCM headroom exceeded")
            pcm=np.repeat(q.astype("<i2"),2)
            path=args.output/f"{row['key']}-{name}.pcm";path.write_bytes(pcm.tobytes())
            out=path.with_suffix(".raw")
            subprocess.run([args.dotnet,str(args.renderer),"reference",str(path),str(out),str(args.profile)],check=True,stdout=subprocess.DEVNULL)
            data=np.fromfile(out,dtype="<i2").astype(float)/32768
            if len(data)!=len(pcm):raise ValueError("renderer length mismatch")
            energy=np.array([log(np.mean(data[i*24000:(i+1)*24000]**2)) if len(data)>= (i+1)*24000 else np.nan for i in range(1,len(x)+1)])
            block_power=np.mean(data.reshape(-1,480)**2,axis=1)
            observed=None
            if name=="baseline":
                # Independent actual observation CLI resets every 100 hops;
                # proves low measured support, not exact continuous state.
                obs=path.with_suffix(".evidence")
                subprocess.run([args.dotnet,str(args.renderer),"tactile-observe",str(path),str(obs),str(args.profile)],check=True,stdout=subprocess.DEVNULL)
                evidence=np.fromfile(obs,dtype="<f8").reshape(-1,128)
                bands=evidence[:,:126].reshape(-1,18,7)
                observed=float(np.max(np.sqrt(np.sum(bands[:,:4,:2]**2,axis=2))))
                obs.unlink()
            path.unlink();out.unlink();return energy,block_power,observed
        rb,baseline_power,observed=render(raw,"baseline");rc,candidate_power,_=render(candidate,"candidate")
        entry={"family":row["family"],"trial":row["key"],"gain_min":float(gain.min()),"gain_median":float(np.median(gain)),
               "native_sample_rate_hz":RATE,"native_channels":1,
               "baseline_input_resampled_peak":float(np.max(np.abs(raw))),
               "baseline_input_resampled_rms":float(np.sqrt(np.mean(raw**2))),
               "max_observed_coarse_band_rms_reset100_hops":observed,
               "digital_baseline_active_5ms":int(np.count_nonzero(baseline_power>0)),
               "digital_baseline_active_candidate_zero_5ms":int(np.count_nonzero((baseline_power>0)&(candidate_power==0))),
               "candidate_baseline_digital_power_ratio":float(candidate_power.sum()/baseline_power.sum()) if baseline_power.sum()>0 else None,
               "metrics":[{"clock_shift_ms":s/1e6,"rms_baseline":metric(base,labels[:,j]),"model":metric(pred,labels[:,j]),
                           "renderer_baseline":metric(rb,labels[:,j],False),"renderer_candidate":metric(rc,labels[:,j],False)} for j,s in enumerate(SHIFTS)]}
        receipt["trials"].append(entry)
    # Descriptive per-material trial medians. Repeated windows within a
    # trial and three trials in one material are not independent families.
    receipt["material_summary"]={}
    for family in sorted({r["family"] for r in receipt["trials"]}):
        subset=[r for r in receipt["trials"] if r["family"]==family]
        receipt["material_summary"][family]={"trials":len(subset)}
        for j,shift in enumerate(SHIFTS):
            med={}
            for key in ("rms_baseline","model","renderer_baseline","renderer_candidate"):
                values=[r["metrics"][j][key]["corr"] for r in subset if r["metrics"][j][key]["corr"] is not None]
                med[key]=float(np.median(values)) if values else None
            receipt["material_summary"][family][str(shift/1e6)]=med
    (args.output/"receipt.json").write_text(json.dumps(receipt,indent=2,allow_nan=False))
    print(json.dumps(receipt,indent=2,allow_nan=False))
if __name__=="__main__":main()
