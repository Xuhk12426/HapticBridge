"""Compare Python targets and actual C# features on identical signed PCM."""
from pathlib import Path
import subprocess
import sys
import tempfile
import numpy as np

root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root / 'neural'))
from mix import features

pcm = np.random.default_rng(73).integers(-32768, 32768, size=(240*160, 2), dtype='<i2')
pcm[:2400] = 0
pcm[4800:7200, 0] = pcm[4800:7200, 1]
pcm[7200:9600, 0] = -pcm[7200:9600, 1]
pcm[9600:12000, 0] = 0
pcm[12000:14400] = 0
with tempfile.TemporaryDirectory() as out:
    src, dest = Path(out)/'scene.raw', Path(out)/'features.raw'
    pcm.tofile(src)
    subprocess.run(['dotnet', 'build', '-m:1', '-c', 'Release', root/'tests/NeuralLab'], check=True)
    subprocess.run(['dotnet', root/'tests/NeuralLab/bin/Release/net10.0/NeuralLab.dll',
                    'features', src, dest], check=True)
    expected = features(pcm.astype(float)/32768)
    actual = np.fromfile(dest, '<f4').reshape(-1,42)
    np.testing.assert_allclose(actual, expected, atol=1e-6, rtol=1e-6)
    print('ABI parity', actual.shape, 'maximum absolute error', abs(actual-expected).max())
