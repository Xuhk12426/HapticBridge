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

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("header",type=Path)
    parser.add_argument("output",type=Path)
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
    lines=["#pragma once","// Generated from the pinned game-owned asset enumeration; no semantic labels.","#include <array>","#include <string_view>","namespace hb {",f"inline constexpr std::array<std::string_view,{len(names)}> MarathonSourceNames{{{{"]
    lines += [f'    "{name}",' for name in names]
    lines += ["}};","inline std::string_view marathonSourceName(int id) noexcept {","    return id>=0&&static_cast<std::size_t>(id)<MarathonSourceNames.size()?MarathonSourceNames[static_cast<std::size_t>(id)]:std::string_view{};","}","}",""]
    args.output.write_text("\n".join(lines))
    print(f"Generated {len(names)} exact source names, no classifications.")

if __name__=="__main__":
    main()
