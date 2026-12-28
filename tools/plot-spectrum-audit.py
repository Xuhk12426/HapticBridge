#!/usr/bin/env python3
"""Plot digital QA CSVs (matplotlib only, not a runtime dependency)."""
import csv, pathlib, sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
root=pathlib.Path(sys.argv[1])
def read(name):
    with (root/name).open(newline="") as f: return list(csv.DictReader(f))
rows=read("frequency.csv")
colors={"v1":"#9ca3af","coarse":"#b77918","fine-legacy":"#64748b","fine":"#167b91","manual":"#8d57b3"}
fig,axes=plt.subplots(2,2,figsize=(12,8.2),layout="constrained")
for label,color in colors.items():
    r=[x for x in rows if x["kind"]=="pulse" and x["renderer"]==label and x["side"]=="right" and float(x["amplitude"])==.32]
    hz=[float(x["hz"]) for x in r]; rms=[float(x["right_rms"]) for x in r]
    axes[0,0].plot(hz,np.maximum(.1,rms),marker="o",markersize=3,label=label,color=color)
    axes[0,1].plot(hz,[float(x["dominant_hz"]) if v>1 else np.nan for x,v in zip(r,rms)],marker="o",markersize=3,label=label,color=color)
for ax in axes[0]:
    ax.set_xscale("log"); ax.set_xlabel("Audible input frequency (Hz)"); ax.axvline(20000,ls=":",color="gray"); ax.grid(alpha=.25)
axes[0,0].set_yscale("log");axes[0,0].set_ylabel("Right output RMS (PCM counts)")
axes[0,0].set_title("Repeated right-side pulses; zero plotted at 0.1")
axes[0,0].legend(fontsize=8)
axes[0,1].set_ylabel("Measured dominant digital carrier (Hz)")
axes[0,1].set_title("Carrier estimate from actual output PCM")
for hz in [3900,6200,11200,20000]:
    r=sorted([x for x in rows if x["kind"]=="pulse" and x["renderer"]=="fine" and x["side"]=="right" and float(x["hz"])==hz],key=lambda x:float(x["amplitude"]))
    axes[1,0].plot([float(x["amplitude"]) for x in r],[float(x["right_rms"]) for x in r],marker="o",label=f"{hz:,} Hz")
axes[1,0].set(xlabel="Input peak (fraction of PCM scale)",ylabel="Right digital RMS",title="New fine renderer: intensity response")
axes[1,0].legend(fontsize=8);axes[1,0].grid(alpha=.25)
mix=read("mixtures.csv")
names=["voice-like-centred","pitched-directional-bed","engine-centred","repeated-footstep","broadband-impact","UI-tone"]
width=.15;pos=np.arange(len(names))
for k,(label,color) in enumerate(colors.items()):
    values=[]
    for cue in names:
        r=next(x for x in mix if x["renderer"]==label and x["fixture"]==cue)
        values.append(np.hypot(float(r["left_rms"]),float(r["right_rms"])))
    axes[1,1].bar(pos+(k-2)*width,values,width=width,label=label,color=color)
axes[1,1].set_xticks(pos,names,rotation=30,ha="right",fontsize=8)
axes[1,1].set_ylabel("Combined output RMS (PCM counts)")
axes[1,1].set_title("Proxy effects: more output is not always better")
fig.suptitle("HapticBridge • controlled digital spectrum audit (not actuator response)",fontsize=16)
fig.savefig(root/"spectrum.png",dpi=110)
# Quantization plot; reports are different durations across routes, so
# active reports / total is only a within-route digital activity measure.
providers=read("providers.csv")
fig,ax=plt.subplots(figsize=(11,6),layout="constrained")
selected=["E","F-PRO","G-PRO","F-ULTRA","G-ULTRA","F-XL_HID","G-XL_HID","F-XL_ANDROID","G-XL_ANDROID","G-PCM-V2"]
x=np.arange(len(selected));width=.25
for j,fixture in enumerate(["bass-left","presence-right","air-right"]):
    y=[]
    for p in selected:
        r=next(r for r in providers if r["provider"]==p and r["fixture"]==fixture)
        y.append(100*int(r["active_reports"])/max(1,int(r["reports"])))
    ax.bar(x+(j-1)*width,y,width,label=fixture)
ax.set_xticks(x,selected,rotation=25,ha="right");ax.set_ylabel("Nonzero reports (%)")
ax.set_title("Production finite encoder activity • digital only; route frame lengths differ")
ax.legend();ax.grid(axis="y",alpha=.25)
fig.savefig(root/"providers.png",dpi=110)
if len(sys.argv)>2:
    from scipy.signal import stft
    pcm=pathlib.Path(sys.argv[2])
    fig,axes=plt.subplots(2,1,figsize=(10.5,6),layout="constrained",sharex=True)
    for ax,file,limit,title in [(axes[0],"air-right.input.pcm",22000,"Original 14.2 kHz right-side pulses"),
                                (axes[1],"air-right.pcm",500,"Actual synthesized right output")]:
        x=np.fromfile(pcm/file,dtype="<i2")[1::2].astype(float)/32768
        f,t,z=stft(x,fs=48000,nperseg=2048,noverlap=1792)
        power=20*np.log10(np.maximum(np.abs(z),1e-6))
        # Same dBFS color range. Axes deliberately differ: otherwise output
        # below 500 Hz is invisible on a 22 kHz scale.
        mesh=ax.pcolormesh(t,f,power,shading="auto",vmin=-100,vmax=-6,cmap="magma")
        ax.set_ylim(0,limit);ax.set_ylabel("Hz");ax.set_title(title)
    axes[1].set_xlabel("Time (s)");fig.colorbar(mesh,ax=axes,label="dBFS")
    fig.suptitle("High spectral detail downmapping • actual digital PCM")
    fig.savefig(root/"spectrogram.png",dpi=110)
# Time traces from the separate measured envelope corpus.
if (root/"envelope.csv.gz").exists():
    import gzip
    with gzip.open(root/"envelope.csv.gz","rt",newline="") as f: trace=list(csv.DictReader(f))
    with (root/"envelope-summary.csv").open("w",newline="") as output:
        writer=csv.writer(output,lineterminator="\n")
        writer.writerow(["renderer","fixture","normalized_envelope_correlation","active_output_rms","steady_500_1500_rms","onset_delta_ms","release_delta_ms","output_pan_mae"])
        for label in dict.fromkeys(r["renderer"] for r in trace):
            for fixture in dict.fromkeys(r["fixture"] for r in trace):
                rows=[r for r in trace if r["renderer"]==label and r["fixture"]==fixture]
                t=np.array([int(r["ms"]) for r in rows])
                il,ir,ol,orr=[np.array([float(r[key]) for r in rows]) for key in ["input_l_rms","input_r_rms","output_l_rms","output_r_rms"]]
                ins=np.hypot(il,ir);outs=np.hypot(ol,orr)
                active=(t>=100)&(t<1700);both=(ins>20)&(outs>20)
                corr=np.corrcoef(ir[active],orr[active])[0,1] if np.std(ir[active])>0 and np.std(orr[active])>0 else float("nan")
                ia=np.where(ins>=20)[0];oa=np.where(outs>=20)[0]
                onset=t[oa[0]]-t[ia[0]] if len(ia) and len(oa) else ""
                release=t[oa[-1]]-t[ia[-1]] if len(ia) and len(oa) else ""
                pan=np.mean(np.abs((orr[both]**2-ol[both]**2)/outs[both]**2-(ir[both]**2-il[both]**2)/ins[both]**2)) if np.any(both) else float("nan")
                writer.writerow([label,fixture,f"{corr:.4f}",f"{np.sqrt(np.mean(orr[active]**2)):.3f}",f"{np.sqrt(np.mean(orr[(t>=500)&(t<1500)]**2)):.3f}",onset,release,f"{pan:.4f}"])
    fig,axes=plt.subplots(2,2,figsize=(12,7.5),layout="constrained")
    for ax,fixture in zip(axes.flat,["bright-pulses","bright-am","bright-steady","quiet-high-with-bass"]):
        for label,color in colors.items():
            samples=[r for r in trace if r["renderer"]==label and r["fixture"]==fixture]
            tm=np.array([float(r["ms"])/1000 for r in samples])
            ax.plot(tm,[float(r["output_r_rms"]) for r in samples],color=color,label=label,alpha=.9)
        ax.set_title(fixture);ax.set_xlabel("Seconds");ax.set_ylabel("Right output RMS (PCM)")
        ax.grid(alpha=.25)
        # Overlay source envelope on a separately labelled axis, no fake
        # equal amplitude assumption across audio and haptic carrier.
        ax2=ax.twinx();ax2.plot(tm,[float(r["input_r_rms"]) for r in samples],ls=":",color="black",alpha=.65,label="input")
        ax2.set_ylabel("Right input RMS (PCM)")
    axes[0,0].legend(fontsize=8)
    fig.suptitle("Measured 5 ms input/output envelopes • high-frequency controlled cues")
    fig.savefig(root/"envelopes.png",dpi=110)
