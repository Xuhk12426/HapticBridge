#!/usr/bin/env python3
"""Verify the shared HapticBridge translation catalog and exact Avalonia resource keys.

This structural check does not substitute for a real translated UI rendering.
"""
import hashlib
import html
import json
import re
from pathlib import Path

root = Path(__file__).resolve().parents[1]
catalog_path = root / "mobile/assets/ui-zh-Hans.json"
def unique(pairs):
    result = {}
    for english, chinese in pairs:
        assert english not in result, f"Duplicate label: {english}"
        assert isinstance(chinese, str) and chinese.strip(), f"Empty translation: {english}"
        result[english] = chinese
    return result
catalog = json.loads(catalog_path.read_text(encoding="utf-8"), object_pairs_hook=unique)
keys = {"UiText_" + hashlib.sha256(text.encode("utf-8")).hexdigest()[:16] for text in catalog}
assert len(keys) == len(catalog), "Resource key collision"
refs = set()
for file in (root / "src/HapticBridge.UI/Views").glob("*.axaml"):
    refs.update(re.findall(r"UiText_[0-9a-f]{16}", file.read_text(encoding="utf-8")))
assert refs <= keys, f"Missing localization keys: {refs - keys}"
for text in ("Game library", "AI adaptive profiling", "Controller haptics", "Font", "Language",
             "Search fonts", "Search languages", "No matches"):
    assert catalog[text] != text
print(f"PASS: {len(catalog)} shared Chinese entries; {len(refs)} exact XAML resource references.")

# App-owned declarative labels should use localization resources. Product names,
# physical button legends and multilingual font samples stay invariant.
invariant={"HapticBridge","HapticBridge ","LB / RB → L1 / R1","LT / RT → L2 / R2",
           "Aa · HapticBridge 0123 · 触觉反馈"}
remaining=[]
for file in (root/"src/HapticBridge.UI/Views").glob("*.axaml"):
    for match in re.finditer(r'(?<![\w.])(?:Text|Content|Header|Title|Watermark|PlaceholderText|ToolTip.Tip|AutomationProperties.Name)="([^"{][^"]*)"',file.read_text(encoding="utf-8")):
        value=html.unescape(match[1])
        if re.search(r"[A-Za-z]",value) and value not in invariant:
            remaining.append((file.name,value))
assert not remaining, f"Unlocalized declarative labels: {remaining}"
# Common Compose text wrappers must have a translation entry. Interpolated
# runtime strings and callback data require separate UI tests; never translate
# arbitrary user data to satisfy this static check.
remaining_mobile=[]
for file in (root/"mobile/src/dev/hapticbridge/mobile").glob("*.kt"):
    for match in re.finditer(r'\b(?:Text|Hint|Heading|Action|Toggle|Link|Choice|FeatureStatus)\(\s*("(?:[^"\\]|\\.)*")',file.read_text(encoding="utf-8")):
        try:
            value=json.loads(match[1])
        except json.JSONDecodeError:
            continue
        if "$" not in value and re.search(r"[A-Za-z]",value) and value not in catalog and value not in invariant:
            remaining_mobile.append((file.name,value))
assert not remaining_mobile, f"Unlocalized static Compose labels: {remaining_mobile}"
print("PASS: Windows declarative and common Compose labels covered (excluding invariant names).")
