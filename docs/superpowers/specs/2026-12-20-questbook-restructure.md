# Aeroscapes Questbook Restructure — Design Spec

**Date:** 2026-12-20
**Status:** Approved by owner (chapter structure + keep/prune/new split confirmed)

## Goal

Replace the current 18-quest linear questbook with a dense, multi-chapter
Skybound-style FTB Quests book, pruned to the mods actually installed, plus new
chapters for the pack's unique content. It must load in-game with zero
invalid-item / broken-dependency errors, and sync to the co-op player over e4mc
(they need no files of their own).

## Source material

- **Base:** the `Create: Aeronautics Skybound` modpack questbook (~490 quests /
  14 chapters), from `Create-Aeronautics-Skybound-MC-1.21.1-22.0.0.zip` →
  `overrides/config/ftbquests/`. Analysis copy extracted to
  `%LOCALAPPDATA%\Temp\opencode\skybound-ref\quests\`.
- **Design model:** Skybound's structure — a Welcome "map" chapter, one dense
  web per theme, tiered weighted reward tables, quest shape/size hierarchy.

## Verified findings (checked against the live install)

1. **Aeronautics modid is `aeronautics`.** Confirmed by the owner's existing
   validated chapters (39 `aeronautics:` item refs, 29/29 valid).
2. **`create-aeronautics-bundled` is a jar-in-jar bundle** nesting three mods:
   `aeronautics` (dev.eriksonn), `offroad` (dev.ryanhcode), `simulated`
   (dev.simulated_team). ⇒ **Simulated and Offroad ARE installed.** The Skybound
   aeronautics chapter's `aeronautics:`, `simulated:`, and `offroad:` content is
   usable. (An earlier assumption that they were absent was wrong.)
3. **Item-validation source:** scan installed jars — recursing into
   `META-INF/jarjar/*.jar` — for `assets/<modid>/models/item/*.json`. This is
   authoritative per-mod. The legacy `reference/item-ids.txt` is **Create-only**
   (5185 lines) and insufficient on its own.
4. **Mods NOT installed** — their Skybound chapters are pruned: Big Cannons,
   Copycats, Crafts & Additions, Deep Seas/submarines, Interiors, Ore Excavation,
   Slice & Dice, Aeroworks, Dyeable Components (HATS), Toolgun, Create Propulsion,
   AeroCali, AeroClaims, AeroCovers.

## Approved chapter structure

### Keep / adapt (mods present)

| # | Chapter | Source | Tree |
|---|---------|--------|------|
| 1 | **Welcome — the map** | rebuilt | Central goal node ringed by one marker per chapter; each marker completes when its chapter is done; map converges on the center. |
| 2 | **Create — the machine web** | Skybound `create` (~101q), re-validated against Create 6 | Two roots → wide tree: Power · Transmission · Automation · Processing · Components · Logistics, with merge points. Backbone. |
| 3 | **Aeronautics — flight → airships** | Skybound `aeronautics`, pruned | goggles → envelopes → propellers/bearings → gyro → burner → steam → smart prop → levitite → pearlescent → first airship → skyfarer. Keeps `aeronautics:`+`simulated:`+`offroad:`+throwable-rope+waystone; adds owner's Gyroscope Stabilizers / aero-cam. Prunes AeroCali/AeroClaims/AeroCovers/CreatePropulsion. |

### Prune (mods absent) — ~344 quests

Big Cannons · Copycats · Crafts & Additions · Deep Seas · Interiors · Ore
Excavation · Slice & Dice · Aeroworks · Dyeable Components (HATS) · Toolgun ·
Create Propulsion. These were optional side content; the Create→Aeronautics
spine is unaffected.

### New (owner's mods Skybound ignored)

| # | Chapter | Mods | Tree |
|---|---------|------|------|
| 4 | **From Soil to Table** | Farmer's Delight, Croptopia (+compat), Overweight/Smarter Farmers | Farming roots → cooking / gardening / foraging branches → feast milestones. |
| 5 | **The Create Kitchen** | Create Food, Ratatouille, cratedelight | Create automation → automated kitchens → mass-produced meals. Feeds off Create. |
| 6 | **Builder's Yard** | Supplementaries, Quark, Dramatic Doors, Bits'n'Bob's, Diagonal Windows/Fences/Walls | One cluster per mod → "build your sky-base" milestone. |
| 7 | **The Wide World** | Terralith, Waystones, Dungeons-and-Taverns, Philip's Ruins | Visit biomes → light waystones → clear dungeons/ruins (exploration tasks). |
| 8 | **Hunter & Beast** | Alex's Mobs, nyfsspiders, BigShot | Hunt mobs → gather drops → craft gear → bosses (kill tasks). |
| 9 | **Feet First** | reliable gliders, grapplemod, walljump, AirHop, immersive-winds | Learn each traversal skill → chaining challenges → cross the world airborne. |

The owner's existing 4 chapters are absorbed/expanded into Create + Aeronautics.

## Reward design (generous + fun — owner directive 2026-12-20)

Rewards must feel **generous and fun**, accelerating progression rather than punishing it:

- **Every quest pays a bundle**, not a single item: XP points (`xp`) + XP levels
  (`xp_levels`) + **2–4 progression-useful items** + **1 random pull** from the
  current tier's reward table.
- **Tiered reward tables** (`quests/reward_tables/`): each tier holds ~10–20 weighted
  entries; counts are **stacks, not singles**; common useful items are high-weight,
  rare/fun items are low-weight **jackpots**.
- **`loot_size` scales with importance:** 1 for normal quests, **2–3 for milestone
  quests** (chapter gates, first airship, skyfarer/dragon).
- **Milestones use the generous reward types:** `all_table` (give everything) or
  `choice` (player picks) instead of a single `random` pull — never `loot` (which can
  give nothing). Milestone bundles also include a **special/fun** item (cosmetic,
  music disc, rare drop, player head).
- **Progression acceleration:** rewards deliberately include materials for the *next*
  step (so players aren't grinding), and each chapter opens with a **starter bundle**.
- Reward item IDs are validated like any other item, and every `random`/`all_table`/
  `loot`/`choice` table reference must resolve to an existing reward table.

## Constraints

- Every item/reward ID must exist in the installed mods (offline validate + in-game verify).
- Every quest/chapter needs a `lang/en_us.snbt` entry (`quest.<id>.title`, etc.); descriptions optional.
- Every `dependencies` ID must resolve to a quest in the book.
- No references to pruned mods.
- Quest completion is per-world; content syncs via e4mc.
- Deploy is repo → game (`deploy.ps1`), then a full game restart (`/reload` unreliable).
- Keep tracked files launcher-agnostic (no TLauncher paths; machine path lives in gitignored `.local/`).

## Target scale

~250–300 quests across 9 chapters.