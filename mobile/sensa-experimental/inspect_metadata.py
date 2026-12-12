#!/usr/bin/env python3
"""Validate metadata JSON or recorded OpenNOW-style metadata reply reports. Offline only."""
import argparse
import json
from pathlib import Path

MAX_METADATA = 4096
MAX_CHUNK = 50


def reply(report, command):
    if not 6 <= len(report) <= 64 or report[0] != 1 or report[2:5] != bytes([0, 1, command]):
        raise ValueError("Unexpected metadata reply header")
    end = report[1] + 1
    if not 6 <= end <= len(report):
        raise ValueError("Invalid metadata reply length")
    return report[5:end]


def reassemble(reports):
    reports = iter(reports)
    length = reply(next(reports, b""), 0x90)
    if len(length) != 2:
        raise ValueError("Missing metadata length")
    size = int.from_bytes(length, "big")
    if not 1 <= size <= MAX_METADATA:
        raise ValueError("Unsupported metadata size")
    payload = bytearray()
    for report in reports:
        chunk = reply(report, 0x91)
        if len(chunk) < 4:
            raise ValueError("Missing metadata chunk")
        offset, count = int.from_bytes(chunk[:2], "big"), chunk[2]
        if offset != len(payload) or count != len(chunk) - 3 or not 1 <= count <= MAX_CHUNK:
            raise ValueError("Unexpected metadata offset or count")
        if offset + count > size:
            raise ValueError("Metadata exceeds advertised size")
        payload.extend(chunk[3:])
    if len(payload) != size:
        raise ValueError("Incomplete metadata capture")
    return bytes(payload)


def unique_fields(pairs):
    result = {}
    for name, value in pairs:
        if name in result:
            raise ValueError(f"Duplicate metadata key {name!r}")
        result[name] = value
    return result


def reject_constant(value):
    raise ValueError(f"Invalid JSON value {value!r}")


def require_integer(mapping, key, expected):
    value = mapping.get(key)
    if type(value) is not int or value != expected:
        raise ValueError(f"Expected {key}={expected}")


def validate(payload):
    if not 1 <= len(payload) <= MAX_METADATA:
        raise ValueError("Unsupported metadata size")
    root = json.loads(payload.rstrip(b"\0").decode("utf-8"), object_pairs_hook=unique_fields,
                      parse_constant=reject_constant)
    try:
        require_integer(root, "StreamBodyType", 1)
        parts = root["Bodypart"]
        if len(parts) != 2:
            raise ValueError("Expected two bodyparts")
        if "NumberBodyPart" in root:
            require_integer(root, "NumberBodyPart", 2)
        for body, side_id in zip(parts, (216, 116)):
            require_integer(body, "BodypartID", side_id)
            stream = body["StreamCharacteristics"]
            for name, expected in (("Bands", 3), ("Points", 4), ("Transients", 2)):
                require_integer(stream, name, expected)
            values = body["Characteristics"]["ValueReport"]
            if len(values) != 1:
                raise ValueError("Expected one value report per grip")
            require_integer(values[0], "FrequencyMin", 30)
            require_integer(values[0], "FrequencyMax", 400)
    except (AttributeError, KeyError, TypeError) as error:
        raise ValueError("Missing or malformed capability fields") from error
    return root  # Preserve descriptive, vendor-specific and future fields for inspection.


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("json", "replies"))
    parser.add_argument("file", type=Path, help="Metadata JSON or one hex reply per line in request order")
    args = parser.parse_args()
    try:
        if args.mode == "json":
            with args.file.open("rb") as stream:
                payload = stream.read(MAX_METADATA + 1)
        else:
            with args.file.open(encoding="ascii") as stream:
                payload = reassemble(bytes.fromhex(line) for line in stream if line.strip())
        print(json.dumps(validate(payload), ensure_ascii=False, indent=2))
    except (ValueError, OSError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
