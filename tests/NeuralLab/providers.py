"""Inspect digital E/F/G packets for a NeuralLab output directory using JDK 17."""
from pathlib import Path
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[2]
sources = sorted(p for p in (root / 'mobile/hypersense/src').rglob('*.java')
                 if p.name not in {'SensaHdOutput.java', 'HyperSenseOutput.java'})
sources.append(root / 'mobile/tests/SpatialProviderAudit.java')
with tempfile.TemporaryDirectory() as out:
    subprocess.run(['javac', '--release', '8', '-encoding', 'UTF-8', '-d', out, *sources], check=True)
    command = ['java', '-cp', out, 'dev.kishilab.diagnostics.SpatialProviderAudit']
    if sys.argv[1:]==['--pairs']:
        subprocess.run(command+['--pairs'], check=True)
    else:
        subprocess.run(command+['--neural', sys.argv[1]], check=True)
