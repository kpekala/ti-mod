# Task: EU4 total conversion mod "Twilight Hexes"

## Goal
Create a small, playable Europa Universalis IV mod that replaces the world with a hexagonal galaxy inspired by Twilight Imperium 4th Edition. Stability and simplicity matter more than features.

## Before you start
- Ask me for the path to my EU4 installation and my game version. Use the vanilla files as the reference for every file format. Do not guess syntax.
- Never edit or commit vanilla game files.

## Map
- A hex grid of radius 3 (37 hexes), centred, with flat-topped hexes.
- Each hex is one province. Planets are land provinces; empty space is sea provinces.
- The centre hex is Mecatol Rex: a high-development, unowned or neutral province.
- Six home systems sit at the corners of the outer ring. A home system with several planets uses adjacent land hexes.
- Every faction must be roughly equally far from Mecatol Rex.
- Area outside the grid is impassable.

## Map generation
Write `tools/generate_map.py` (Python + Pillow) that builds all map files from one data file, `tools/galaxy.json`. Do not draw bitmaps by hand. Output must be deterministic.

Generate or provide:
- `map/provinces.bmp` (24-bit, unique colour per province, no anti-aliasing, width and height multiples of 256)
- `map/definition.csv`, `map/default.map`, `map/positions.txt`
- `map/terrain.bmp`, `map/heightmap.bmp`, `map/rivers.bmp`, `map/trees.bmp`, `map/world_normal.bmp`, matching the bit depth and palette of vanilla
- `map/area.txt`, `region.txt`, `superregion.txt`, `continent.txt`, `climate.txt`, `adjacencies.csv`

## Factions

| Tag | Faction | Home planets |
|---|---|---|
| SOL | Federation of Sol | Jord |
| HAC | Emirates of Hacan | Arretze, Hercant, Kamdorn |
| LET | Barony of Letnev | Arc Prime, Wren Terra |
| JOL | Universities of Jol-Nar | Jol, Nar |
| XXC | Xxcha Kingdom | Archon Ren, Archon Tau |
| LZX | L1Z1X Mindnet | [0.0.0] |

Check that no tag collides with a vanilla tag. Keep total starting development equal across factions.

Give each faction a colour, a simple original flag (TGA, 128×128), a ruler, a culture, a government and one set of national ideas reflecting its TI4 identity (for example, Hacan: trade; Letnev: military; Jol-Nar: technology). One shared religion is enough.

## Other game data
- Country tags, country files, country and province history for the 11 November 1444 start
- A few neutral planets with one-province minor countries
- A simple trade network with no cycles, ending at Mecatol Rex
- English localisation (`*_l_english.yml`, UTF-8 with BOM)
- `descriptor.mod` with `replace_path` entries for vanilla history and other content that references removed provinces or tags

## Out of scope
Custom missions, events, units, 3D models, music, expansion factions and copied Twilight Imperium artwork or text.

## Work in phases
Commit after each phase and stop so I can test in game.
1. Mod skeleton and hex map that loads to the main menu.
2. Six factions, selectable and playable.
3. Trade, national ideas, flags and localisation.

## Acceptance criteria
- `tools/validate.py` passes: unique province IDs and colours, every colour in `provinces.bmp` listed in `definition.csv`, every land province has history and belongs to an area, no missing localisation keys.
- The game loads and runs 10 in-game years in observer mode without crashing.
- `error.log` has no errors caused by the mod. You cannot run the game, so ask me to send the log after each phase.
- `README.md` explains how to generate the map and install the mod.
