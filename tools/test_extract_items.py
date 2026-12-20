import os
import sys

sys.path.insert(0, os.path.dirname(__file__))

import pytest

from extract_items import extract, resolve_mods_dir


def test_extract_real_mods():
    try:
        mods = resolve_mods_dir()
    except Exception:
        pytest.skip("game folder config not available")
    if not mods.exists():
        pytest.skip(f"mods dir not found: {mods}")

    items, modids = extract(mods)

    # Top-level jar items (Create + Farmer's Delight).
    assert "create:brass_ingot" in items
    assert "farmersdelight:apple_pie" in items

    # Vanilla items come from the version jar (versions/<ver>/<ver>.jar), not the
    # mods folder — quests legitimately reward vanilla items.
    assert "minecraft:oak_log" in items
    assert "minecraft:bread" in items
    assert "minecraft" in modids

    # Aeronautics lives in a NESTED jar inside create-aeronautics-bundled
    # (META-INF/jarjar/...). Finding it proves the jar-in-jar recursion works.
    assert "aeronautics:white_envelope" in items
    assert any(i.startswith("simulated:") for i in items), "simulated (nested) items missing"
    assert any(i.startswith("offroad:") for i in items), "offroad (nested) items missing"

    # Mod ids are collected too (for the pruned-mod check).
    for mid in ("create", "farmersdelight", "aeronautics", "simulated", "offroad"):
        assert mid in modids, f"modid {mid} missing"