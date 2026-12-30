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

headers="""enum /* media sounds */ { _media_snd_feet_entering, _media_snd_feet_leaving, _media_snd_head_entering, _media_snd_head_leaving, _media_snd_splashing, _media_snd_ambient_over, _media_snd_ambient_under, _media_snd_platform_entering, _media_snd_platform_leaving, NUMBER_OF_MEDIA_SOUNDS };"""
row="{NONE, NONE, _snd_enter, _snd_leave, _snd_splash, _ambient_snd_liquid, NONE, _snd_enter, _snd_leave}"
definitions="static struct media_definition media_definitions[] = {"+",".join(row for _ in range(5))+"};"
roles=module.parse_media_roles(headers,definitions,["_snd_enter","_snd_leave","_snd_splash","_snd_unknown"])
assert roles["_snd_leave"]=="original media roles head leaving and platform leaving"
assert roles["_snd_enter"]=="original media roles head entering and platform entering"
assert roles["_snd_splash"]=="original media roles splashing" and "_snd_unknown" not in roles
try:
    module.parse_media_roles(headers,definitions.replace(row,"{NONE}",1),["_snd_leave"])
    raise AssertionError("malformed original source arrays accepted")
except ValueError:pass
print("PASS exact original media role binding, invalid array rejection, no invented semantic labels")

# Source hints cross the existing native and managed bounded wire whitelist.
# Do not weaken that boundary to accommodate generated punctuation.
import re
assert all(re.fullmatch(r"[A-Za-z0-9 :/.\-_{}]{0,128}", hint) for hint in roles.values()), "generated metadata is discarded by native wire validator"

actor="""_snd_actor_alert, NONE, NONE, NONE, NONE, NONE, /* sounds: activation, friendly activation, clear, kill, apology, friendly-fire */
_snd_actor_wail, /* dying flaming */
_snd_actor_chat, 15, /* random sound, random sound mask */"""
a=module.parse_actor_roles(actor,["_snd_actor_alert","_snd_actor_wail","_snd_actor_chat"],(1,1,1))
assert a["_snd_actor_chat"]=="original actor sound roles random sound while moving and locked"
assert a["_snd_actor_alert"]=="original actor sound roles activation"
assert a["_snd_actor_wail"]=="original actor sound roles dying in flames"
proj=module.parse_projectile_roles("_snd_pass, _snd_bounce, /* flyby sound, rebound sound */",["_snd_pass","_snd_bounce"],1)
assert proj=={"_snd_pass":"original projectile sound roles flyby","_snd_bounce":"original projectile sound roles rebound"}
assert all(re.fullmatch(r"[A-Za-z0-9 :/.\-_{}]{0,128}",hint) for hint in [*a.values(),*proj.values()])
print("PASS exact bounded actor and projectile source roles, no haptic category or audio guess")

environment="""static struct ambient_sound_definition ambient_sound_definitions[NUMBER_OF_AMBIENT_SOUND_DEFINITIONS] =
{
    {_snd_loop},
    // original table comment
    {_snd_both}
};
static struct random_sound_definition random_sound_definitions[NUMBER_OF_RANDOM_SOUND_DEFINITIONS] =
{
    {_snd_random},
    {_snd_both}
};"""
env=module.parse_environment_roles(environment,["_snd_loop","_snd_random","_snd_both","_snd_other"],(2,2))
assert env=={"_snd_loop":"original environment loop table","_snd_random":"original environment random table","_snd_both":"original environment loop table and original environment random table"}
try:
    module.parse_environment_roles(environment.replace("{_snd_random}","{_snd_both}"),["_snd_both"],(2,2))
    raise AssertionError("duplicate original role table accepted")
except ValueError:pass
assert all(re.fullmatch(r"[A-Za-z0-9 :/.\-_{}]{0,128}",hint) for hint in env.values())
print("PASS exact loop/random environmental authored slot context without semantic classification")
