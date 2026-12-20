import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(__file__))

import snbt
from build_chapter import build

HEX16 = re.compile(r"^[0-9A-F]{16}$")

DEFINITION = {
    "filename": "testchapter",
    "title": "Test Chapter",
    "subtitle": "A chapter for tests",
    "quests": [
        {
            "key": "q1",
            "title": "First Quest",
            "desc": "Gather brass.",
            "tasks": [{"type": "item", "item": "create:brass_ingot", "count": 4}],
            "rewards": {
                "xp": 100,
                "xp_levels": 2,
                "items": ["minecraft:bread", {"item": "create:andesite_alloy", "count": 3}],
                "table": "26420CEB0F9C9093",
            },
        },
        {
            "key": "q2",
            "title": "Second Quest",
            "depends": ["q1"],
            "tasks": [{"type": "checkmark"}],
            "rewards": {
                "xp": 50,
                "items": [("minecraft:apple", 5)],
                "table": 2756780125622931603,
                "table_kind": "choice",
            },
        },
    ],
}


def _build():
    chapter_text, lang = build(DEFINITION)
    return snbt.loads(chapter_text), lang, chapter_text


def test_build_structure():
    ch, lang, _ = _build()
    assert HEX16.match(ch["id"]), ch["id"]
    assert ch["filename"] == "testchapter"
    q1, q2 = ch["quests"]
    assert HEX16.match(q1["id"]) and HEX16.match(q2["id"])
    assert q1["id"] != q2["id"]

    # dependency wiring: q2 depends on q1's auto-assigned id; q1 has none
    assert q2["dependencies"] == [q1["id"]]
    assert "dependencies" not in q1

    # lang coverage for chapter + both quest titles (+ desc)
    assert lang[f"chapter.{ch['id']}.title"] == "Test Chapter"
    assert lang[f"chapter.{ch['id']}.chapter_subtitle"] == "A chapter for tests"
    assert lang[f"quest.{q1['id']}.title"] == "First Quest"
    assert lang[f"quest.{q2['id']}.title"] == "Second Quest"
    assert lang[f"quest.{q1['id']}.quest_desc"] == "Gather brass."

    # task normalization: convenience item form -> item stack, auto id
    t = q1["tasks"][0]
    assert t["type"] == "item"
    assert t["item"] == {"count": 4, "id": "create:brass_ingot"}
    assert HEX16.match(t["id"])
    assert q2["tasks"][0]["type"] == "checkmark"
    assert HEX16.match(q2["tasks"][0]["id"])

    # reward bundles on q1: xp + xp_levels + 2 items + 1 random table pull
    r1 = q1["rewards"]
    types1 = [r["type"] for r in r1]
    assert types1.count("xp") == 1 and types1.count("xp_levels") == 1
    assert types1.count("item") == 2
    assert types1.count("random") == 1
    xp = next(r for r in r1 if r["type"] == "xp")
    assert xp["xp"] == 100
    xpl = next(r for r in r1 if r["type"] == "xp_levels")
    assert xpl["xp_levels"] == 2
    rand = next(r for r in r1 if r["type"] == "random")
    assert rand["table_id"] == int("26420CEB0F9C9093", 16)  # hex string -> decimal long
    assert rand["exclude_from_claim_all"] is True
    bread = next(r for r in r1 if r["type"] == "item" and r["item"]["id"] == "minecraft:bread")
    assert bread["item"]["count"] == 1 and "count" not in bread  # qty 1 -> no outer count
    alloy = next(r for r in r1 if r["type"] == "item" and r["item"]["id"] == "create:andesite_alloy")
    assert alloy["count"] == 3  # qty > 1 -> outer count multiplier

    # q2: decimal int table id + choice kind
    r2 = q2["rewards"]
    choice = next(r for r in r2 if r["type"] == "choice")
    assert choice["table_id"] == 2756780125622931603
    apple = next(r for r in r2 if r["type"] == "item")
    assert apple["count"] == 5

    # every emitted compound has unique 16-hex ids for id-bearing objects
    all_ids = [ch["id"], q1["id"], q2["id"], t["id"], q2["tasks"][0]["id"]]
    all_ids += [r["id"] for r in r1] + [r["id"] for r in r2]
    assert len(all_ids) == len(set(all_ids)), "duplicate ids emitted"


def test_table_id_emitted_as_nbt_long():
    # FTB Quests reads reward table_id with CompoundTag.getLong (verified in
    # RandomReward bytecode) and its own writer emits <n>L. A plain int would
    # serialize as an IntTag — wrong NBT type for a getLong read.
    _, _, text = _build()
    ids = re.findall(r"table_id: (\S+)", text)
    assert ids, "expected table_id rewards in the test chapter"
    for tid in ids:
        assert tid.endswith("L"), f"table_id must be an NBT long, got {tid}"


def test_deterministic():
    a, la = build(DEFINITION)
    b, lb = build(DEFINITION)
    assert a == b
    assert la == lb


def test_explicit_ids_and_positions():
    d = json.loads(json.dumps(DEFINITION))
    d["id"] = "AAAAAAAAAAAAAAAA"
    d["quests"][0]["id"] = "BBBBBBBBBBBBBBBB"
    d["quests"][0]["x"] = 1.5
    d["quests"][0]["y"] = -2.5
    text, _ = build(d)
    ch = snbt.loads(text)
    assert ch["id"] == "AAAAAAAAAAAAAAAA"
    assert ch["quests"][0]["id"] == "BBBBBBBBBBBBBBBB"
    assert ch["quests"][0]["x"] == 1.5
    assert ch["quests"][0]["y"] == -2.5


def test_bad_dependency_key_fails():
    d = json.loads(json.dumps(DEFINITION))
    d["quests"][1]["depends"] = ["nonexistent"]
    try:
        build(d)
        raise AssertionError("expected ValueError for unknown dependency key")
    except ValueError:
        pass


def test_layout_separates_dependent_quests():
    ch, _, _ = _build()
    q1, q2 = ch["quests"]
    assert (q1["x"], q1["y"]) != (q2["x"], q2["y"]), "quests would overlap"


def test_missing_titles_raise():
    d = json.loads(json.dumps(DEFINITION))
    del d["title"]
    try:
        build(d)
        raise AssertionError("expected ValueError for missing chapter title")
    except ValueError:
        pass
    d = json.loads(json.dumps(DEFINITION))
    del d["quests"][0]["title"]
    try:
        build(d)
        raise AssertionError("expected ValueError for missing quest title")
    except ValueError:
        pass
