# Aeroscapes / Create-Aeronautics Questbook Restructure — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rebuild the FTB Quests book as a dense Skybound-style multi-chapter questbook pruned to installed mods, plus 6 new chapters for the pack's unique content, with a generous/fun reward economy, validated to load in-game with zero errors.

**Architecture:** A Python toolkit parses/emits/validates FTB Quests SNBT and extracts an authoritative per-mod item list from the installed jars (recursing into jar-in-jar bundles). Skybound's chapters are extracted, pruned by mod availability, and adapted; new chapters are authored as structured definitions the builder compiles to SNBT + lang. Every chapter is gated by the validator before it is committed. Rewards follow the spec's Reward design: every quest pays a multi-item bundle + a random tier-table pull; milestones pay big.

**Tech Stack:** Python 3.12 (toolkit; `pytest` for tests), FTB Quests SNBT (format version 13), Minecraft 1.21.1 NeoForge, the installed mod jars (item-validation source), PowerShell (`deploy.ps1`).

**Spec:** `docs/superpowers/specs/2026-12-20-questbook-restructure.md`

## Global Constraints

- Every item/reward ID must exist in the installed mods — validated offline (`tools/validate_questbook.py`) and in-game (Task 13).
- Every quest and chapter needs a `quests/lang/en_us.snbt` entry; keys `quest.<id>.title`, `quest.<id>.quest_desc`, `chapter.<id>.title`, `chapter.<id>.chapter_subtitle`.
- Every `dependencies` entry must resolve to a quest ID present in the book.
- **Every quest pays a reward bundle per spec §Reward design** — XP + XP levels + 2–4 progression-useful items + 1 random table pull; milestones get bigger bundles (`loot_size` 2–3, `all_table`/`choice`, a fun jackpot). Never use `loot` rewards (can give nothing).
- No references to pruned mods (spec §Verified findings #4).
- IDs are 16-char uppercase hex; anything referenced by `dependencies` needs an explicit ID.
- Tracked files stay launcher-agnostic; the machine game/mods path is a CLI argument or read from gitignored `.local/config.ps1` — never hard-coded.
- Work in `C:\Users\pc\Documents\GitHub\minecraft-create-aeronautics-questbook\minecraft-aeroscapes-questbook`, on branch `restructure`, one commit per task.
- The old 4 chapters (`create_basics`, `skybound_gear`, `powered_flight`, `mastering_skies`) are replaced by the new book.

## Review Focus

Failure modes the spec implies that only the toolkit's tests catch — each pinned to the task that owns it:

1. **Invalid item ID** (item not in installed mods) → broken icon / load error. Pinned by Task 1 validator test + every chapter task's validation step.
2. **Broken dependency** (dep ID doesn't resolve) → quest never unlocks. Pinned by Task 1 validator test.
3. **Missing lang entry** → blank/raw title in-game. Pinned by Task 1 validator test (lang coverage).
4. **Residual pruned-mod reference** → quest points at a missing mod. Pinned by Task 1 validator test (mod availability) + Task 2 prune check.
5. **Jar-in-jar mods not scanned** → `aeronautics`/`offroad`/`simulated` items falsely flagged invalid. Pinned by Task 1 extractor test (asserts nested items present).
6. **Malformed SNBT** → book fails to load. Pinned by Task 1 snbt round-trip test + Task 13 in-game verify.
7. **Dangling reward-table reference** (`random`/`all_table`/`loot`/`choice` pointing at a nonexistent table) → reward silently fails. Pinned by Task 1 validator test.

---

### Task 1: Questbook toolkit (SNBT I/O, item extraction, validation, chapter builder)

**Files:**
- Create: `tools/snbt.py`, `tools/extract_items.py`, `tools/validate_questbook.py`, `tools/build_chapter.py`
- Create: `tools/test_snbt.py`, `tools/test_extract_items.py`, `tools/test_validate_questbook.py`, `tools/test_build_chapter.py`
- Create (generated): `reference/valid-items.txt`, `reference/installed-modids.txt`

**Interfaces:**
- Consumes: the installed-mods directory (path passed as an argument or read from `.local/config.ps1`; never hard-coded).
- Produces:
  - `snbt.loads(text: str) -> object` and `snbt.dumps(obj) -> str` — FTB Quests SNBT subset (unquoted keys, `L`/`d`/`f`/`B` numeric suffixes, `{}`/`[]`).
  - `extract_items.extract(mods_dir: Path) -> tuple[set[str], set[str]]` → (`{"create:brass_ingot", …}`, `{"create", …}`); recurses into `META-INF/jarjar/*.jar`; CLI writes `reference/valid-items.txt` + `reference/installed-modids.txt`.
  - `validate_questbook.validate(quests_dir: Path, valid_items: set[str], installed_modids: set[str]) -> list[str]` (problem descriptions); CLI exits 1 when non-empty. Checks item IDs, dependency resolution, lang coverage, mod availability, **and reward-table references**.
  - `build_chapter.build(definition: dict) -> tuple[str, dict[str, str]]` → (chapter SNBT, `{lang_key: value}`); auto-assigns 16-hex IDs, lays quests on a grid, wires dependencies, and emits **reward bundles** (multiple `item`/`xp`/`xp_levels` rewards + `random`/`all_table`/`choice` table refs with `loot_size`).

- [ ] **Step 1:** Ensure pytest — `python -m pip install pytest` (skip if already present).
- [ ] **Step 2: Write the failing SNBT round-trip test** (`tools/test_snbt.py`): parse a sample FTB quest snippet (fields `id`, `x: 0.0d`, `count: 8L`, nested `item: { id, count }`, `type: "item"`); assert the parsed structure; `dumps` then `loads` again and assert equality.
- [ ] **Step 3:** Run `python -m pytest tools/test_snbt.py -v` — expect FAIL (`snbt` missing).
- [ ] **Step 4:** Implement `tools/snbt.py` (minimal reader/writer for the subset above).
- [ ] **Step 5:** Run the test — expect PASS.
- [ ] **Step 6: Write the failing extractor test** (`tools/test_extract_items.py`): run `extract` against the real mods dir; assert `create:brass_ingot` and `farmersdelight:apple_pie` are in items, and that nested-bundle items `aeronautics:white_envelope`, a `simulated:` item, and an `offroad:` item are present (proves jarjar recursion).
- [ ] **Step 7:** Run — expect FAIL; implement `tools/extract_items.py`; run — expect PASS. Then run its CLI to generate `reference/valid-items.txt` + `reference/installed-modids.txt`.
- [ ] **Step 8: Write the failing validator test** (`tools/test_validate_questbook.py`): construct a tiny in-memory book with (a) a valid item-quest, (b) a quest with a bogus item, (c) a quest with a dangling dependency, (d) a quest missing its lang title, (e) a quest whose `random` reward references a nonexistent reward table; assert `validate` reports exactly the 4 problems (b, c, d, e) and not (a).
- [ ] **Step 9:** Run — expect FAIL; implement `tools/validate_questbook.py`; run — expect PASS.
- [ ] **Step 10: Write the failing builder test** (`tools/test_build_chapter.py`): `build` a 2-quest definition where quest2 depends on quest1 and both carry reward bundles; assert the output parses via `snbt.loads`, the two quests have distinct 16-hex IDs, quest2's `dependencies` equals `[quest1_id]`, lang entries exist for both titles, and each quest's `rewards` list contains the bundled `item`/`xp`/`xp_levels`/table entries.
- [ ] **Step 11:** Run — expect FAIL; implement `tools/build_chapter.py`; run — expect PASS.
- [ ] **Step 12: Commit** — `git add tools reference/valid-items.txt reference/installed-modids.txt && git commit -m "feat(tools): SNBT I/O, jar item extraction, questbook validator, chapter builder"`.

---

### Task 2: Scaffold the book + extract and prune the Skybound base

**Files:**
- Delete: `quests/chapters/create_basics.snbt`, `skybound_gear.snbt`, `powered_flight.snbt`, `mastering_skies.snbt`
- Create: `quests/chapters/*.snbt` (kept Skybound set), `quests/lang/en_us.snbt`, `quests/reward_tables/*.snbt`, `quests/chapter_groups.snbt`, `quests/data.snbt`

**Interfaces:**
- Consumes: Skybound `quests/` from `Create-Aeronautics-Skybound-MC-1.21.1-22.0.0.zip` → `overrides/config/ftbquests/quests/` (durable source; the `%LOCALAPPDATA%\Temp\opencode\skybound-ref` copy is ephemeral — re-extract from the zip if it's gone). Task 1's `snbt` + `validate_questbook`.
- Produces: a `quests/` tree containing only chapters whose mods are installed.

- [ ] **Step 1:** Extract Skybound `quests/` into `quests/` from the zip, replacing the old 4 chapters.
- [ ] **Step 2:** Run `python tools/validate_questbook.py quests` — record the baseline problem count (expected high: pruned-mod items + lang gaps).
- [ ] **Step 3:** Delete the pruned chapters (spec §Prune): `create_big_cannons`, `create_copycats`, `create_crafts__additions`, `create_deep_seas`, `create_interiors`, `create_ore_excavation`, `create_slice__dice`, `create_aeroworks`, `dyeable_components`, `toolgun`, `propulsion`. Keep `welcome`, `create`, `aeronautics`.
- [ ] **Step 4:** Prune quests **inside** kept chapters that reference absent mods. In `aeronautics.snbt`, drop quests whose items come only from `aerocali`/`aeroclaims`/`aeronauticscovers`/`createpropulsion`/`create_aeronautics_toolgun`; keep quests using `aeronautics`/`simulated`/`offroad`/`create_aeronautics_throwable_rope_connector`/`waystones`/`create`/`minecraft`. Do this by `snbt.loads` → filter the `quests` list → `snbt.dumps`.
- [ ] **Step 5:** Re-run the validator — problem count should drop to only Create-version + lang-coverage issues (expected this stage).
- [ ] **Step 6: Commit** — `git add quests && git commit -m "feat(quests): extract Skybound base, prune chapters/quests for absent mods"`.

---

### Task 3: Adapt the Create chapter to Create 6

**Files:** Modify `quests/chapters/create.snbt`, `quests/lang/en_us.snbt`

**Interfaces:** Consumes Task 1 tools + `reference/valid-items.txt`. Produces a `create.snbt` that passes validation.

- [ ] **Step 1:** Run the validator scoped to `create.snbt`; list every item ID not in `valid-items.txt` (Create-6 renames/removals).
- [ ] **Step 2:** Fix each invalid ID to its Create-6 equivalent (verify against `valid-items.txt`); drop any quest whose item no longer exists and isn't needed as a dependency.
- [ ] **Step 3:** Ensure lang coverage for every Create quest/chapter title.
- [ ] **Step 4:** **Beef up rewards per spec §Reward design** — give every Create quest a bundle (XP + XP levels + 2–4 useful items + 1 table pull); upgrade Skybound's leaner rewards.
- [ ] **Step 5:** Validate `create.snbt` → 0 item/dependency/lang/table problems.
- [ ] **Step 6: Commit.**

---

### Task 4: Adapt the Aeronautics chapter

**Files:** Modify `quests/chapters/aeronautics.snbt`, `quests/lang/en_us.snbt`

**Interfaces:** Consumes Tasks 1–2. Produces an Aeronautics chapter covering the full flight arc via `aeronautics`/`simulated`/`offroad` + the owner's addons.

- [ ] **Step 1:** Validate `aeronautics.snbt`; fix item IDs against `valid-items.txt` (nested-mod items now resolve).
- [ ] **Step 2:** Verify the core arc is intact — goggles → envelope → propeller/bearing → gyro → burner → steam → smart prop → levitite → pearlescent → first airship → skyfarer; add any missing link as a quest.
- [ ] **Step 3:** Add 2–4 quests for the owner's addons (Gyroscope Stabilizers, aero-cam sync) **only if** their items are in `valid-items.txt`.
- [ ] **Step 4:** **Beef up rewards per spec §Reward design** — bundles on every quest; make the first-airship and skyfarer quests big milestones (`loot_size` 2–3, `all_table`/`choice`, a special/fun item).
- [ ] **Step 5:** Lang coverage; validate → 0 problems.
- [ ] **Step 6: Commit.**

---

### Task 5: Generous tiered reward tables (the reward-economy backbone)

**Files:** Create/modify `quests/reward_tables/*.snbt`

Per spec §Reward design, the tables are what make rewards feel abundant and fun.

- [ ] **Step 1:** Keep/adapt Skybound's `create_base_tier_1..5` + `create_tier_1..3`; drop tables tied to pruned content (cannons moulds/cartridge, interiors).
- [ ] **Step 2:** **Fatten each tier to ~10–20 weighted entries** with **stack counts** (not singles): high-weight common useful items (ingots, sheets, shafts, gears, food) + low-weight **jackpots** (rare/fun/cosmetic — music discs, rare Alex's Mobs drops, decorative blocks, player heads).
- [ ] **Step 3:** Add **milestone tables** with `loot_size: 2–3` (used by chapter-gate / first-airship / skyfarer quests) and `choice`-style option sets for milestone quests.
- [ ] **Step 4:** Validate every table's item IDs against `valid-items.txt`, and confirm every table referenced by any quest exists.
- [ ] **Step 5:** Wire kept quests to tables: normal quests get 1 `random` pull + an `xp`/`xp_levels` bundle; milestones get `all_table`/`choice` + larger `loot_size`.
- [ ] **Step 6:** Validate → 0 problems. **Commit.**

---

### Task 6: Welcome map

**Files:** Create `quests/chapters/welcome.snbt`, modify `quests/lang/en_us.snbt`

- [ ] **Step 1:** Build with `build_chapter`: one central goal node (large hexagon) + one marker per chapter (welcome/create/aeronautics now; the 6 new ones as they land). Each marker's `dependencies` = that chapter's quest IDs; the central node depends on all markers.
- [ ] **Step 2:** Give the central goal node a **generous milestone bundle** (it's the "you did it" payoff).
- [ ] **Step 3:** Lang coverage; validate → 0 problems.
- [ ] **Step 4: Commit.** (Re-run after each new chapter to add its marker.)

---

### Tasks 7–12: New chapters

Each follows the **same procedure** (defined once here, DRY):
1. Pick item IDs **only** from `reference/valid-items.txt` for that chapter's mods.
2. Author the chapter definition (quests + tasks + **reward bundles per spec §Reward design** + dependencies) following the approved tree (spec table), target ~15–30 quests. Every quest pays XP + XP levels + 2–4 useful items + 1 table pull; chapter gates/milestones get bigger bundles + a fun jackpot.
3. `build_chapter` → SNBT + lang, with a layout (clusters/radial) matching the tree.
4. `validate_questbook` → 0 problems.
5. Add its marker to the Welcome map (Task 6).
6. Commit.

- [ ] **Task 7 — From Soil to Table.** Mods: `farmersdelight`, `croptopia` (+compat). Tree: farming roots → cooking/gardening/foraging branches → feast milestones. Mix `item` + `checkmark` tasks. Feast milestones pay big food bundles.
- [ ] **Task 8 — The Create Kitchen.** Mods: `createfood`, `create_ratatouille`, cratedelight. Tree: Create automation → automated kitchens → mass-produced meals. Reuses Create-chapter items.
- [ ] **Task 9 — Builder's Yard.** Mods: `supplementaries`, `quark`, DramaticDoors, `bits_n_bobs`, Diagonal*. Tree: one cluster per mod → "build your sky-base" milestone.
- [ ] **Task 10 — The Wide World.** Mods: Terralith, `waystones`, dungeons-and-taverns, Philips-Ruins. Tree: visit biomes → light waystones → clear dungeons/ruins. Use `location`/`checkmark` tasks.
- [ ] **Task 11 — Hunter & Beast.** Mods: `alexsmobs`, nyfsspiders, BigShot. Tree: hunt mobs → gather drops → craft gear → bosses. Use `kill`/`item` tasks. Boss milestones pay rare-drop jackpots.
- [ ] **Task 12 — Feet First.** Mods: reliable_gliders, `grapplemod`, walljump, AirHop, immersive-winds. Tree: per-skill → chaining challenges. Use `checkmark`/`stat`/`location` tasks.

(Each task = Steps 1–6 above; validate → 0 problems; commit.)

---

### Task 13: Full validation, deploy, in-game verify

**Files:** all of `quests/`; game config via `deploy.ps1`.

- [ ] **Step 1:** Run `python tools/validate_questbook.py quests` → **0 problems** (items, deps, lang, mod availability, reward-table refs).
- [ ] **Step 2:** Temporarily set `verify_on_load: true` in `quests/data.snbt` (for the in-game check).
- [ ] **Step 3:** Deploy — `./deploy.ps1` (copies `quests/` → the game config).
- [ ] **Step 4:** Have the owner launch the game; check `logs/latest.log` for FTB Quests errors / invalid-item warnings; confirm the Welcome map + chapters render and rewards are claimed correctly.
- [ ] **Step 5:** Fix anything the log flags; redeploy; re-verify.
- [ ] **Step 6:** Set `verify_on_load` back to `false`; final commit + push.