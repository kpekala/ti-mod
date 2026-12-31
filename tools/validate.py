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
        header = next(csv.reader(definition_file, delimiter=";"), None)
        if header != ["province", "red", "green", "blue", "x", "x"]:
            fail("definition.csv must use the vanilla province header.")
        definition_file.seek(0)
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

    if (0, 0, 0) in image_colors:
        fail("provinces.bmp contains black pixels, which EU4 reserves.")

    unlisted = image_colors - colors
    if unlisted:
        fail(f"provinces.bmp contains colors missing from definition.csv: {sorted(unlisted)}")
    absent = colors - image_colors
    if absent:
        fail(f"definition.csv contains colors absent from provinces.bmp: {sorted(absent)}")

    boundary = data["boundary"]
    expected_ids = {province["id"] for province in data["provinces"]}
    expected_ids.add(boundary["id"])
    if province_ids != expected_ids:
        fail(
            "definition.csv province IDs do not match galaxy.json: "
            f"missing={sorted(expected_ids - province_ids)}, "
            f"extra={sorted(province_ids - expected_ids)}"
        )

    climate_text = (map_dir / "climate.txt").read_text(encoding="utf-8")
    impassable = re.search(r"\bimpassable\s*=\s*\{([^}]*)\}", climate_text)
    impassable_ids = (
        {int(value) for value in re.findall(r"\d+", impassable[1])}
        if impassable
        else set()
    )
    if boundary["id"] not in impassable_ids:
        fail("The galaxy boundary must be assigned to the impassable climate.")

    default_map = (map_dir / "default.map").read_text(encoding="utf-8")
    if (
        'provincegroup = "provincegroup.txt"' not in default_map
        or not (map_dir / "provincegroup.txt").is_file()
    ):
        fail("default.map must reference the generated provincegroup.txt.")
    if not re.search(r"(?m)^\s*tree\s*=\s*\{[^}]*\}", default_map):
        fail("default.map must define tree bitmap indices.")
    max_provinces = re.search(
        r"(?m)^\s*max_provinces\s*=\s*(\d+)", default_map
    )
    if not max_provinces or int(max_provinces[1]) != max(province_ids) + 1:
        fail("default.map max_provinces must follow the highest defined province ID.")

    tree_definition = re.search(
        r"(?m)^\s*tree\s*=\s*\{([^}]*)\}", default_map
    )
    tree_indices = {int(value) for value in re.findall(r"\d+", tree_definition[1])}
    terrain_text = (map_dir / "terrain.txt").read_text(encoding="utf-8")
    terrain_tree_block = re.search(r"(?s)\btree\s*=\s*\{(.*?)\n\}", terrain_text)
    if not terrain_tree_block:
        fail("terrain.txt must define tree types.")
    tree_types = [
        (name, {int(value) for value in re.findall(r"\d+", colors)})
        for name, colors in re.findall(
            r"(\w+)\s*=\s*\{\s*terrain\s*=\s*\w+\s+color\s*=\s*\{([^}]*)\}\s*\}",
            terrain_tree_block[1],
        )
    ]
    if not tree_types:
        fail("terrain.txt must define at least one tree type.")
    with Image.open(map_dir / "trees.bmp") as image:
        if image.mode != "P":
            fail(f"trees.bmp must be indexed, not {image.mode}.")
        tree_pixels = set(image.getdata())
        missing_tree_indices = tree_indices - tree_pixels
    if missing_tree_indices:
        fail(
            "trees.bmp must contain every tree index from default.map: "
            f"{sorted(missing_tree_indices)}"
        )
    missing_tree_types = [
        name for name, colors in tree_types if not colors & tree_pixels
    ]
    if missing_tree_types:
        fail(
            "trees.bmp must contain a pixel for every defined tree type: "
            f"{sorted(missing_tree_types)}"
        )

    adjacency_lines = (map_dir / "adjacencies.csv").read_text(
        encoding="utf-8"
    ).splitlines()
    if (
        not adjacency_lines
        or adjacency_lines[0]
        != "From;To;Type;Through;start_x;start_y;stop_x;stop_y;Comment"
        or adjacency_lines[-1] != "-1;-1;;-1;-1;-1;-1;-1;-1;"
    ):
        fail("adjacencies.csv must use the vanilla header and final sentinel.")
    adjacency_rows = list(
        csv.reader(adjacency_lines[1:-1], delimiter=";")
    )
    if not adjacency_rows:
        fail("adjacencies.csv must define at least one adjacency.")
    for row in adjacency_rows:
        if len(row) != 9:
            fail(f"Invalid adjacency row: {row!r}")
        try:
            endpoints = (int(row[0]), int(row[1]))
            through = int(row[3])
        except ValueError as error:
            fail(f"Invalid adjacency province ID in {row!r}: {error}")
        if not set((*endpoints, through)) <= province_ids or not row[2]:
            fail(f"Adjacency references an undefined province: {row!r}")

    trade_node_alias = MOD / "common" / "00_tradenodes.txt"
    trade_node_path = MOD / "common" / "tradenodes" / "00_tradenodes.txt"
    if not trade_node_alias.is_file() or not trade_node_path.is_file():
        fail("Bootstrap trade-node files must match the game file lookups.")
    trade_node_text = trade_node_path.read_text(encoding="utf-8")
    trade_locations = {
        int(value)
        for value in re.findall(r"\blocation\s*=\s*(\d+)", trade_node_text)
    }
    trade_members = {
        int(value)
        for block in re.findall(
            r"\bmembers\s*=\s*\{([^}]*)\}", trade_node_text
        )
        for value in re.findall(r"\d+", block)
    }
    if (
        not trade_locations
        or not trade_members
        or (trade_locations | trade_members) - province_ids
    ):
        fail("Bootstrap trade-node references must use defined province IDs.")

    land_ids = {
        province["id"] for province in data["provinces"] if province["kind"] == "land"
    }
    land_ids.add(boundary["id"])
    history_dir = MOD / "history" / "provinces"
    history_ids = {
        int(match.group(1))
        for path in history_dir.glob("*.txt")
        if (match := re.match(r"(\d+)-", path.name))
    }
    missing_history = land_ids - history_ids
    if missing_history:
        fail(f"Land provinces missing history: {sorted(missing_history)}")

    countries = data["countries"]
    tag_file = MOD / "common" / "country_tags" / "twilight_hexes.txt"
    tag_definitions = {
        tag: path
        for tag, path in re.findall(
            r'(?m)^\s*([A-Z0-9]{3})\s*=\s*"([^"]+)"',
            tag_file.read_text(encoding="utf-8"),
        )
    }
    expected_tags = {country["tag"] for country in countries}
    if set(tag_definitions) != expected_tags:
        fail(
            "Country tag definitions do not match galaxy.json: "
            f"missing={sorted(expected_tags - set(tag_definitions))}, "
            f"extra={sorted(set(tag_definitions) - expected_tags)}"
        )
    country_history_dir = MOD / "history" / "countries"
    owned_development: dict[str, int] = {}
    owned_provinces: dict[str, list[dict[str, object]]] = {
        country["tag"]: [] for country in countries
    }
    for province in data["provinces"]:
        owner = province.get("owner")
        if owner:
            owned_provinces[owner].append(province)
    for country in countries:
        tag = country["tag"]
        country_file = MOD / "common" / tag_definitions[tag]
        if not country_file.is_file():
            fail(f"Country {tag} references a missing country file.")
        country_history = country_history_dir / f'{tag} - {country["name"]}.txt'
        if not country_history.is_file():
            fail(f"Country {tag} is missing its 1444 history.")
        country_history_text = country_history.read_text(encoding="utf-8")
        capital = re.search(r"(?m)^\s*capital\s*=\s*(\d+)", country_history_text)
        if (
            not capital
            or int(capital[1]) != country["capital"]
            or f"primary_culture = {country['culture']}" not in country_history_text
            or "government = monarchy" not in country_history_text
            or "religion = catholic" not in country_history_text
            or "1444.11.11 = {" not in country_history_text
        ):
            fail(f"Country {tag} has incomplete start history.")
        capital_province = next(
            (
                province
                for province in owned_provinces[tag]
                if province["id"] == country["capital"]
            ),
            None,
        )
        if capital_province is None:
            fail(f"Country {tag} does not own its configured capital.")
        for province in owned_provinces[tag]:
            history_path = next(
                history_dir.glob(f'{province["id"]}-*.txt'), None
            )
            if history_path is None:
                fail(f"Owned province {province['id']} has no history file.")
            province_history = history_path.read_text(encoding="utf-8")
            if (
                f"owner = {tag}" not in province_history
                or f"add_core = {tag}" not in province_history
                or f"culture = {country['culture']}" not in province_history
            ):
                fail(
                    f"Owned province {province['id']} lacks owner, core, or culture data."
                )
            development = province["development"]
            expected_development = (
                f"base_tax = {development[0]}",
                f"base_production = {development[1]}",
                f"base_manpower = {development[2]}",
            )
            if not all(line in province_history for line in expected_development):
                fail(f"Province {province['id']} development is out of sync.")
            owned_development[tag] = owned_development.get(tag, 0) + sum(
                development
            )
        if not country.get("faction") and len(owned_provinces[tag]) != 1:
            fail(f"Neutral minor {tag} must own exactly one province.")
    faction_totals = {
        country["tag"]: owned_development.get(country["tag"], 0)
        for country in countries
        if country.get("faction")
    }
    if len(faction_totals) != 6 or len(set(faction_totals.values())) != 1:
        fail(f"Faction starting development must be equal: {faction_totals}")
    culture_file = MOD / "common" / "cultures" / "twilight_hexes.txt"
    if not culture_file.is_file():
        fail("Custom faction cultures are missing.")
    culture_text = culture_file.read_text(encoding="utf-8")
    for culture in {country["culture"] for country in countries}:
        if not re.search(rf"(?m)^\s*{re.escape(culture)}\s*=\s*\{{", culture_text):
            fail(f"Culture {culture} is missing from the custom culture group.")

    area_text = (map_dir / "area.txt").read_text(encoding="utf-8")
    area_text = re.sub(r"#.*", "", area_text)
    area_membership: dict[int, list[str]] = {}
    area_names: set[str] = set()
    for area_name, contents in re.findall(
        r"(?m)^\s*([A-Za-z0-9_]+_area)\s*=\s*\{([^}]*)\}", area_text
    ):
        area_names.add(area_name)
        for province_id in re.findall(r"\b\d+\b", contents):
            area_membership.setdefault(int(province_id), []).append(area_name)
    expected_ids = {province["id"] for province in data["provinces"]}
    expected_ids.add(boundary["id"])
    missing_areas = expected_ids - area_membership.keys()
    extra_areas = area_membership.keys() - expected_ids
    duplicate_areas = {
        province_id
        for province_id, memberships in area_membership.items()
        if len(memberships) != 1
    }
    if missing_areas or extra_areas or duplicate_areas:
        fail(
            "Area assignments must cover each province exactly once: "
            f"missing={sorted(missing_areas)}, extra={sorted(extra_areas)}, "
            f"duplicates={sorted(duplicate_areas)}"
        )

    space_ids = {
        province["id"] for province in data["provinces"] if province["kind"] == "space"
    }
    land_area_names = {area_membership[province_id][0] for province_id in land_ids}
    space_area_names = {area_membership[province_id][0] for province_id in space_ids}
    if land_area_names & space_area_names:
        fail("Land and sea provinces must be assigned to separate areas.")

    localization_dir = MOD / "localisation"
    localization_keys: set[str] = set()
    for path in localization_dir.glob("*_l_english.yml"):
        content = path.read_text(encoding="utf-8-sig")
        for line_number, line in enumerate(content.splitlines(), start=1):
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            if line.strip() == "l_english:":
                continue
            match = re.match(r"\s*([A-Za-z0-9_.:-]+):\d*\s+", line)
            if not match:
                fail(f"Invalid English localization entry at {path}:{line_number}")
            key = match.group(1)
            if key in localization_keys:
                fail(f"Duplicate English localization key {key!r} in {path}")
            localization_keys.add(key)
    missing_area_localization = area_names - localization_keys
    if missing_area_localization:
        fail(
            "Missing English area localization keys: "
            f"{sorted(missing_area_localization)}"
        )
    required_country_keys = {
        key
        for country in countries
        for key in (country["tag"], f'{country["tag"]}_ADJ', country["culture"])
    }
    missing_country_localization = required_country_keys - localization_keys
    if missing_country_localization:
        fail(
            "Missing English country/culture localization keys: "
            f"{sorted(missing_country_localization)}"
        )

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
