#!/usr/bin/env python3
"""Generate descriptive SDK/game asset metadata, never semantic categories.

This reads the developer-owned Aleph One SoundManagerEnums.h from the
authorized source checkout. Exact version boundary: 1.11.1, header digest
b00b7da72af92cb24be60cc9e2be9e31d573082b42357cda3a9ade59665cf5e5.
The output remains in the private game build, not in HapticBridge.
"""
from pathlib import Path
import argparse
import hashlib
import re

def parse_context(table,names):
    """Only named rows in the same contiguous authored section are evidence."""
    hints={}
    group=""
    for line in table.splitlines():
        if not line.strip():
            group=""
            continue
        section=re.match(r"^\s*//\s*([A-Za-z0-9][A-Za-z0-9 -]{0,45})\s*$",line)
        if section:
            group=section.group(1).strip()
        entry=re.search(r"\{[^}]*\}\s*,?\s*//\s*(_snd_[A-Za-z0-9_]+)(.*)$",line)
        if entry and entry.group(1) in names:
            context=[]
            if group:
                context.append("original table group "+group)
            if '"' in entry.group(2):
                context.append("original asset comment quotes spoken words")
            hints[entry.group(1)]=" - ".join(context)[:128]
    return hints

def parse_environment_roles(definitions,names,expected_counts=(28,5)):
    """Read exact original looping and random environment slot tables.

    Membership is only authored context. A randomly scheduled explosion
    can still be meaningful; no tactile category is emitted.
    """
    result={}
    for kind,role,expected in zip(("ambient","random"),
        ("original environment loop table","original environment random table"),expected_counts):
        declaration=fr"static struct {kind}_sound_definition {kind}_sound_definitions[NUMBER_OF_{kind.upper()}_SOUND_DEFINITIONS]"
        table=definitions.split(declaration,1)[1].split("};",1)[0]
        table=re.sub(r"//[^\n]*","",table)
        rows=re.findall(r"\{\s*(_snd_[A-Za-z0-9_]+)\s*\}",table)
        if len(rows)!=expected or len(set(rows))!=expected:
            raise ValueError("Unexpected authored environment sound table")
        for name in rows:
            if name in names:result.setdefault(name,[]).append(role)
    return {name:" and ".join(roles) for name,roles in result.items()}


def parse_media_roles(header,definitions,names):
    """Bind actual author-defined media sound slots to existing opaque IDs.

    Roles such as head leaving/platform leaving or ambient over are original
    engine information, not HapticBridge semantic categories. No event is
    classified and no missing role is invented.
    """
    enum=header.split("enum /* media sounds */",1)[1].split("};",1)[0]
    roles=re.findall(r"\b_media_snd_([a-z_]+)\s*,",enum)
    if len(roles)!=9 or len(set(roles))!=9:
        raise ValueError("Unexpected authored media slot enumeration")
    table=definitions.split("static struct media_definition media_definitions",1)[1].split("};",1)[0]
    arrays=[]
    for body in re.findall(r"\{([^{}]+)\}",table):
        values=[v.strip() for v in body.split(",")]
        if len(values)==len(roles) and all(re.fullmatch(r"NONE|_(?:ambient_)?snd_[a-zA-Z0-9_]+",v) for v in values):
            arrays.append(values)
    if len(arrays)!=5:
        raise ValueError("Unexpected number of authored media sound arrays")
    result={}
    for values in arrays:
        for role,value in zip(roles,values):
            if value in names:result.setdefault(value,set()).add(role.replace("_"," "))
    return {name:"original media roles "+" and ".join(sorted(values)) for name,values in result.items()}


def parse_actor_roles(table,names,expected_counts=(47,20,47)):
    """Read original actor sound slots, not inferred audio classifications."""
    fields=[
        ("sounds: activation, friendly activation, clear, kill, apology, friendly-fire",
         ("activation","friendly activation","clear","kill","apology","friendly fire")),
        ("dying flaming",("dying in flames",)),
        ("random sound, random sound mask",("random sound while moving and locked",))]
    result={}
    for (comment,roles),expected in zip(fields,expected_counts):
        count=0
        for line in table.splitlines():
            match=re.fullmatch(r"\s*([^/]+?)\s*/\* "+re.escape(comment)+r" \*/\s*",line)
            if not match:continue
            values=[v.strip() for v in match.group(1).strip().rstrip(",").split(",")]
            if len(values)!=len(roles)+(comment.startswith("random sound")):
                raise ValueError("Unexpected authored actor sound fields")
            if comment.startswith("random sound") and not re.fullmatch(r"0[xX][0-9A-Fa-f]+|[0-9]+",values[-1]):
                raise ValueError("Unexpected original random sound mask")
            for role,value in zip(roles,values):
                if value!="NONE" and not re.fullmatch(r"_snd_[A-Za-z0-9_]+",value):
                    raise ValueError("Unexpected original actor sound identifier")
                if value in names:result.setdefault(value,set()).add(role)
            count+=1
        if count!=expected:raise ValueError("Unexpected authored actor sound table row count")
    return {name:"original actor sound roles "+" and ".join(sorted(roles)) for name,roles in result.items()}

def parse_projectile_roles(table,names,expected_count=37):
    """Read authored flyby/rebound slots; no game category is assigned."""
    result={};count=0
    for line in table.splitlines():
        match=re.fullmatch(r"\s*([^/]+?)\s*/\* flyby sound, rebound sound \*/\s*",line)
        if not match:continue
        values=[v.strip() for v in match.group(1).strip().rstrip(",").split(",")]
        if len(values)!=2 or any(v!="NONE" and not re.fullmatch(r"_snd_[A-Za-z0-9_]+",v) for v in values):
            raise ValueError("Unexpected projectile sound fields")
        for role,value in zip(("flyby","rebound"),values):
            if value in names:result.setdefault(value,set()).add(role)
        count+=1
    if count!=expected_count:raise ValueError("Unexpected authored projectile sound table row count")
    return {name:"original projectile sound roles "+" and ".join(sorted(roles)) for name,roles in result.items()}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("header",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--definitions",type=Path,help="Optional exact original sound-definition notes, not labels")
    parser.add_argument("--media-header",type=Path,help="Exact authoring enum, optional together with --media-definitions")
    parser.add_argument("--media-definitions",type=Path,help="Exact authoring sound-role table, never labels")
    parser.add_argument("--actor-definitions",type=Path,help="Exact author-owned actor sound slots")
    parser.add_argument("--projectile-definitions",type=Path,help="Exact authored projectile sound slots")
    args=parser.parse_args()
    if bool(args.media_header)!=bool(args.media_definitions):
        parser.error("Supply both media role inputs or neither")
    raw=args.header.read_bytes()
    if hashlib.sha256(raw).hexdigest()!="b00b7da72af92cb24be60cc9e2be9e31d573082b42357cda3a9ade59665cf5e5":
        raise SystemExit("Unreviewed game asset enumeration version; inspect the source before adapting.")
    body=raw.decode("utf-8").split("enum /* sound codes */",1)[1].split("};",1)[0]
    body=re.sub(r"//[^\n]*","",body).strip().removeprefix("{")
    tokens=[x.strip() for x in body.split(",") if x.strip()]
    names=[]
    for entry in tokens:
        if re.fullmatch(r"_snd_[A-Za-z0-9_]+",entry):
            names.append(entry)
        elif entry.startswith("NUMBER_OF_SOUND"):
            break
        else:
            raise SystemExit("Unsupported enum syntax: "+entry)
    if not names or len(names)>1024:
        raise SystemExit("Invalid bounded source metadata inventory")
    # Extract only original authoring context; the engine's table is
    # historical, so report it as such and never assign a Sound category.
    hints={}
    if args.definitions:
        definitions=args.definitions.read_bytes()
        if hashlib.sha256(definitions).hexdigest()!="beeef2a1a152f0bae1aae2622d0469eaad9219ceb8de135ddc16f865c9958fd5":
            raise SystemExit("Unreviewed original game sound-definition version")
        table=definitions.decode("utf-8").split("static struct sound_definition sound_definitions",1)[1].split("};",1)[0]
        hints=parse_context(table,names)
        for name,role in parse_environment_roles(definitions.decode("utf-8"),names).items():
            former=hints.get(name,"")
            hints[name]=(role+(" - "+former if former else ""))[:128]
    if args.media_header:
        header=args.media_header.read_bytes()
        definitions=args.media_definitions.read_bytes()
        if hashlib.sha256(header).hexdigest()!="7d6b15e19ac4065a474a922d1baad3fb5f22381d4cb2f1f831eb07e20033b237" or hashlib.sha256(definitions).hexdigest()!="971c7a79a96adefb1a8e801a6e9fdb5e3b76b6d7eb6e1775bfafcf2bf6b2d52a":
            raise SystemExit("Unreviewed original media role version")
        for name,role in parse_media_roles(header.decode("utf-8"),definitions.decode("utf-8"),names).items():
            former=hints.get(name,"")
            hints[name]=(role+(" - "+former if former else ""))[:128]
    for file,expected,parse in [
        (args.actor_definitions,"3a18a088ae627c1cd7640a4de950a0aa3d74a2c1c03d18ce68ca50e04598234e",parse_actor_roles),
        (args.projectile_definitions,"c1de6be14b1674fda2563867dc73992f2c925cf526025415d4f862af1850d7d8",parse_projectile_roles)]:
        if not file:continue
        raw=file.read_bytes()
        if hashlib.sha256(raw).hexdigest()!=expected:raise SystemExit("Unreviewed authored sound-role table")
        for name,role in parse(raw.decode("utf-8"),names).items():
            former=hints.get(name,"")
            hints[name]=(role+(" - "+former if former else ""))[:128]
    # Match the existing bounded native/managed metadata wire alphabet.
    # A valid semantic note must not be silently dropped by the publisher.
    if any(not re.fullmatch(r"[A-Za-z0-9 :/.\-_{}]{0,128}", hint) for hint in hints.values()):
        raise ValueError("Generated hint is incompatible with discovery wire format")
    lines=["#pragma once","// Generated from the pinned game-owned asset enumeration; no semantic labels.","#include <array>","#include <string_view>","namespace hb {",f"inline constexpr std::array<std::string_view,{len(names)}> MarathonSourceNames{{{{"]
    lines += [f'    "{name}",' for name in names]
    lines += ["}};",f"inline constexpr std::array<std::string_view,{len(names)}> MarathonSourceHints{{{{"]
    lines += [f'    "{hints.get(name,"")}",' for name in names]
    lines += ["}};","inline std::string_view marathonSourceName(int id) noexcept {","    return id>=0&&static_cast<std::size_t>(id)<MarathonSourceNames.size()?MarathonSourceNames[static_cast<std::size_t>(id)]:std::string_view{};","}",
              "inline std::string_view marathonSourceHint(int id) noexcept {","    return id>=0&&static_cast<std::size_t>(id)<MarathonSourceHints.size()?MarathonSourceHints[static_cast<std::size_t>(id)]:std::string_view{};","}","}",""]
    args.output.write_text("\n".join(lines))
    print(f"Generated {len(names)} exact source names, no classifications.")

if __name__=="__main__":
    main()
