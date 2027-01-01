# Exact cloud recovery and resumed Phase-1 training, Jan 1 09:42 PT

Workspace reset stopped both jobs. Original archived N1 local300/global1220
and balanced N2 local150/global350 checkpoint bytes, exact models, Adam states,
history, RNG, frozen parent development bytes, source code and original
renderer (both DLLs and static profile) were recovered. The historical
ragtime train index serialization alone was lost; its source audio was not.
No reconstructed unobserved optimizer updates were counted.

The full historical metadata index regenerated its exact original hash.
The original private train archive independently verified all eight ordered
records and every exact source byte. The recovered train-only index has a
different serialization digest; it is **not** called the old index. The
other seven ordered index bytes, all family/split and source identities, and
all original 1,023 N2 QA payloads / 8,184 windows were unchanged.

* N1: regenerated all 75 actual historical music draws; full metadata,
  mixture and clean-target SHA matched, except the explicit recovered index
  digest. Derived a separate checkpoint with only that single config hash
  changed; preserved model/optimizer/RNG/history/evaluation and original
  checkpoint. Original runner validate-only accepted local300/Adam1220.
* N2: separate copied QA DB changes only index binding; original result
  payload strings exact. Reconstructed old level plan exactly; new plan
  differs only by new QA identity. Derived separate checkpoint with four
  hash fields changed and 57 tensor bytes, optimizer/RNG/history/evaluations
  exact. The explicit recovery runner validates exact historic history prefix
  and translates its old shared-plan identity **only in temporary reporting**;
  fresh history must use actual new plan identity. Original runner and
  curriculum checks unchanged. Three adversarial tests passed and actual
  validate-only accepted local150/Adam350.

The independent reviewer approved the migration, rejected any generic
validation bypass, and verified no data/renderer/split change. Both jobs
subsequently performed new actual successful updates (N1 local320/Adam1240,
N2 local160/Adam360); pending evaluations are not new acceptance results.
Recovery source utilities carry no audio, weights or private file locations.
