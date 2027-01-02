"""Offline metadata-only DnR prerequisite guard; never accesses audio or network."""
from dataclasses import dataclass, replace
from enum import Enum
import re
import operator
from urllib.parse import urlsplit

PINNED_COMMIT = "548ed67df39cac7fcd221e97233d1ee3ee7c1887"
PINNED_SHA256 = "132d4563d92241a4513cf4eba52d4f937198eef0afbe9fb3fa3aaeefd23af987"
CODE_LICENSE_URL = ("https://github.com/kwatcharasupat/divide-and-remaster-v3/blob/"
                    + PINNED_COMMIT + "/dnr-v3/LICENSE")
STEMS = frozenset(("music", "speech", "sfx_fg", "sfx_bg"))
EFFECT_ROLES = frozenset(("sfx_fg", "sfx_bg"))


class Policy(Enum):
    MIXTURE_BY_SA_4 = "cc-by-sa-4.0"
    PERMISSIVE_ONLY = "permissive-input-only"


@dataclass(frozen=True)
class License:
    family: str
    label: str
    url: str
    evidence_ref: str  # reviewer-supplied source-specific documentary evidence
    attribution: str
    rights_holder: str
    reviewed: bool


@dataclass(frozen=True)
class Source:
    source_id: str
    recording_family: str
    roles: frozenset[str]
    recording: License
    content: License  # composition for music; speech/text/effect underlying content otherwise
    review_ref: str  # recording/performer/privacy and ML eligibility review
    ml_review_complete: bool
    aliases: tuple[str, ...] = ()

    def __post_init__(self):
        # Foreground/background are uses of a recording, not distinct rights.
        # Speech and music remain separate source categories.
        if (not isinstance(self.roles, frozenset) or not self.roles
                or not (self.roles <= EFFECT_ROLES or self.roles in (
                    frozenset({"music"}), frozenset({"speech"})))):
            raise ValueError("invalid or mutable source roles")


@dataclass(frozen=True)
class Provenance:
    generator_commit: str
    code_license: License
    dataset_license: License
    generator_source_sha256: str = ""
    # Intentionally separate from source rights and data candidate policy.
    model_provenance_ref: str = ""
    model_distribution_reviewed: bool = False


@dataclass(frozen=True)
class Event:
    stem: str
    source_id: str


@dataclass(frozen=True)
class Decision:
    legal_candidate: bool
    audio_acquisition_allowed: bool
    model_distribution_reviewed: bool
    reasons: tuple[str, ...]


def _nonblank(value):
    return isinstance(value, str) and bool(value.strip())


def _url_path(value):
    if (not _nonblank(value) or any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in value)
            or "\\" in value):
        return None
    try:
        p = urlsplit(value)
        host = p.hostname
        if (p.scheme not in ("http", "https") or not host or p.username or p.password
                or p.port is not None or p.query or p.fragment
                or p.netloc.lower() != host or len(host) > 253 or "." not in host
                or re.fullmatch(r"[0-9.]+", host)
                or not all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", part)
                           for part in host.split("."))
                or not p.path.startswith("/") or any(part in {".", ".."} for part in p.path.split("/"))
                or "//" in p.path or re.search(r"%(?:2f|5c|2e|25|0[0-9a-f]|1[0-9a-f]|7f)|%(?![0-9a-f]{2})", p.path, re.I)):
            return None
        return (host, p.path.rstrip("/"))
    except ValueError:
        return None


def _family_from_url(value):
    parsed = _url_path(value)
    if parsed is None:
        return None
    host, path = parsed
    if host == "creativecommons.org":
        if path in ("/publicdomain/zero/1.0", "/publicdomain/zero/1.0/legalcode"):
            return "CC0-1.0"
        if path.startswith("/publicdomain/mark/"):
            return "PDM"
        match = re.fullmatch(r"/licenses/(by|by-sa|by-nc|by-nd|by-nc-sa|by-nc-nd)/"
                             r"(1\.0|2\.0|2\.5|3\.0|4\.0)(?:/([a-z]{2}))?"
                             r"(?:/legalcode)?", path)
        if match:
            family, version, port = match.groups()
            # Exact port set observed in the official raw FMA metadata panel.
            # Other jurisdictions are not guessed from syntactically valid URLs.
            if port and (version == "4.0" or port not in _PORT_NAMES):
                return None
            return f"CC-{family.upper()}-{version}"
        return None
    if host in {"apache.org", "www.apache.org"} and path in {"/licenses/LICENSE-2.0", "/licenses/LICENSE-2.0.txt"}:
        return "Apache-2.0"  # explicit reviewed data license, not inferred from generator code
    if host == "artlibre.org" and path == "/licence/lal/en":
        return "FAL-1.3"  # primary text is specifically FAL 1.3
    return None


_PORT_NAMES = {
    "us": "united states", "uk": "uk: england", "ca": "canada",
    "fi": "finland", "fr": "france", "nl": "netherlands",
    "ro": "romania", "pt": "portugal", "it": "italy", "de": "germany",
}


def _label_matches(lic):
    """Recognize exact canonical names or documented FMA aliases, not arbitrary labels."""
    label = " ".join(lic.label.casefold().split()) if isinstance(lic.label, str) else ""
    actual = _family_from_url(lic.url)
    if not actual:
        return False
    if label == actual.casefold():
        return True
    if actual == "CC0-1.0":
        return label in {"cc0 1.0 universal", "cc0 1.0"}
    if actual == "Apache-2.0":
        return label in {"apache license 2.0", "apache license, version 2.0", "apache license v.2.0", "apache license v2.0"}
    if actual == "FAL-1.3":
        return label in {"free art license 1.3", "art libre", "licence art libre 1.3"}
    if not (actual.startswith("CC-BY-") and not any(x in actual for x in ("-NC-", "-ND-"))):
        return False
    version = actual.rsplit("-", 1)[-1]
    path = _url_path(lic.url)[1].split("/")
    port = path[4] if len(path) > 4 and path[4] != "legalcode" else None
    suffix = _PORT_NAMES[port] if port else "international"
    if actual.startswith("CC-BY-SA-"):
        stems = {"attribution-sharealike", "attribution-share alike", "attribution sharealike"}
        abbreviations = {"cc by-sa", "creative commons attribution-sharealike",
                         "creative commons attribution-share alike"}
        generic = version == "4.0" and port is None and label == "attribution-sharealike"
    else:
        stems = {"attribution"}
        abbreviations = {"cc by", "creative commons attribution"}
        generic = ((version, port, label) in {("4.0", None, "attribution"),
                                               ("3.0", None, "creative commons attribution")})
    # Raw FMA jurisdiction is explicit where the label includes a location.
    # Canonical family IDs above can be paired with reviewed ported URLs.
    return (generic or any(label == f"{base} {version} {suffix}" for base in stems | abbreviations)
            or (port is None and any(label == f"{base} {version}" for base in stems | abbreviations)))



def _license_errors(lic, policy):
    if not isinstance(lic, License):
        return ["missing rights record"]
    errors = []
    if not (lic.reviewed is True and _nonblank(lic.evidence_ref) and _nonblank(lic.rights_holder)
            and _nonblank(lic.label)):
        errors.append("missing verified rights provenance")
    lower_label = lic.label.casefold() if isinstance(lic.label, str) else ""
    if re.search(r"non[ -]?commercial|no[ -]?derivatives?|noderivatives|(?:^|[- ])nc(?:[- ]|$)|(?:^|[- ])nd(?:[- ]|$)", lower_label):
        errors.append("restricted declared license label")
    # A public-domain *claim* requires source-specific documentary proof;
    # a PDM label or recording date is not sufficient. PD evidence URL is
    # not itself a standard grant: require actual reviewer evidence reference.
    if lic.family == "PD-verified":
        if (not _url_path(lic.url) or _family_from_url(lic.url) is not None
                or lower_label not in {"public domain", "public domain (independently verified)"}
                or not _nonblank(lic.evidence_ref)):
            errors.append("unresolved public-domain evidence")
        return errors
    actual = _family_from_url(lic.url)
    if actual is None or actual != lic.family or not _label_matches(lic):
        errors.append("unknown or inconsistent license family/URL")
        return errors
    if actual == "CC0-1.0":
        return errors
    if not _nonblank(lic.attribution):
        errors.append("missing attribution")
    if actual == "Apache-2.0":
        # Reviewed source-layer permission with retained attribution; no implied
        # waiver of NOTICE/license terms, compilation or model distribution rights.
        return errors
    if actual.startswith("CC-BY-") and actual.split("-")[-2] == "BY":
        return errors
    if policy is Policy.MIXTURE_BY_SA_4:
        if actual in {"CC-BY-SA-2.0", "CC-BY-SA-2.5", "CC-BY-SA-3.0",
                      "CC-BY-SA-4.0", "FAL-1.3"}:
            return errors
    errors.append("incompatible, restricted, or unverified license")
    return errors


def _source_errors(source, policy):
    errors = []
    if (not source.roles <= STEMS or not _nonblank(source.source_id)
            or not _nonblank(source.recording_family)):
        errors.append("missing source identity/role")
    for layer in ("recording", "content"):
        errors.extend(f"{layer}: {e}" for e in _license_errors(getattr(source, layer), policy))
    if not (source.ml_review_complete is True and _nonblank(source.review_ref)):
        errors.append("ML/performer/privacy review missing")
    return errors


def build_registry(records):
    """Deduplicate exact identity; merge FG/BG *uses*, never rights or families.

    The same canonical recording may appear in both FSD effect pools. Separate
    metadata rows are merged only if every non-role and non-alias field is
    identical. Alias ownership is checked globally even before merging.
    """
    sources = {}
    owners = {}
    for source in records:
        if not isinstance(source, Source):
            raise ValueError("invalid source record")
        for key in (source.source_id, *source.aliases):
            if not _nonblank(key):
                raise ValueError("blank source alias")
            if key in owners and owners[key] != source.source_id:
                raise ValueError(f"conflicting source/alias: {key}")
            owners[key] = source.source_id
        previous = sources.get(source.source_id)
        if previous is None:
            sources[source.source_id] = source
            continue
        if replace(previous, roles=source.roles, aliases=source.aliases) != source:
            raise ValueError(f"conflicting source rights/family: {source.source_id}")
        # Source validates that only FG/BG can be combined. Distinct speech/
        # music identities cannot be laundered through an effects alias.
        sources[source.source_id] = replace(
            previous, roles=previous.roles | source.roles,
            aliases=tuple(dict.fromkeys((*previous.aliases, *source.aliases))),
        )
    return {key: sources[owner] for key, owner in owners.items()}


def _provenance_errors(prov, policy):
    errors = []
    if not isinstance(prov, Provenance):
        return ["missing generator/dataset provenance"]
    if prov.generator_commit != PINNED_COMMIT or prov.generator_source_sha256 != PINNED_SHA256:
        errors.append("unverified generator revision or source hash")
    code = prov.code_license
    # Code permission does not grant rights to data. Explicit evidence plus
    # a recognized code license identity; exact code URL and hash reviewed.
    if not isinstance(code, License) or not (code.reviewed is True
            and code.family == "Apache-2.0"
            and code.label in {"Apache-2.0", "Apache License 2.0", "Apache License, Version 2.0"}
            and code.url == CODE_LICENSE_URL
            and _nonblank(code.evidence_ref) and _nonblank(code.rights_holder)
            and _nonblank(code.attribution)):
        errors.append("missing or unsupported code provenance")
    # The DnR compilation is BY-SA 4.0; even permissive-only source
    # selection does not change the original compilation license.
    errors.extend("dataset: " + e for e in _license_errors(prov.dataset_license, Policy.MIXTURE_BY_SA_4))
    if not isinstance(prov.dataset_license, License) or prov.dataset_license.family != "CC-BY-SA-4.0":
        errors.append("dataset must retain CC BY-SA 4.0 provenance")
    return errors


def filter_pool(ids, registry, policy, *, role):
    """Ordered stable filter; does not change original RNG or eligible duplicates."""
    if not isinstance(policy, Policy) or role not in STEMS:
        raise ValueError("unsupported policy or stem")
    return [key for key in ids if key in registry and role in registry[key].roles
            and not _source_errors(registry[key], policy)]


def preflight(events, registry, provenance, policy):
    """Every event of every stem must pass. This is candidacy, never audio authorization."""
    if not isinstance(policy, Policy):
        raise ValueError("unsupported policy")
    errors = _provenance_errors(provenance, policy)
    seen = set()
    for event in events:
        if event.stem not in STEMS:
            errors.append(f"unexpected stem {event.stem}")
            continue
        seen.add(event.stem)
        source = registry.get(event.source_id)
        if source is None:
            errors.append(f"{event.stem}/{event.source_id}: missing source rights")
            continue
        if event.stem not in source.roles:
            errors.append(f"{event.stem}/{event.source_id}: source role mismatch")
        errors.extend(f"{event.stem}/{event.source_id}: {e}" for e in _source_errors(source, policy))
    if seen != STEMS:
        errors.append("missing required stem evidence")
    model_reviewed = (isinstance(provenance, Provenance)
                      and provenance.model_distribution_reviewed is True
                      and _nonblank(provenance.model_provenance_ref))
    # Deliberate policy invariant for this environment: metadata eligibility
    # is not authority to fetch, decode, generate or acquire ANY audio.
    return Decision(not errors, False, bool(model_reviewed), tuple(errors))


def filter_fma_metadata(rows, registry, policy, *, upstream_license_filter):
    """Replacement for the bypassed upstream metadata-filter step.

    Input rows come from already-loaded metadata, *not* media. Preserve input
    ordering and contents, then apply the existing usage filter and independent
    source rights checks. The caller may not treat these candidates as audio
    authorization. Expected keys: source_id, license_usage, license_family,
    license_url, and license_label; don't infer canonical identity from filename.
    """
    if not isinstance(policy, Policy) or not upstream_license_filter:
        raise ValueError("explicit compatible usage filter and policy required")
    out = []
    for row in rows:
        required = ("source_id", "license_usage", "license_family", "license_url", "license_label")
        if not all(_nonblank(row.get(k)) for k in required):
            continue
        source = registry.get(row["source_id"])
        if (row["license_usage"] not in upstream_license_filter
                or source is None or "music" not in source.roles or _source_errors(source, policy)):
            continue
        verified = source.recording
        # Do not allow supplied metadata to override verified rights.
        if (row["license_family"] != verified.family
                or row["license_url"] != verified.url or row["license_label"] != verified.label):
            continue
        out.append(row)
    return out

def filter_fma_frame(df, registry, policy, *, declared_labels, upstream_license_filter):
    """Bridge the pinned upstream dataframe to the independent metadata guard.

    Original FMA label must come from the independent raw metadata for the
    same exact ID. Upstream load_metadata discarded that label, retaining a
    derived family and URL, so do not substitute the rights record's label.
    Positional selection preserves repeated indices, ordering and duplicates.
    """
    if not upstream_license_filter or not isinstance(policy, Policy):
        raise ValueError("explicit compatible usage filter and policy required")
    accepted_positions = []
    for position, row in enumerate(df.to_dict("records")):
        try:
            tid = operator.index(row["id"])
        except (KeyError, TypeError):
            continue
        if isinstance(row["id"], bool) or tid < 0:
            continue
        key = f"fma:{tid}"
        source = registry.get(key)
        if source is None:
            continue
        candidate = {"source_id": key, "license_usage": row.get("license_usage"),
                     "license_family": source.recording.family,
                     "license_url": row.get("license_url"), "license_label": declared_labels.get(tid)}
        if filter_fma_metadata([candidate], registry, policy, upstream_license_filter=upstream_license_filter):
            accepted_positions.append(position)
    return df.iloc[accepted_positions]
