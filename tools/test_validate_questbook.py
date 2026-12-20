import os
import re
import sys

sys.path.insert(0, os.path.dirname(__file__))

from validate_questbook import validate


def _write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_fixture_catches_bad_refs(tmp_path):
    quests = tmp_path / "quests"
    valid = tmp_path / "valid-items.txt"
    valid.write_text("create:brass_ingot\nminecraft:stone\n", encoding="utf-8")

    # Reward table: id hex 26420CEB0F9C9093 -> decimal 2756780125622931603
    _write(quests / "reward_tables" / "good_table.snbt", """{
\tchance: 1.0f
\tid: "26420CEB0F9C9093"
\titems: [{ count: 1, id: "create:brass_ingot" }]
}""")

    _write(quests / "chapters" / "demo.snbt", """{
\tid: "DEMOCHAPTER000001"
\tquests: [
\t\t{
\t\t\tid: "QUEST0000000001"
\t\t\ttasks: [{
\t\t\t\tcount: 1
\t\t\t\tid: "TASK0000000001"
\t\t\t\titem: { count: 4, id: "create:brass_ingot" }
\t\t\t\ttype: "item"
\t\t\t}]
\t\t\trewards: [
\t\t\t\t{ id: "REWARD000000001", type: "xp" }
\t\t\t\t{ exclude_from_claim_all: true, id: "REWARD000000002", table_id: 2756780125622931603L, type: "random" }
\t\t\t\t{ id: "REWARD000000003", table_id: 999L, type: "random" }
\t\t\t]
\t\t}
\t\t{
\t\t\tid: "QUEST0000000002"
\t\t\ttasks: [{
\t\t\t\tcount: 1
\t\t\t\tid: "TASK0000000002"
\t\t\t\titem: { count: 1, id: "notamod:not_a_real_item" }
\t\t\t\ttype: "item"
\t\t\t}]
\t\t\tdependencies: ["MISSINGQUEST0000001"]
\t\t}
\t]
}""")

    problems = validate(quests, valid)

    kinds = {p.kind for p in problems}
    assert "unknown_item" in kinds, problems
    bad_item = next(p for p in problems if p.kind == "unknown_item")
    assert "notamod:not_a_real_item" in bad_item.detail
    assert "create:brass_ingot" not in " ".join(p.detail for p in problems if p.kind == "unknown_item")

    assert "broken_table_ref" in kinds, problems
    table_p = next(p for p in problems if p.kind == "broken_table_ref")
    assert "999" in table_p.detail

    assert "broken_dependency" in kinds, problems
    dep_p = next(p for p in problems if p.kind == "broken_dependency")
    assert "MISSINGQUEST0000001" in dep_p.detail

    # The good refs must NOT be flagged.
    assert not any(p.kind == "broken_table_ref" and "2756780125622931603" in p.detail for p in problems)


def test_lang_coverage(tmp_path):
    """missing_chapter_title is critical; blank quests are info only.

    Reality check (see ledger): FTB Quests lang keys are optional — Skybound
    ships 119 quests with no title/subtitle/desc. So blank quests must NOT
    block; a chapter with no lang title must.
    """
    quests = tmp_path / "quests"
    valid = tmp_path / "valid-items.txt"
    valid.write_text("", encoding="utf-8")

    _write(quests / "lang" / "en_us.snbt", """{
\tchapter.AAAA000000000001.title: "Titled Chapter"
\tquest.BBBB000000000001.title: "Named Quest"
}""")

    _write(quests / "chapters" / "a.snbt", """{
\tid: "AAAA000000000001"
\tquests: [
\t\t{ id: "BBBB000000000001" }
\t\t{ id: "BBBB000000000002" }
\t]
}""")

    _write(quests / "chapters" / "b.snbt", """{
\tid: "AAAA000000000002"
\tquests: [
\t\t{ id: "BBBB000000000003" }
\t]
}""")

    problems = validate(quests, valid)

    ch_title = [p for p in problems if p.kind == "missing_chapter_title"]
    assert len(ch_title) == 1, problems
    assert "AAAA000000000002" in ch_title[0].detail
    assert "AAAA000000000001" not in ch_title[0].detail  # titled chapter not flagged

    blank = {p.detail for p in problems if p.kind == "blank_quest"}
    assert any("BBBB000000000002" in d for d in blank), problems
    assert any("BBBB000000000003" in d for d in blank), problems
    assert not any("BBBB000000000001" in d for d in blank), problems  # titled quest not flagged

    # blank_quest must be info, not critical.
    from validate_questbook import CRITICAL_KINDS
    assert "blank_quest" not in CRITICAL_KINDS
    assert "missing_chapter_title" in CRITICAL_KINDS


def test_table_entries_validated(tmp_path):
    """Items INSIDE reward tables must be valid too (the copycat_wing bug class)."""
    quests = tmp_path / "quests"
    valid = tmp_path / "valid-items.txt"
    valid.write_text("create:brass_ingot\n", encoding="utf-8")

    _write(quests / "reward_tables" / "bad_table.snbt", """{
\tid: "AAAAAAAAAAAAAAAA"
\tloot_size: 1
\trewards: [
\t\t{ count: 4, id: "BBBBBBBBBBBBBBBB", item: { count: 1, id: "create:brass_ingot" } }
\t\t{ count: 1, id: "CCCCCCCCCCCCCCCC", item: { count: 1, id: "absentmod:ghost_item" } }
\t]
}""")

    _write(quests / "chapters" / "demo.snbt", """{
\tid: "DEMOCHAPTER000001"
\tquests: [
\t\t{ id: "QUEST0000000001",
\t\t  rewards: [{ exclude_from_claim_all: true, id: "REWARD000000001",
\t\t              table_id: 12297829382473034410L, type: "random" }] }
\t]
}""")

    problems = validate(quests, valid)
    bad = [p for p in problems if p.kind == "unknown_item" and "absentmod:ghost_item" in p.detail]
    assert bad, problems
    # the valid table entry must not be flagged
    assert not any(p.kind == "unknown_item" and "create:brass_ingot" in p.detail for p in problems)


def test_real_repo_table_ids_are_nbt_longs():
    """Every table_id in the live book must be an NBT long (FTB reads it with
    CompoundTag.getLong — verified in RandomReward bytecode; Skybound's own
    files carry the L suffix). Plain ints are IntTags and must not ship."""
    repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    chapters = os.path.join(repo, "quests", "chapters")
    if not os.path.isdir(chapters):
        import pytest
        pytest.skip("no quest files yet")
    bad = []
    for name in sorted(os.listdir(chapters)):
        if not name.endswith(".snbt"):
            continue
        with open(os.path.join(chapters, name), encoding="utf-8-sig") as fh:
            text = fh.read()
        for m in re.finditer(r"table_id: (\S+)", text):
            if not m.group(1).endswith("L"):
                bad.append(f"{name}: {m.group(1)}")
    assert not bad, "table_id without L suffix:\n" + "\n".join(bad)


def test_real_repo_validates_clean(tmp_path):
    """Smoke test against the actual repo quests dir (skipped until Task 2 lands)."""
    repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    quests = os.path.join(repo, "quests")
    valid = os.path.join(repo, "reference", "valid-items.txt")
    chapters = os.path.join(quests, "chapters")
    has_chapters = os.path.isdir(chapters) and any(
        f.endswith(".snbt") for f in os.listdir(chapters)
    )
    if not has_chapters or not os.path.isfile(valid):
        import pytest
        pytest.skip("no quest files yet (Task 2+)")
    problems = validate(quests, valid)
    critical = [p for p in problems if p.kind in ("unknown_item", "broken_table_ref", "broken_dependency", "duplicate_id")]
    assert not critical, "\n".join(f"{p.kind}: {p.detail}" for p in critical[:20])
