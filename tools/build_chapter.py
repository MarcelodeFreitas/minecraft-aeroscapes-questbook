"""Build FTB Quests chapter SNBT + lang entries from a compact definition dict.

Definition format (all keys optional unless noted):

    {
      "filename": "food",            # REQUIRED — output file quests/chapters/<filename>.snbt
      "title": "From Soil to Table", # REQUIRED — chapter lang title
      "subtitle": "...",             # optional chapter_subtitle lang entry
      "id": "AAAAAAAAAAAAAAAA",      # optional explicit 16-hex chapter id
      "group": "<chapter-group-id>", # optional
      "icon": {...},                 # optional chapter icon (pass-through)
      "order_index": 0,              # optional
      "quests": [
        {
          "key": "q1",               # local ref key used by "depends" (default: q<index>)
          "title": "...",            # REQUIRED — quest lang title
          "desc": "...",             # optional quest_desc lang entry
          "subtitle": "...",         # optional quest_subtitle lang entry
          "id": "<16-hex>",          # optional explicit quest id
          "icon": {...},             # optional (pass-through; default = task item icon)
          "shape": "hexagon",        # optional: circle/square/pentagon/hexagon/
                                     #        rsquare/octagon/diamond/gear/star...
          "size": 1.5,               # optional double
          "x": 0.0, "y": 0.0,        # optional explicit position (overrides grid layout)
          "tasks": [
            {"type": "item", "item": "create:brass_ingot", "count": 8},
            {"type": "checkmark"},
            {"type": "advancement", "advancement": "aeronautics:x", "criterion": ""},
            # ...any FTB task type; extra fields pass through as-is
          ],
          "depends": ["q1", "AABBCCDDEEFF0011"],  # keys resolve to quest ids;
                                                   # 16-hex strings pass through (cross-chapter)
          "rewards": {
            "xp": 100,               # optional
            "xp_levels": 2,          # optional
            "items": [               # optional direct item rewards
              "minecraft:bread",                       # count 1
              ("minecraft:apple", 5),                  # tuple
              {"item": "create:andesite_alloy", "count": 3},
            ],
            "table": "26420CEB0F9C9093",  # reward table: 16-hex string (hex) or int (decimal long)
            "table_kind": "random",  # random | all_table | choice | loot (default random)
          },
        },
      ],
    }

``build(definition)`` returns ``(chapter_snbt_text, lang_dict)``. IDs are
deterministic (sha256-derived from filename + keys), so rebuilding a chapter
produces byte-identical output — safe for git diffs.

CLI:  python tools/build_chapter.py <definition.json> [--quests-dir quests]
Writes quests/chapters/<filename>.snbt and merges lang into quests/lang/en_us.snbt
(existing keys are kept unless --force-lang).
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

import snbt

REPO_ROOT = Path(__file__).resolve().parent.parent
HEX16 = re.compile(r"^[0-9A-Fa-f]{16}$")
TABLE_KINDS = ("random", "all_table", "choice", "loot")

# Grid layout constants (world units; Skybound nodes sit ~1.0-3.0 in size).
_COL_DX = 4.0
_ROW_DY = 3.0


def _auto_id(scope: str, *parts: str) -> str:
    digest = hashlib.sha256(":".join((scope, *parts)).encode("utf-8")).hexdigest()
    return digest[:16].upper()


def _id_or_auto(scope: str, parts: tuple[str, ...], explicit) -> str:
    if explicit is not None:
        eid = str(explicit).upper()
        if not HEX16.match(eid):
            raise ValueError(f"explicit id must be 16 hex chars, got {explicit!r}")
        return eid
    return _auto_id(scope, *parts)


def _sort_deep(obj):
    """Recursively sort compound keys (FTB's writer emits alphabetical order)."""
    if isinstance(obj, dict):
        return {k: _sort_deep(obj[k]) for k in sorted(obj)}
    if isinstance(obj, list):
        return [_sort_deep(v) for v in obj]
    return obj


def _parse_item(spec) -> tuple[str, int]:
    """Normalize an item reward spec to (item_id, count)."""
    if isinstance(spec, str):
        return spec, 1
    if isinstance(spec, (list, tuple)) and len(spec) == 2:
        return str(spec[0]), int(spec[1])
    if isinstance(spec, dict):
        item_id = spec.get("item") or spec.get("id")
        if not item_id:
            raise ValueError(f"item reward missing 'item' id: {spec!r}")
        return str(item_id), int(spec.get("count", 1))
    raise ValueError(f"cannot parse item reward spec: {spec!r}")


def _parse_table_id(spec) -> int:
    """16-hex string containing a letter -> hex value; int/digit string -> decimal long.

    Returns snbt.Long so the emitted SNBT carries the ``L`` suffix: FTB Quests
    reads ``table_id`` with ``CompoundTag.getLong`` (RandomReward bytecode) and
    its own writer emits longs with ``L`` — a plain IntTag is the wrong type.
    """
    if isinstance(spec, int):
        return snbt.Long(spec)
    s = str(spec).strip()
    if HEX16.match(s) and re.search(r"[A-Fa-f]", s):
        return snbt.Long(int(s, 16))
    return snbt.Long(int(s))


def _build_tasks(tasks, filename: str, qkey: str) -> list[dict]:
    out = []
    for j, t in enumerate(tasks or []):
        if not isinstance(t, dict):
            raise ValueError(f"task must be a dict, got {t!r}")
        task = {k: v for k, v in t.items() if k != "type"}
        # Convenience: item tasks may write {"item": "mod:id", "count": N}.
        it = task.get("item")
        if isinstance(it, str):
            count = task.pop("count", 1)
            task["item"] = {"count": int(count), "id": it}
        task = {"id": _auto_id("task", filename, qkey, str(j)), **task}
        if "type" in t:
            task["type"] = t["type"]
        out.append(task)
    return out


def _build_rewards(spec, filename: str, qkey: str) -> list[dict]:
    out: list[dict] = []
    if not spec:
        return out
    counter = [0]

    def rid() -> str:
        counter[0] += 1
        return _auto_id("reward", filename, qkey, str(counter[0]))

    if spec.get("xp"):
        out.append({"id": rid(), "type": "xp", "xp": int(spec["xp"])})
    if spec.get("xp_levels"):
        out.append({"id": rid(), "type": "xp_levels", "xp_levels": int(spec["xp_levels"])})
    for item_spec in spec.get("items") or []:
        item_id, count = _parse_item(item_spec)
        reward = {"id": rid(), "item": {"count": 1, "id": item_id}, "type": "item"}
        if count > 1:
            reward["count"] = count  # outer count = quantity granted (ItemReward semantics)
        out.append(reward)
    if spec.get("table") is not None:
        kind = spec.get("table_kind", "random")
        if kind not in TABLE_KINDS:
            raise ValueError(f"table_kind must be one of {TABLE_KINDS}, got {kind!r}")
        out.append({
            "exclude_from_claim_all": True,
            "id": rid(),
            "table_id": _parse_table_id(spec["table"]),
            "type": kind,
        })
    return out


def _compute_depths(quests: list[dict]) -> dict[str, int]:
    """Longest-path depth from dependency roots; raises on cycles/unknown deps."""
    by_key = {q.get("key") or f"q{i}": q for i, q in enumerate(quests)}
    depth: dict[str, int] = {}
    state: dict[str, int] = {}  # 0=visiting, 1=done

    def compute(key: str, stack: tuple[str, ...]) -> int:
        if key in depth:
            return depth[key]
        if state.get(key) == 0:
            raise ValueError(f"dependency cycle: {' -> '.join(stack + (key,))}")
        state[key] = 0
        d = 0
        for dep in by_key[key].get("depends") or []:
            if dep in by_key:
                d = max(d, compute(dep, stack + (key,)) + 1)
            elif not HEX16.match(str(dep)):
                raise ValueError(f"unknown dependency {dep!r} (not a quest key or 16-hex id)")
        state[key] = 1
        depth[key] = d
        return d

    for key in by_key:
        compute(key, ())
    return depth


def _layout(quests: list[dict], depths: dict[str, int]) -> dict[str, tuple[float, float]]:
    columns: dict[int, list[str]] = {}
    for i, q in enumerate(quests):
        key = q.get("key") or f"q{i}"
        columns.setdefault(depths[key], []).append(key)
    pos: dict[str, tuple[float, float]] = {}
    for d, keys in columns.items():
        n = len(keys)
        for i, key in enumerate(keys):
            pos[key] = (d * _COL_DX, ((n - 1) / 2.0 - i) * _ROW_DY)
    return pos


def build(definition: dict) -> tuple[str, dict[str, str]]:
    """Build (chapter SNBT, lang dict) from a chapter definition."""
    filename = definition.get("filename")
    if not filename:
        raise ValueError("definition requires 'filename'")
    chapter_title = definition.get("title")
    if not chapter_title:
        raise ValueError("definition requires 'title' (chapter lang title)")
    quests_def = definition.get("quests") or []
    if not quests_def:
        raise ValueError("definition requires at least one quest")

    chapter_id = _id_or_auto("chapter", (filename,), definition.get("id"))
    lang: dict[str, str] = {f"chapter.{chapter_id}.title": chapter_title}
    if definition.get("subtitle"):
        lang[f"chapter.{chapter_id}.chapter_subtitle"] = definition["subtitle"]

    # Pass 1: assign ids + validate keys/deps.
    key_to_id: dict[str, str] = {}
    for i, q in enumerate(quests_def):
        key = q.get("key") or f"q{i}"
        if key in key_to_id:
            raise ValueError(f"duplicate quest key {key!r}")
        if not q.get("title"):
            raise ValueError(f"quest {key!r} requires a 'title'")
        key_to_id[key] = _id_or_auto("quest", (filename, key), q.get("id"))

    depths = _compute_depths(quests_def)
    pos = _layout(quests_def, depths)

    # Pass 2: emit quests.
    quests_out: list[dict] = []
    for i, q in enumerate(quests_def):
        key = q.get("key") or f"q{i}"
        qid = key_to_id[key]
        lang[f"quest.{qid}.title"] = q["title"]
        if q.get("desc"):
            lang[f"quest.{qid}.quest_desc"] = q["desc"]
        if q.get("subtitle"):
            lang[f"quest.{qid}.quest_subtitle"] = q["subtitle"]

        quest: dict = {"id": qid, "tasks": _build_tasks(q.get("tasks"), filename, key)}

        deps = q.get("depends") or []
        if deps:
            quest["dependencies"] = [key_to_id.get(d, d) for d in deps]

        rewards = _build_rewards(q.get("rewards"), filename, key)
        if rewards:
            quest["rewards"] = rewards

        if q.get("icon") is not None:
            quest["icon"] = q["icon"]
        if q.get("shape"):
            quest["shape"] = q["shape"]
        if q.get("size") is not None:
            quest["size"] = float(q["size"])
        if q.get("x") is not None and q.get("y") is not None:
            quest["x"] = float(q["x"])
            quest["y"] = float(q["y"])
        else:
            quest["x"], quest["y"] = pos[key]
        quests_out.append(quest)

    chapter: dict = {"filename": filename, "id": chapter_id, "quests": quests_out}
    for opt in ("group", "icon", "order_index", "autofocus_id",
                "default_quest_shape", "default_hide_dependency_lines", "images"):
        if opt in definition:
            chapter[opt] = definition[opt]

    return snbt.dumps(_sort_deep(chapter)), lang


# --------------------------------------------------------------------------- CLI


def _merge_lang(quests_dir: Path, lang: dict, force: bool) -> Path:
    lang_dir = quests_dir / "lang"
    lang_dir.mkdir(parents=True, exist_ok=True)
    lang_file = lang_dir / "en_us.snbt"
    existing: dict = {}
    if lang_file.is_file():
        loaded = snbt.loads(lang_file.read_text(encoding="utf-8"))
        if isinstance(loaded, dict):
            existing = loaded
    merged = dict(existing)
    added = 0
    for k, v in lang.items():
        if force or k not in merged:
            merged[k] = v
            added += 1
    lang_file.write_text(snbt.dumps(_sort_deep(merged)) + "\n", encoding="utf-8")
    print(f"  lang: {added} new/updated key(s) -> {lang_file}")
    return lang_file


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("usage: python tools/build_chapter.py <definition.json> "
              "[--quests-dir quests] [--force-lang]", file=sys.stderr)
        return 2
    def_file = Path(argv[1])
    quests_dir = REPO_ROOT / "quests"
    force_lang = False
    args = argv[2:]
    i = 0
    while i < len(args):
        if args[i] == "--quests-dir":
            quests_dir = Path(args[i + 1])
            i += 2
        elif args[i] == "--force-lang":
            force_lang = True
            i += 1
        else:
            print(f"unknown argument: {args[i]}", file=sys.stderr)
            return 2

    definition = json.loads(def_file.read_text(encoding="utf-8-sig"))
    chapter_text, lang = build(definition)

    filename = definition["filename"]
    out_dir = quests_dir / "chapters"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / f"{filename}.snbt"
    out_file.write_text(chapter_text + "\n", encoding="utf-8")
    print(f"  chapter: {len(definition.get('quests') or [])} quest(s) -> {out_file}")
    _merge_lang(quests_dir, lang, force_lang)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
