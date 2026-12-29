"""Select the speech spatial diagnostic once, by license and metadata only."""
import concurrent.futures
import gzip
import json
from pathlib import Path
import sys

from data import audit, write_manifest
from established_acquire import candidates, fetch
from local_guard import atomic, digest, Guard

E = Path(__file__).parent / 'evidence'
ROLES = ('dialogue', 'physical')


def sources(root):
    root.mkdir(exist_ok=True, parents=True)
    guard = Guard(root)
    dev = []
    for name in ('fsd50k', 'fsd-speech'):
        dev.extend(json.load(gzip.open(E/f'source-conditioned/{name}-acquisition.json.gz'))['rows'])
    prior = list(dev)
    for name in ('unseen', 'unseen2'):
        with gzip.open(E/f'interference/{name}-manifest.jsonl.gz') as f:
            prior.extend(map(json.loads, f))
    old = list(prior)
    with gzip.open(E/'teacher/corpus.jsonl.gz') as f:
        old.extend(map(json.loads, f))
    for name in ('mls', 'musan'):
        old.extend(json.load(gzip.open(E/f'source-conditioned/{name}-acquisition.json.gz'))['rows'])
    identities = {k: {r[k] for r in old if r.get(k)} for k in ('sha256','fingerprint','sketch')}
    allowed = {r['dataset_id']: r for r in dev if r['eligible'] and not r['reasons']
               and r['split'] == 'train' and not r.get('ambiguous_isolated')}
    selected = []
    groups = {r['group'] for r in prior}
    ids = {r['dataset_id'] for r in prior}
    for role in ROLES:
        train = candidates(root, 5000, role)
        pool = [r for r in train if r['id'] in allowed and allowed[r['id']]['label'] == role]
        selected.extend(pool[:96])
        count = 0
        for r in reversed(candidates(root, 5000, role, ids, 'eval', groups)):
            if r['group'] in groups:
                continue
            groups.add(r['group'])
            selected.append(r)
            count += 1
            if count == 32:
                break
    guard.reserve(len(selected)*3_000_000)
    atomic(root/'plan.json', selected)

    def acquire(r):
        try:
            row = fetch(root, r)
        except Exception as exc:
            print(r['id'], type(exc).__name__, flush=True)
            return None
        if r['split'] == 'train' and digest(row['path']) != allowed[r['id']]['sha256']:
            raise ValueError('training source changed')
        return row

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as workers:
        fetched = list(filter(None, workers.map(acquire, selected)))
    rows = list(audit(fetched, guard))
    for r in rows:
        if r['split'] == 'validation' and any(r[k] in values for k, values in identities.items()):
            r['split'] = 'quarantine'
            r['reasons'].append('prior corpus match')
    write_manifest(root, rows)
    print('planned', len(selected), 'fetched', len(rows), 'eligible', sum(not r['reasons'] for r in rows))


if __name__ == '__main__':
    sources(Path(sys.argv[1]).resolve())
