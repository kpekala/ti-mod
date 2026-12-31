# Twilight Hexes

Twilight Hexes is a small Europa Universalis IV total-conversion prototype. Phase 1
replaces the world map with a radius-3, flat-topped hex galaxy (37 provinces).
Planet provinces are land; open-space provinces are sea. The six faction home
systems occupy the six outer corners, all three hexes from unowned, high-development
Mecatol Rex. Pixels outside the grid use a separate impassable boundary province. A minimal
Mecatol Rex trade node replaces vanilla trade-node data whose province IDs refer
to the replaced map. Vanilla colonial-region, native, trade-company, and
great-project definitions are also excluded for that reason.

## Generate and validate the map

The generator uses Python and Pillow. It reads the vanilla installation's indexed
map bitmaps only to reproduce their BMP modes and palettes; it never writes to the
game installation.

```powershell
python -m pip install Pillow
python .\tools\generate_map.py --eu4-path "C:\Program Files (x86)\Steam\steamapps\common\Europa Universalis IV"
python .\tools\validate.py
```

`tools\galaxy.json` is the single source of province and grid data. Generation is
deterministic. To write to another mod directory, pass `--output "C:\path\to\mod"`.

## Install phase 1

Copy the `TwilightImperium` directory and `TwilightImperium.mod` file into:

```text
%USERPROFILE%\Documents\Paradox Interactive\Europa Universalis IV\mod
```

Enable **Twilight Hexes** in the EU4 launcher and start the game. This phase
provides the map and a bootstrap trade node; factions and the full trade network
are added in later phases.
After testing, send the game's `logs\error.log` so mod-caused errors can be
checked before proceeding.
