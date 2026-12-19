"""Generate deterministic, previously unseen stereo audit inputs using the standard library."""
import array
import json
import math
from pathlib import Path
import random
import sys
import wave

ROOT = Path(__file__).resolve().parent
RATE, SAMPLES = 4000, 4800
NAMES = ("tone_137", "off_grid", "close_7", "close_18", "wide", "fast_chirp",
         "steps", "am_mod", "ramp", "isolated", "repeated", "weak_hits",
         "broadband", "mixed", "stereo", "silence", "near_silence", "switching",
         "held_pair", "held_chord", "held_noise", "held_pulses", "held_burst", "held_stereo")

def sample(name, i, noise):
    t = i / RATE
    phase = 2 * math.pi
    tone = lambda hz, a=1, p=0: a * math.sin(phase * hz * t + p)
    if name == "tone_137": return tone(137, .65, .31), 0
    if name == "off_grid": return tone(287.3, .37, 1.1), tone(83.6, .21, .6)
    if name == "close_7": return tone(173.2, .36) + tone(180.2, .26, .8), 0
    if name == "close_18": return tone(192.6, .38) + tone(210.6, .28, .3), 0
    if name == "wide": return tone(62.3, .38) + tone(343.8, .29, .4), 0
    if name == "fast_chirp":
        u = t % .12
        return .62 * math.sin(phase * (55*u + 2700*u*u/2)), 0
    if name == "steps": return tone((91, 327, 146, 266)[int(t/.075) % 4], .6), 0
    if name == "am_mod": return tone(185.4, .35 * (1 + .85*math.sin(phase*13.7*t))), 0
    if name == "ramp": return tone(242.1, .85*t/1.2), 0
    if name == "isolated": return (1 if i == 1917 else 0), 0
    if name == "repeated": return (0.8 if i % 173 == 19 else 0), 0
    if name == "weak_hits": return (0.04 if i % 137 == 23 else 0), 0
    if name == "broadband": return noise.uniform(-.48, .48), noise.uniform(-.31, .31)
    if name == "mixed":
        hit = .26 if i % 401 == 30 else 0
        return tone(105, .24) + tone(277, .17) + hit, tone(193, .23, .8)
    if name == "stereo": return tone(119.7, .54), tone(311.2, .23, .5)
    if name == "silence": return 0, 0
    if name == "near_silence": return tone(175, .0005), 0
    if name == "switching":
        part = int(t/.055) % 4
        if part == 0: return tone(96, .6), 0
        if part == 1: return 0, tone(296, .45)
        if part == 2: return (0.9 if i % 79 == 0 else 0), 0
        return 0, 0
    if name == "held_pair": return tone(148.4, .31, .7) + tone(163.8, .27, 1.6), 0
    if name == "held_chord": return tone(74.2, .21) + tone(229.7, .18, .9), tone(310.4, .33)
    if name == "held_noise":
        return .22 * noise.uniform(-1, 1) + tone(116, .15), .13 * noise.uniform(-1, 1)
    if name == "held_pulses":
        return (.12 if i % 109 == 37 else 0), (.07 if i % 157 == 11 else 0)
    if name == "held_burst":
        gate = 1 if i % 337 < 24 else 0
        return gate * noise.uniform(-.3, .3), gate * tone(247, .19)
    if name == "held_stereo": return tone(201.3, .15 + .1*math.sin(2*math.pi*8*t)), tone(204.7, .23, .2)
    raise ValueError(name)

def write_wav(path, rate, values):
    pcm = array.array("h", values)
    if sys.byteorder != "little": pcm.byteswap()
    with wave.open(str(path), "wb") as out:
        out.setnchannels(2)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(pcm.tobytes())

def main():
    base = (Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "fixtures")
    for name in ("4khz", "48khz"): (base / name).mkdir(parents=True, exist_ok=True)
    for name in NAMES:
        rng = random.Random(8017)
        pcm = []
        for i in range(SAMPLES):
            pcm.extend(max(-32768, min(32767, round(v*32767))) for v in sample(name, i, rng))
        write_wav(base / "4khz" / (name + ".wav"), RATE, pcm)
        # Linear interpolation provides a common 48 kHz input for the official desktop converter.
        up = []
        for i in range(SAMPLES):
            for j in range(12):
                for side in range(2):
                    a, b = pcm[2*i+side], pcm[2*min(i+1, SAMPLES-1)+side]
                    up.append(round(a + (b-a)*j/12))
        write_wav(base / "48khz" / (name + ".wav"), 48000, up)
    (base / "README.json").write_text(json.dumps({"seed": 8017, "duration_s": 1.2,
        "input": "4 kHz stereo signed PCM16; 48 kHz files linearly interpolated from these samples",
        "signals": NAMES}, indent=2), encoding="utf-8")

if __name__ == "__main__": main()
