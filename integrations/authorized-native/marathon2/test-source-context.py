#!/usr/bin/env python3
"""Independent generated metadata parser regression; no game assets."""
import importlib.util
from pathlib import Path

spec=importlib.util.spec_from_file_location("source_names",Path(__file__).with_name("generate-source-names.py"))
module=importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
fixture="""
// flame source
{1, flags}, // _snd_flame

{2, flags}, // _snd_impact
// 21300 fighter
{3, flags}, // _snd_chatter
// civil NPC
{4, flags}, // _snd_clear "example spoken line"

{5, flags}, // _snd_unrelated
"""
result=module.parse_context(fixture,["_snd_flame","_snd_impact","_snd_chatter","_snd_clear","_snd_unrelated"])
assert result["_snd_flame"]=="original table group flame source"
assert result["_snd_impact"]==result["_snd_unrelated"]==""
assert result["_snd_chatter"]=="original table group 21300 fighter"
assert result["_snd_clear"]=="original table group civil NPC - original asset comment quotes spoken words"
assert "example spoken line" not in repr(result)
print("PASS exact named original source notes, numbered sections and no group carryover or copied dialogue")
