"""N2-only research sampler: unconditional mixed arm + common native strata.

The plan is frozen from actual train-only QA before training. Never changes
audio gain or renderer. Shared source selection precedes fresh, ordinary
OnDemandGenerator geometry. A bounded second same-source natural placement
may improve native-stratum match; no record substitution or hard level gate.
"""
from __future__ import annotations
from collections import defaultdict

from on_demand_curriculum import (
    OnDemandGenerator, GeneratorConfig, _rng, _split, _role, canonical, digest,
)
from recording_deck_curriculum import RecordingDeckOnDemandGenerator, recording_identity
from n2_level_plan import ROLES, level, occupancy
from train_source_qa import FixedSourceView, dbfs

SCHEMA="HB-N2-SHARED-STRATA-SAMPLER-1"
CANDIDATE_GEOMETRIES=2


def stratum_name(l,o):
    return l if o is None else f"{l}/{o}"


class N2SharedLevelGenerator:
    """Deterministic isolated N2 sampling with equal unconditional/shared arms.

    Every even role draw delegates to the existing alternating mixed deck
    (contiguous arm-local draw index). Every odd role draw traverses the same
    sequence of common strata for both roles; alternate independent-family and
    recording decks within each stratum. The unconditional arm has no new
    level/occupancy restriction and retains rare quiet/sparse tails.
    """
    def __init__(self,bank,plan,seed,config=GeneratorConfig()):
        if not plan.receipt["shared_arm_viable"]:
            raise ValueError("Insufficient independent common native-level strata; use ordinary mixed deck")
        self.bank=bank;self.plan=plan;self.seed=int(seed);self.config=config
        self.ordinary=RecordingDeckOnDemandGenerator(bank,seed=seed,config=config)
        self._family_groups={}
        for role in ROLES:
            for key,recs in plan.assignments[role].items():
                groups=defaultdict(list)
                for rec in recs:
                    groups[plan.records[(role,rec)]["component"]].append(rec)
                self._family_groups[(role,key)]=tuple((k,tuple(sorted(v))) for k,v in sorted(groups.items()))

    def select_shared(self,role,draw):
        """No waveform reads: choose shared stratum/recording/row deterministically."""
        role=_role(role)
        if role not in ROLES or draw<0:raise ValueError("N2 shared draw requires music/effects")
        n=len(self.plan.strata)
        visit,i=divmod(int(draw),n)
        # Same shuffled stratum order across the two semantic roles.
        strata=list(range(n));_rng(self.seed,"n2_shared_stratum_deck",visit).shuffle(strata)
        l,o=self.plan.strata[strata[i]];key=stratum_name(l,o)
        deck_draw,parity=divmod(visit,2)
        if parity==0:
            # Conservative independent components, then rotating original recordings.
            groups=self._family_groups[(role,key)]
            epoch,slot=divmod(deck_draw,len(groups))
            order=list(range(len(groups)));_rng(self.seed,"n2_shared_family",role,key,epoch).shuffle(order)
            component,recs=groups[order[slot]]
            cycle,offset=divmod(epoch,len(recs))
            rec_order=list(recs);_rng(self.seed,"n2_shared_family_record",role,key,component,cycle).shuffle(rec_order)
            rec=rec_order[offset];kind="shared-family"
        else:
            recs=self.plan.assignments[role][key]
            epoch,slot=divmod(deck_draw,len(recs))
            order=list(recs);_rng(self.seed,"n2_shared_recording",role,key,epoch).shuffle(order)
            rec=order[slot];kind="shared-recording"
        members=self.plan.records[(role,rec)]["members"]
        epoch,slot=divmod(visit,len(members))
        order=list(members);_rng(self.seed,"n2_shared_original_variant",role,key,rec,epoch).shuffle(order)
        row=self.bank.by_id[order[slot]]
        if row.split!="train" or row.role!=role or recording_identity(row)!=rec:
            raise ValueError("Shared recording source identity drift")
        return row,l,o,{"deck":kind,"shared_stratum":key,"shared_stratum_visit":visit,
                         "shared_deck_draw":deck_draw,"recording_identity":rec,
                         "recording_component":self.plan.records[(role,rec)]["component"]}

    def sample(self,phase,split,index,*,roles=None,role=None,family=None,**kwargs):
        # This wrapper cannot change existing dev/other phase/explicit family behavior.
        if phase!=1 or _split(split)!="train" or family is not None:
            return self.ordinary.sample(phase,split,index,roles=roles,role=role,family=family,**kwargs)
        if roles is not None and role is not None:
            raise ValueError("Use role OR roles")
        chosen=tuple(roles) if roles is not None else (role,) if role is not None else ()
        if len(chosen)!=1 or _role(chosen[0]) not in ROLES or index<0:
            raise ValueError("Explicit isolated N2 role and nonnegative draw required")
        role=_role(chosen[0]);arm_draw,parity=divmod(int(index),2)
        if parity==0:
            sample=self.ordinary.sample(1,"train",arm_draw,roles=(role,),**kwargs)
            sample.metadata["selection_deck"].update({"balance_arm":"unconditional",
                "global_role_draw":int(index),"shared_plan_sha256":self.plan.plan_sha256})
            return sample
        row,l,o,deck=self.select_shared(role,arm_draw)
        wave=self.bank.decode(row)
        # All candidate waveforms are ordinary generator draws at the exact
        # selected source, unchanged role-independent gain range and mastering.
        # Native measurements alone choose the first matching placement, not
        # post-gain RMS or model/label outcomes.
        token=canonical([self.seed,"shared-natural-geometry",role,arm_draw,row.id])
        seed=int(digest(token)[:16],16)
        gen=OnDemandGenerator(FixedSourceView(self.bank,row,wave),seed=seed,config=self.config)
        first=None;selected=None;valid=0;attempted=0;matched=False;last=None
        for attempt in range(CANDIDATE_GEOMETRIES):
            attempted+=1
            try:sample=gen.sample(1,"train",attempt,roles=(role,),**kwargs)
            except ValueError as e:last=e;continue
            valid+=1
            if first is None:first=sample
            src=sample.metadata["sources"][0]
            native=level(dbfs(src["native_scored_rms"]))
            occ=occupancy(src["active_scored_blocks"]/(sample.metadata["score_samples"]/240))
            if native==l and (o is None or occ==o):
                selected=sample;matched=True;break
        if selected is None:
            if first is None:raise ValueError(f"Frozen shared-source placement failed: {last}")
            selected=first # no crop-level hard veto and no record substitution
        src=selected.metadata["sources"][0]
        actual_level=level(dbfs(src["native_scored_rms"]))
        actual_occ=occupancy(src["active_scored_blocks"]/(selected.metadata["score_samples"]/240))
        selected.metadata["selection_deck"]={"schema":SCHEMA,**deck,"balance_arm":"shared-native",
            "global_role_draw":int(index),"shared_plan_sha256":self.plan.plan_sha256,
            "target_level":l,"target_occupancy":o,"actual_native_level":actual_level,
            "actual_occupancy":actual_occ,"matched_native_stratum":matched,
            "candidate_natural_placements_attempted":attempted,
            "candidate_natural_placements_valid":valid,
            "selected_candidate":selected.metadata["index"]}
        return selected
