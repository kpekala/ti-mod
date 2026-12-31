#!/usr/bin/env python3
"""Generate the Twilight Hexes EU4 map from tools/galaxy.json."""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw


ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "tools" / "galaxy.json"


def axial_distance(first: dict[str, Any], second: dict[str, Any]) -> int:
    dq = first["q"] - second["q"]
    dr = first["r"] - second["r"]
    return max(abs(dq), abs(dr), abs(dq + dr))


def expected_coordinates(radius: int) -> set[tuple[int, int]]:
    return {
        (q, r)
        for q in range(-radius, radius + 1)
        for r in range(-radius, radius + 1)
        if max(abs(q), abs(r), abs(q + r)) <= radius
    }


def load_galaxy() -> dict[str, Any]:
    data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    provinces = data.get("provinces", [])
    radius = data.get("radius")
    ids = [province.get("id") for province in provinces]
    coordinates = [(province.get("q"), province.get("r")) for province in provinces]

    if radius != 3:
        raise ValueError("galaxy.json must define a radius-3 grid.")
    if len(provinces) != 37 or set(coordinates) != expected_coordinates(radius):
        raise ValueError("galaxy.json must contain every cell in the radius-3 grid.")
    if len(set(ids)) != len(ids) or sorted(ids) != list(range(1, 38)):
        raise ValueError("Province IDs must be unique and exactly 1 through 37.")
    if len(set(coordinates)) != len(coordinates):
        raise ValueError("Province axial coordinates must be unique.")
    if len({province["name"] for province in provinces}) != len(provinces):
        raise ValueError("Province names must be unique.")
    if any(province.get("kind") not in {"land", "space"} for province in provinces):
        raise ValueError("Every province kind must be either 'land' or 'space'.")
    boundary = data.get("boundary", {})
    if (
        boundary.get("id") != max(ids) + 1
        or not isinstance(boundary.get("name"), str)
        or not boundary["name"]
        or not isinstance(boundary.get("color"), list)
        or len(boundary["color"]) != 3
        or boundary["color"] == [0, 0, 0]
        or any(
            not isinstance(component, int) or not 0 <= component <= 255
            for component in boundary["color"]
        )
    ):
        raise ValueError(
            "boundary must define the next province ID, a name, and a non-black RGB color."
        )
    if tuple(boundary["color"]) in {province_color(pid) for pid in ids}:
        raise ValueError("The boundary color must be unique.")

    countries = data.get("countries", [])
    tags = [country.get("tag") for country in countries]
    if not countries or len(set(tags)) != len(tags):
        raise ValueError("countries must define unique country tags.")
    country_by_tag = {country["tag"]: country for country in countries}
    for country in countries:
        if (
            not isinstance(country.get("tag"), str)
            or not re.fullmatch(r"[A-Z0-9]{3}", country["tag"])
            or not isinstance(country.get("name"), str)
            or not country["name"]
            or not isinstance(country.get("adjective"), str)
            or not country["adjective"]
            or not isinstance(country.get("culture"), str)
            or not re.fullmatch(r"[a-z0-9_]+", country["culture"])
            or not isinstance(country.get("capital"), int)
            or not isinstance(country.get("ruler"), str)
            or not isinstance(country.get("dynasty"), str)
            or not isinstance(country.get("color"), list)
            or len(country["color"]) != 3
            or not isinstance(country.get("revolutionary_color"), list)
            or len(country["revolutionary_color"]) != 3
            or any(
                not isinstance(value, int) or not 0 <= value <= 255
                for value in country["color"] + country["revolutionary_color"]
            )
        ):
            raise ValueError(f"Invalid country definition: {country!r}")

    if len({tuple(country["color"]) for country in countries}) != len(countries):
        raise ValueError("Country colors must be unique.")
    province_by_id = {province["id"]: province for province in provinces}
    faction_development: dict[str, int] = {}
    for province in provinces:
        if province["kind"] == "space":
            if any(key in province for key in ("owner", "culture", "development")):
                raise ValueError(
                    f"Space province {province['id']} cannot have land history data."
                )
            continue
        development = province.get("development")
        culture = province.get("culture")
        owner = province.get("owner")
        if (
            not isinstance(development, list)
            or len(development) != 3
            or any(not isinstance(value, int) or value < 1 for value in development)
            or not isinstance(culture, str)
            or not re.fullmatch(r"[a-z0-9_]+", culture)
        ):
            raise ValueError(
                f"Land province {province['id']} needs culture and three positive development values."
            )
        if owner is not None:
            if owner not in country_by_tag:
                raise ValueError(
                    f"Province {province['id']} has unknown owner tag {owner!r}."
                )
            country = country_by_tag[owner]
            if country["culture"] != culture:
                raise ValueError(
                    f"Province {province['id']} culture does not match {owner}."
                )
            faction_development[owner] = faction_development.get(owner, 0) + sum(
                development
            )
    for country in countries:
        capital = province_by_id.get(country["capital"])
        if capital is None or capital.get("owner") != country["tag"]:
            raise ValueError(
                f"Country {country['tag']} capital must be one of its owned provinces."
            )
        if country.get("faction") and not country.get("home_system"):
            raise ValueError(f"Faction {country['tag']} must define its home system.")
        if country.get("faction") and not any(
            province.get("owner") == country["tag"]
            and province.get("system") == country["home_system"]
            for province in provinces
        ):
            raise ValueError(
                f"Faction {country['tag']} must own its configured home system."
            )
    faction_totals = {
        tag: faction_development.get(tag, 0)
        for tag, country in country_by_tag.items()
        if country.get("faction")
    }
    if len(faction_totals) != 6 or len(set(faction_totals.values())) != 1:
        raise ValueError(
            f"The six factions must have equal starting development: {faction_totals}"
        )

    corners = {
        (-radius, 0),
        (-radius, radius),
        (0, -radius),
        (0, radius),
        (radius, -radius),
        (radius, 0),
    }
    home_systems: dict[str, list[dict[str, Any]]] = {}
    for province in provinces:
        if "system" in province and province["system"] not in {
            "Mecatol Rex",
            "Neutral Alpha",
            "Neutral Beta",
            "Neutral Gamma",
            "Neutral Delta",
        }:
            home_systems.setdefault(province["system"], []).append(province)

    if len(home_systems) != 6:
        raise ValueError("The six faction home systems must be present.")
    occupied_corners: set[tuple[int, int]] = set()
    for name, planets in home_systems.items():
        home_corners = {
            (planet["q"], planet["r"])
            for planet in planets
            if (planet["q"], planet["r"]) in corners
        }
        if len(home_corners) != 1:
            raise ValueError(
                f"Home system {name} must occupy exactly one outer-ring corner."
            )
        corner = next(iter(home_corners))
        if corner in occupied_corners:
            raise ValueError("Each home system must occupy a different grid corner.")
        occupied_corners.add(corner)
        if len(planets) > 1:
            reachable = {id(planets[0])}
            changed = True
            while changed:
                changed = False
                for first in planets:
                    if id(first) not in reachable:
                        continue
                    for second in planets:
                        if (
                            id(second) not in reachable
                            and axial_distance(first, second) == 1
                        ):
                            reachable.add(id(second))
                            changed = True
            if len(reachable) != len(planets):
                raise ValueError(f"Planets in home system {name} must be adjacent.")
    if occupied_corners != corners:
        raise ValueError("Home systems must occupy all six outer-ring corners.")

    width = data.get("width")
    height = data.get("height")
    tile_radius = data.get("tile_radius")
    if (
        not isinstance(width, int)
        or not isinstance(height, int)
        or width % 256 != 0
        or height % 256 != 0
    ):
        raise ValueError("Map width and height must be multiples of 256.")
    if not isinstance(tile_radius, int) or tile_radius < 1:
        raise ValueError("tile_radius must be a positive integer.")

    return data


def province_color(province_id: int) -> tuple[int, int, int]:
    return (
        32 + (province_id * 47) % 192,
        32 + (province_id * 89) % 192,
        32 + (province_id * 131) % 192,
    )


def axial_to_pixel(
    q: int, r: int, width: int, height: int, tile_radius: int
) -> tuple[float, float]:
    x = width / 2 + 1.5 * tile_radius * q
    y = height / 2 + math.sqrt(3) * tile_radius * (r + q / 2)
    return x, y


def hex_points(
    center: tuple[float, float], tile_radius: int
) -> list[tuple[int, int]]:
    cx, cy = center
    return [
        (
            round(cx + tile_radius * math.cos(math.radians(angle))),
            round(cy + tile_radius * math.sin(math.radians(angle))),
        )
        for angle in range(0, 360, 60)
    ]


def read_palette(vanilla_map: Path, filename: str) -> list[int]:
    path = vanilla_map / filename
    with Image.open(path) as image:
        if image.mode != "P":
            raise ValueError(
                f"Expected vanilla {filename} to be an 8-bit indexed bitmap; "
                f"found mode {image.mode}."
            )
        palette = image.getpalette()
        if palette is None:
            raise ValueError(f"Vanilla {filename} does not contain a palette.")
        return palette


def indexed_image(
    size: tuple[int, int], fill: int, palette: list[int]
) -> Image.Image:
    image = Image.new("P", size, fill)
    image.putpalette(palette)
    return image


def write_utf8(path: Path, content: str) -> None:
    with path.open("w", encoding="utf-8", newline="\n") as output_file:
        output_file.write(content)


def validate_country_tags(data: dict[str, Any], vanilla_common: Path) -> None:
    vanilla_tag_dir = vanilla_common / "country_tags"
    vanilla_tags: set[str] = set()
    for path in vanilla_tag_dir.rglob("*.txt"):
        vanilla_tags.update(
            re.findall(r"(?m)^\s*([A-Z0-9]{3})\s*=", path.read_text(encoding="latin-1"))
        )
    collisions = sorted(
        country["tag"]
        for country in data["countries"]
        if country["tag"] in vanilla_tags
    )
    if collisions:
        raise ValueError(f"Country tags collide with vanilla EU4 tags: {collisions}")


def write_map_text(data: dict[str, Any], output: Path) -> None:
    map_dir = output / "map"
    history_dir = output / "history" / "provinces"
    map_dir.mkdir(parents=True, exist_ok=True)
    history_dir.mkdir(parents=True, exist_ok=True)
    provinces = sorted(data["provinces"], key=lambda province: province["id"])
    land = [province for province in provinces if province["kind"] == "land"]
    space = [province for province in provinces if province["kind"] == "space"]
    boundary = data["boundary"]
    boundary_id = boundary["id"]

    with (map_dir / "definition.csv").open(
        "w", encoding="utf-8", newline=""
    ) as definition_file:
        writer = csv.writer(definition_file, delimiter=";", lineterminator="\n")
        writer.writerow(("province", "red", "green", "blue", "x", "x"))
        for province in provinces:
            red, green, blue = province_color(province["id"])
            writer.writerow((province["id"], red, green, blue, province["name"], "x"))
        writer.writerow((boundary_id, *boundary["color"], boundary["name"], "x"))

    sea_starts = " ".join(str(province["id"]) for province in space)
    default_map = f"""width = {data["width"]}
height = {data["height"]}

max_provinces = {boundary_id + 1}
sea_starts = {{ {sea_starts} }}
only_used_for_random = {{ }}
lakes = {{ }}
force_coastal = {{ }}

definitions = "definition.csv"
provinces = "provinces.bmp"
positions = "positions.txt"
rivers = "rivers.bmp"
terrain = "terrain.bmp"
terrain_definition = "terrain.txt"
heightmap = "heightmap.bmp"
tree_definition = "trees.bmp"
continent = "continent.txt"
climate = "climate.txt"
region = "region.txt"
superregion = "superregion.txt"
area = "area.txt"
adjacencies = "adjacencies.csv"
provincegroup = "provincegroup.txt"
tree = {{ 3 4 7 10 }}
"""
    write_utf8(map_dir / "default.map", default_map)

    land_ids = " ".join(str(province["id"]) for province in land) + f" {boundary_id}"
    space_ids = " ".join(str(province["id"]) for province in space)
    area_text = f"""# Keep land and sea provinces in separate areas.
galaxy_land_area = {{
\t{land_ids}
}}
galaxy_space_area = {{
\t{space_ids}
}}
"""
    write_utf8(map_dir / "area.txt", area_text)
    write_utf8(
        map_dir / "region.txt",
        "random_new_world_region = {\n}\n\n"
        "galaxy_region = {\n\tareas = {\n\t\tgalaxy_land_area\n\t}\n}\n"
        "galaxy_space_region = {\n\tareas = {\n\t\tgalaxy_space_area\n\t}\n}\n",
    )
    write_utf8(
        map_dir / "superregion.txt",
        "galaxy_superregion = {\n\tgalaxy_region\n}\n"
        "galaxy_space_superregion = {\n\tgalaxy_space_region\n}\n",
    )
    write_utf8(map_dir / "continent.txt", f"galaxy = {{\n\t{land_ids}\n}}\n")
    mild_winter_ids = " ".join(str(province["id"]) for province in land)
    write_utf8(
        map_dir / "climate.txt",
        f"mild_winter = {{\n\t{mild_winter_ids}\n}}\n"
        f"impassable = {{ {boundary_id} }}\n",
    )
    write_utf8(map_dir / "provincegroup.txt", "# No custom province groups.\n")
    localisation_dir = output / "localisation"
    localisation_dir.mkdir(parents=True, exist_ok=True)
    with (localisation_dir / "galaxy_l_english.yml").open(
        "w", encoding="utf-8-sig", newline="\n"
    ) as localisation_file:
        localisation_file.write(
            'l_english:\n'
            ' galaxy_land_area:0 "Galaxy"\n'
            ' galaxy_space_area:0 "Galactic Void"\n'
        )
    write_utf8(
        map_dir / "adjacencies.csv",
        "From;To;Type;Through;start_x;start_y;stop_x;stop_y;Comment\n"
        "6;19;sea;12;-1;-1;-1;-1;New Terra-Mecatol Rex\n"
        "-1;-1;;-1;-1;-1;-1;-1;-1;\n",
    )
    write_utf8(
        map_dir / "terrain.txt",
        """categories = {
\tpti = {
\t\ttype = pti
\t}
\tocean = {
\t\tcolor = { 255 255 255 }
\t\tsound_type = sea
\t\tis_water = yes
\t\tmovement_cost = 1.0
\t}
\tfarmlands = {
\t\tcolor = { 179 255 64 }
\t\ttype = plains
\t\tsound_type = plains
\t\tmovement_cost = 1.0
\t\tlocal_development_cost = -0.05
\t\tsupply_limit = 10
\t}
\tforest = {
\t\tcolor = { 18 74 9 }
\t\ttype = forest
\t\tsound_type = forest
\t\tmovement_cost = 1.25
\t}
\twoods = {
\t\tcolor = { 41 155 22 }
\t\ttype = forest
\t\tsound_type = forest
\t\tmovement_cost = 1.10
\t}
\tgrasslands = {
\t\tcolor = { 90 235 27 }
\t\ttype = plains
\t\tsound_type = plains
\t\tmovement_cost = 1.0
\t}
\tjungle = {
\t\tcolor = { 98 163 18 }
\t\ttype = jungle
\t\tsound_type = jungle
\t\tmovement_cost = 1.5
\t}
\tdesert = {
\t\tcolor = { 242 242 111 }
\t\ttype = desert
\t\tsound_type = desert
\t\tmovement_cost = 1.05
\t}
}

terrain = {
\tplains = { type = grasslands color = { 4 } }
\tocean = { type = ocean color = { 15 } }
}

tree = {
\tforest = { terrain = forest color = { 3 4 6 7 19 20 } }
\twoods = { terrain = woods color = { 2 5 8 18 } }
\tjungle = { terrain = jungle color = { 13 14 15 } }
\tpalms = { terrain = desert color = { 12 } }
\tsavana = { terrain = grasslands color = { 27 28 29 30 } }
}
""",
    )

    positions: list[str] = []
    for province in provinces:
        center = axial_to_pixel(
            province["q"],
            province["r"],
            data["width"],
            data["height"],
            data["tile_radius"],
        )
        x, y = center
        positions.append(f'#{province["name"]}\n{province["id"]}={{')
        positions.append(
            "\tposition={\n\t\t"
            + " ".join(f"{value:.3f}" for _ in range(7) for value in (x, y))
            + " \n\t}"
        )
        positions.append("\trotation={\n\t\t" + " ".join(["0.000"] * 7) + "\n\t}")
        positions.append("\theight={\n\t\t" + " ".join(["0.000"] * 7) + "\n\t}")
        positions.append("}")
    positions.extend(
        [
            f'#{boundary["name"]}\n{boundary_id}={{',
            "\tposition={\n\t\t"
            + " ".join(["32.000"] * 14)
            + "\n\t}",
            "\trotation={\n\t\t" + " ".join(["0.000"] * 7) + "\n\t}",
            "\theight={\n\t\t" + " ".join(["0.000"] * 7) + "\n\t}",
            "}",
        ]
    )
    write_utf8(map_dir / "positions.txt", "\n".join(positions) + "\n")

    for province in land:
        tax, production, manpower = province["development"]
        history_lines = [
            f"base_tax = {tax}",
            f"base_production = {production}",
            f"base_manpower = {manpower}",
            "trade_goods = grain",
            "is_city = yes",
            f"culture = {province['culture']}",
            "religion = catholic",
        ]
        owner = province.get("owner")
        if owner:
            history_lines.extend(
                (f"add_core = {owner}", f"owner = {owner}", f"controller = {owner}")
            )
        history = "\n".join(history_lines) + "\n"
        history_path = history_dir / f'{province["id"]}-{province["name"]}.txt'
        write_utf8(history_path, history)
    write_utf8(
        history_dir / f'{boundary_id}-{boundary["name"]}.txt',
        "# Impassable map boundary.\n",
    )


def write_country_files(data: dict[str, Any], output: Path) -> None:
    common_dir = output / "common"
    tag_dir = common_dir / "country_tags"
    country_dir = common_dir / "countries"
    culture_dir = common_dir / "cultures"
    history_dir = output / "history" / "countries"
    for directory in (tag_dir, country_dir, culture_dir, history_dir):
        directory.mkdir(parents=True, exist_ok=True)

    tags: list[str] = []
    for country in data["countries"]:
        tag = country["tag"]
        tags.append(f'{tag} = "countries/{tag}.txt"')
        color = " ".join(str(value) for value in country["color"])
        revolutionary_color = " ".join(
            str(value) for value in country["revolutionary_color"]
        )
        write_utf8(
            country_dir / f"{tag}.txt",
            "graphical_culture = westerngfx\n"
            f"color = {{ {color} }}\n"
            f"revolutionary_colors = {{ {revolutionary_color} }}\n",
        )
        country_history = (
            "government = monarchy\n"
            "technology_group = western\n"
            f"primary_culture = {country['culture']}\n"
            "religion = catholic\n"
            f"capital = {country['capital']}\n"
            "1444.11.11 = {\n"
            "\tmonarch = {\n"
            f"\t\tname = \"{country['ruler']}\"\n"
            f"\t\tdynasty = \"{country['dynasty']}\"\n"
            "\t\tbirth_date = 1400.1.1\n"
            "\t\tadm = 3\n"
            "\t\tdip = 3\n"
            "\t\tmil = 3\n"
            "\t}\n"
            "}\n"
        )
        write_utf8(
            history_dir / f"{tag} - {country['name']}.txt", country_history
        )
    write_utf8(tag_dir / "twilight_hexes.txt", "\n".join(tags) + "\n")

    cultures: dict[str, list[dict[str, Any]]] = {}
    for country in data["countries"]:
        cultures.setdefault(country["culture"], []).append(country)
    culture_lines = ["galactic = {", "\tgraphical_culture = westerngfx"]
    for culture, culture_countries in sorted(cultures.items()):
        names = sorted(
            {country["ruler"].split()[0] for country in culture_countries}
        )
        dynasties = sorted({country["dynasty"] for country in culture_countries})
        culture_lines.append(f"\t{culture} = {{")
        primary_tag = next(
            (
                country["tag"]
                for country in culture_countries
                if country.get("faction")
            ),
            None,
        )
        if primary_tag:
            culture_lines.append(f"\t\tprimary = {primary_tag}")
        culture_lines.extend(
            (
                f"\t\tmale_names = {{ {' '.join(names)} }}",
                f"\t\tfemale_names = {{ {' '.join(names)} }}",
                f"\t\tdynasty_names = {{ {' '.join(dynasties)} }}",
                "\t}",
            )
        )
    culture_lines.append("}")
    write_utf8(culture_dir / "twilight_hexes.txt", "\n".join(culture_lines) + "\n")

    localization_dir = output / "localisation"
    localization_dir.mkdir(parents=True, exist_ok=True)
    with (localization_dir / "countries_l_english.yml").open(
        "w", encoding="utf-8-sig", newline="\n"
    ) as localization_file:
        localization_file.write("l_english:\n")
        for country in data["countries"]:
            localization_file.write(
                f" {country['tag']}:0 \"{country['name']}\"\n"
                f" {country['tag']}_ADJ:0 \"{country['adjective']}\"\n"
            )
        for culture in sorted(cultures):
            localization_file.write(f" {culture}:0 \"{culture.replace('_', ' ').title()}\"\n")


def write_bitmaps(data: dict[str, Any], vanilla_map: Path, output: Path) -> None:
    map_dir = output / "map"
    map_dir.mkdir(parents=True, exist_ok=True)
    size = (data["width"], data["height"])
    tile_radius = data["tile_radius"]
    province_image = Image.new("RGB", size, tuple(data["boundary"]["color"]))
    province_draw = ImageDraw.Draw(province_image)

    for province in sorted(data["provinces"], key=lambda item: item["id"]):
        center = axial_to_pixel(
            province["q"], province["r"], data["width"], data["height"], tile_radius
        )
        points = hex_points(center, tile_radius)
        province_draw.polygon(points, fill=province_color(province["id"]))

    province_image.save(map_dir / "provinces.bmp", format="BMP")

    terrain = indexed_image(size, 4, read_palette(vanilla_map, "terrain.bmp"))
    terrain_draw = ImageDraw.Draw(terrain)
    with Image.open(vanilla_map / "heightmap.bmp") as vanilla_heightmap:
        if vanilla_heightmap.mode != "L":
            raise ValueError(
                "Expected vanilla heightmap.bmp to be an 8-bit grayscale bitmap; "
                f"found mode {vanilla_heightmap.mode}."
            )
    heightmap = Image.new("L", size, 128)
    heightmap_draw = ImageDraw.Draw(heightmap)

    for province in sorted(data["provinces"], key=lambda item: item["id"]):
        center = axial_to_pixel(
            province["q"], province["r"], data["width"], data["height"], tile_radius
        )
        points = hex_points(center, tile_radius)
        is_land = province["kind"] == "land"
        terrain_draw.polygon(points, fill=4 if is_land else 15)
        heightmap_draw.polygon(points, fill=128 if is_land else 64)

    terrain.save(map_dir / "terrain.bmp", format="BMP")
    heightmap.save(map_dir / "heightmap.bmp", format="BMP")

    rivers = indexed_image(size, 0, read_palette(vanilla_map, "rivers.bmp"))
    rivers.save(map_dir / "rivers.bmp", format="BMP")

    with Image.open(vanilla_map / "provinces.bmp") as vanilla_provinces:
        if vanilla_provinces.mode != "RGB":
            raise ValueError(
                "Expected vanilla provinces.bmp to be a 24-bit RGB bitmap; "
                f"found mode {vanilla_provinces.mode}."
            )
        with Image.open(vanilla_map / "trees.bmp") as vanilla_trees:
            if vanilla_trees.mode != "P":
                raise ValueError(
                    "Expected vanilla trees.bmp to be an 8-bit indexed bitmap; "
                    f"found mode {vanilla_trees.mode}."
                )
            tree_size = (
                round(data["width"] * vanilla_trees.width / vanilla_provinces.width),
                round(data["height"] * vanilla_trees.height / vanilla_provinces.height),
            )
    trees = indexed_image(tree_size, 0, read_palette(vanilla_map, "trees.bmp"))
    for x, tree_type in enumerate((3, 4, 7, 10, 2, 13, 12, 27)):
        trees.putpixel((x, 0), tree_type)
    trees.save(map_dir / "trees.bmp", format="BMP")

    with Image.open(vanilla_map / "world_normal.bmp") as vanilla_normal:
        if vanilla_normal.mode != "RGB":
            raise ValueError(
                "Expected vanilla world_normal.bmp to be a 24-bit RGB bitmap; "
                f"found mode {vanilla_normal.mode}."
            )
    normal = Image.new("RGB", (data["width"] // 2, data["height"] // 2), (128, 128, 255))
    normal.save(map_dir / "world_normal.bmp", format="BMP")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--eu4-path",
        type=Path,
        required=True,
        help="Path to the EU4 installation used as a bitmap-format reference.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "TwilightImperium",
        help="Mod directory to write (defaults to ./TwilightImperium).",
    )
    args = parser.parse_args()

    vanilla_map = args.eu4_path / "map"
    for filename in (
        "terrain.bmp",
        "heightmap.bmp",
        "rivers.bmp",
        "trees.bmp",
        "world_normal.bmp",
    ):
        if not (vanilla_map / filename).is_file():
            raise FileNotFoundError(f"Vanilla map reference not found: {vanilla_map / filename}")

    data = load_galaxy()
    validate_country_tags(data, args.eu4_path / "common")
    output = args.output.resolve()
    write_map_text(data, output)
    write_country_files(data, output)
    write_bitmaps(data, vanilla_map, output)
    print(f"Generated {len(data['provinces'])} provinces in {output}")


if __name__ == "__main__":
    main()
