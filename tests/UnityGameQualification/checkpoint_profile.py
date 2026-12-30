#!/usr/bin/env python3
"""Test-only private checkpoint archive for the exact Unity qualification scope.

This never changes or activates a profile in an existing root, never archives
model weights/listening PCM/game files, and is not a substitute for Profiler
validation/review. Supply a fresh production qualify-unity-binding-test receipt.
"""
import argparse
import hashlib
import json
import math
import os
import pathlib
import re
import stat
import sys
import uuid
import zipfile

MAX_TOTAL = 64 * 1024 * 1024
MAX_FILES = 4096
MAX_MANIFEST = 1024 * 1024
MAX_ZIP = MAX_TOTAL + 2 * MAX_MANIFEST
HEX64 = re.compile(r"^[0-9A-Fa-f]{64}$")
COMMIT = re.compile(r"^[0-9A-Fa-f]{40}$")
ID = re.compile(r"^local-[0-9A-F]{64}$")
PROVENANCE = "AuthorizedFeed.Generic"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest().upper()


def unique_pairs(pairs):
    obj = {}
    for k, v in pairs:
        require(k not in obj, "Duplicate JSON field: " + k)
        obj[k] = v
    return obj


def parse(raw):
    def invalid_constant(v):
        raise ValueError("Invalid JSON number: " + v)
    return json.loads(raw, object_pairs_hook=unique_pairs, parse_constant=invalid_constant)


def digest(v):
    require(isinstance(v, str) and HEX64.fullmatch(v), "Required SHA256 receipt is invalid")
    return v.upper()


def plain_ancestors(path, include_leaf=False):
    # Never follow symlinks in the source or output path chain.
    full = pathlib.Path(os.path.abspath(path))
    candidates = list(reversed(full.parents)) + ([full] if include_leaf else [])
    for part in candidates:
        require(stat.S_ISDIR(part.lstat().st_mode), f"Linked/non-directory ancestor: {part}")
    return full


def read_regular(path, limit):
    full = plain_ancestors(path)
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(full, flags)
    try:
        before = os.fstat(fd)
        require(stat.S_ISREG(before.st_mode) and before.st_nlink == 1, f"Linked/nonregular file: {full}")
        require(0 < before.st_size <= limit, f"File exceeds bounded size: {full.name}")
        with os.fdopen(fd, "rb", closefd=False) as stream:
            data = stream.read(limit + 1)
        after = os.fstat(fd)
        require(len(data) == before.st_size and before.st_size == after.st_size and
                before.st_mtime_ns == after.st_mtime_ns, f"File changed while reading: {full.name}")
        return data, before.st_mtime_ns
    finally:
        os.close(fd)


def scope(args):
    receipt, _ = read_regular(args.binding, MAX_MANIFEST)
    binding = parse(receipt)
    require(isinstance(binding, dict) and binding.get("Passed") ==
            "Exact installed reusable identity and six negative controls",
            "Need a fresh production qualify-unity-binding-test receipt")
    game_id, build, runtime = binding.get("Id"), binding.get("Build"), binding.get("Runtime")
    require(isinstance(game_id, str) and ID.fullmatch(game_id) and
            isinstance(build, str) and 0 < len(build) <= 128 and isinstance(runtime, dict),
            "Invalid Unity binding receipt")
    fingerprint = digest(runtime.get("AdapterFingerprint"))
    require(runtime.get("GameBuild") == build and (runtime.get("Adapter") == "Generic" or type(runtime.get("Adapter")) is int and runtime["Adapter"] == 0) and
            runtime.get("RuntimeVersion") == "Unity AudioSource" and
            runtime.get("Architecture") in ("ELF x64", "Windows x64") and
            runtime.get("EngineVersion") in ("Unity Mono 2019.4.40f1", "Unity Mono 2022.3.5f1"),
            "Not the exact approved Unity runtime binding")
    require(os.path.isabs(args.game_executable), "Provide the exact absolute game executable path")
    executable = os.path.abspath(args.game_executable)
    identity_path = executable.upper() if os.name == "nt" or executable.lower().endswith(".exe") else executable
    require(game_id == "local-" + sha(identity_path.encode()), "Absolute game path does not match binding identity")
    require(COMMIT.fullmatch(args.source_commit), "Invalid source commit")
    return {
        "gameId": game_id, "build": build, "runtimeAdapterFingerprint": fingerprint,
        "runtimeVersion": runtime["RuntimeVersion"], "engineVersion": runtime["EngineVersion"],
        "architecture": runtime["Architecture"], "gameExecutable": executable,
        "modelSha256": digest(args.model_sha), "workerSha256": digest(args.worker_sha),
        "sourceCommit": args.source_commit.lower(),
        "gameMetadataSha256": digest(args.game_metadata_sha) if args.game_metadata_sha else None
    }


def cache_prefix(identity):
    return sha((identity["gameId"] + "|" + identity["build"]).encode()) + "-"


def file_limit(name, identity):
    gid = identity["gameId"]
    if name in (gid + ".json", gid + ".json.bak"):
        return 65536
    if name in (gid + ".checkpoint", gid + ".knowledge", gid + ".commit"):
        return MAX_MANIFEST
    prefix = "cache/" + cache_prefix(identity)
    require(name.startswith(prefix), "Foreign or unapproved path: " + name)
    leaf = name[len(prefix):]
    fp = identity["runtimeAdapterFingerprint"][:16]
    if re.fullmatch(r"[0-9A-F-]{1,48}\.hbobs", leaf) and leaf.endswith("-F" + fp + ".hbobs"):
        return 16383
    if re.fullmatch(r"(?:F" + fp + r"-)?[a-f0-9]{32}\.hbeffect", leaf):
        return 131072
    raise ValueError("Foreign, mixed-audio or unapproved observation path: " + name)


def game_profile(value, identity):
    require(isinstance(value, dict) and value.get("Version") == 2 and
            value.get("GameId") == identity["gameId"] and value.get("Build") == identity["build"] and
            value.get("Route") == "Engine" and
            value.get("RuntimeAdapterFingerprint") == identity["runtimeAdapterFingerprint"],
            "Profile belongs to foreign build, game, route or adapter")
    # The normal renderer's full structural/safety validation still runs on restore.


def decision(value, identity):
    require(isinstance(value, dict) and value.get("Build") == identity["build"], "Foreign checkpoint/knowledge build")
    game_profile(value.get("Candidate"), identity)
    digest(value.get("StartingProfile"))
    require(type(value.get("Revisions")) is int and 0 <= value["Revisions"] <= 16,
            "Invalid bounded checkpoint revisions")


def capture_id(value):
    require(isinstance(value, str), "Invalid capture ID")
    result = uuid.UUID(value)
    require(result.int != 0, "Empty capture ID")
    return result.hex


def number(v, lo, hi):
    return type(v) in (int,float) and math.isfinite(v) and lo <= v <= hi


def spectrum_ok(v):
    return v is None or isinstance(v,list) and len(v)==14 and all(number(n,0,1) for n in v)


def discovery_ok(v):
    if v is None:
        return True
    keys={"Name","Bus","SourceHint","Spatial","StableIdentity"}
    return isinstance(v,dict) and set(v)<=keys and all(
        n is None or type(n) is bool if k=="Spatial" else n is None or isinstance(n,str) and len(n)<=128
        for k,n in v.items())


def validate_payload(payload, identity, boundary):
    gid = identity["gameId"]
    active_raw = payload.get(gid + ".json")
    active = parse(active_raw) if active_raw is not None else None
    current = sha(active_raw if active_raw is not None else b"null")
    backup = parse(payload[gid + ".json.bak"]) if gid + ".json.bak" in payload else None
    ck = parse(payload[gid + ".checkpoint"]) if gid + ".checkpoint" in payload else None
    knowledge = parse(payload[gid + ".knowledge"]) if gid + ".knowledge" in payload else None
    journal = parse(payload[gid + ".commit"]) if gid + ".commit" in payload else None
    for suffix, profile in ((".json", active), (".json.bak", backup)):
        if gid+suffix in payload:
            game_profile(profile, identity)
    for suffix, item in ((".checkpoint", ck), (".knowledge", knowledge)):
        if gid+suffix in payload:
            decision(item, identity)
    require(gid+".commit" not in payload or isinstance(journal,dict), "Invalid journal payload")
    if boundary == "live":
        require(ck is not None and journal is None, "Live pack requires a durable checkpoint and no pending activation journal")
    if journal is None:
        require(ck is None or digest(ck["StartingProfile"]) == current,
                "Checkpoint StartingProfile does not match exact active baseline bytes")
        require(knowledge is None or active is not None and knowledge["Candidate"] == active,
                "Knowledge is not bound to active profile")
    else:
        require(boundary == "quiescent" and isinstance(journal, dict) and
                journal.get("Build") == identity["build"], "Pending journal is not quiescent/current")
        item = journal.get("Decision")
        decision(item, identity)
        start = digest(journal.get("StartingProfile"))
        require(digest(item["StartingProfile"]) == start and item.get("HoldoutPassed") is True and
                type(item.get("HoldoutSeed")) is int, "Invalid paired activation journal")
        require(current == start or active == item["Candidate"], "Journal is not paired with original or committed active state")
        require(ck is not None and ck == item and
                digest(ck["StartingProfile"]) == start or
                ck is None and active == item["Candidate"] and knowledge is not None and knowledge["Candidate"] == active,
                "Journal lacks its paired durable candidate/checkpoint")
        if knowledge is not None:
            require(knowledge["Candidate"] == active or knowledge["Candidate"] == backup,
                    "Journal knowledge does not correspond to current/prior stored active profile")
        receipts = journal.get("Receipts")
        require(isinstance(receipts, dict) and len(receipts) <= 8, "Invalid transaction receipts")
        for name, value in receipts.items():
            file_limit("cache/" + name, identity)
            require(name.endswith(".hbobs"), "Journal receipt is not an engine snapshot")
            digest(value)
    histories = snapshots = measured = 0
    fp = identity["runtimeAdapterFingerprint"]
    prefix = cache_prefix(identity)
    for name, raw in payload.items():
        limit = file_limit(name, identity)
        require(0 < len(raw) <= limit, "Entry exceeds bound: " + name)
        if not name.startswith("cache/"):
            continue
        record = parse(raw)
        require(isinstance(record, dict) and record.get("RuntimeAdapterFingerprint") == fp,
                "Foreign full observation fingerprint: " + name)
        leaf = name[6:]
        if leaf.endswith(".hbobs"):
            allowed = {"Key", "Bands", "Pcm", "Event", "CaptureId", "RuntimeAdapterFingerprint"}
            require(set(record) <= allowed, "Unexpected snapshot members")
            event, pcm = record.get("Event"), record.get("Pcm")
            require(isinstance(event, dict) and event.get("Provenance") == PROVENANCE and
                    isinstance(pcm, list) and len(pcm) == 480 and
                    all(type(v) is int and v == 0 for v in pcm),
                    "Snapshot contains listening PCM or lacks exact engine event provenance")
            event_fields = {"Id","Instance","Phase","Milliseconds","Category","Pan","Confidence","Level","Provenance",
                            "Position","Listener","Units","Version","ListenerYawRadians","ListenerPitchRadians","Generation","Spectrum","Discovery"}
            require(set(event) <= event_fields and event.get("Version")==1 and event.get("Phase")==0 and event.get("Instance")==1 and event.get("Milliseconds")==0 and
                    all(event.get(k) is None for k in ("Position","Listener","Units","ListenerYawRadians","ListenerPitchRadians")) and
                    number(event.get("Level"),0,1) and spectrum_ok(event.get("Spectrum")) and discovery_ok(event.get("Discovery")),
                    "Unexpected or unbounded engine source event data")
            require(leaf == prefix + record.get("Key", "") + ".hbobs", "Snapshot key/filename mismatch")
            capture_id(record.get("CaptureId"))
            bands=record.get("Bands")
            band_fields={"Energy","Pan","Direct","Correlation","Flux","Class"}
            require(isinstance(bands,list) and len(bands)==4 and all(isinstance(b,dict) and set(b)==band_fields and
                all(number(b[k],-1,1) for k in ("Energy","Pan","Direct","Correlation","Flux")) and type(b["Class"]) is int for b in bands),
                "Invalid engine snapshot band data")
            snapshots += 1
            if isinstance(event.get("Spectrum"), list) and len(event["Spectrum"]) == 14 and event.get("Level", 0) > 0:
                measured += 1
        else:
            fields={"Version","CaptureId","GameId","Build","EngineVersion","MiddlewareVersion","Id","Instance","Generation",
                    "Category","Provenance","DurationMs","Complete","Points","Discovery","Downsampled","SessionId","SessionOffsetMs","MetadataConflict","RuntimeAdapterFingerprint"}
            require(set(record) <= fields, "Unexpected history members")
            require(record.get("Version") == 4 and record.get("GameId") == gid and
                    record.get("Build") == identity["build"] and record.get("EngineVersion") == identity["engineVersion"] and
                    record.get("MiddlewareVersion") == identity["runtimeVersion"] and record.get("Provenance") == PROVENANCE,
                    "Foreign history build/runtime")
            cid = capture_id(record.get("CaptureId"))
            require(leaf in (prefix + cid + ".hbeffect", prefix + "F" + fp[:16] + "-" + cid + ".hbeffect"),
                    "History capture/filename mismatch")
            points = record.get("Points")
            require(isinstance(points, list) and 1 <= len(points) <= 128, "Invalid history point count")
            point_fields={"OffsetMs","Level","Pan","Confidence","Spectrum","RelativePosition","Units","Concurrent"}
            require(discovery_ok(record.get("Discovery")) and all(isinstance(q,dict) and set(q) <= point_fields and
                        number(q.get("Level"),0,1) and spectrum_ok(q.get("Spectrum")) and
                        (q.get("RelativePosition") is None or isinstance(q["RelativePosition"],list) and len(q["RelativePosition"])==3 and
                         all(number(v,-1e6,1e6) for v in q["RelativePosition"])) and
                        (q.get("Units") is None or isinstance(q["Units"],str) and len(q["Units"])<=20)
                        for q in points), "Unexpected history point or discovery data")
            histories += 1
            if record.get("Complete") is True and any(isinstance(q.get("Spectrum"),list) and len(q["Spectrum"])==14 and q.get("Level",0)>0 for q in points):
                measured += 1
    require(measured > 0, "No measured positive isolated-source observations to preserve")
    return {"activePresent": active_raw is not None, "activeSha256": current, "checkpointPresent": ck is not None,
            "journalPresent": journal is not None, "snapshots": snapshots, "histories": histories}


def inventory(root, identity):
    root = plain_ancestors(root, include_leaf=True)
    gid = identity["gameId"]
    entries = {}
    ignored = {gid+".profile-job.lock", gid+".commit.invalid", gid+".settings"}
    temporary = re.compile(re.escape(gid) + r"\.(?:json|checkpoint|knowledge|commit)\.[a-f0-9]{32}(?:\.pending)?$")
    total=0
    def check_file(path, name):
        nonlocal total
        require(not path.is_symlink(), "Linked profile/cache path")
        require(len(entries)<MAX_FILES,"Profile/cache archive file count exceeded")
        raw, mtime = read_regular(path, file_limit(name, identity))
        total+=len(raw)
        require(total<=MAX_TOTAL,"Profile/cache archive byte bound exceeded")
        entries[name] = (raw, mtime)
    for path in root.iterdir():
        require(not path.is_symlink(), "Linked profile/cache path")
        if path.name == "cache":
            require(path.is_dir(), "Cache must be a directory")
            for item in path.iterdir():
                require(not item.is_symlink() and item.is_file(), "Unexpected cache link/directory")
                # Writer-owned incomplete parts are never archived.
                if item.name.endswith(".hbpart") and item.name.startswith(cache_prefix(identity)):
                    continue
                check_file(item, "cache/" + item.name)
        elif path.name in ignored or temporary.fullmatch(path.name):
            require(path.is_file(), "Unexpected transient link/directory")
            continue
        else:
            check_file(path, path.name)
        require(len(entries) <= MAX_FILES, "Profile/cache archive file count exceeded")
    require(sum(len(raw) for raw, _ in entries.values()) <= MAX_TOTAL, "Profile/cache archive byte bound exceeded")
    return entries


def manifest_entries(entries):
    return {name: {"sha256": sha(raw), "bytes": len(raw), "mtime_ns": mt}
            for name, (raw, mt) in sorted(entries.items())}


def pack(args):
    identity = scope(args)
    root = plain_ancestors(args.root, include_leaf=True)
    output = plain_ancestors(args.output)
    require(root not in output.parents and output != root, "Archive must be outside profile root")
    require(not output.exists() and not output.is_symlink(), "Archive path already exists")
    first = inventory(root, identity)
    payload = {name: raw for name, (raw, _) in first.items()}
    state = validate_payload(payload, identity, args.boundary)
    indexed = manifest_entries(first)
    # Atomic source writes flush before rename. Re-enumerate exact state,
    # including mtimes, to reject a concurrent edit/activation or observer.
    require(indexed == manifest_entries(inventory(root, identity)), "Profile/cache changed during capture; retry at next durable boundary")
    manifest = {"version": 1, "boundary": args.boundary, "identity": identity,
                "state": state, "entries": indexed}
    data = json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode()
    require(len(data) <= MAX_MANIFEST, "Archive manifest exceeds bound")
    def write(z, name, value):
        info = zipfile.ZipInfo(name, date_time=(1980,1,1,0,0,0))
        info.create_system = 3
        info.external_attr = (stat.S_IFREG | 0o600) << 16
        info.compress_type = zipfile.ZIP_DEFLATED
        z.writestr(info, value)
    with open(output, "xb") as f:
        os.chmod(output, 0o600)
        with zipfile.ZipFile(f, "w", allowZip64=False) as z:
            write(z, "manifest.json", data)
            for name, raw in sorted(payload.items()):
                write(z, "payload/" + name, raw)
        f.flush(); os.fsync(f.fileno())
    # If the profiler committed while compression was running, the archive
    # still represents the verified earlier exact state; never mix files.
    raw, _ = read_regular(output, MAX_ZIP)
    print(json.dumps({"archive": str(output), "sha256": sha(raw), "bytes": len(raw), "state": state},
                     sort_keys=True))


def checked_archive(args):
    identity = scope(args)
    raw, _ = read_regular(args.archive, MAX_ZIP)
    require(sha(raw) == digest(args.sha256), "Archive hash mismatch; do not restore")
    import io
    payload = {}
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        infos = z.infolist()
        require(1 <= len(infos) <= MAX_FILES + 1 and len({i.filename for i in infos}) == len(infos),
                "Duplicate or excessive archive entries")
        entries = {i.filename: i for i in infos}
        for info in infos:
            require(stat.S_ISREG(info.external_attr >> 16) and not info.is_dir() and
                    info.compress_type in (zipfile.ZIP_DEFLATED, zipfile.ZIP_STORED) and not (info.flag_bits & 1),
                    "Archive contains non-regular/unsupported entry")
        require("manifest.json" in entries and 0 < entries["manifest.json"].file_size <= MAX_MANIFEST,
                "Invalid archive manifest entry")
        manifest = parse(z.read("manifest.json"))
        require(isinstance(manifest, dict) and manifest.get("version") == 1 and
                manifest.get("boundary") in ("live","quiescent") and manifest.get("identity") == identity,
                "Archive identity does not match fresh binding/model/worker/source receipts")
        expected = manifest.get("entries")
        require(isinstance(expected, dict) and len(expected) <= MAX_FILES and
                set(entries) == {"manifest.json"} | {"payload/" + n for n in expected},
                "Archive contains unexpected or missing entries")
        total = 0
        for name, meta in expected.items():
            limit = file_limit(name, identity)
            require(isinstance(meta,dict) and set(meta)=={"sha256","bytes","mtime_ns"} and
                    type(meta["bytes"]) is int and 0<meta["bytes"]<=limit and
                    type(meta["mtime_ns"]) is int and 0<=meta["mtime_ns"]<=2**63-1,
                    "Invalid entry size/timestamp manifest")
            info = entries["payload/"+name]
            require(info.file_size == meta["bytes"], "ZIP entry size mismatch")
            total += info.file_size
            require(total <= MAX_TOTAL, "Archive expands beyond bounded total")
            value = z.read(info)
            require(len(value)==meta["bytes"] and sha(value)==digest(meta["sha256"]), "Entry integrity mismatch")
            payload[name] = value
    state = validate_payload(payload, identity, manifest["boundary"])
    require(manifest.get("state") == state, "Archive state receipt mismatch")
    return manifest, payload, state


def verify_restore(args):
    manifest, payload, state = checked_archive(args)
    if args.action == "restore":
        target = plain_ancestors(args.target)
        # Never overwrite any root or promote the candidate to active.
        require(not target.exists() and not target.is_symlink(), "Restore target must be a new nonexisting directory")
        target.mkdir(mode=0o700)
        try:
            (target/"cache").mkdir(mode=0o700)
            for name, data in sorted(payload.items()):
                path = target/name
                with open(path, "xb") as stream:
                    os.chmod(path, 0o600)
                    stream.write(data);stream.flush();os.fsync(stream.fileno())
                mt=manifest["entries"][name]["mtime_ns"]
                os.utime(path, ns=(mt,mt), follow_symlinks=False)
            restored=inventory(target,manifest["identity"])
            require(manifest_entries(restored)==manifest["entries"], "Restored bytes/mtime differ; do not resume")
        except Exception as e:
            raise ValueError("Restore incomplete; leave this directory inactive, choose a new empty root") from e
    print(json.dumps({"action": args.action, "archiveSha256": digest(args.sha256),
                      "state": state, "note": "Normal profiler validation/review/CAS required; no activation performed."},
                     sort_keys=True))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="action", required=True)
    for action in ("pack","verify","restore"):
        q=sub.add_parser(action)
        q.add_argument("--binding", required=True, help="fresh qualify-unity-binding-test JSON")
        q.add_argument("--game-executable", required=True)
        q.add_argument("--model-sha", required=True)
        q.add_argument("--worker-sha", required=True)
        q.add_argument("--source-commit", required=True)
        q.add_argument("--game-metadata-sha")
        if action=="pack":
            q.add_argument("--root", required=True)
            q.add_argument("--output", required=True)
            q.add_argument("--boundary", choices=("live","quiescent"), required=True)
        else:
            q.add_argument("--archive", required=True)
            q.add_argument("--sha256", required=True, help="independently recorded external archive SHA256")
            if action=="restore":q.add_argument("--target", required=True)
    args=p.parse_args(argv)
    if args.action=="pack": pack(args)
    else: verify_restore(args)


if __name__=="__main__":
    try: main()
    except (OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError, zipfile.BadZipFile) as e:
        print(f"Refused: {e}", file=sys.stderr);sys.exit(2)
