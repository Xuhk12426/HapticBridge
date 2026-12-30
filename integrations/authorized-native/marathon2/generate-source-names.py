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

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("header",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--definitions",type=Path,help="Optional exact original sound-definition notes, not labels")
    args=parser.parse_args()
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
