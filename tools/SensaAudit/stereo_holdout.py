"""Generate held-out stationary stereo fixtures for AuditStress.java."""
import math
import random
import struct
import sys
import wave
from pathlib import Path

out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=False)
rng = random.Random(260198)
for n in range(48):
    voices = [(rng.uniform(35, 395), rng.uniform(.06, .86), rng.random()*math.tau)
              for _ in range(2)]
    with wave.open(str(out / f"blind{n:02}.wav"), "wb") as wav:
        wav.setparams((2, 2, 4000, 0, "NONE", ""))
        wav.writeframes(b"".join(struct.pack("<h", round(32767*a*math.sin(math.tau*f*i/4000+p)))
                                 for i in range(4800) for f, a, p in voices))
