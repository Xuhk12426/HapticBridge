"""Original reproducible broadband cue rendered through published measured HRIRs.

Bill Gardner and Keith Martin, MIT Media Lab (1994), KEMAR HRTF database:
https://sound.media.mit.edu/resources/KEMAR.html
Compact data: symmetric ears, interaural time delay retained, 45 degrees right
is positive per FAQ Q10/Q11. Opposite positions use mirrored ear channels.
No user/game recording, proprietary decoder, music or inferred 3D position.
"""
import io
import sys
import zipfile
from pathlib import Path
import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, sosfilt, fftconvolve, resample_poly

archive, target = sys.argv[1], Path(sys.argv[2])
rate = 48000
rng = np.random.default_rng(7403)
t = np.arange(rate * 2) / rate
noise = sosfilt(butter(3, [55, 1800], fs=rate, btype="bandpass", output="sos"), rng.standard_normal(t.size))
envelope = np.zeros_like(t)
for start, duration in [(0.1, .24), (.48, .19), (.8, .35), (1.4, .28)]:
    n = int(duration * rate)
    envelope[int(start * rate):int(start * rate)+n] = np.sin(np.pi*np.arange(n)/n)**.5
cue = noise * envelope
rendered = {}
with zipfile.ZipFile(archive) as data:
    for angle in range(0,181,30):
        sr, hrir = wavfile.read(io.BytesIO(data.read(f"elev0/H0e{angle:03}a.wav")))
        assert sr == 44100 and hrir.shape == (128,2)
        hrir = resample_poly(hrir.astype(np.float64)/32768,160,147,axis=0)
        stereo = np.column_stack([fftconvolve(cue, hrir[:,ch])[:len(cue)] for ch in range(2)])
        rendered[angle] = stereo
        if angle not in (0,180):
            rendered[-angle] = stereo[:,::-1]
scale = .75/max(np.max(np.abs(x)) for x in rendered.values())
with (target/"kemar.tsv").open("w") as manifest:
    for angle, stereo in sorted(rendered.items()):
        name = f"kemar_{angle}.wav"
        wavfile.write(target/name, rate, np.rint(stereo*scale*32767).astype(np.int16))
        manifest.write(f"{name}\t{angle}\t{np.sin(np.deg2rad(angle)):.9f}\n")
