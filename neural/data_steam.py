"""Read-only Steam discovery. Import requires affirmative, hash-bound local rights."""
from __future__ import annotations
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import threading

import soundfile as sf

from local_guard import atomic, digest

AUDIO = set(".wav .ogg .oga .flac .aiff .aif .mp3 .opus .caf .au .w64".split())
MIDDLEWARE = {
    ".wem": "Wwise", ".bnk": "Wwise", ".pck": "possible Wwise",
    ".bank": "FMOD", ".fsb": "FMOD", ".xma": "XMA", ".adx": "ADX",
    ".hca": "CRI", ".awb": "CRI", ".acb": "CRI", ".xwb": "XACT",
}
UNKNOWN = set(".pak .vpk .ucas .utoc .bundle .assets .unity3d .resource .mp4 .avi .m4a .aac .wma .snd .sfx .pcm .dat .bik .usm .pca .wemx".split())
RECOGNIZED = AUDIO | set(MIDDLEWARE) | UNKNOWN
LABELS = {"effect", "dialogue", "environment", "music"}
SPLITS = {"train", "validation", "test", "external"}


def roots():
    paths = [Path.home()/".steam/steam", Path.home()/".local/share/Steam",
             Path.home()/".var/app/com.valvesoftware.Steam/.local/share/Steam",
             Path.home()/"Library/Application Support/Steam"]
    if os.name == "nt":
        import winreg
        for hive, key, field in [
            (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
            (winreg.HKEY_LOCAL_MACHINE, r"Software\WOW6432Node\Valve\Steam", "InstallPath"),
            (winreg.HKEY_LOCAL_MACHINE, r"Software\Valve\Steam", "InstallPath"),
        ]:
            try:
                with winreg.OpenKey(hive, key) as k:
                    paths.append(Path(winreg.QueryValueEx(k, field)[0]))
            except OSError:
                pass
        for var in ("ProgramFiles", "ProgramFiles(x86)"):
            if var in os.environ:
                paths.append(Path(os.environ[var])/"Steam")
    return paths


def fields(path):
    return [(k.lower(), v.replace("\\\\", "\\")) for k, v in re.findall(
        r'"([^"]+)"\s*"([^"]*)"', path.read_text(encoding="utf-8-sig", errors="replace"))]


def games(initial, errors):
    pending = list(initial)
    seen = set()
    while pending:
        base = pending.pop().resolve()
        if base in seen:
            continue
        seen.add(base)
        apps = base/"steamapps"
        for index in [apps/"libraryfolders.vdf", base/"config/libraryfolders.vdf"]:
            if index.is_file():
                try:
                    for key, value in fields(index):
                        if (key == "path" or key.isdigit()) and Path(value).is_absolute():
                            pending.append(Path(value))
                except OSError as e:
                    errors.append(str(e))
        for acf in sorted(apps.glob("appmanifest_*.acf")):
            try:
                obj = dict(fields(acf))
                common = (apps/"common").resolve()
                path = (common/obj["installdir"]).resolve()
                if path.is_dir() and path.parent == common and obj["appid"].isdigit():
                    yield path, obj["appid"], obj.get("name"), obj.get("buildid")
                else:
                    errors.append(f"missing or out of scope: {acf}")
            except (OSError, KeyError) as e:
                errors.append(f"{acf}: {e}")


def hint(name):
    hits = [label for label, words in {
        "dialogue": "speech dialogue dialog narrator talking voice vo",
        "music": "music bgm soundtrack theme score song",
        "effect": "footstep footsteps gun gunshot impact explosion machine engine reload fx weapon",
        "environment": "wind ambience ambient rain weather",
    }.items() if set(words.split()) & set(re.findall("[a-z]+", name.lower()))]
    return (hits[0], .65) if len(hits) == 1 else ("uncertain", 0.)


def unpack(path, stream, root, g):
    exe = shutil.which("vgmstream-cli")
    if not exe:
        raise ValueError("vgmstream-cli unavailable")
    if not stream.isdigit() or not 1 <= int(stream) <= 65535:
        raise ValueError("invalid stream index")
    args = ["-i", "-s", stream, str(path)]
    info = json.loads(subprocess.check_output([exe, "-I", *args], timeout=20))
    n, c, rate = info["numberOfSamples"], info["channels"], info["sampleRate"]
    if not (0 < n <= min(900*rate, 50_000_000) and 1 <= c <= 8 and 4000 <= rate <= 192000):
        raise ValueError("invalid stream dimensions")
    if info.get("mixingInfo") and info["mixingInfo"]["inputChannels"] != c:
        raise ValueError("decoder would downmix")
    cap = n*c*4 + 65536
    g.reserve(cap)
    out = root/"decoded"
    out.mkdir(exist_ok=True)
    temp = out/"stream.part"
    with subprocess.Popen([exe, "-w", "-p", *args], stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL) as proc:
        timer = threading.Timer(90, proc.kill)
        timer.start()
        try:
            with temp.open("wb") as target:
                while block := proc.stdout.read(65536):
                    g.check()
                    if target.tell()+len(block) > cap:
                        raise ValueError("decoded size overflow")
                    target.write(block)
            if proc.wait():
                raise ValueError("decoder failed")
        finally:
            timer.cancel()
            if proc.poll() is None:
                proc.kill()
    decoded = sf.info(temp)
    if (decoded.frames, decoded.channels, decoded.samplerate) != (n, c, rate):
        raise ValueError("decoded geometry mismatch")
    dst = out/(digest(temp)+".wav")
    temp.replace(dst)
    return dst, info


def approved(p, grant, root, g, source, version, identity, log):
    # No implicit license or distribution permission from owning a game.
    if not grant.get("training_allowed") or grant["training_allowed"] is not True:
        raise ValueError("no training permission")
    if any(not isinstance(grant.get(k),str) or not grant[k].strip()
           for k in ("license","evidence","group")):
        raise ValueError("incomplete rights metadata")
    if grant.get("split") not in SPLITS:
        raise ValueError("missing split")
    if p.suffix.lower() in MIDDLEWARE:
        if grant.get("unencrypted") is not True:
            raise ValueError("refuse unverified protected containers")
        streams = grant.get("streams")
        if not isinstance(streams,dict) or not streams:
            raise ValueError("bank needs per-stream permission and labels")
    elif p.suffix.lower() in AUDIO:
        streams = {"0": grant.get("label")}
    else:
        raise ValueError("unrecognized local format")
    for index, label in streams.items():
        if label not in LABELS:
            raise ValueError("unreviewed label")
        info, path = {}, p
        if index != "0" or p.suffix.lower() in MIDDLEWARE:
            path, info = unpack(p, index, root, g)
            if digest(p)!=identity:
                raise ValueError("approved container changed while decoding")
        log["status"] = "rights checked"
        yield dict(path=str(path), source=source, origin=str(p), version=version,
                   license=grant["license"], evidence=grant["evidence"], label=label,
                   group=grant["group"], split=grant["split"], eligible=True,
                   confidence=1., distribution="private only", parent_sha256=identity,
                   history=[info or "direct read"], stream=index)


def local(root, g, steam, initial=None):
    try:
        raw = (root/"rights.json").read_bytes()
    except FileNotFoundError:
        grants = {}
    else:
        grants = json.loads(raw)
        rights_sha256 = hashlib.sha256(raw).hexdigest()
        g.bind_rights(rights_sha256)
    errors, skipped = [], Counter()
    used = 0
    g.reserve(100_000_000)
    with (root/"inventory.jsonl").open("w", encoding="utf8") as inventory:
        def record(entry):
            nonlocal used
            line = json.dumps(entry)+"\n"
            if used + len(line) > 90_000_000:
                g.reserve(100_000_000)
                used = 0
            used += len(line)
            inventory.write(line)

        def inspect(path, grant, identity, source, version, row):
            try:
                if grant:
                    for item in approved(path, grant, root, g, source, version, identity, row):
                        yield dict(item,rights_sha256=rights_sha256)
            except (OSError, ValueError, KeyError, subprocess.SubprocessError, sf.LibsndfileError) as e:
                row["status"] = str(e)
            record(row)

        for grant in grants.get("files", []):
            path = Path(grant["path"]).resolve()
            expected = grant["sha256"]
            if not path.is_file() or digest(path) != expected:
                raise ValueError("local file missing or changed: "+str(path))
            yield from inspect(path, grant, expected, grant["source"], grant.get("version"),
                               dict(path=str(path), sha256=expected))
        if steam:
            for game, appid, name, version in games(roots() if initial is None else initial, errors):
                if root == game or root.is_relative_to(game) or game.is_relative_to(root):
                    raise ValueError("training root overlaps game directory")
                record(dict(game=name, appid=appid, build=version, directory=str(game)))
                game_grants = grants.get("steam", {}).get(appid, {})
                for folder, dirs, files in os.walk(game, onerror=lambda e: errors.append(str(e))):
                    g.check()
                    dirs[:] = sorted(d for d in dirs if not (Path(folder)/d).is_symlink()
                                     and not (Path(folder)/d).is_junction())
                    for filename in sorted(files):
                        p = Path(folder)/filename
                        ext = p.suffix.lower()
                        if ext not in RECOGNIZED:
                            skipped[ext] += 1
                            continue
                        relative = str(p.relative_to(game))
                        label, confidence = hint(relative)
                        log = dict(appid=appid, build=version, path=relative,
                                   format=MIDDLEWARE.get(ext, ext), hint=label, confidence=confidence,
                                   status="unreviewed" if ext not in UNKNOWN else "unsupported")
                        try:
                            g.check()
                            if p.is_symlink() or not p.is_file():
                                raise ValueError("inaccessible or linked")
                            if ext in UNKNOWN:
                                record(log)
                                continue
                            if ext in AUDIO:
                                meta = sf.info(p)
                                log.update(rate=meta.samplerate, channels=meta.channels,
                                           duration=meta.duration, codec=meta.subtype)
                            identity = log["sha256"] = digest(p)
                            grant = game_grants.get(identity)
                            if grant and grant["split"] != grants["splits"][appid]:
                                raise ValueError("game split conflict")
                            yield from inspect(p, grant, identity, "Steam:"+appid, version, log)
                        except (OSError, KeyError, ValueError, sf.LibsndfileError) as e:
                            record(dict(log, status=str(e)))
    atomic(root/"discovery.json", dict(errors=errors, unrecognized_extensions=skipped))
