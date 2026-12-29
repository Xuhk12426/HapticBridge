"""Independent format and source-name review on deterministic public strata."""
import json
from pathlib import Path
import re
import subprocess
import sys

from data_report import summarize


def check(root):
    manifest = root/"manifest.jsonl"
    summarize(manifest)  # Refuse private data. Do not invoke external decoders on it.
    audit = json.loads((root/"audit.json").read_text())
    rows = {r["sha256"]: r for r in map(json.loads, manifest.read_text().splitlines())
            if r["split"] in ("train", "validation")}
    report = {}
    for stratum, samples in audit["review"].items():
        split, source, label = stratum.split("/")
        if split not in ("train", "validation"):
            continue
        mismatches, names = [], []
        for sha in samples:
            row = rows[sha]
            path = Path(row["path"])
            stream = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-of", "json",
                          "-show_streams", "-select_streams", "a:0", str(path)], timeout=10))["streams"][0]
            if int(stream["sample_rate"]) != row["rate"] or stream["channels"] != row["channels"]:
                mismatches.append(sha)
            # Flag name conflicts for independent human review, never relabel automatically.
            if label == "effect" and re.search("music|voice|ambience|song|vocal|speech", path.name, re.I):
                mismatches.append(sha)
            if source == "digits" and not re.fullmatch(r"[0-9]_[a-z]+_[0-9]+.wav", path.name):
                mismatches.append(sha)
            names.append(path.name)
        report[stratum] = dict(samples=names, flags=mismatches)
    print(json.dumps(report, indent=2, sort_keys=True))
    return int(any(item["flags"] for item in report.values()))


if __name__ == "__main__":
    sys.exit(check(Path(sys.argv[1])))
