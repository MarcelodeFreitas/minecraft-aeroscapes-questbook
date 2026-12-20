"""Validate a quests/ directory against the installed-mod item list.

Checks (critical = fails the build):
  - unknown_item      item id not in reference/valid-items.txt
  - broken_table_ref  quest references a table_id with no matching reward table
  - broken_dependency quest dependency ids that exist nowhere
  - duplicate_id      two chapters / two quests sharing one id

Info-level:
  - unused_table      a reward table no quest references (fine, not fatal)

CLI:  python tools/validate_questbook.py [quests_dir] [valid_items_file]
Exit code 0 = no critical problems, 1 = at least one.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

import snbt

REPO_ROOT = Path(__file__).resolve().parent.parent

CRITICAL_KINDS = {"unknown_item", "broken_table_ref", "broken_dependency", "duplicate_id",
                  "missing_chapter_title", "parse_error"}
# Info-level kinds are surfaced for polish but never fail the build:
#   blank_quest   â€” no title/subtitle/desc (optional per FTB Quests; Skybound ships
#                   119 of these, so it must not block)
#   unused_table  â€” a reward table no quest references


@dataclass
class Problem:
    kind: str
    detail: str
    file: str = ""

    def __str__(self) -> str:
        loc = f" ({self.file})" if self.file else ""
        return f"[{self.kind}] {self.detail}{loc}"


def _load_valid_items(path: Path) -> set[str]:
    if not Path(path).exists():
        raise FileNotFoundError(f"valid-items file not found: {path}")
    return {ln.strip() for ln in Path(path).read_text(encoding="utf-8-sig").splitlines() if ln.strip()}


def _collect_table_ids(quests_dir: Path) -> tuple[set[int], dict[int, str]]:
    """Map decimal table id -> filename for every reward table file."""
    tables: dict[int, str] = {}
    rt_dir = quests_dir / "reward_tables"
    if not rt_dir.is_dir():
        return set(), tables
    for f in sorted(rt_dir.glob("*.snbt")):
        try:
            obj = snbt.loads(f.read_text(encoding="utf-8-sig"))
        except snbt.SNBTError as exc:
            continue
        tid = obj.get("id")
        if isinstance(tid, str):
            try:
                tables[int(tid, 16)] = f.name
            except ValueError:
                pass
    return set(tables), tables


def _load_lang(quests_dir: Path) -> dict:
    """Load quests/lang/en_us.snbt (empty dict when absent)."""
    lang_file = quests_dir / "lang" / "en_us.snbt"
    if not lang_file.is_file():
        return {}
    try:
        obj = snbt.loads(lang_file.read_text(encoding="utf-8-sig"))
    except snbt.SNBTError:
        return {}
    return obj if isinstance(obj, dict) else {}


def _walk_items(node, out: list[str]) -> None:
    """Collect every 'id' string that looks like an item ref (mod:path, not a hex UUID)."""
    if isinstance(node, dict):
        for k, v in node.items():
            if k == "item" and isinstance(v, dict) and isinstance(v.get("id"), str):
                out.append(v["id"])
            elif k == "item_id" and isinstance(v, str):
                out.append(v)
            else:
                _walk_items(v, out)
    elif isinstance(node, list):
        for v in node:
            _walk_items(v, out)


def _walk_table_refs(node, out: list[int]) -> None:
    if isinstance(node, dict):
        tid = node.get("table_id")
        if isinstance(tid, int):
            out.append(tid)
        for v in node.values():
            _walk_table_refs(v, out)
    elif isinstance(node, list):
        for v in node:
            _walk_table_refs(v, out)


def _check_table_items(quests_dir: Path, valid: set[str], problems: list[Problem]) -> None:
    """Items INSIDE reward tables must be valid too (a dead table entry is a
    silent reward failure when the table is pulled)."""
    rt_dir = quests_dir / "reward_tables"
    if not rt_dir.is_dir():
        return
    for f in sorted(rt_dir.glob("*.snbt")):
        try:
            t = snbt.loads(f.read_text(encoding="utf-8-sig"))
        except snbt.SNBTError:
            continue
        refs: list[str] = []
        _walk_items(t, refs)
        for ref in refs:
            if ref not in valid:
                problems.append(Problem("unknown_item", ref + " (table entry)", f.name))


def validate(quests_dir: Path | str, valid_items: Path | str) -> list[Problem]:
    quests_dir = Path(quests_dir)
    valid = _load_valid_items(Path(valid_items))
    problems: list[Problem] = []

    chapters_dir = quests_dir / "chapters"
    chapter_files = sorted(chapters_dir.glob("*.snbt")) if chapters_dir.is_dir() else []

    valid_table_ids, table_by_id = _collect_table_ids(quests_dir)
    lang = _load_lang(quests_dir)

    quest_ids: dict[str, str] = {}   # quest id -> chapter file (for dup detection)
    chapter_ids: dict[str, str] = {}
    all_deps: list[tuple[str, str]] = []  # (dep id, chapter file)

    for cf in chapter_files:
        rel = cf.name
        try:
            ch = snbt.loads(cf.read_text(encoding="utf-8-sig"))
        except snbt.SNBTError as exc:
            problems.append(Problem("parse_error", str(exc), rel))
            continue

        cid = ch.get("id")
        if isinstance(cid, str):
            if cid in chapter_ids:
                problems.append(Problem("duplicate_id", f"chapter id {cid} in {rel} and {chapter_ids[cid]}", rel))
            else:
                chapter_ids[cid] = rel
            # CRITICAL: a chapter with no lang title renders a blank tab.
            if f"chapter.{cid}.title" not in lang:
                problems.append(Problem("missing_chapter_title", f"chapter {cid} has no 'chapter.{cid}.title' lang entry", rel))

        quests = ch.get("quests") or []
        if not isinstance(quests, list):
            problems.append(Problem("parse_error", "chapter 'quests' is not a list", rel))
            continue

        for q in quests:
            if not isinstance(q, dict):
                continue
            qid = q.get("id")
            if isinstance(qid, str):
                if qid in quest_ids:
                    problems.append(Problem("duplicate_id", f"quest id {qid} in {quest_ids[qid]} and {rel}", rel))
                else:
                    quest_ids[qid] = rel
                # INFO: a quest with no title/subtitle/desc renders blank (optional
                # per FTB Quests â€” Skybound ships 119 of these), so this is a
                # polish advisor, never a build blocker.
                if not any(f"quest.{qid}.{suf}" in lang
                           for suf in ("title", "quest_subtitle", "quest_desc")):
                    problems.append(Problem("blank_quest", f"quest {qid} has no title/subtitle/desc lang entry", rel))

            item_refs: list[str] = []
            _walk_items(q, item_refs)
            for ref in item_refs:
                if ref not in valid:
                    problems.append(Problem("unknown_item", ref, rel))

            table_refs: list[int] = []
            _walk_table_refs(q, table_refs)
            for tid in table_refs:
                if tid not in valid_table_ids:
                    problems.append(Problem("broken_table_ref", f"table_id {tid}L has no table file", rel))

            deps = q.get("dependencies") or []
            if isinstance(deps, list):
                for d in deps:
                    if isinstance(d, str):
                        all_deps.append((d, rel))

    known_ids = set(quest_ids) | set(chapter_ids)
    for dep, rel in all_deps:
        if dep not in known_ids:
            problems.append(Problem("broken_dependency", f"dependency {dep} not found", rel))

    _check_table_items(quests_dir, valid, problems)

    referenced_tables = set()
    for cf in chapter_files:
        refs: list[int] = []
        try:
            _walk_table_refs(snbt.loads(cf.read_text(encoding="utf-8-sig")), refs)
        except snbt.SNBTError:
            continue
        referenced_tables.update(refs)
    for tid in sorted(set(valid_table_ids) - referenced_tables):
        problems.append(Problem("unused_table", f"table {tid}L ({table_by_id[tid]}) is never referenced", ""))

    return problems


def main(argv: list[str]) -> int:
    quests_dir = Path(argv[1]) if len(argv) > 1 else REPO_ROOT / "quests"
    valid_items = Path(argv[2]) if len(argv) > 2 else REPO_ROOT / "reference" / "valid-items.txt"

    problems = validate(quests_dir, valid_items)
    critical = [p for p in problems if p.kind in CRITICAL_KINDS]
    info = [p for p in problems if p.kind not in CRITICAL_KINDS]

    for p in critical:
        print(p)

    # Info problems: summarise by kind (count + a few examples) to keep output
    # readable on the Skybound base, which legitimately has many blank quests.
    by_kind: dict[str, list[Problem]] = {}
    for p in info:
        by_kind.setdefault(p.kind, []).append(p)
    for kind in sorted(by_kind):
        ps = by_kind[kind]
        print(f"[{kind}] {len(ps)} problem(s)")
        for p in ps[:3]:
            print(f"    e.g. {p.detail}" + (f" ({p.file})" if p.file else ""))
        if len(ps) > 3:
            print(f"    ... and {len(ps) - 3} more")

    n_q = 0
    ch_dir = quests_dir / "chapters"
    if ch_dir.is_dir():
        for cf in ch_dir.glob("*.snbt"):
            try:
                ch = snbt.loads(cf.read_text(encoding="utf-8-sig"))
                n_q += len(ch.get("quests") or [])
            except snbt.SNBTError:
                pass

    print(f"\n{len(critical)} critical, {len(info)} info | chapters: "
          f"{len(list(ch_dir.glob('*.snbt'))) if ch_dir.is_dir() else 0}, quests: {n_q}")
    return 1 if critical else 0


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    raise SystemExit(main(sys.argv))
