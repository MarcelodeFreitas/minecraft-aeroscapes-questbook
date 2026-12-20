"""Extract the set of valid item IDs + installed mod ids from the installed mods.

Scans every ``*.jar`` in the game's mods folder for ``assets/<modid>/models/item/*.json``
model files (an item's registry path is its model's path), and recurses into
``META-INF/jarjar/*.jar`` nested bundles — e.g. ``create-aeronautics-bundled`` nests
the ``aeronautics``, ``offroad`` and ``simulated`` mods inside it.

The game/mods location is resolved from the gitignored ``.local/config.ps1``
(``$GameFolder``), never hard-coded, so the toolkit stays launcher-agnostic.

CLI:  python tools/extract_items.py
Writes ``reference/valid-items.txt`` and ``reference/installed-modids.txt``.
"""

from __future__ import annotations

import io
import os
import re
import sys
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

_ITEM_MODEL = re.compile(r"^assets/([^/]+)/models/item/(.+)\.json$")
_ASSET_MODID = re.compile(r"^assets/([^/]+)/")
_JARJAR = re.compile(r"^META-INF/jarjar/.+\.jar$")


def resolve_mods_dir() -> Path:
    """Resolve the game's mods dir from the gitignored .local/config.ps1."""
    cfg = REPO_ROOT / ".local" / "config.ps1"
    if not cfg.exists():
        raise FileNotFoundError(f"game config not found: {cfg}")
    text = cfg.read_text(encoding="utf-8")
    m = re.search(r"\$GameFolder\s*=\s*\"(.+?)\"", text)
    if not m:
        raise ValueError(f"could not find $GameFolder in {cfg}")
    raw = m.group(1)
    expanded = re.sub(r"\$env:(\w+)", lambda mo: os.environ.get(mo.group(1), ""), raw)
    return Path(expanded) / "mods"


def resolve_version_jars(mods_dir: Path) -> list[Path]:
    """Locate the vanilla/NeoForge version jars for the installed MC version.

    The mods folder only holds mod jars; vanilla item models (``minecraft:*``)
    live in ``game/versions/<ver>/<ver>.jar``. The MC version is derived from
    the NeoForge loader folder name (``neoforge-21.1.268`` -> MC ``1.21.1``),
    so stale version jars (e.g. an old 1.19 install) are NOT scanned — they
    would hide items that no longer exist.
    """
    game_folder = Path(mods_dir).parent
    versions = game_folder / "versions"
    if not versions.is_dir():
        return []
    mc_version = None
    for d in sorted(versions.iterdir()):
        m = re.match(r"^neoforge-(\d+)\.(\d+)\.\d+$", d.name)
        if m:
            major, minor = m.group(1), m.group(2)
            mc_version = f"1.{major}" if minor == "0" else f"1.{major}.{minor}"
            break
    exact = versions / mc_version / f"{mc_version}.jar" if mc_version else None
    if exact and exact.is_file():
        jars = [exact]
    else:
        if mc_version:
            print(f"  [warn] version jar {mc_version}.jar not found; "
                  f"falling back to scanning all version jars", file=sys.stderr)
        jars = sorted(versions.glob("*/*.jar"))
    # Include the NeoForge loader jar too (its assets merge into the game).
    for j in sorted(versions.glob("neoforge-*/*.jar")):
        if j not in jars:
            jars.append(j)
    return jars


def extract(mods_dir: Path) -> tuple[set[str], set[str]]:
    """Return (item_ids, mod_ids) found across all jars (incl. nested bundles)."""
    items: set[str] = set()
    modids: set[str] = set()
    if not Path(mods_dir).exists():
        raise FileNotFoundError(f"mods dir not found: {mods_dir}")
    jars = sorted(Path(mods_dir).glob("*.jar")) + resolve_version_jars(mods_dir)
    for jar in jars:
        try:
            with zipfile.ZipFile(jar) as zf:
                _scan_zip(zf, items, modids)
        except (zipfile.BadZipFile, OSError) as exc:
            print(f"  [warn] skipping unreadable jar {jar.name}: {exc}", file=sys.stderr)
    return items, modids


def _scan_zip(zf: zipfile.ZipFile, items: set[str], modids: set[str]) -> None:
    nested: list[bytes] = []
    for name in zf.namelist():
        m = _ITEM_MODEL.match(name)
        if m:
            items.add(f"{m.group(1)}:{m.group(2)}")
            modids.add(m.group(1))
        am = _ASSET_MODID.match(name)
        if am:
            modids.add(am.group(1))
        if _JARJAR.match(name):
            try:
                nested.append(zf.read(name))
            except (OSError, zipfile.BadZipFile):
                pass
    for blob in nested:
        try:
            with zipfile.ZipFile(io.BytesIO(blob)) as nzf:
                _scan_zip(nzf, items, modids)
        except (zipfile.BadZipFile, OSError):
            pass


def main() -> int:
    mods = resolve_mods_dir()
    print(f"scanning mods: {mods}")
    items, modids = extract(mods)
    ref = REPO_ROOT / "reference"
    ref.mkdir(exist_ok=True)
    (ref / "valid-items.txt").write_text("\n".join(sorted(items)) + "\n", encoding="utf-8")
    (ref / "installed-modids.txt").write_text("\n".join(sorted(modids)) + "\n", encoding="utf-8")
    print(f"  {len(items)} item ids, {len(modids)} mod ids")
    print(f"  wrote reference/valid-items.txt and reference/installed-modids.txt")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())