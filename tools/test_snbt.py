import os
import sys

sys.path.insert(0, os.path.dirname(__file__))

import snbt

# A snippet in the mixed style FTB Quests actually emits: newline-separated
# compound entries in places, comma-separated in others, L/d suffixes.
SAMPLE = """{
    id: "00000000000A0001"
    x: 0.0d
    y: 0.0d
    tasks: [{
        count: 8L
        id: "221CA5ABE26A1690"
        item: { count: 1, id: "minecraft:oak_log" }
        type: "item"
    }]
}"""


def test_parse_structure():
    obj = snbt.loads(SAMPLE)
    assert obj["id"] == "00000000000A0001"
    assert obj["x"] == 0.0
    assert isinstance(obj["x"], float)
    task = obj["tasks"][0]
    assert task["count"] == 8
    assert task["type"] == "item"
    assert task["item"]["id"] == "minecraft:oak_log"
    assert task["item"]["count"] == 1


def test_roundtrip_preserves_values():
    obj = snbt.loads(SAMPLE)
    again = snbt.loads(snbt.dumps(obj))
    assert again == obj


def test_parses_skybound_style_no_commas():
    # Real Skybound style: list elements and compound entries separated by
    # newlines only (no commas), quoted keys with ':' must parse.
    src = """{
        id: "ABC"
        icon: {
            components: {
                "ftbquests:icon": "cas:textures/quest/sky_logo.png"
            }
            id: "ftbquests:custom_icon"
        }
        dependencies: [
            "AAA"
            "BBB"
        ]
        weight: 0.75f
    }"""
    obj = snbt.loads(src)
    assert obj["id"] == "ABC"
    assert obj["icon"]["components"]["ftbquests:icon"] == "cas:textures/quest/sky_logo.png"
    assert obj["dependencies"] == ["AAA", "BBB"]
    assert obj["weight"] == 0.75


def test_long_suffix():
    # FTB Quests reads some fields with CompoundTag.getLong (reward table_id,
    # KillTask value) and its own writer emits those as <n>L — an IntTag there
    # is the wrong NBT type. snbt.Long pins the long tag through dumps().
    out = snbt.dumps({"table_id": snbt.Long(12297829382473034410), "count": 8})
    assert "table_id: 12297829382473034410L" in out
    assert "count: 8" in out
    assert "count: 8L" not in out  # plain ints stay plain (getInt fields)
    assert snbt.loads(out) == {"table_id": 12297829382473034410, "count": 8}