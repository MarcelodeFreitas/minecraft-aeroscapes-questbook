# Minecraft: Aeroscapes — Questbook

The FTB Quests questbook for the **Aeroscapes** modpack (Minecraft 1.21.1, NeoForge —
Create + Create: Aeronautics), built for two-player e4mc sessions.

This repo is the **source of truth** for the questbook. The live copy lives in your
Minecraft game folder and is deployed from here with `deploy.ps1`.

## What's here

| Path | What it is |
|---|---|
| `quests/chapters/*.snbt` | Chapter content: quests, tasks, rewards, dependencies, layout |
| `quests/lang/en_us.snbt` | All quest/chapter **titles and descriptions** (FTB Quests stores text as translation keys) |
| `quests/data.snbt` | Global book settings (progression mode, grid scale, …) |
| `quests/chapter_groups.snbt` | Chapter grouping (currently empty) |
| `reference/justquests-original/` | The original JustQuests datapack the book was based on |
| `reference/item-ids*.txt` | Item-ID lists used to validate quest/reward items against the mod jars |
| `deploy.ps1` | Copies `quests/` into a game folder's `config/ftbquests/quests/` |

## Deploying to the game

The game reads the questbook from `<game-folder>/config/ftbquests/quests/`, where
`<game-folder>` is your Minecraft game directory — the one containing `config/`, `mods/`,
`saves/`. The exact location depends on your launcher and instance, so it is **not**
hard-coded here.

Point `deploy.ps1` at your game folder in one of two ways:

1. Create the gitignored local config `.local/config.ps1`:
   ```powershell
   $GameFolder = "C:\Path\To\Your\GameFolder"
   ```
2. Or pass it each time: `./deploy.ps1 -GameFolder "C:\Path\To\Your\GameFolder"`

Then **restart the game** — config changes need a full restart (`/reload` is unreliable
for this pack). Quest *completion* is per-world and is NOT stored here; only the book
content is.

> ⚠️ Direction is one-way: **repo → game**. If you ever tweak the book in-game with the
> FTB Quests editor, copy those changes back into this repo before the next deploy, or
> they will be overwritten.

## Editing notes

- Chapter / quest / task / reward IDs are 16-char hex. Anything referenced by
  `dependencies` must have an explicit ID.
- Titles and descriptions live in `lang/en_us.snbt`, keyed:
  `quest.<id>.title`, `quest.<id>.quest_desc`, `chapter.<id>.title`,
  `chapter.<id>.chapter_subtitle`.
- Validate every item ID against the mod jars before adding a quest
  (see `reference/item-ids*.txt`).
- The other player needs **no** questbook files of their own — FTB Quests syncs chapter
  content over e4mc automatically.