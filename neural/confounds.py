"""Falsify pilot class separation with a bandwidth-only baseline on development data."""
import argparse
from collections import defaultdict
import json
from pathlib import Path

from data_report import summarize


def audit(root):
    path = root/'manifest.jsonl'
    summarize(path)  # public manifest, partition and provenance guards
    counts = defaultdict(lambda:dict(n=0,predicted_dialogue=0,correct=0))
    with path.open(encoding='utf8') as f:
        for row in map(json.loads,f):
            if row['split'] not in ('train','validation') or row['eligible'] is not True:
                continue
            label = row['label']
            # The 8 kHz digit corpus has no energy above 4 kHz. Do not use
            # sample rate itself. Count physical events lost by this shortcut.
            if label not in ('dialogue','effect','environment'):
                continue
            prediction = row['bandwidth_hz']<=4000
            item = counts[row['split']+'/'+label]
            item['n'] += 1
            item['predicted_dialogue'] += int(prediction)
            item['correct'] += int(prediction==(label=='dialogue'))
    return dict(rule='estimated support <=4000 Hz predicts dialogue',strata=counts)


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('root',type=Path)
    print(json.dumps(audit(p.parse_args().root),sort_keys=True,indent=2))
