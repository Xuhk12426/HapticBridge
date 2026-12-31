"""Shared bounded research-POC disk accounting; no acquisition or training.

The laptop's 200 GB allocation / 25 GB reserve is the default. A caller must
explicitly choose cloud-poc on a smaller managed cloud volume; the measured
capacity ties that run to a concrete allocation. This never bypasses a data,
quality, rights, or model acceptance gate.
"""
import pathlib
import shutil
import stat

LOCAL = "local-200gb"
CLOUD = "cloud-poc"
POLICIES = (LOCAL, CLOUD)
LOCAL_ALLOCATION = 200_000_000_000
LOCAL_RESERVE = 25_000_000_000
CLOUD_MIN_RESERVE = 2_000_000_000
CHECKPOINT_RESERVE = 1_000_000_000
FRAMES = 2_880_000
ROLES = ("baseline", "clean", "foreground", "candidate")


def policy_limits(policy, usage):
    if policy == LOCAL:
        allocation, reserve = LOCAL_ALLOCATION, LOCAL_RESERVE
    elif policy == CLOUD:
        allocation = min(LOCAL_ALLOCATION, int(usage.total))
        # At least two decimal GB or one tenth of this managed volume, rounded up.
        reserve = max(CLOUD_MIN_RESERVE, (allocation + 9) // 10)
        if reserve >= allocation:
            raise ValueError("Cloud volume too small for bounded POC reserve")
    else:
        raise ValueError("Unknown prototype storage policy")
    return {"storage_policy": policy, "allocation_bytes": allocation, "free_reserve_bytes": reserve}


def volume_check(path, policy, committed, remaining, expected_limits=None):
    if min(committed, remaining) < 0:
        raise ValueError("Invalid negative prototype storage accounting")
    usage = shutil.disk_usage(path)
    limits = policy_limits(policy, usage)
    if expected_limits is not None and limits != expected_limits:
        raise ValueError("Resume storage policy/allocation differs from frozen run")
    allocation = limits["allocation_bytes"]
    reserve = limits["free_reserve_bytes"]
    if committed + remaining + reserve > allocation:
        label = "200 GB" if policy == LOCAL else f"{allocation} byte cloud"
        raise ValueError(f"Selected DnR + private prototype outputs + reserve exceed the {label} allocation")
    if usage.free < reserve + remaining:
        raise ValueError(f"Insufficient output volume free space: require {reserve + remaining} bytes including {reserve} byte reserve")
    return limits


def regular_bytes(folder):
    """Count only an owned tree, refusing symlinks and reparse points."""
    import os
    folder = pathlib.Path(folder)
    if folder.is_symlink():
        raise ValueError("Private prototype output cannot be linked")
    if not folder.exists():
        return 0
    st = folder.lstat()
    if not stat.S_ISDIR(st.st_mode) or getattr(st, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0):
        raise ValueError("Private prototype output must be an unlinked directory")
    used = 0
    for directory, dirs, files in os.walk(folder, followlinks=False):
        for name in dirs + files:
            p = pathlib.Path(directory) / name
            st = p.lstat()
            if stat.S_ISLNK(st.st_mode) or getattr(st, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0):
                raise ValueError("Private prototype output cannot contain symlink/reparse points")
            if name in files:
                if not stat.S_ISREG(st.st_mode):
                    raise ValueError("Nonregular private prototype output")
                used += st.st_size
    return used


def remaining_output_bytes(output, test_scene_ids, models, rendered, frames=FRAMES):
    """Credit only exact-sized canonical output files of the same resumed run.

    Already written files will still undergo exact hash/renderer verification
    by the trainer; a corrupt file stops evaluation, never silently replaces
    it. Other files (including partial writes) count as committed bytes but do
    not earn a credit. Leave a separate 1 GB allocation for checkpoints,
    receipts and temporary renderer verification.
    """
    if frames <= 0:
        raise ValueError("Invalid renderer frame count")
    scenes, candidates = tuple(test_scene_ids), tuple(models)
    if len(set(scenes)) != len(scenes) or len(set(candidates)) != len(candidates):
        raise ValueError("Duplicate expected POC output identity")
    # Trusted scene/model names from the independently validated manifest/CLI.
    if any(not str(s).isdigit() for s in scenes) or any(c not in ("cascade", "direct", "complex") for c in candidates):
        raise ValueError("Invalid expected POC output identity")
    size = frames * 4
    estimated = len(scenes) * len(candidates) * len(ROLES) * size * (2 if rendered else 1) + CHECKPOINT_RESERVE
    if output is None:
        return estimated
    folder = pathlib.Path(output) / "renderer-inputs"
    if folder.is_symlink():
        raise ValueError("Invalid linked renderer output directory")
    if not folder.exists():
        return estimated
    st = folder.lstat()
    if not stat.S_ISDIR(st.st_mode) or getattr(st, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0):
        raise ValueError("Invalid linked or non-directory renderer output")
    credited = 0
    for scene in scenes:
        for model in candidates:
            for role in ROLES:
                name = folder / f"{model}-{scene}-0-{role}.pcm"
                paths = (name, name.with_suffix(".rendered.raw")) if rendered else (name,)
                for path in paths:
                    if path.is_symlink():
                        raise ValueError("Invalid linked renderer output")
                    if path.exists():
                        st = path.lstat()
                        if not stat.S_ISREG(st.st_mode) or getattr(st, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0):
                            raise ValueError("Invalid renderer output file")
                        if st.st_size == size:
                            credited += size
    return estimated - credited
