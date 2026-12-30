"""Prove pinned early-return defect without executing upstream source."""
import ast
import hashlib
from pathlib import Path

COMMIT = "548ed67df39cac7fcd221e97233d1ee3ee7c1887"
SHA256 = "132d4563d92241a4513cf4eba52d4f937198eef0afbe9fb3fa3aaeefd23af987"
PATH = "dnr-v3/src/organize/datasets/fma.py"


def locate_defect(data):
    if hashlib.sha256(data).hexdigest() != SHA256:
        raise ValueError("unreviewed upstream source bytes")
    module = ast.parse(data)
    organizer = next(x for x in module.body if isinstance(x, ast.FunctionDef) and x.name == "organize_split")
    loop = next(x for x in organizer.body if isinstance(x, ast.For))
    load, ret, license_filter, *_ = loop.body
    assert isinstance(load, ast.Assign) and isinstance(load.value, ast.Call)
    assert isinstance(load.value.func, ast.Name) and load.value.func.id == "load_metadata"
    assert isinstance(ret, ast.Return) and isinstance(ret.value, ast.Name) and ret.value.id == "df"
    assert isinstance(license_filter, ast.If) and "license_filter" in ast.unparse(license_filter.test)
    caller = next(x for x in module.body if isinstance(x, ast.FunctionDef) and x.name == "organize_fma")
    assert any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
               and n.func.id == "organize_split" for n in ast.walk(caller))
    assert any(isinstance(n, ast.Call) and ast.unparse(n.func) == "pd.concat"
               for n in ast.walk(caller))
    return {"unconditional_return_line": ret.lineno, "unreachable_filter_line": license_filter.lineno,
            "caller_line": caller.lineno, "caller_requires_dataframes": True}


def metadata_fixture(rows, allowed, corrected):
    """Minimal independent reproduction; only simple data, never upstream code."""
    df = list(rows)
    if not corrected:
        return df
    return [row for row in df if row[1] in allowed]




# An exact, text-only adapter for the pinned file. The original organizer
# performed audio work below a dead return; this local prerequisite deliberately
# disables those entry points and exposes only the candidate metadata path.
METADATA_ADAPTER = '''def organize_metadata_split(split: str, cfg: DictConfig, rights_registry, rights_policy, declared_labels):
    """HapticBridge adaptation: metadata candidacy ONLY, no media processing."""
    from neural.research.dnr_license_guard.guard import filter_fma_frame

    usage_filter = cfg.fma.get("license_filter", None)
    if not usage_filter:
        raise ValueError("Explicit FMA license_filter is required")
    frames = []
    for raw_cfg in cfg.splits[split]:
        df = load_metadata(split=split, cfg=cfg, src_cfg=raw_cfg)
        df = df[df.license_usage.isin(usage_filter)]
        df = filter_fma_frame(
            df, rights_registry, rights_policy,
            declared_labels=declared_labels, upstream_license_filter=usage_filter,
        )
        frames.append(df)
    if not frames:
        raise ValueError("No FMA metadata source configured")
    return pd.concat(frames)


def organize_split(split: str, cfg: DictConfig, parallel=True) -> None:
    raise RuntimeError("Audio organization disabled: metadata-only prerequisite")
'''


def adapt_source(data):
    """Produce local metadata-only patch bytes; never imports/executes source."""
    locate_defect(data)
    text = data.decode("utf-8")
    module = ast.parse(text)
    split = next(n for n in module.body if isinstance(n, ast.FunctionDef) and n.name == "organize_split")
    caller = next(n for n in module.body if isinstance(n, ast.FunctionDef) and n.name == "organize_fma")
    lines = text.splitlines(keepends=True)
    body = "".join(lines[caller.lineno-1:caller.end_lineno])
    # The caller remains a summary; remove preface (unverified side effects)
    # and route all raw configs through the guarded, explicitly metadata path.
    body = body.replace('def organize_fma(cfg: DictConfig) -> None:',
                        'def organize_fma_metadata(cfg: DictConfig, rights_registry, rights_policy, declared_labels) -> None:', 1)
    body = body.replace('Main entry point for organizing the FMA dataset.', 'Metadata compatibility summary only; no generation.', 1)
    body = body.replace('    preface(cfg)\n', '', 1)
    call = 'df = organize_split(split=split, cfg=cfg)'
    assert body.count(call) == 1
    body = body.replace(call, '''df = organize_metadata_split(
            split, cfg, rights_registry, rights_policy, declared_labels,
        )''', 1)
    body += '''\n\n\ndef organize_fma(cfg: DictConfig) -> None:
    raise RuntimeError("Audio generation disabled: metadata-only prerequisite")
'''
    adapted = ("# HapticBridge local metadata-only adaptation of Apache-2.0 licensed upstream.\n"
               "# Upstream source: https://github.com/kwatcharasupat/divide-and-remaster-v3\n"
               "# Pinned revision: " + COMMIT + "\n"
               + "".join(lines[:split.lineno-1]) + METADATA_ADAPTER + "\n\n"
               + "".join(lines[split.end_lineno:caller.lineno-1]) + body
               + "".join(lines[caller.end_lineno:]))
    verify_adapted_source(adapted)
    return adapted


def verify_adapted_source(text):
    module = ast.parse(text)
    functions = {n.name:n for n in module.body if isinstance(n, ast.FunctionDef)}
    for disabled in ("organize_split", "organize_fma"):
        fn = functions[disabled]
        assert len(fn.body) == 1 and isinstance(fn.body[0], ast.Raise)
    fn = functions["organize_metadata_split"]
    loop = next(n for n in fn.body if isinstance(n, ast.For))
    load, original_filter, guarded_filter, append = loop.body
    assert ast.unparse(load.value.func) == "load_metadata"
    assert ast.unparse(original_filter.value) == "df[df.license_usage.isin(usage_filter)]"
    assert ast.unparse(guarded_filter.value.func) == "filter_fma_frame"
    assert ast.unparse(append.value) == "frames.append(df)"
    assert len([n for n in ast.walk(fn) if isinstance(n, ast.Return)]) == 1
    assert isinstance(fn.body[-1], ast.Return) and ast.unparse(fn.body[-1].value) == "pd.concat(frames)"
    assert all(not isinstance(n, ast.Return) for n in ast.walk(loop))
    call_names = {ast.unparse(n.func) for n in ast.walk(fn) if isinstance(n, ast.Call)}
    assert call_names == {"cfg.fma.get", "ValueError", "load_metadata", "df.license_usage.isin",
                          "filter_fma_frame", "frames.append", "pd.concat"}
    summary = functions["organize_fma_metadata"]
    names = {ast.unparse(n.func) for n in ast.walk(summary) if isinstance(n, ast.Call)}
    assert "organize_metadata_split" in names and "organize_split" not in names and "preface" not in names
    return {"metadata_filter_before_return": True, "metadata_summary_separate": True,
            "audio_organizer_entrypoints_disabled": True}


def make_patch(data):
    import difflib
    return "".join(difflib.unified_diff(
        data.decode("utf-8").splitlines(keepends=True), adapt_source(data).splitlines(keepends=True),
        fromfile="a/"+PATH, tofile="b/"+PATH, n=0,
    ))


def audit_manifest_nonempty(path):
    """Check exact already acquired *metadata* archive only; no extraction."""
    import tarfile
    import csv
    import io
    from collections import Counter, defaultdict
    from guard import License, Source, build_registry, filter_pool, Policy
    expected = "777202b3c9d12e610c6f0c6567dbf1a0af5e81c7f02f7ccb4d6f8d390cd4fe05"
    with Path(path).open("rb") as handle:
        if hashlib.file_digest(handle, "sha256").hexdigest() != expected:
            raise ValueError("unrecognized DnR metadata archive")
    stems = {"music.csv", "speech.csv", "sfx_fg.csv", "sfx_bg.csv"}
    splits = {"train":6000, "val":600, "test":1200}
    seen, empty = set(), []
    counts = Counter()
    effect_roles = defaultdict(set)
    with tarfile.open(path, "r:gz") as archive:
        for m in archive:
            parts = m.name.split("/")
            if len(parts) != 5 or parts[:2] != ["multi", "manifest"]:
                continue
            _, _, split, scene, stem = parts
            if split not in splits or not scene.isdigit() or stem not in stems or not m.isfile() or m.size > 100000:
                raise ValueError("unexpected manifest member")
            key = split, scene, stem
            if key in seen:
                raise ValueError("duplicate manifest member")
            seen.add(key)
            counts[split, stem] += 1
            with io.TextIOWrapper(archive.extractfile(m), encoding="utf8") as f:
                rows = csv.DictReader(f)
                first = next(rows, None)
                if first is None:
                    empty.append(key)
                elif stem in ("sfx_fg.csv", "sfx_bg.csv"):
                    import itertools
                    for row in itertools.chain((first,), rows):
                        effect_path = row["file"]
                        if "/effects-fsd50k/" in effect_path:
                            effect_roles[effect_path].add(stem.removesuffix(".csv"))
    assert counts == {(split, stem):n for split,n in splits.items() for stem in stems}
    # Do NOT fabricate rights from official manifests. Use these actual path
    # identities solely to prove that role merging works on real metadata.
    unknown = License("unknown", "unknown", "", "", "", "", False)
    occurrences = [Source(path, path, frozenset({role}), unknown, unknown, "", False)
                   for path, roles in effect_roles.items() for role in sorted(roles)]
    registry = build_registry(occurrences)
    overlap = sum(len(roles) == 2 for roles in effect_roles.values())
    assert overlap == 15716
    assert len(registry) == len(effect_roles)
    assert all(registry[path].roles == frozenset(roles) for path, roles in effect_roles.items())
    candidates = sum(len(filter_pool([path for path, roles in effect_roles.items() if role in roles],
                                     registry, Policy.MIXTURE_BY_SA_4, role=role))
                     for role in ("sfx_fg", "sfx_bg"))
    assert candidates == 0, "Unreviewed real paths must never become candidates"
    return {"manifest_count": len(seen), "empty_manifests": empty,
            "fsd_unique_effect_paths": len(effect_roles), "fsd_shared_fg_bg_paths": overlap,
            "unreviewed_actual_effect_candidates": candidates}

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--check-patch", type=Path)
    parser.add_argument("--metadata", type=Path)
    args = parser.parse_args()
    data = args.source.read_bytes()
    print(locate_defect(data))
    print(verify_adapted_source(adapt_source(data)))
    rows = [(1, "com"), (2, "nc"), (3, "unknown")]
    print("before:", metadata_fixture(rows, {"com"}, False))
    print("after:", metadata_fixture(rows, {"com"}, True))
    if args.check_patch:
        assert args.check_patch.read_text() == make_patch(data), "patch differs from pinned adaptation"
        print("exact patch matches")
    if args.metadata:
        print(audit_manifest_nonempty(args.metadata))
