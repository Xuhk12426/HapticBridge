#!/usr/bin/env python3
"""Independent labeled diagnostic stems. Original procedural material and
local TTS only; no downloaded music, game samples, or model weights."""
import pathlib, sys, subprocess, wave
import numpy as np
from scipy import signal
root=pathlib.Path(sys.argv[1]); root.mkdir(parents=True,exist_ok=True)
rate=48000; duration=6; n=rate*duration
t=np.arange(n)/rate
rng=np.random.default_rng(284601)
def stereo(mono, pan=0):
    pan=np.broadcast_to(pan,mono.shape)
    return np.stack([mono*np.sqrt((1-pan)/2),mono*np.sqrt((1+pan)/2)],axis=1)
def save(name,data):
    if np.max(np.abs(data))>=1: raise ValueError("fixture clipping")
    with wave.open(str(root/(name+".wav")),"wb") as w:
        w.setnchannels(2);w.setsampwidth(2);w.setframerate(rate)
        w.writeframes(np.round(data*32767).astype("<i2").tobytes())
def normalized(x,peak):
    return x*peak/max(1e-12,np.max(np.abs(x)))
# Original sentence synthesized offline with a traditional TTS synthesizer.
# Deliberately not a claim of natural recorded speech.
raw=subprocess.check_output(["ffmpeg","-v","error","-f","lavfi","-i",
    "flite=text='Check the road ahead. The signal is clear. Stay near the gate.':voice=slt",
    "-ar",str(rate),"-ac","1","-f","s16le","-"])
speech=np.zeros(n); words=np.frombuffer(raw,dtype="<i2").astype(float)
speech[:min(n,len(words))]=normalized(words[:n],.26)
# Original, deterministic short accompaniment: chord pads and syncopated
# percussion with unrelated frequencies. It is synthesized, not a commercial song.
music=np.zeros(n)
for i,notes in enumerate([(146.83,220,293.66),(164.81,246.94,329.63),(130.81,196,261.63),(155.56,233.08,311.13)]):
    start=int(i*1.5*rate); end=min(n,start+int(1.5*rate))
    x=np.arange(end-start)/rate
    env=np.minimum(1,np.minimum(x/.06,(1.5-x)/.12))
    for freq in notes: music[start:end]+=.018*env*(np.sin(2*np.pi*freq*x)+.22*np.sin(2*np.pi*freq*2*x))
    for beat in [0,.49,.97]:
        j=start+int(beat*rate); length=min(int(.14*rate),n-j)
        if length>0:
            y=np.arange(length)/rate
            music[j:j+length]+=.08*np.exp(-y*38)*np.sin(2*np.pi*(68*y-14*y*y))
music=normalized(music,.21)
engine=.12*(.85+.15*np.sin(2*np.pi*.7*t))*np.sin(2*np.pi*(64*t+5*t*t))+.055*np.sin(2*np.pi*(128*t+10*t*t))
engine=stereo(engine,np.sin(2*np.pi*t/7))
# Partially overlapping directional impacts: broadband filtered noise plus
# low body and high transient envelope, with no clipping.
hit=np.zeros(n)
for when in [1.6,3.2,4.4]:
    start=int(when*rate);length=int(.22*rate);x=np.arange(length)/rate
    noise=signal.sosfilt(signal.butter(3,[2400,17000],btype="bandpass",fs=rate,output="sos"),rng.normal(size=length))
    event=(.18*np.sin(2*np.pi*112*x)+.12*normalized(noise,1))*np.minimum(1,x/.003)*np.exp(-x/.047)
    hit[start:start+length]+=event
stems={"speech":stereo(speech),"music":stereo(music,.45),"engine":engine,"impact":stereo(hit,1)}
for name,stem in stems.items(): save(name,stem)
save("bed",stems["speech"]+stems["music"]+stems["engine"])
save("mix",sum(stems.values()))
