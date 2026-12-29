"""Aggregate public-only index. Deliberately refuses to export local inventory or rights."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import numpy as np

from data import ZIP, EXTRA, LIBRI, META


def summarize(manifest):
    allowed = {name: {item[1]} for name, item in (ZIP | EXTRA).items()}
    allowed.update(oculus={META}, LibriSpeech={item[0] for item in LIBRI.values()})
    groups = {}
    shards, seconds, strata, quarantine = defaultdict(list), Counter(), defaultdict(list), Counter()
    with manifest.open(encoding="utf8") as f:
        for r in map(json.loads, f):
            src, split, label = r["source"], r["split"], r["label"]
            if r["version"] not in allowed.get(src, set()) or r["distribution"] != "review required":
                raise ValueError("not a built-in public recording")
            shards[src].append(r["sha256"])
            if split == "quarantine":
                quarantine.update(r["reasons"])
                continue
            for k in ("sha256", "group", "fingerprint"):
                if groups.setdefault((k, r[k]), split) != split:
                    raise ValueError("leakage in "+k)
            seconds[label] += r["duration"]
            strata[split+"/"+src+"/"+label].append(r)
    return {
        "rows": sum(map(len, shards.values())),
        "shards": {key: dict(count=len(values), sorted_sha256_digest=hashlib.sha256(
            "".join(sorted(values)).encode()).hexdigest()) for key, values in shards.items()},
        "seconds": seconds,
        "quarantine_reasons": quarantine,
        "strata": {key: dict(count=len(rows), groups=len({r["group"] for r in rows}),
                             seconds=sum(r["duration"] for r in rows),
                             bandwidth_hz_p10_p50_p90=np.percentile(
                                 [r["bandwidth_hz"] for r in rows], [10, 50, 90]).tolist(),
                             rates=Counter(r["rate"] for r in rows)) for key, rows in strata.items()}
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("manifest", type=Path)
    print(json.dumps(summarize(parser.parse_args().manifest), sort_keys=True, indent=2))
