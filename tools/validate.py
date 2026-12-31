#!/usr/bin/env python3
"""Validate the generated Twilight Hexes map and its province references."""

from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path

from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
MOD = ROOT / "TwilightImperium"


def fail(message: str) -> None:
    raise ValueError(message)


def validate() -> None:
    data = json.loads((ROOT / "tools" / "galaxy.json").read_text(encoding="utf-8"))
    map_dir = MOD / "map"
    with (map_dir / "definition.csv").open(
        encoding="utf-8-sig", newline=""
    ) as definition_file:
        rows = list(csv.DictReader(definition_file, delimiter=";"))

    if not rows:
        fail("definition.csv contains no province definitions.")

    province_ids: set[int] = set()
    colors: set[tuple[int, int, int]] = set()
    for row in rows:
        try:
            province_id = int(row["province"])
            color = (int(row["red"]), int(row["green"]), int(row["blue"]))
        except (KeyError, ValueError) as error:
            fail(f"Invalid province definition row: {row!r} ({error})")
        if province_id in province_ids:
            fail(f"Duplicate province ID: {province_id}")
        if color in colors:
            fail(f"Duplicate province color: {color}")
        if any(component < 0 or component > 255 for component in color):
            fail(f"Province {province_id} has an invalid RGB color: {color}")
        province_ids.add(province_id)
        colors.add(color)

    with Image.open(map_dir / "provinces.bmp") as image:
        if image.mode != "RGB":
            fail(f"provinces.bmp must be 24-bit RGB, not {image.mode}.")
        if image.width % 256 or image.height % 256:
            fail("provinces.bmp dimensions must be multiples of 256.")
        image_colors = set(image.getdata())

    image_colors.discard((0, 0, 0))
    unlisted = image_colors - colors
    if unlisted:
        fail(f"provinces.bmp contains colors missing from definition.csv: {sorted(unlisted)}")
    absent = colors - image_colors
    if absent:
        fail(f"definition.csv contains colors absent from provinces.bmp: {sorted(absent)}")

    expected_ids = {province["id"] for province in data["provinces"]}
    if province_ids != expected_ids:
        fail(
            "definition.csv province IDs do not match galaxy.json: "
            f"missing={sorted(expected_ids - province_ids)}, "
            f"extra={sorted(province_ids - expected_ids)}"
        )

    land_ids = {
        province["id"] for province in data["provinces"] if province["kind"] == "land"
    }
    history_dir = MOD / "history" / "provinces"
    history_ids = {
        int(match.group(1))
        for path in history_dir.glob("*.txt")
        if (match := re.match(r"(\d+)-", path.name))
    }
    missing_history = land_ids - history_ids
    if missing_history:
        fail(f"Land provinces missing history: {sorted(missing_history)}")

    area_text = (map_dir / "area.txt").read_text(encoding="utf-8")
    area_text = re.sub(r"#.*", "", area_text)
    area_ids = {int(match) for match in re.findall(r"\b\d+\b", area_text)}
    missing_areas = land_ids - area_ids
    if missing_areas:
        fail(f"Land provinces not assigned to an area: {sorted(missing_areas)}")

    localization_dir = MOD / "localisation"
    localization_keys: set[str] = set()
    for path in localization_dir.glob("*_l_english.yml"):
        content = path.read_text(encoding="utf-8-sig")
        for line_number, line in enumerate(content.splitlines(), start=1):
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            match = re.match(r"\s*([A-Za-z0-9_.:-]+):\d*\s+", line)
            if not match:
                fail(f"Invalid English localization entry at {path}:{line_number}")
            key = match.group(1)
            if key in localization_keys:
                fail(f"Duplicate English localization key {key!r} in {path}")
            localization_keys.add(key)

    idea_dir = MOD / "common" / "ideas"
    for path in idea_dir.glob("*.txt"):
        for line_number, line in enumerate(
            path.read_text(encoding="utf-8").splitlines(), start=1
        ):
            match = re.match(r'\s*(?:name|desc)\s*=\s*"?([A-Za-z0-9_.:-]+)"?\s*$', line)
            if match and match.group(1) not in localization_keys:
                fail(
                    f"Missing English localization key {match.group(1)!r} "
                    f"referenced at {path}:{line_number}"
                )

    print(
        f"Validation passed: {len(province_ids)} provinces, "
        f"{len(land_ids)} land provinces, all colors and land references valid."
    )


if __name__ == "__main__":
    try:
        validate()
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(f"Validation failed: {error}", file=sys.stderr)
        sys.exit(1)
