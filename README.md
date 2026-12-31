# Twilight Hexes

Twilight Hexes is a small Europa Universalis IV total-conversion prototype. Phase 2
provides a radius-3, flat-topped hex galaxy (37 provinces) and six playable factions.
Planet provinces are land; open-space provinces are sea. The six faction home
systems occupy the six outer corners, all three hexes from unowned, high-development
Mecatol Rex. Pixels outside the grid use a separate impassable boundary province.
Four neutral planets begin as one-province minor countries. The Sol and Jol-Nar
tags use `FDS` and `UJN` because vanilla EU4 already assigns `SOL` and `JOL`.
A minimal Mecatol Rex trade node replaces vanilla trade-node data whose province
IDs refer to the replaced map. Vanilla colonial-region, native, trade-company,
and great-project definitions are also excluded for that reason.

## Generate and validate the map

The generator uses Python and Pillow. It reads the vanilla installation's indexed
map bitmaps only to reproduce their BMP modes and palettes; it never writes to the
game installation.

```powershell
python -m pip install Pillow
python .\tools\generate_map.py --eu4-path "C:\Program Files (x86)\Steam\steamapps\common\Europa Universalis IV"
python .\tools\validate.py
```

`tools\galaxy.json` is the single source of province, ownership, development,
country, and grid data. Generation is deterministic and checks custom tags
against the selected vanilla installation. To write to another mod directory,
pass `--output "C:\path\to\mod"`.

## Install

Copy the `TwilightImperium` directory and `TwilightImperium.mod` file into:

```text
%USERPROFILE%\Documents\Paradox Interactive\Europa Universalis IV\mod
```

Enable **Twilight Hexes** in the EU4 launcher and start a 1444 game. National
ideas, flags, and the full trade network are planned for phase 3. After testing,
send the game's `logs\error.log` so mod-caused errors can be checked before
proceeding.
