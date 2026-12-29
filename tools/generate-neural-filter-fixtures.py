#!/usr/bin/env python3
"""Seeded, original synthetic stereo training *fixtures*, not a real-audio corpus.
Outputs mixtures with exact speech/music/effects stems. No external audio.
Dependencies: Python 3, numpy, scipy, FFmpeg built with flite.
"""
import argparse
import hashlib
import itertools
import json
import pathlib
import subprocess
import wave

import numpy as np
from scipy import signal

RATE = 48000
N = RATE * 6
T = np.arange(N) / RATE
NAMES = ("speech", "music", "engine", "footstep", "impact")
EFFECTS = frozenset(("engine", "footstep", "impact"))
SENTENCES = (
    "Take the road on the left. We will meet near the bridge.",
    "The doors are closing. Please wait for the next signal.",
    "Check the map and follow the path beyond the hill.",
)


def normalize(x, peak):
    return x * (peak / max(float(np.max(np.abs(x))), 1e-12))


def stereo(x, pan):
    p = np.clip(np.broadcast_to(pan, x.shape), -1, 1)
    return np.column_stack((x * np.sqrt((1-p)/2), x * np.sqrt((1+p)/2)))


def noise_band(rng, length, lo, hi):
    return signal.sosfilt(signal.butter(2, [lo, hi], fs=RATE,
                                       btype="bandpass", output="sos"),
                          rng.standard_normal(length))


def synth(seed):
    rng = np.random.default_rng(seed)
    # Local synthetic speech. Vary speaker and offset; no recording downloaded.
    sentence = SENTENCES[seed % len(SENTENCES)]
    voice = ("slt", "kal", "rms")[seed % 3]
    speech_raw = subprocess.check_output(["ffmpeg", "-v", "error", "-f", "lavfi",
        "-i", f"flite=text='{sentence}':voice={voice}", "-ar", str(RATE),
        "-ac", "1", "-f", "s16le", "-"])
    speech = np.zeros(N)
    offset = int(rng.uniform(0, .4) * RATE)
    words = np.frombuffer(speech_raw, dtype="<i2").astype(float)[:N-offset]
    speech[offset:offset+len(words)] = normalize(words, 1)

    # Original generated harmonic accompaniment and rhythm, not existing music.
    music = np.zeros(N)
    beat = rng.uniform(.35, .65)
    base = rng.uniform(103, 183)
    for i in range(4):
        start = i*N//4
        end = (i+1)*N//4
        x = np.arange(end-start)/RATE
        envelope = np.minimum(1, np.minimum(x/.05, (len(x)/RATE-x)/.09))
        for ratio in (1, 2**(rng.choice([3,4])/12), 2**(7/12)):
            f = base * rng.choice([1, 1.122, 1.335, 0.891]) * ratio
            music[start:end] += .065*envelope*(np.sin(2*np.pi*f*x)
                                               + .15*np.sin(2*np.pi*2*f*x))
    for when in np.arange(0, 6, beat):
        j = int(when*RATE)
        x = np.arange(min(int(.15*RATE), N-j))/RATE
        music[j:j+len(x)] += .30*np.exp(-35*x)*np.sin(2*np.pi*(75*x-40*x*x))

    # Engine: continuously varying pitch, harmonic content, and lateral movement.
    f0 = rng.uniform(34, 91)
    speed = rng.uniform(3, 10)
    phase = 2*np.pi*(f0*T+speed*T*T)
    engine = (.7+.3*np.sin(2*np.pi*rng.uniform(.35,.8)*T)) * (
        np.sin(phase)+.42*np.sin(phase*2)+.14*np.sin(phase*5))
    engine += .10*noise_band(rng,N,350,2200)

    footstep = np.zeros(N)
    for when in np.arange(.21,5.8,rng.uniform(.36,.65)):
        j = int(when*RATE)
        x = np.arange(min(int(.13*RATE),N-j))/RATE
        decay = np.minimum(1,x/.006)*np.exp(-x*rng.uniform(19,38))
        f = rng.uniform(65,160)
        footstep[j:j+len(x)] += decay*(.6*np.sin(2*np.pi*f*x)
                              + .4*normalize(noise_band(rng,len(x),180,3200),1))

    # Broadband material-like impacts, intentionally overlap the dialogue/bed.
    impact = np.zeros(N)
    for when in (1.1+rng.uniform(-.15,.15), 2.45, 4.2):
        j = int(when*RATE)
        x = np.arange(int(.24*RATE))/RATE
        f = rng.uniform(85,180)
        env = np.minimum(1,x/.002)*np.exp(-x*rng.uniform(10,25))
        impact[j:j+len(x)] += env*(.5*np.sin(2*np.pi*f*x)
             + .3*normalize(noise_band(rng,len(x),1600,18000),1))

    # Fixed seed determines all spatial positions and gains. Never normalize
    # independently after summation, which would destroy ground truth intensity.
    side = rng.choice([-1,1])
    raw = {
        "speech": stereo(speech, rng.uniform(-.8,.8)),
        "music": stereo(music, rng.uniform(-.9,.9)),
        "engine": stereo(engine, side*np.sin(2*np.pi*T/rng.uniform(5,9))),
        "footstep": stereo(footstep, -side*rng.uniform(.65,1)),
        "impact": stereo(impact, side*rng.uniform(.65,1)),
    }
    return {k: normalize(v, float(rng.uniform(.075,.38))) for k,v in raw.items()}


def combine(stems, names):
    selected = {k: stems[k] for k in names}
    mixture = sum(selected.values())
    # One common scale for the mixture and all reference sources.
    gain = min(1., .89/max(float(np.max(np.abs(mixture))), 1e-12))
    selected = {k:v*gain for k,v in selected.items()}
    zero = np.zeros((N,2))
    keep = sum((v for k,v in selected.items() if k in EFFECTS), zero)
    reject = sum((v for k,v in selected.items() if k not in EFFECTS), zero)
    return selected, keep, reject, mixture*gain


def save(path, samples):
    if not np.isfinite(samples).all() or np.max(np.abs(samples)) >= 1:
        raise ValueError(f"Invalid/clipped fixture: {path}")
    pcm = np.rint(samples*32767).astype("<i2")
    with wave.open(str(path),"wb") as f:
        f.setnchannels(2); f.setsampwidth(2); f.setframerate(RATE)
        f.writeframes(pcm.tobytes())
    return pcm


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("output",type=pathlib.Path)
    ap.add_argument("--seed",type=int,default=491)
    ap.add_argument("--sets",type=int,default=3)
    args = ap.parse_args()
    if not 1 <= args.sets <= 32:
        ap.error("--sets must be 1..32")
    args.output.mkdir(parents=True, exist_ok=True)
    by_count = {str(n):0 for n in range(1,6)}
    max_residual = 0.
    max_peak = 0.
    for i in range(args.sets):
        stems = synth(args.seed+i)
        for count in range(1,6):
            for combo in itertools.combinations(NAMES,count):
                chosen,keep,reject,mix=combine(stems,combo)
                residual=float(np.max(np.abs(mix-(keep+reject))))
                peak=float(np.max(np.abs(mix)))
                if residual>1e-12 or not np.isfinite(mix).all() or peak>=1:
                    raise AssertionError((combo,residual,peak))
                by_count[str(count)]+=1
                max_residual=max(max_residual,residual)
                max_peak=max(max_peak,peak)
                if i==0 and combo==NAMES:
                    for k,v in chosen.items():
                        save(args.output/(k+".wav"),v)
                    p=save(args.output/"mixed-five-sources.wav",mix)
                    a=save(args.output/"physical-effects-reference.wav",keep)
                    b=save(args.output/"unwanted-audio-reference.wav",reject)
                    # Readback confirms WAV framing is 48 kHz, PCM16, stereo.
                    with wave.open(str(args.output/"mixed-five-sources.wav"),"rb") as w:
                        assert (w.getnchannels(),w.getsampwidth(),w.getframerate(),w.getnframes())==(2,2,RATE,N)
                        assert np.array_equal(p,np.frombuffer(w.readframes(N),dtype="<i2").reshape(-1,2))
                    assert np.max(np.abs(p.astype(int)-a.astype(int)-b.astype(int)))<=1
    data={"sample_rate":RATE,"channels":2,"duration_seconds":6,"seeds":list(range(args.seed,args.seed+args.sets)),
          "counts_by_simultaneous_sources":by_count,"total_mixtures":sum(by_count.values()),
          "peak_mixture":max_peak,"max_float_reconstruction_error":max_residual,
          "provenance":"original procedural effects/accompaniment and FFmpeg flite speech; not neural audio generation or trained model",
          "sha256":{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(args.output.glob("*.wav"))}}
    (args.output/"summary.json").write_text(json.dumps(data,indent=2)+"\n",encoding="utf8")
    print(json.dumps(data,indent=2))


if __name__=="__main__":
    main()
