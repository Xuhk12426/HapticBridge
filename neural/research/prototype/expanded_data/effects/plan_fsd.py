#!/usr/bin/env python3
"""Create deterministic supplementary effect candidate pool from official metadata only."""
import collections,csv,hashlib,io,json,pathlib,re,tarfile
ROOT=pathlib.Path(__file__).resolve().parent; M=ROOT/'meta'; BANK=ROOT/'bank'/'fsd'
BASE=ROOT.parent; HFREV='ccf1acaff12f3f4a4c10052dddafbb6d22152c9b'
OFFREV='24b089134ed926a364e4d165c47938cc76afbbd1'
assert hashlib.sha256((M/'fsd-dev.json').read_bytes()).hexdigest()=='b31a2eb130aea6d545d4b48511b24dfd0120420567a8d1066c52d54968bb3735'
assert hashlib.sha256((M/'fsd-eval.json').read_bytes()).hexdigest()=='ced921d00c4f7ace86b92c259689a1a40a8452808e93235021165ad2d8b77e6c'
md={**json.load(open(M/'fsd-dev.json')),**json.load(open(M/'fsd-eval.json'))}
labels=collections.defaultdict(set)
for split in ('dev','eval'):
 for r in csv.DictReader(open(M/f'collection_{split}.csv')):labels[r['fname']].update(r['labels'].split(','))
# Strict explicit nonmusic physical categories. All labels must belong to this list;
# generic classes are only accepted in combination with at least one specific category.
groups={
'footstep_movement':'Walk_and_footsteps Run Clip-clop Skateboard Rustling_leaves',
'impact_material':'Boom Burst_and_pop Chink_and_clink Chop Chopping_(food) Clunk Coin_(dropping) Crack Crackle Crumpling_and_crinkling Crushing Cutlery_and_silverware Dishes_and_pots_and_pans Glass Hammer Knock Packing_tape_and_duct_tape Rattle Shatter Slam Snap Splinter Tap Tearing Thump_and_thud Thunk Wood',
'mechanical_controls':'Bicycle Camera Cash_register Clock Computer_keyboard Cupboard_open_or_close Door Drawer_open_or_close Gears Keys_jangling Microwave_oven Power_windows_and_electric_windows Printer Pulleys Ratchet_and_pawl Scissors Sew ing_machine Sliding_door Squeak Squish Typewriter Typing Velcro_and_hook_and_loop_fastener Writing Zipper_(clothing)',
'engine_transport':'Accelerating_and_revving_and_vroom Aircraft Aircraft_engine Boat_and_Water_vehicle Bus Car Car_passing_by Engine Engine_starting Fixed-wing_aircraft_and_airplane Helicopter Idling Light_engine_(high_frequency) Medium_engine_(mid_frequency) Motor_vehicle_(road) Motorcycle Race_car_and_auto_racing Rail_transport Sailboat_and_sailing_ship Ship Skidding Subway_and_metro_and_underground Tire_squeal Traffic_noise_and_roadway_noise Train Truck Vehicle',
'tools_appliance':'Air_conditioning Blender Chainsaw Drill Electric_shaver_and_electric_razor Electric_toothbrush Filing_(rasp) Hair_dryer Jackhammer Lawn_mower Mechanical_fan Power_tool Sanding Sawing Sewing_machine Toothbrush Vacuum_cleaner',
'water_environment':'Bathtub_(filling_or_washing) Boiling Drip Fill_(with_liquid) Fire Frying_(food) Gurgling Hiss Howl_(wind) Liquid Ocean Pour Rain Rain_on_surface Raindrop Sink_(filling_or_washing) Slosh Splash_and_splatter Spray Steam Stir Stream Thunder Thunderstorm Toilet_flush Trickle_and_dribble Water Water_tap_and_faucet Waterfall Waves_and_surf Wildfire Wind Wind_noise_(microphone)',
'explosive_transient':'Explosion Firecracker Fireworks',
'movement_air':'Whoosh_and_swoosh_and_swish',
}
group_of={lab:g for g,v in groups.items() for lab in v.split() if lab not in {'Sew','ing_machine'}}
generic=set('Mechanisms Tools Natural_sounds Domestic_sounds_and_home_sounds'.split())
badtext=re.compile(r'\b(?:music(?:al)?|song|sing(?:ing|er)?|soundtrack|instrument(?:al)?|orchestra|guitar|piano|drum(?:s|kit)?|percussion|symphony|melody|harmon(?:y|ic)|rhythm|beat(?:s)?|chord|tonal|vocal(?:s)?|speech|voice(?:s)?|conversation|spoken|talk(?:ing)?|dialog(?:ue)?|narration|radio|television|tv|youtube|spotify|movie|film|cinema|copyright|ripp?ed|sampled|soundfont|remix|midi|daw|game[- ]?rip)\b',re.I)
# DnR exact annotation metadata: global heldout uploader embargo, never touch frozen official
# test/validation sounds for supplemental train or tune on their audio.
tar=BASE/'handoff-input/dnr-frozen-metadata/netflix-metadata.tar.gz'
assert hashlib.sha256(tar.read_bytes()).hexdigest()=='777202b3c9d12e610c6f0c6567dbf1a0af5e81c7f02f7ccb4d6f8d390cd4fe05'
dnr_ids=collections.defaultdict(set); dnr_events={}
with tarfile.open(tar) as t:
 for m in t:
  p=m.name.split('/')
  if len(p)==5 and p[:2]==['multi','manifest'] and p[4] in ('sfx_fg.csv','sfx_bg.csv'):
   for r in csv.DictReader(io.TextIOWrapper(t.extractfile(m),encoding='utf-8')):
    if '/effects-fsd50k/' not in r['file']:raise ValueError('Unexpected FX corpus')
    dnr_ids[p[2]].add(pathlib.PurePosixPath(r['file']).stem)
def uploader(i):
 return 'fsd-uploader:'+md[i]['uploader'].strip().casefold()
dnr_families={s:{uploader(i) for i in ids if i in md and md[i].get('uploader')} for s,ids in dnr_ids.items()}
# Old manifest records, even nonactive or previously exposed, are conservatively reserved by exact source ID.
old_ids=set(); old_families=collections.defaultdict(set)
for p in (BASE/'handoff-input/old-bank').rglob('manifest*.json'):
 x=json.load(open(p))
 for r in x.get('sources',[]):
  if r['role']!='fx':continue
  pv=r.get('provenance',{}); pv=json.loads(pv) if isinstance(pv,str) else pv
  if 'fsd_clip_id' in pv:old_ids.add(str(pv['fsd_clip_id']))
  if 'original_freesound_id' in pv:old_ids.add(str(pv['original_freesound_id']))
  old_families[r['split']].add(r['family'].casefold())
prior=json.load(open(BASE/'HapticBridge/neural/research/DATA_EXPANSION_20270101_RECEIPT.json'))
for k,split in (('train','train'),('sealed','val')):
 for r in prior['esc10'][k]['files']:
  old_ids.add(r['original_freesound_id'])
  old_families[split].add('fsd-uploader:'+r['attribution'].casefold())
# Entire list is checked against the resolved mirror revision, per-file LFS SHA/size.
hf=json.load(open(M/'fsd-hf.json'));assert hf['sha']==HFREV
pins={r['rfilename']:r for r in hf['siblings']}
assert len(pins)==len(hf['siblings'])
approved_licenses={'http://creativecommons.org/publicdomain/zero/1.0/':'CC0-1.0','http://creativecommons.org/licenses/by/3.0/':'CC-BY-3.0'}
all_dnr_families=set.union(*dnr_families.values()); all_dnr_ids=set.union(*dnr_ids.values())
hold_dnr_families=dnr_families['val']|dnr_families['test']; hold_dnr_ids=dnr_ids['val']|dnr_ids['test']
hold_old_families=set.union(*(v for s,v in old_families.items() if s!='train')); all_old_families=set.union(*old_families.values())
candidates=[]; reasons=collections.Counter()
for i,m in md.items():
 labs=labels[i]
 if m.get('license') not in approved_licenses:reasons['license']+=1;continue
 if not labs or not labs<=set(group_of)|generic or not labs&set(group_of):reasons['source_labels']+=1;continue
 text=' '.join((m.get('title',''),m.get('description',''),' '.join(m.get('tags',[]))))
 if badtext.search(text):reasons['possible_music_or_voice_or_third_party']+=1;continue
 if not m.get('uploader') or not m.get('title') or not m.get('description'):reasons['insufficient_source_metadata']+=1;continue
 if i in old_ids:reasons['already_present_or_exposed']+=1;continue
 fam=uploader(i)
 if i in hold_dnr_ids or fam in hold_dnr_families or fam in hold_old_families:reasons['prior_or_official_heldout_family']+=1;continue
 source_split='dev' if f'clips/dev/{i}.wav' in pins else 'eval'
 path=f'clips/{source_split}/{i}.wav'; pinned=pins.get(path,{})
 if not pinned.get('lfs',{}).get('sha256') or pinned['lfs']['size']!=pinned['size'] or pinned['size']<9000:reasons['no_exact_pin_or_short']+=1;continue
 # Independent dev chosen from additional families outside all official DnR and prior banks.
 # Reserve ~20% of such families; do not classify an uploader differently for different recordings.
 independent=fam not in all_dnr_families|all_old_families and i not in all_dnr_ids
 dev=independent and int(hashlib.sha256(('HB-FSD-DATA-20270101:'+fam).encode()).hexdigest()[:8],16)%5==0
 split='dev' if dev else 'train'
 category=sorted({group_of[l] for l in labs if l in group_of})[0]
 candidates.append({'id':'fsd:'+i,'role':'effects','family':fam,'split':split,'path':str(BANK/split/f'{i}.wav'),
   'rights':approved_licenses[m['license']],'category':category,'sha256':pinned['lfs']['sha256'],
   'provenance':{'collection':'FSD50K source-level original WAV mirror','original_freesound_id':i,'uploader':m['uploader'],
      'source_title':m['title'],'source_description':m['description'],'source_tags':m['tags'],'official_collection_labels':sorted(labs),
      'source_license_url':m['license'],'attribution':m['uploader'],'source_page':f'https://freesound.org/people/{m["uploader"]}/sounds/{i}/',
      'publisher_bytes':pinned['size'],'publisher_sha256':pinned['lfs']['sha256'],'mirror_revision':HFREV,
      'source_url':f'https://huggingface.co/datasets/fhrozen/FSD50K/resolve/{HFREV}/{path}',
      'dnr_train_source':i in dnr_ids['train'],'source_original_split':source_split,'rights_screen':'exact official FSD metadata CC0/BY3 and explicit all-physical label allowlist; source title/description/tags reject likely music, speech, vocals, third-party recordings; contextual uncertainty remains possible'}})
# Frozen ordered acquisition prioritizes independent uploader exposure over count:
# cycle category groups, one recording per family before repeated recordings. All qualified candidates retained, not an arbitrary cap.
by_split={sp:[r for r in candidates if r['split']==sp] for sp in ('train','dev')}
def sortkey(r):return hashlib.sha256(('HB:' + r['id']).encode()).hexdigest()
def order(rows):
 by_family=collections.defaultdict(list)
 for r in sorted(rows,key=sortkey):by_family[r['family']].append(r)
 # Round one picks one source per uploader, prioritizing underrepresented category.
 emitted=[]
 while by_family:
  cat=collections.defaultdict(list)
  for fam,rs in by_family.items():cat[rs[0]['category']].append((fam,rs[0]))
  for k in cat:cat[k].sort(key=lambda x:sortkey(x[1]),reverse=True)
  while any(cat.values()):
   for k in sorted(cat):
    if not cat[k]:continue
    fam,r=cat[k].pop(); emitted.append(r);by_family[fam].pop(0)
    if not by_family[fam]:del by_family[fam]
 return emitted
ordered={sp:order(rows) for sp,rows in by_split.items()}
# Interleave actual dev exposures early for meaningful independent development.
plan=[]; it=iter(ordered['dev'])
for j,r in enumerate(ordered['train']):
 plan.append(r)
 if j%4==0:
  v=next(it,None)
  if v:plan.append(v)
plan.extend(it)
assert len(plan)==len(candidates)
assert not {r['family'] for r in by_split['train']}&{r['family'] for r in by_split['dev']}
print('pool',len(candidates),'excluded',dict(reasons))
for k,rows in ordered.items():
 print(k,'records',len(rows),'families',len({r['family'] for r in rows}),'publisher MiB',sum(r['provenance']['publisher_bytes'] for r in rows)/2**20,collections.Counter(r['category'] for r in rows))
(ROOT/'fsd_plan.json').write_text(json.dumps({'records':plan,'screening_exclusions':dict(reasons),'metadata_pins':{'fsd_official_metadata_md5':'b9ea0c829a411c1d42adb9da539ed237','dnr_metadata_sha256':'777202b3c9d12e610c6f0c6567dbf1a0af5e81c7f02f7ccb4d6f8d390cd4fe05','mirror_revision':HFREV}},indent=2))
