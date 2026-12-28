#!/usr/bin/env python3
"""Verify the shared HapticBridge translation catalog and exact Avalonia resource keys.

This structural check does not substitute for a real translated UI rendering.
"""
import hashlib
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
assert "移动" not in catalog["Controller haptics"]
print(f"PASS: {len(catalog)} shared Chinese entries; {len(refs)} exact XAML resource references.")
