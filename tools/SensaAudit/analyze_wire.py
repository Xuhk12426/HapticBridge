"""Independently decode captured writer bytes and compare unique pitch assignments."""
import csv
import itertools
import math
import sys
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parent
MODES = {"BASELINE": (30, 30, 1, 0), "SDK_10": (10, 10, 3, 2),
         "OPENNOW_10": (10, 40, 3, 2), "ULTRA": (10, 10, 1, 0),
         "XL_DESIGN": (10, 40, 3, 2), "XL_STREAM": (30, 30, 1, 0),
         "XL_DUAL": (30, 30, 2, 0)}
PITCH_SIGNALS = {"tone_137", "off_grid", "close_7", "close_18", "wide", "fast_chirp",
                 "steps", "am_mod", "ramp", "mixed", "stereo", "switching"}


def decode(hex_data, mode, profile):
    if not hex_data:
        return [([], []), ([], [])]
    b = bytes.fromhex(hex_data)
    period, duration, max_bands, max_events = MODES[mode]
    if profile == "G" and mode == "XL_DESIGN": max_events = 2
    if len(b) not in (20, 64) or b[0] != 2 or b[2:5] != bytes((0, 1, 14)):
        raise ValueError("Invalid header")
    end = b[1] + 1
    if end > len(b) or any(b[end:]): raise ValueError("Invalid report length or padding")
    bits = ''.join(f'{v:08b}' for v in b[5:end]); pos = 0
    def get(n):
        nonlocal pos
        if pos+n > len(bits): raise ValueError("Truncated report")
        result = int(bits[pos:pos+n], 2); pos += n
        return result
    if get(7) != duration: raise ValueError("Unexpected duration")
    grips = []
    for _ in range(2):
        bands, events = [], []
        while len(bands) < 3 and get(1):
            bands.append([(get(6), get(7)) for _ in range(4)])
        while len(events) < 2 and get(1):
            events.append((get(6), get(7), get(7)))
        if len(bands) > max_bands or len(events) > max_events:
            raise ValueError("Mode capability exceeded")
        if any(e[2] >= duration for e in events) or any(a[2] >= b[2] for a, b in zip(events, events[1:])):
            raise ValueError("Invalid event offset")
        grips.append((bands, events))
    if len(bits)-pos >= 8 or any(c != '0' for c in bits[pos:]): raise ValueError("Invalid bit padding")
    return grips


def targets(name, side, t):
    if name == 'tone_137': return [137] if side == 0 else []
    if name == 'off_grid': return [287.3 if side == 0 else 83.6]
    if name == 'close_7': return [173.2, 180.2] if side == 0 else []
    if name == 'close_18': return [192.6, 210.6] if side == 0 else []
    if name == 'wide': return [62.3, 343.8] if side == 0 else []
    if name == 'fast_chirp': return [55+2700*(t % .12)] if side == 0 else []
    if name == 'steps': return [(91,327,146,266)[int(t/.075)%4]] if side == 0 else []
    if name == 'am_mod': return [185.4] if side == 0 else []
    if name == 'ramp': return [242.1] if side == 0 else []
    if name == 'mixed': return [105,277] if side == 0 else [193]
    if name == 'stereo': return [119.7 if side == 0 else 311.2]
    if name == 'switching':
        part = int(t/.055)%4
        return [96] if part == 0 and side == 0 else [296] if part == 1 and side == 1 else []
    return []


def assign(wanted, found):
    # Maximize the number of distinct assignments, then minimize total absolute error.
    if not wanted: return []
    choices = list(range(len(found))) + [-1] * len(wanted)
    candidates = (p for p in itertools.product(choices, repeat=len(wanted))
                  if len([x for x in p if x >= 0]) == len(set(x for x in p if x >= 0)))
    best = min(candidates, key=lambda p: (sum(x < 0 for x in p),
               sum(abs(w-found[x]) for w, x in zip(wanted, p) if x >= 0)))
    return [abs(w-found[x]) if x >= 0 else None for w, x in zip(wanted, best)]


def main():
    output = []
    for version in ('alpha7', 'alpha8', 'corrected'):
        stats = {}
        with (ROOT / f'{version}-wire.tsv').open(encoding='utf-8', newline='') as f:
            for row in csv.DictReader(f, delimiter='\t'):
                name, route = row['signal'], row['route']
                mode, profile = row['mode_profile'].split('/')
                slot = int(row['slot']); period = MODES[mode][0]
                key = (version, name, route, mode, profile)
                s = stats.setdefault(key, dict(reports=0, invalid=0, max_bands=0, max_events=0,
                    target_points=0, matched=0, within_5hz=0, abs_error=0., events=0))
                s['reports'] += 1
                try: grips = decode(row['usb_hex'], mode, profile)
                except ValueError as e:
                    s['invalid'] += 1
                    raise ValueError(f'{key} slot {slot}: {e}') from e
                for side, (bands, events) in enumerate(grips):
                    s['max_bands'] = max(s['max_bands'], len(bands))
                    s['max_events'] = max(s['max_events'], len(events)); s['events'] += len(events)
                    if name not in PITCH_SIGNALS: continue
                    for p in range(4):
                        t = (slot*period+(p+.5)*period/4)/1000
                        want = targets(name, side, t)
                        got = [30+370*band[p][1]/127 for band in bands if band[p][0] > 0]
                        errors = assign(want, got)
                        s['target_points'] += len(errors)
                        s['matched'] += sum(e is not None for e in errors)
                        s['within_5hz'] += sum(e is not None and e <= 5 for e in errors)
                        s['abs_error'] += sum(e for e in errors if e is not None)
        for key, s in stats.items():
            s['matched_mae_hz'] = round(s['abs_error']/s['matched'], 5) if s['matched'] else ''
            del s['abs_error']
            output.append(dict(zip(('version','signal','route','mode','profile'), key), **s))
    with (ROOT / 'wire-analysis.csv').open('w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=output[0]); writer.writeheader(); writer.writerows(output)
    print(f'{len(output)} route/signal summaries; no invalid packets')


if __name__ == '__main__': main()
