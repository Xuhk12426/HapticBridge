"""Regression checks for CSV output of Run-SensaAudit.ps1."""
import csv
import sys
from pathlib import Path

root = Path(sys.argv[1])
with (root / "corrected-stress.csv").open() as stream:
    rows = {(r["profile"], r["signal"]): r for r in csv.DictReader(stream)
            if r["mode"] == "XL_DUAL" and r["route"] == "XL_ANDROID"}
for profile in ("F", "G"):
    for signal, bound in {"off_grid": .026, "stereo": .021, "held_chord": .040,
                          "close_7": .023, "close_18": .027, "held_pair": .028}.items():
        row = rows[profile, signal]
        if not (float(row["joint_nrmse"]) < bound and int(row["missing"]) == 0
                and int(row["writes"]) == int(row["slots"])):
            raise SystemExit(f"XL reconstruction regression {row}")
print("Both XL dual profiles passed stationary and close-pair checks.")
