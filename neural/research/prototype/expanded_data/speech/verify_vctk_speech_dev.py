"""Independent no-model source audit of official VCTK selected member data."""
import json,hashlib,binascii,sys
from pathlib import Path
from collections import defaultdict,Counter
R=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else Path(__file__).resolve().parent
plan=json.load(open(R/'vctk_speech_dev_plan.json'));index=json.load(open(R/'vctk_speech_dev_index.json'));rows=index['records']
wanted={r['member']:r for r in plan['rows']};seen=set();pcm=set();g=defaultdict(set)
old_pcm={r['qa']['pcm_s32le_sha256'] for n in ['libri_speech_index.corrected.json','dnr_speech_index.final.json'] for r in json.load(open(R/n))['records']}
for r in rows:
    assert r['split']=='dev' and r['role']=='speech'
    pr=r['provenance'];member=pr['publisher_member'];q=wanted[member];assert member not in seen;seen.add(member)
    raw=Path(r['path']).read_bytes();assert len(raw)==q['publisher_member_bytes'] and hashlib.sha256(raw).hexdigest()==r['sha256'] and f'{binascii.crc32(raw):08x}'==q['crc32']
    ph=r['qa']['pcm_s32le_sha256'];assert ph not in pcm|old_pcm;pcm.add(ph)
    a,b=r['families'];g[a].add(b);g[b].add(a)
assert len(seen)+len(index['rejects'])==len(wanted)
visited=set();comp=[];speaker_counts=[]
for n in g:
    if n in visited:continue
    stack=[n];nodes=set()
    while stack:
        x=stack.pop()
        if x in nodes:continue
        nodes.add(x);stack.extend(g[x]-nodes)
    visited|=nodes
    comp.append(sum(r['family'] in nodes for r in rows));speaker_counts.append(sum(x.startswith('vctk-speaker:') for x in nodes))
assert sorted(comp,reverse=True)==index['independent_components']
report={'verified_raw_objects':len(seen),'raw_bytes':sum(Path(r['path']).stat().st_size for r in rows),'distinct_pcm_hashes':len(pcm),'cross_previous_pcm_duplicates':0,'speaker_families':len({r['family'] for r in rows}),'independent_components':len(comp),'component_record_counts':sorted(comp,reverse=True),'component_speaker_counts':sorted(speaker_counts,reverse=True),'duration_seconds':sum(r['samples']/r['sample_rate'] for r in rows),'minimum_independent_components_30_pass':len(comp)>=30,'gender_counts':dict(Counter(r['provenance']['speaker_metadata'][1] for r in rows)),'scope':'independent integrity / lineage check only; no model evaluation, no representative DnR claim'}
print(json.dumps(report,indent=2))
