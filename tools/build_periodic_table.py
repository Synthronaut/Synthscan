"""Build the Star Citizen Periodic Table & Harvestables catalog (data/periodic_table.json).

Combines extracted Data.p4k records from ``research/game_reference_cache`` with
SynthScan's exported game, mining, refinery, crafting, and Wikelo catalogs to
produce an element-by-element dossier and laser/rig setup advisor.
"""
from __future__ import annotations

import csv
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Symbol assignments chosen to feel like a real scientific Periodic Table while
# avoiding collisions across all Star Citizen ores, gems, and harvestables.
ELEMENT_SYMBOLS: dict[str, str] = {
    # Ship ores
    "Ice": "Ic",
    "Aluminum": "Al",
    "Tin": "Sn",
    "Titanium": "Ti",
    "Tungsten": "W",
    "Diamond": "Dm",
    "Borase": "Bo",
    "Copper": "Cu",
    "Corundum": "Cr",
    "Iron": "Fe",
    "Quartz": "Qz",
    "Silicon": "Si",
    "Agricium": "Ag",
    "Beryl": "Be",
    "Hephaestanite": "Hp",
    "Laranite": "Lr",
    "Gold": "Au",
    "Torite": "To",
    "Bexalite": "Bx",
    "Ouratite": "Ou",
    "Aslarite": "As",
    "Taranite": "Tr",
    "Riccite": "Rc",
    "Stileron": "St",
    "Lindinium": "Ln",
    "Quantainium": "Qn",
    "Savrilium": "Sv",
    # ROC & FPS gems/ores
    "Aphorite": "Ap",
    "Beradom": "Bm",
    "Dolivine": "Dl",
    "Glacosite": "Gl",
    "Jaclium": "Jc",
    "Saldynium": "Sd",
    "Feynmaline": "Fy",
    "Hadanite": "Hd",
    "Sadaryx": "Sx",
    "Carinite": "Cn",
    "Carinite (Pure)": "Cp",
    "Janalite": "Jn",
    # Harvestables — Flora, Fungi & Fauna
    "Amiant Pod": "Am",
    "Amioshi Plague": "Ao",
    "Bluemoon Fungus": "Bf",
    "Miner's Horn": "Mh",
    "Blue Bilva": "Bb",
    "Decari Pod": "Dc",
    "Degnous Root": "Dg",
    "Flareweed Stalk": "Fw",
    "Fotia Seedpod": "Ft",
    "Gasping Weevil Eggs": "Gw",
    "Golden Medmon": "Gm",
    "Heart of the Woods": "Hw",
    "Jumping Limes": "Jl",
    "Kopion Horn": "Kh",
    "Lunes (Spiral Fruit)": "Lu",
    "Marok Gem": "Mg",
    "Molina Mold": "Mm",
    "Oza": "Oz",
    "Pingala Seeds": "Pg",
    "Pitambu": "Pt",
    "Prota": "Pr",
    "Quasi Grazer Egg": "Qe",
    "Quasi Grazer Tongue": "Qt",
    "Ranta Dung": "Rd",
    "Revenant Pod": "Rv",
    "Stone Bug Shell": "Sb",
    "Sunset Berries": "Su",
    "Valakkar Fang": "Vf",
    "Valakkar Pearl": "Vp",
    "Wuotan Seed": "Wu",
    "Yormandi Eye": "Ye",
    "Yormandi Tongue": "Yt",
}

# Periodic grid placement for the 27 Ship Ores (rows 1..3, cols 1..10) +
# 12 ROC/FPS minerals (rows 4..5, cols 1..12 or rows 4..5 cols 1..10).
# Columns progress left-to-right from 0 instability (cool blue) to 1000 instability (volatile crimson).
SHIP_GRID_LAYOUT: list[tuple[str, int, int]] = [
    # Period 1 (7 elements — classic periodic top arch with cols 4..6 open, Light/Common/Volatile bookends)
    ("Ice", 1, 1),
    ("Aluminum", 1, 2),
    ("Tin", 1, 3),
    ("Titanium", 1, 7),
    ("Borase", 1, 8),
    ("Quantainium", 1, 10),
    ("Savrilium", 1, 9),
    # Period 2 (10 elements — Industrial & Uncommon Transition Series)
    ("Tungsten", 2, 1),
    ("Diamond", 2, 2),
    ("Copper", 2, 3),
    ("Iron", 2, 4),
    ("Agricium", 2, 5),
    ("Hephaestanite", 2, 6),
    ("Gold", 2, 7),
    ("Bexalite", 2, 8),
    ("Taranite", 2, 9),
    ("Lindinium", 2, 10),
    # Period 3 (10 elements — Dense Silicates, Refractories & Exotic Alloys)
    ("Quartz", 3, 1),
    ("Silicon", 3, 2),
    ("Corundum", 3, 3),
    ("Beryl", 3, 4),
    ("Laranite", 3, 5),
    ("Torite", 3, 6),
    ("Ouratite", 3, 7),
    ("Aslarite", 3, 8),
    ("Riccite", 3, 9),
    ("Stileron", 3, 10),
]

GROUND_FPS_LAYOUT: list[tuple[str, int, int]] = [
    ("Aphorite", 4, 1),
    ("Beradom", 4, 2),
    ("Dolivine", 4, 3),
    ("Glacosite", 4, 4),
    ("Jaclium", 4, 5),
    ("Saldynium", 4, 6),
    ("Feynmaline", 4, 7),
    ("Hadanite", 4, 8),
    ("Sadaryx", 4, 9),
    ("Carinite", 4, 10),
    ("Carinite (Pure)", 5, 9),
    ("Janalite", 5, 10),
]

# Rarity tiers aligned with MiningData.h & StarBreaker quality distributions
SHIP_RARITY: dict[str, tuple[str, int, int, list[str]]] = {
    # name: (rarity, base_signature, max_cluster, default_systems)
    "Quantainium": ("Legendary", 5200, 2, ["Stanton", "Pyro", "Nyx"]),
    "Savrilium": ("Legendary", 5300, 2, ["Pyro", "Nyx"]),
    "Stileron": ("Epic", 4800, 3, ["Pyro"]),
    "Riccite": ("Epic", 4700, 3, ["Pyro"]),
    "Lindinium": ("Epic", 4600, 3, ["Pyro"]),
    "Ouratite": ("Epic", 4500, 3, ["Pyro"]),
    "Bexalite": ("Rare", 4200, 4, ["Stanton", "Pyro"]),
    "Taranite": ("Rare", 4100, 4, ["Stanton", "Pyro"]),
    "Aslarite": ("Rare", 4050, 4, ["Pyro"]),
    "Gold": ("Rare", 3950, 4, ["Stanton", "Pyro", "Nyx"]),
    "Beryl": ("Uncommon", 3600, 5, ["Stanton", "Pyro", "Nyx"]),
    "Borase": ("Uncommon", 3550, 5, ["Stanton", "Pyro"]),
    "Laranite": ("Uncommon", 3500, 5, ["Stanton", "Pyro"]),
    "Agricium": ("Uncommon", 3450, 5, ["Stanton", "Pyro"]),
    "Torite": ("Uncommon", 3400, 5, ["Nyx", "Pyro"]),
    "Hephaestanite": ("Uncommon", 3350, 5, ["Stanton", "Pyro", "Nyx"]),
    "Titanium": ("Common", 3100, 6, ["Stanton", "Pyro", "Nyx"]),
    "Tungsten": ("Common", 3080, 6, ["Stanton", "Pyro", "Nyx"]),
    "Corundum": ("Common", 3050, 6, ["Stanton", "Pyro", "Nyx"]),
    "Copper": ("Common", 3020, 6, ["Stanton", "Pyro", "Nyx"]),
    "Iron": ("Common", 3000, 6, ["Stanton", "Pyro", "Nyx"]),
    "Quartz": ("Common", 2980, 6, ["Stanton", "Pyro", "Nyx"]),
    "Silicon": ("Common", 2960, 6, ["Stanton", "Pyro", "Nyx"]),
    "Tin": ("Common", 2940, 6, ["Stanton", "Pyro", "Nyx"]),
    "Aluminum": ("Common", 2920, 6, ["Stanton", "Pyro", "Nyx"]),
    "Ice": ("Common", 2900, 6, ["Stanton", "Pyro", "Nyx"]),
    "Diamond": ("Common", 3000, 6, ["Stanton"]),
}

HARVESTABLE_SPECS: list[dict] = [
    {
        "name": "Amiant Pod",
        "kind": "flora",
        "rarity": "Uncommon",
        "stem": "harvestable_amiant",
        "preset": "plant_amiant",
        "aliases": ["Amiant Pod", "Amiant"],
        "extra_locs": [("Pyro IV", "Pyro", "planet")],
        "method": "Tree-canopy hand gather on temperate Pyro IV groves",
    },
    {
        "name": "Amioshi Plague",
        "kind": "fungus",
        "rarity": "Common",
        "stem": "harvestable_amioshiplague",
        "preset": "plant_amioshi",
        "aliases": ["Amioshi Plague"],
        "extra_locs": [("Stanton & Pyro Caves", "Stanton / Pyro", "cave")],
        "method": "Hand gather from invasive lichen colonies on damp rock faces & cave walls",
    },
    {
        "name": "Bluemoon Fungus",
        "kind": "fungus",
        "rarity": "Uncommon",
        "stem": "harvestable_armillaria",
        "preset": "plant_armillaria",
        "aliases": ["Bluemoon Fungus", "Armillaria"],
        "extra_locs": [("Dark Subterranean Caves", "Stanton / Pyro", "cave")],
        "method": "Hand gather fruiting caps deep inside humid underground caves",
    },
    {
        "name": "Miner's Horn",
        "kind": "fungus",
        "rarity": "Rare",
        "stem": "harvestable_armillaria_lev",
        "preset": "",
        "aliases": ["Miner's Horn"],
        "extra_locs": [("Delamar / QV Mining Station", "Nyx", "station")],
        "method": "Hand gather near industrial water/sewer conduits at QV Station / Nyx",
    },
    {
        "name": "Blue Bilva",
        "kind": "flora",
        "rarity": "Common",
        "stem": "harvestable_bluebilva",
        "preset": "",
        "aliases": ["Blue Bilva"],
        "extra_locs": [("Hurston", "Stanton", "planet"), ("microTech", "Stanton", "planet")],
        "method": "Hand forage ripe fruit pods from temperate flora",
    },
    {
        "name": "Decari Pod",
        "kind": "flora",
        "rarity": "Uncommon",
        "stem": "harvestable_decari",
        "preset": "plant_decari",
        "aliases": ["Decari Pod", "Decari"],
        "extra_locs": [("Pyro I", "Pyro", "planet")],
        "method": "Hand gather spore pods on Pyro I volcanic flats",
    },
    {
        "name": "Degnous Root",
        "kind": "flora",
        "rarity": "Common",
        "stem": "harvestable_degnous",
        "preset": "plant_degnous",
        "aliases": ["Degnous Root", "Degnous"],
        "extra_locs": [("Hurston", "Stanton", "planet"), ("microTech", "Stanton", "planet")],
        "method": "Hand forage along damp shorelines & shallow basins",
    },
    {
        "name": "Flareweed Stalk",
        "kind": "flora",
        "rarity": "Uncommon",
        "stem": "harvestable_flareweed",
        "preset": "plant_flareweed",
        "aliases": ["Flareweed Stalk", "Flareweed"],
        "extra_locs": [("Pyro IV", "Pyro", "planet")],
        "method": "Hand gather resilient water-filtering stalks on Pyro IV",
    },
    {
        "name": "Fotia Seedpod",
        "kind": "flora",
        "rarity": "Rare",
        "stem": "harvestable_fotia",
        "preset": "plant_fotia",
        "aliases": ["Fotia Seedpod", "Fotia"],
        "extra_locs": [("Pyro I", "Pyro", "planet")],
        "method": "Hand gather solar-flare scrub seedpods across Pyro I",
    },
    {
        "name": "Golden Medmon",
        "kind": "flora",
        "rarity": "Uncommon",
        "stem": "harvestable_goldenmedmon",
        "preset": "plant_goldenmedmon",
        "aliases": ["Golden Medmon"],
        "extra_locs": [("Hurston", "Stanton", "planet"), ("microTech", "Stanton", "planet")],
        "method": "Collect fallen ripe fruit beneath Maru Ebony trees in temperate biomes",
    },
    {
        "name": "Heart of the Woods",
        "kind": "fungus",
        "rarity": "Rare",
        "stem": "harvestable_heartofthewoods",
        "preset": "plant_heartofthewoods",
        "aliases": ["Heart of the Woods"],
        "extra_locs": [("microTech", "Stanton", "planet")],
        "method": "Hand harvest toxic crimson fungi growing on cold conifer bark",
    },
    {
        "name": "Jumping Limes",
        "kind": "flora",
        "rarity": "Common",
        "stem": "harvestable_jumpinglime",
        "preset": "",
        "aliases": ["Jumping Limes", "Jumping Lime"],
        "extra_locs": [("Daymar / Pyro Savannah", "Stanton / Pyro", "moon")],
        "method": "Hand harvest desert cactus fruit in arid biomes",
    },
    {
        "name": "Lunes (Spiral Fruit)",
        "kind": "flora",
        "rarity": "Uncommon",
        "stem": "harvestable_spiral",
        "preset": "",
        "aliases": ["Lunes (Spiral Fruit)", "Spiral Fruit", "Lunes"],
        "extra_locs": [("Temperate Biomes / Loot", "Stanton / Pyro", "planet")],
        "method": "Hand gather spiral-patterned orchard fruit in warm zones",
    },
    {
        "name": "Molina Mold",
        "kind": "fungus",
        "rarity": "Uncommon",
        "stem": "harvestable_molinamold",
        "preset": "",
        "aliases": ["Molina Mold"],
        "extra_locs": [("Levski / Abandoned Habs", "Nyx / Stanton", "cave")],
        "method": "Wear a sealed helmet; gather aggressive spore clusters in damp ruins & caves",
    },
    {
        "name": "Oza",
        "kind": "flora",
        "rarity": "Common",
        "stem": "harvestable_oza",
        "preset": "",
        "aliases": ["Oza"],
        "extra_locs": [("Temperate Agricultural Zones", "Stanton", "planet")],
        "method": "Hand gather hardy citrus produce",
    },
    {
        "name": "Pingala Seeds",
        "kind": "flora",
        "rarity": "Rare",
        "stem": "harvestable_pingala",
        "preset": "plant_pingala",
        "aliases": ["Pingala Seeds", "Pingala"],
        "extra_locs": [("Pyro II (Monox)", "Pyro", "planet")],
        "method": "Hand gather Fibonacci-spiral seeds on Monox (Pyro II)",
    },
    {
        "name": "Pitambu",
        "kind": "flora",
        "rarity": "Common",
        "stem": "harvestable_pitambu",
        "preset": "plant_pitambu",
        "aliases": ["Pitambu"],
        "extra_locs": [("Hurston", "Stanton", "planet"), ("microTech", "Stanton", "planet")],
        "method": "Hand forage immune-boosting fruit from Hurston & microTech flora",
    },
    {
        "name": "Prota",
        "kind": "fungus",
        "rarity": "Rare",
        "stem": "harvestable_prota",
        "preset": "plant_prota",
        "aliases": ["Prota"],
        "extra_locs": [("Hurston", "Stanton", "planet"), ("Arial", "Stanton", "moon")],
        "method": "Hand scrape industrial adhesive slime mold from caustic/hot surfaces on Hurston & Arial",
    },
    {
        "name": "Revenant Pod",
        "kind": "flora",
        "rarity": "Uncommon",
        "stem": "harvestable_revenant",
        "preset": "plant_revenant",
        "aliases": ["Revenant Pod", "Revenant"],
        "extra_locs": [("Hurston", "Stanton", "planet"), ("Daymar", "Stanton", "moon")],
        "method": "Harvest dark Altrucia tree seed pods on arid plateaus & Hurston/Daymar",
    },
    {
        "name": "Sunset Berries",
        "kind": "flora",
        "rarity": "Common",
        "stem": "harvestable_sunsetberry",
        "preset": "plant_sunsetberry",
        "aliases": ["Sunset Berries", "Sunset Berry"],
        "extra_locs": [("microTech", "Stanton", "planet")],
        "method": "Hand forage alpine bushes on microTech (inedible raw — toxic!)",
    },
    {
        "name": "Wuotan Seed",
        "kind": "flora",
        "rarity": "Rare",
        "stem": "harvestable_wuotan",
        "preset": "plant_wuotan",
        "aliases": ["Wuotan Seed", "Wuotan"],
        "extra_locs": [("Pyro I", "Pyro", "planet")],
        "method": "Spot bioluminescent pods at dusk/night across Pyro I",
    },
    {
        "name": "Ranta Dung",
        "kind": "fauna",
        "rarity": "Uncommon",
        "stem": "harvestable_rantadung",
        "preset": "",
        "aliases": ["Ranta Dung"],
        "extra_locs": [("Stanton & Pyro Caves / Outposts", "Stanton / Pyro", "cave")],
        "method": "Forage cubic crustacean droppings inside caves (used in industrial bio-fuel/crafting)",
    },
    {
        "name": "Gasping Weevil Eggs",
        "kind": "fauna",
        "rarity": "Rare",
        "stem": "carryable_2h_fl_05x05x05_commodity_food_gaspingweevileggs",
        "preset": "",
        "aliases": ["Gasping Weevil Eggs"],
        "extra_locs": [("Contested Outposts & Freighter Wrecks", "Pyro", "outpost")],
        "method": "Tractor-beam 2H bio-canister from derelict wrecks & Pyro stashes (seal-eating pest risk!)",
    },
    {
        "name": "Kopion Horn",
        "kind": "fauna",
        "rarity": "Rare",
        "stem": "harvestable_trophy_1h_kopionhorn",
        "preset": "",
        "aliases": [
            "Kopion Horn",
            "Cave Kopion Horn",
            "Irradiated Kopion Horn",
            "Savannah Kopion Horn",
            "Tundra Kopion Horn",
        ],
        "extra_locs": [("microTech Tundra / Hurston Savannah / Caves / Lazarus Pyro I", "Stanton / Pyro", "surface")],
        "method": "Hunt & loot pack-predator Kopions across caves, savannahs, tundra, or Storm Breaker sites for Wikelo barters",
    },
    {
        "name": "Marok Gem",
        "kind": "fauna",
        "rarity": "Rare",
        "stem": "harvestable_trophy_1h_marockpearl",
        "preset": "",
        "aliases": ["Marok Gem", "Marok Pearl"],
        "extra_locs": [("Stanton & Pyro Skies / Mountain Cliffs", "Stanton / Pyro", "surface")],
        "method": "Hunt airborne Marok predators & extract their compressed gizzard stones",
    },
    {
        "name": "Quasi Grazer Egg",
        "kind": "fauna",
        "rarity": "Rare",
        "stem": "harvestable_trophy_1h_quasigrazeregg",
        "preset": "",
        "aliases": [
            "Quasi Grazer Egg",
            "Desert Quasi Grazer Egg",
            "Boreal Quasi Grazer Egg",
            "Grassland Quasi Grazer Egg",
            "Jungle Quasi Grazer Egg",
            "Tundra Quasi Grazer Egg",
        ],
        "extra_locs": [("Hurston Grasslands / microTech Boreal & Tundra / Pyro III", "Stanton / Pyro", "surface")],
        "method": "Track Quasi Grazer herds & gather biome eggs for Wikelo Collector missions",
    },
    {
        "name": "Quasi Grazer Tongue",
        "kind": "fauna",
        "rarity": "Rare",
        "stem": "harvestable_trophy_1h_quasigrazertongue",
        "preset": "",
        "aliases": ["Quasi Grazer Tongue"],
        "extra_locs": [("microTech / Tundra Biomes", "Stanton", "surface")],
        "method": "Hunt tundra Quasi Grazers and harvest culinary/crafting trophy",
    },
    {
        "name": "Valakkar Fang",
        "kind": "fauna",
        "rarity": "Epic",
        "stem": "harvestable_trophy_1h_vlkadultfang",
        "preset": "",
        "aliases": [
            "Valakkar Fang",
            "Valakkar Fang (Juvenile)",
            "Valakkar Fang (Adult)",
            "Valakkar Fang (Apex)",
            "Irradiated Valakkar Fang (Juvenile)",
            "Irradiated Valakkar Fang (Adult)",
            "Irradiated Valakkar Fang (Apex)",
        ],
        "extra_locs": [("Pyro I (Lazarus Radiation Storms)", "Pyro", "surface")],
        "method": "Bring Rad-suit & heavy FPS weapons to Pyro I Storm Breaker zones; Apex fangs require a Tractor Beam",
    },
    {
        "name": "Valakkar Pearl",
        "kind": "fauna",
        "rarity": "Legendary",
        "stem": "carryable_2h_fl_vlk_pearl_irradiated_super_01",
        "preset": "",
        "aliases": [
            "Valakkar Pearl",
            "Irradiated Valakkar Pearl",
            "Irradiated Valakkar Pearl (Grade AAA)",
            "Irradiated Valakkar Pearl (Grade AA)",
            "Irradiated Valakkar Pearl (Grade A)",
            "Irradiated Valakkar Pearl (Grade B)",
            "Irradiated Valakkar Pearl (Grade C)",
        ],
        "extra_locs": [("Pyro I (Apex Valakkar / Lazarus Complex)", "Pyro", "surface")],
        "method": "Apex Storm Breaker boss encounter on Pyro I; top Grade AA/AAA pearls unlock Wikelo Favorites, Ships & Polaris",
    },
    {
        "name": "Yormandi Eye",
        "kind": "fauna",
        "rarity": "Epic",
        "stem": "harvestable_trophy_1h_yormandi_eye",
        "preset": "",
        "aliases": ["Yormandi Eye"],
        "extra_locs": [("ASD / Pyro Containment Chambers", "Pyro", "facility")],
        "method": "Combat trophy from Yormandi specimens — prized for stealth gear blueprints & Wikelo XDL/Fresnel trades",
    },
    {
        "name": "Yormandi Tongue",
        "kind": "fauna",
        "rarity": "Epic",
        "stem": "carryable_2h_cy_yormandi_tongue",
        "preset": "",
        "aliases": ["Yormandi Tongue"],
        "extra_locs": [("ASD / Pyro Containment Chambers", "Pyro", "facility")],
        "method": "2H combat trophy from Yormandi specimens — traded at Wikelo Emporium for weapons & optical rangefinders",
    },
    {
        "name": "Stone Bug Shell",
        "kind": "fauna",
        "rarity": "Uncommon",
        "stem": "harvestable_stonebug",
        "preset": "",
        "aliases": ["Stone Bug Shell", "Stone Bug"],
        "extra_locs": [("Pyro / Hurston Rocky Biomes & Caves", "Stanton / Pyro", "cave")],
        "method": "2H carapace collected from armored Stone Bugs in rocky caverns",
    },
]


def _find_latest_cache() -> Path | None:
    root = ROOT / "research" / "game_reference_cache"
    if not root.exists():
        return None
    dirs = [p for p in root.iterdir() if p.is_dir() and (p / "records").exists()]
    if not dirs:
        return None
    return max(dirs, key=lambda p: p.stat().st_mtime)


def _get_comps(rv: dict) -> dict[str, dict]:
    c = rv.get("Components")
    if isinstance(c, dict):
        return c
    if isinstance(c, list):
        return {(x.get("_Type_") or str(i)): x for i, x in enumerate(c) if isinstance(x, dict)}
    return {}


def _load_global_ini(cache: Path | None) -> dict[str, str]:
    gini: dict[str, str] = {}
    if not cache:
        return gini
    path = cache / "localization" / "Data" / "Localization" / "english" / "global.ini"
    if not path.exists():
        return gini
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            gini[k.strip().lstrip("@")] = v.strip()
    return gini


def _load_location_labels() -> dict[str, tuple[str, str, str]]:
    out: dict[str, tuple[str, str, str]] = {}
    path = ROOT / "data" / "mining_location_labels.csv"
    if not path.exists():
        return out
    with path.open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            out[row["preset"].strip()] = (
                row["name"].strip(),
                row["system"].strip(),
                row["kind"].strip(),
            )
    return out


def _parse_refineries() -> dict[str, list[dict]]:
    """Extract all refinery yields per material name directly from RefineryData.h."""
    hpath = ROOT / "native" / "synthscan" / "include" / "RefineryData.h"
    if not hpath.exists():
        return {}
    text = hpath.read_text(encoding="utf-8")

    mats_match = re.search(r"REFINERY_MATERIALS\[\]\s*=\s*\{(.*?)\};", text, re.S)
    yields_match = re.search(r"REFINERY_YIELDS\[REFINERY_PROFILE_COUNT\]\[REFINERY_MATERIAL_COUNT\]\s*=\s*\{(.*?)\n\};", text, re.S)
    refs_match = re.search(r"REFINERIES\[\]\s*=\s*\{(.*?)\n\};", text, re.S)
    if not (mats_match and yields_match and refs_match):
        return {}

    mats = re.findall(r'"([^"]+)"', mats_match.group(1))
    profiles: list[list[int | None]] = []
    for row_str in re.findall(r"\{([^{}]+)\}", yields_match.group(1)):
        vals = [None if tok.strip() == "REFINERY_NONE" else int(tok.strip()) for tok in row_str.split(",")]
        profiles.append(vals)

    refineries = [
        (m.group(1), m.group(2), int(m.group(3)))
        for m in re.finditer(r'\{"([^"]+)",\s*"([^"]+)",\s*(\d+)\}', refs_match.group(1))
    ]

    by_mat: dict[str, list[dict]] = {}
    for m_idx, raw_label in enumerate(mats):
        clean_name = re.sub(r"\s*\((?:Ore|Raw)\)$", "", raw_label, flags=re.I)
        clean_name = re.sub(r"^Raw\s+", "", clean_name, flags=re.I).strip()
        if clean_name.lower() == "ice":
            clean_name = "Ice"
        rows = []
        for st_name, st_sys, prof_idx in refineries:
            bonus = profiles[prof_idx][m_idx]
            if bonus is not None:
                rows.append({"station": st_name, "system": st_sys, "bonus_pct": bonus})
        rows.sort(key=lambda r: (-r["bonus_pct"], r["system"], r["station"]))
        by_mat[clean_name.lower()] = rows
    return by_mat


def _clean_elem_name(raw_record_name: str, gini: dict[str, str], r_display: str) -> str:
    if r_display:
        resolved = gini.get(r_display.lstrip("@"), "")
        if resolved and "LOC_" not in resolved:
            n = re.sub(r"\s*\((?:Ore|Raw)\)$", "", resolved, flags=re.I)
            n = re.sub(r"^Raw\s+", "", n, flags=re.I)
            n = n.replace("Pressurized Ice", "Ice").replace("Aluminium", "Aluminum")
            return n.strip()
    key = raw_record_name.replace("ResourceType.", "")
    key = re.sub(r"^(?:Ore_|Raw_?|minableelement_(?:fps|groundvehicle)_)", "", key, flags=re.I)
    if key.lower() == "carinitepure":
        return "Carinite (Pure)"
    if key.lower() == "stileron":
        return "Stileron"
    if key.lower() == "aluminium":
        return "Aluminum"
    return key


def _extract_hardware(cache: Path | None, gini: dict[str, str]) -> dict:
    """Merge data/mining_hardware.json with exact Data.p4k laser/module/gadget modifiers."""
    mh = json.loads((ROOT / "data" / "mining_hardware.json").read_text(encoding="utf-8"))
    rec = cache / "records" / "libs" / "foundry" / "records" if cache else None

    lasers: list[dict] = []
    for base in mh.get("lasers", []):
        entry = {
            "id": base["id"],
            "name": base["name"],
            "size": base["size"],
            "slots": base["slots"],
            "power": base["power"],
            "full_range": base["full_range"],
            "zero_range": base["zero_range"],
            "throttle_min": 0.2,
            "min_power": round(base["power"] * 0.2),
            "modifiers": {},
        }
        if rec:
            p = rec / "entities" / "scitem" / "ships" / "weapons" / f"mining_laser_{base['id']}.json"
            if p.exists():
                rv = json.loads(p.read_text(encoding="utf-8")).get("_RecordValue_", {})
                wm = _get_comps(rv).get("SEntityComponentMiningLaserParams", {})
                thr_min = float(wm.get("throttleMinimum") or 0.2)
                mods = {
                    k: float(v["value"])
                    for k, v in (wm.get("miningLaserModifiers") or {}).items()
                    if isinstance(v, dict) and "value" in v
                }
                entry["throttle_min"] = round(thr_min, 3)
                entry["min_power"] = round(base["power"] * thr_min)
                entry["modifiers"] = mods
        lasers.append(entry)

    modules: list[dict] = []
    mod_by_name: dict[str, dict] = {}
    for base in mh.get("modules", []):
        entry = {
            "id": base["id"],
            "name": base["name"],
            "active": bool(base["active"]),
            "duration_s": None,
            "power_mul": 1.0,
            "modifiers": {},
        }
        if rec:
            p = rec / "entities" / "scitem" / "ships" / "utility" / "mining" / "miningarm" / f"mining_modules_{base['id']}.json"
            if p.exists():
                rv = json.loads(p.read_text(encoding="utf-8")).get("_RecordValue_", {})
                amp = _get_comps(rv).get("EntityComponentAttachableModifierParams", {}).get("modifiers", [])
                for m in amp:
                    if not isinstance(m, dict):
                        continue
                    lt = m.get("modifierLifetime") or {}
                    if isinstance(lt, dict) and lt.get("lifetime"):
                        entry["duration_s"] = float(lt["lifetime"])
                    mlm = m.get("MiningLaserModifier") or {}
                    for k, v in mlm.items():
                        if isinstance(v, dict) and "value" in v:
                            entry["modifiers"][k] = float(v["value"])
                    ws = ((m.get("weaponModifier") or {}).get("weaponStats") or {})
                    if "damageMultiplier" in ws and ws["damageMultiplier"] != 1.0:
                        entry["power_mul"] = float(ws["damageMultiplier"])
        modules.append(entry)
        mod_by_name[entry["name"]] = entry

    gadgets: list[dict] = []
    for base in mh.get("gadgets", []):
        entry = {
            "id": base["id"],
            "name": base["name"],
            "description": base.get("description", ""),
            "modifiers": {},
        }
        if rec:
            p = rec / "entities" / "scitem" / "weapons" / "devices" / f"mining_gadget_{base['id']}.json"
            if p.exists():
                rv = json.loads(p.read_text(encoding="utf-8")).get("_RecordValue_", {})
                amp = _get_comps(rv).get("EntityComponentAttachableModifierParams", {}).get("modifiers", [])
                for m in amp:
                    if not isinstance(m, dict):
                        continue
                    mlm = m.get("MiningLaserModifier") or {}
                    for k, v in mlm.items():
                        if isinstance(v, dict) and "value" in v:
                            entry["modifiers"][k] = float(v["value"])
        gadgets.append(entry)

    return {"lasers": lasers, "modules": modules, "gadgets": gadgets, "ships": mh.get("ships", [])}


def _build_rig_advisor(elem: dict, hardware: dict) -> dict:
    """Compute realistic ship/laser/module/gadget recommendations grounded in Data.p4k physics."""
    family = elem["family"]
    inst = float(elem["instability"])
    res = float(elem["resistance"])
    thin = float(elem["optimal_window_thinness"])
    exp = float(elem["explosion_multiplier"])
    name = elem["name"]

    if family == "harvestable":
        return {
            "verdict_badge": "Hand Gather / Hunt / Loot",
            "verdict_tone": "harvest",
            "recommended_ship": "Starter Cutter / Nomad / Cutlass Black + Backpack",
            "why_this_rig": (
                f"{name} is a {elem['sub_family']} harvestable — no mining laser required. "
                + (elem.get("harvest_method") or "Forage or hunt in target biome with storage crates.")
            ),
            "avoid_warning": (
                "Mining ships cannot laser-crack organic harvestables. Bring a MaxLift / Multi-Tool Tractor Beam for 2H Apex fauna trophies."
                if elem["sub_family"] == "fauna"
                else "Do not waste mining runs on flora — scan ground clutter on foot or fly low over matching biomes."
            ),
            "recommended_lasers": ["Pyro Multi-Tool + TruHold Tractor (for 2H fauna trophies)" if elem["sub_family"] == "fauna" else "No mining laser required (Hand Pickup)"],
            "recommended_modules": ["Heavy Pembroke / Rad-Suit (Pyro I / Caves)" if "Valakkar" in name or "Molina" in name else "1x Large Backpack + 1–2 SCU Stor-All Box"],
            "recommended_gadget": "Handheld MedPens & Bio-Stims",
            "crack_notes": f"Rarity: {elem['rarity']} · Gather in biome rather than refinery",
        }

    if family == "fps_ore":
        high_thin = thin >= 3.0 or res >= 0.3 or inst >= 200
        return {
            "verdict_badge": "Hand Multi-Tool (Careful Throttle)" if high_thin else "Hand Multi-Tool Friendly",
            "verdict_tone": "fps",
            "recommended_ship": "Any small runabout / Pisces C8R / Nomad + Pyro Multi-Tool (OreBit)",
            "why_this_rig": (
                f"{name} spawns in small hand-sized nodes calibrated for the OreBit FPS attachment "
                f"(powerCapacityPerMass 5.0, window thinness {thin:.1f}, instability {int(inst)}). "
                + ("Thin charge window — pulse mouse wheel gently inside the green band." if thin >= 3.0 else "Broad green window makes hand-cracking fast and forgiving.")
            ),
            "avoid_warning": (
                "Do NOT hit hand deposits with a ship S1/S2 laser or full-throttle ROC beam — excessive wattage vaporizes the small rock and destroys yield."
            ),
            "recommended_lasers": ["Pyro RYT Multi-Tool + OreBit Mining Attachment"],
            "recommended_modules": ["Heavy Backpack (Novikov / MacFlex / Pembroke)" if "Carinite" not in name else "Cave/Sandstorm Armor + Spare Batteries"],
            "recommended_gadget": "None needed (Hand Mining)",
            "crack_notes": f"FPS Mass Scale · Inst {int(inst)} · Res {int(round(res * 100))}% · Window Thin {thin:.1f}",
        }

    if family == "roc_ore":
        tough = res >= 0.3 or inst >= 200 or thin >= 5.0
        return {
            "verdict_badge": "ATLS GEO / ROC-DS Precision" if tough else "Greycat ROC / ATLS GEO",
            "verdict_tone": "roc",
            "recommended_ship": "Cutlass Black / Freelancer MAX / Valkyrie carrying Greycat ROC or ATLS GEO",
            "why_this_rig": (
                f"{name} spawns in ground-vehicle nodes (powerCapacityPerMass 4.0 vs Ship 10.0). "
                + (
                    f"With {int(round(res*100))}% resistance, {int(inst)} instability, and razor-thin {thin:.1f} window, ATLS GEO or ROC-DS precision feathering outperforms brute force."
                    if tough
                    else f"Low resistance ({int(round(res*100))}%) and {int(inst)} instability melt cleanly under a stock ROC/ATLS GEO beam."
                )
            ),
            "avoid_warning": (
                "Never shoot ROC deposits with a Ship Prospector or MOLE laser — even lowest S1 throttle is tuned for multi-ton boulders and will overcharge and shatter surface gems."
            ),
            "recommended_lasers": ["Stock ROC Mining Arm / ATLS GEO Arbor-S0 (-40% inst)"],
            "recommended_modules": ["ARGO GEO / ROC-DS Stability Mod (where supported)" if tough else "Stock ROC setup"],
            "recommended_gadget": "Keep throttle feathered at 30–55%" if tough else "Smooth sweep across deposit cluster",
            "crack_notes": f"Ground Mass Scale · Inst {int(inst)} · Res {int(round(res * 100))}% · Win Thin {thin:.1f}",
        }

    # Ship Ores (Data.p4k rock resistance + instability + thinness + explosion analysis)
    res_pct = int(round(res * 100))
    inst_int = int(round(inst))

    if res >= 0.85 or inst >= 850:
        # Quantainium, Savrilium, Lindinium, Riccite, Stileron
        if inst >= 950:
            gadget = "Sabir (-50% res, +50% win) or BoreMax (-70% inst)"
            mods = "2x Rieger-C3 (+25% power ea) + Focus III (+40% win) or Surge/Stampede"
        else:
            gadget = "Sabir (-50% res, +50% win) or Waveshift (-35% inst, +100% win)"
            mods = "Rieger-C3 (+25% power) + Focus III (+40% win) + XTR-XL"
        return {
            "verdict_badge": "MOLE S2 / Multi-Crew Priority",
            "verdict_tone": "extreme",
            "recommended_ship": "Argo MOLE (S2 Helix II / Multi-Turret Crew) — Prospector/Golem struggles on large boulders",
            "why_this_rig": (
                f"Extreme {res_pct}% resistance absorbs up to 95% of beam energy while {inst_int} instability and {thin:.1f} thinness cause violent green-zone spikes (exp x{int(exp)}). "
                "A MOLE S2 Helix II (4,930 W base, 3 module slots) or dual-beam crew easily clears heavy rocks that stall an S1 laser."
            ),
            "avoid_warning": (
                f"Avoid a stock S1 Prospector (Arbor MH1 2,340 W or Hofstede-S1 2,600 W) on 12k+ mass boulders: even with 100% power it will hit 0% charge progress without Sabir + Surge + Rieger-C3. Never overcharge ({name} carries x{int(exp)} explosion multiplier!)."
            ),
            "recommended_lasers": [
                "Helix II (S2 · 4,930 W · -30% res · 3 slots) [MOLE Best]",
                "Hofstede-S2 (S2 · 4,060 W · -30% res · +60% win) or Helix I + Sabir [Solo S1 Max-Gear]",
            ],
            "recommended_modules": [mods, "Active: Surge (+50% power Burst) or Optimum (+win, -inst)"],
            "recommended_gadget": gadget,
            "crack_notes": f"Inst {inst_int} · Res +{res_pct}% · Win Thin {thin:.2f} · Exp x{int(exp)}",
        }

    if res >= 0.45:
        # Laranite (0.5), Beryl (0.65), Bexalite (0.6), Ouratite (0.6), Taranite (0.5), Aslarite (0.5), Gold (0.5), Agricium (0.5)
        needs_window = thin >= 1.5 or inst >= 550
        mods = (
            "Focus III (+40% win) + Rieger-C3 (+25% power) + Surge"
            if needs_window
            else "2x Rieger-C3 (+25% power) + Focus III (+40% win)"
        )
        gadget = (
            "Waveshift (-35% inst, +100% win) or Sabir (-50% res)"
            if needs_window
            else "Sabir (-50% res, +50% win) or OptiMax (-25% res, +60% cluster)"
        )
        return {
            "verdict_badge": "MOLE S2 Recommended",
            "verdict_tone": "heavy",
            "recommended_ship": "Argo MOLE (S2 Helix II / Hofstede-S2) — S1 Prospector/Golem underpowered on large rocks",
            "why_this_rig": (
                f"{name} carries +{res_pct}% resistance (and {inst_int} instability, thinness {thin:.1f}). "
                "A MOLE's S2 Helix II (4,930 W, -30% resistance, 3 module slots) cracks medium and 20k+ boulders smoothly; "
                "a Prospector S1 only succeeds on small boulders if upgraded to Helix I + Rieger-C3 + Sabir."
            ),
            "avoid_warning": (
                f"Do not take a stock Prospector (Arbor MH1) or Impact I out specifically hunting {name}: +{res_pct}% resistance will starve an unbuffed S1 head on standard boulders and waste your trip."
            ),
            "recommended_lasers": [
                "Helix II (S2 · 4,930 W · -30% res · 3 slots)",
                "Hofstede-S2 (S2 · 4,060 W · +60% win) or Helix I + Rieger-C3 (S1 light rocks only)",
            ],
            "recommended_modules": [mods, "Active: Stampede (+35% power) / Surge"],
            "recommended_gadget": gadget,
            "crack_notes": f"Inst {inst_int} · Res +{res_pct}% · Win Thin {thin:.2f} · Exp x{int(exp)}",
        }

    if res >= 0.15 or inst >= 350:
        # Torite (0.25, inst 550, thin 2.1), Borase (0.3, inst 40, thin 0.5), Hephaestanite (-0.3, inst 400)
        if res < 0:
            # Hephaestanite: zero resistance (-30%) yet high instability (400)!
            return {
                "verdict_badge": "Prospector / Golem S1 (Instability Control)",
                "verdict_tone": "precision",
                "recommended_ship": "MISC Prospector / Drake Golem (S1 Hofstede-S1 or Arbor MH1) — Watch MOLE Overpower",
                "why_this_rig": (
                    f"{name} has NEGATIVE {res_pct}% resistance (beams heat it 30% faster) paired with {inst_int} instability. "
                    "You do NOT need MOLE wattage — you need fine low-end throttle (5% floor on Hofstede-S1 / Arbor MH1) to ride instability spikes."
                ),
                "avoid_warning": (
                    f"Avoid Helix II MOLE at high power: 1,479 W minimum throttle amplified by {res_pct}% negative resistance causes instant red-zone spikes on {name}."
                ),
                "recommended_lasers": [
                    "Arbor MH1 (S1 · 117 W floor · -35% inst · +40% win)",
                    "Hofstede-S1 (S1 · 130 W floor · +60% win) or Arbor MH2 (MOLE 145 W floor)",
                ],
                "recommended_modules": ["Focus III (+40% win) + XTR-XL (+25% win)", "Active: Optimum (+win) / Brandt"],
                "recommended_gadget": "Waveshift (-35% inst, +100% win) or BoreMax (-70% inst)",
                "crack_notes": f"Inst {inst_int} · Res {res_pct}% · Win Thin {thin:.2f} · Exp x{int(exp)}",
            }
        return {
            "verdict_badge": "S1 Helix I or S2 Hofstede-S2",
            "verdict_tone": "balanced",
            "recommended_ship": "MISC Prospector (Helix I / Hofstede-S1) for <12k rocks; MOLE Hofstede-S2 for large boulders",
            "why_this_rig": (
                f"Moderate +{res_pct}% resistance is manageable solo, "
                + (
                    f"but {thin:.1f} thinness and {inst_int} instability make the green charge band razor-thin."
                    if thin >= 1.5
                    else f"with calm {inst_int} instability and wide charge window."
                )
            ),
            "avoid_warning": (
                "Avoid stacking double window-shrinking heads/mods (e.g. Lancet/Helix + multiple Rieger-C1) unless paired with Focus III / Waveshift."
                if thin >= 1.5
                else "Avoid wasting Surge/Stampede charges on medium Borase — conserve active consumables for high-mass rocks."
            ),
            "recommended_lasers": [
                "Hofstede-S1 / Hofstede-S2 (+60% optimal window · -30% res)",
                "Helix I (S1 · 3,900 W) paired with Focus III",
            ],
            "recommended_modules": ["Focus III (+40% win) + Vaux-C3 / Rieger-C3" if thin >= 1.5 else "Rieger-C3 + Focus III"],
            "recommended_gadget": "Waveshift (+100% win, -35% inst)" if thin >= 1.5 else "OptiMax (+60% clustering)",
            "crack_notes": f"Inst {inst_int} · Res +{res_pct}% · Win Thin {thin:.2f} · Exp x{int(exp)}",
        }

    # Low/Negative Resistance Common Industrial Ores (Copper, Quartz, Ice, Aluminum, Iron, Tungsten, Tin, Silicon, Titanium, Corundum, Diamond)
    return {
        "verdict_badge": "Prospector / Golem S1 Precision",
        "verdict_tone": "precision",
        "recommended_ship": "MISC Prospector / Drake Golem (S1 Hofstede-S1 or Arbor MH1) — MOLE Helix II Is Overkill",
        "why_this_rig": (
            f"{name} has {'negative' if res < 0 else 'minimal'} {res_pct}% resistance and calm {inst_int} instability. "
            "Small & medium industrial rocks crack cleanly with a delicate 5% minimum-throttle S1 laser (117–130 W floor) and extra-wide charge window."
        ),
        "avoid_warning": (
            f"Do NOT bring a max-power MOLE Helix II (1,479 W minimum throttle floor, -40% window): with {res_pct}% rock resistance, the lowest beam setting dumps far too much energy into small/medium {name} deposits and causes instant overcharge shatters."
        ),
        "recommended_lasers": [
            "Hofstede-S1 (S1 · 130 W min floor · +60% win)",
            "Arbor MH1 (S1 · 117 W min floor · -35% inst) or Arbor MH2 if flying MOLE",
        ],
        "recommended_modules": ["Focus III (+40% win) or FLTR-XL (-24% inert filter)", "Passives only — save active charges"],
        "recommended_gadget": "OptiMax (+60% clustering) or Okunis (+100% charge rate on giant 20k+ slabs)",
        "crack_notes": f"Inst {inst_int} · Res {res_pct}% · Win Thin {thin:.2f} · Exp x{int(exp)}",
    }


def _clean_blueprint_title(name: str) -> str:
    return re.sub(r"\s+", " ", str(name or "").strip())


def build_periodic_table() -> dict:
    cache = _find_latest_cache()
    rec = (cache / "records" / "libs" / "foundry" / "records") if cache else None
    gini = _load_global_ini(cache)
    loc_labels = _load_location_labels()
    hardware = _extract_hardware(cache, gini)
    refineries = _parse_refineries()

    lmc = json.loads((ROOT / "data" / "local_mining_catalog.json").read_text(encoding="utf-8"))
    lgc = json.loads((ROOT / "data" / "local_game_catalog.json").read_text(encoding="utf-8"))
    wd = json.loads((ROOT / "data" / "wikelo_data.json").read_text(encoding="utf-8"))

    # Index LGC material locations & quality bands
    lgc_mats: dict[str, dict] = {}
    for m in lgc.get("materials", []):
        k = m["name"].lower().replace("pressurized ice", "ice").replace(" (ore)", "").replace("aluminium", "aluminum")
        lgc_mats[k] = m

    # Index RTDB properties (density, volatility, description)
    rtdb_props: dict[str, dict] = {}
    if rec and (rec / "resourcetypedatabase" / "resourcetypedatabase.json").exists():
        rtdb = json.loads((rec / "resourcetypedatabase" / "resourcetypedatabase.json").read_text(encoding="utf-8")).get("_RecordValue_", {})

        def walk_rtdb(groups):
            for g in groups:
                for r in g.get("resources", []):
                    rn = r.get("_RecordName_", "")
                    cname = _clean_elem_name(rn, gini, r.get("displayName", ""))
                    dens = ((r.get("densityType") or {}).get("densityUnit") or {}).get("gramsPerCubicCentimeter")
                    vol = None
                    decay = None
                    qdist = ""
                    for prop in (r.get("properties") or []):
                        if not isinstance(prop, dict):
                            continue
                        if prop.get("_Type_") == "ResourceTypeVolatility":
                            vol = prop.get("volatility")
                            decay = prop.get("healthDecayPerSecond")
                        elif prop.get("_Type_") == "ResourceTypeCraftingData":
                            qref = ((prop.get("qualityDistribution") or {}).get("qualityDistributionRecord") or "")
                            qdist = qref.split("/")[-1].replace(".json", "")
                    dk = str(r.get("description") or "").lstrip("@")
                    rtdb_props[cname.lower()] = {
                        "record_name": rn,
                        "density_g_cm3": round(float(dens), 3) if dens is not None else None,
                        "volatile": bool(vol and vol > 0),
                        "health_decay_per_sec": round(float(decay), 4) if decay is not None else None,
                        "quality_dist": qdist,
                        "description": gini.get(dk, "").replace("\\n", " ").strip(),
                    }
                walk_rtdb(g.get("groups", []))

        walk_rtdb(rtdb.get("groups", []))

    # Index crafting blueprint usage from local_game_catalog.json
    bp_usage: dict[str, dict] = defaultdict(lambda: {"count": 0, "stats": Counter(), "samples": []})
    for bp in lgc.get("blueprints", []):
        seen_mats_in_bp = set()
        for slot in (bp.get("slots") or []):
            mat_name = str(slot.get("material") or "").strip()
            if not mat_name:
                continue
            mat_key = mat_name.lower().replace("pressurized ice", "ice").replace(" (ore)", "").replace("aluminium", "aluminum")
            # Collect Carinite (Pure) / variant aliases under base if exact matches fail later
            bucket = bp_usage[mat_key]
            if mat_key not in seen_mats_in_bp:
                bucket["count"] += 1
                seen_mats_in_bp.add(mat_key)
                if len(bucket["samples"]) < 8:
                    bucket["samples"].append({
                        "name": _clean_blueprint_title(bp.get("name")),
                        "type": bp.get("type") or "",
                        "slot": slot.get("name") or "",
                    })
            for eff in (slot.get("effects") or []):
                st = eff.get("stat")
                if st:
                    bucket["stats"][st] += 1

    # Also scan StarBreaker crafting blueprints for any extra harvestables (e.g. Kopion/Valakkar/plants) not yet in LGC
    if rec and (rec / "crafting" / "blueprints" / "crafting").exists():
        for p in sorted((rec / "crafting" / "blueprints" / "crafting").rglob("*.json")):
            rv = json.loads(p.read_text(encoding="utf-8")).get("_RecordValue_", {}).get("blueprint", {})
            tiers = rv.get("tiers") or []
            if not tiers:
                continue
            costs = (tiers[0].get("recipe") or {}).get("costs") or {}
            found_items = set()

            def walk_c(o):
                if isinstance(o, dict):
                    if o.get("_Type_") == "CraftingCost_Item":
                        ent = str(o.get("entityClass", "")).split("/")[-1].replace(".json", "")
                        if ent:
                            found_items.add(ent.lower())
                    for v in o.values():
                        walk_c(v)
                elif isinstance(o, list):
                    for x in o:
                        walk_c(x)

            walk_c(costs)
            for stem_l in found_items:
                for spec in HARVESTABLE_SPECS:
                    if spec["stem"].lower() == stem_l or any(a.lower().replace(" ", "") in stem_l.replace("_", "") for a in spec["aliases"]):
                        sk = spec["name"].lower()
                        if bp_usage[sk]["count"] == 0:
                            bp_usage[sk]["count"] += 1

    # Index Wikelo trades by ingredient token
    wikelo_by_mat: dict[str, list[dict]] = defaultdict(list)
    for sec in ("items", "ships", "currency_exchanges"):
        for entry in wd.get(sec, []):
            recipe = str(entry.get("recipe") or "")
            reward = str(entry.get("reward") or entry.get("name") or entry.get("mission_name") or "").strip()
            for part in recipe.split(";"):
                tok = re.sub(r"^\s*\d+\s*x\s*", "", part.strip(), flags=re.I).strip()
                if tok:
                    wikelo_by_mat[tok.lower()].append({
                        "reward": reward.split(";")[0].strip(),
                        "mission": str(entry.get("mission_name") or "").strip(),
                        "recipe_item": part.strip(),
                        "is_ship": sec == "ships",
                    })

    def match_wikelo(aliases: list[str]) -> list[dict]:
        seen = set()
        out = []
        for al in aliases:
            al_l = al.lower()
            for tok_l, trades in wikelo_by_mat.items():
                if tok_l == al_l or al_l in tok_l or (len(al_l) >= 5 and tok_l in al_l):
                    for tr in trades:
                        key = (tr["reward"], tr["mission"])
                        if key not in seen:
                            seen.add(key)
                            out.append(tr)
        return out

    # Index MineableElement stats from Data.p4k
    mineable_raw: dict[str, dict] = {}
    if rec and (rec / "mining" / "mineableelements").exists():
        for p in sorted((rec / "mining" / "mineableelements").glob("*.json")):
            if "test" in p.stem.lower() or "vlklimpet" in p.stem.lower() or "inert" in p.stem.lower():
                continue
            rv = json.loads(p.read_text(encoding="utf-8")).get("_RecordValue_", {})
            rn = (rv.get("resourceType") or {}).get("_RecordName_") or p.stem
            stem = p.stem.lower()
            if stem.startswith("minableelement_fps_"):
                family = "fps_ore"
            elif stem.startswith("minableelement_groundvehicle_"):
                family = "roc_ore"
            else:
                family = "ship_ore"
            cname = _clean_elem_name(rn, gini, "")
            # Merge Carinite if both FPS & ROC records exist
            prev = mineable_raw.get(cname.lower())
            rec_obj = {
                "name": cname,
                "stem": p.stem,
                "family": "roc_ore" if (prev and prev["family"] == "roc_ore") or family == "roc_ore" else family,
                "families": sorted(set(([family] + (prev["families"] if prev else [])))),
                "instability": round(float(rv.get("elementInstability") or 0.0), 2),
                "resistance": round(float(rv.get("elementResistance") or 0.0), 4),
                "optimal_window_midpoint": round(float(rv.get("elementOptimalWindowMidpoint") or 0.5), 3),
                "optimal_window_thinness": round(float(rv.get("elementOptimalWindowThinness") or 0.0), 3),
                "explosion_multiplier": round(float(rv.get("elementExplosionMultiplier") or 0.0), 2),
                "cluster_factor": round(float(rv.get("elementClusterFactor") or 0.0), 3),
            }
            mineable_raw[cname.lower()] = rec_obj

    # Map harvestable preset locations from Data.p4k providerpresets
    harv_preset_locs: dict[str, list[dict]] = defaultdict(list)
    if rec and (rec / "harvestable" / "providerpresets").exists():
        for p in sorted((rec / "harvestable" / "providerpresets").rglob("*.json")):
            lbl = loc_labels.get(p.stem)
            if not lbl:
                continue
            loc_name, loc_sys, loc_kind = lbl
            rv = json.loads(p.read_text(encoding="utf-8")).get("_RecordValue_", {})
            for hg in (rv.get("harvestableGroups") or []):
                for h in (hg.get("harvestables") or []):
                    ref = h.get("harvestable")
                    if isinstance(ref, dict):
                        ref = ref.get("_RecordName_") or ref.get("_RecordPath_") or ""
                    preset_stem = str(ref or "").split("/")[-1].replace(".json", "")
                    if preset_stem.startswith("plant_"):
                        harv_preset_locs[preset_stem].append({
                            "location": loc_name,
                            "system": loc_sys,
                            "kind": loc_kind,
                            "chance": None,
                        })

    # Precompute periodic grid lookup
    grid_pos: dict[str, tuple[int, int]] = {}
    for nm, r, c in SHIP_GRID_LAYOUT + GROUND_FPS_LAYOUT:
        grid_pos[nm.lower()] = (r, c)

    elements: list[dict] = []
    atomic_num = 1

    # Helper to populate full dossier entry
    def build_mineable_entry(raw: dict) -> dict:
        nonlocal atomic_num
        name = raw["name"]
        low = name.lower()
        row, col = grid_pos.get(low, (4, 1))
        rinfo = SHIP_RARITY.get(name)
        if rinfo:
            rarity, base_sig, max_clust, def_sys = rinfo
        elif raw["family"] == "roc_ore":
            rarity = "Rare" if "Carinite" in name else "Uncommon"
            base_sig, max_clust, def_sys = 4000, 30, ["Stanton", "Pyro"]
        else:
            rarity = "Epic" if "Carinite" in name or "Janalite" in name else ("Rare" if name in ("Hadanite", "Saldynium", "Jaclium", "Sadaryx") else "Common")
            base_sig, max_clust, def_sys = 3000, 50, ["Stanton", "Pyro"]

        # Exact ROC vs FPS vs Ship subtype for badge clarity
        fams = raw["families"]
        if raw["family"] == "ship_ore":
            sub_family = rarity.lower()
            aliases = [name, f"{name} (Ore)", f"{name} (Raw)", f"Raw {name}"]
            if name == "Ice":
                aliases += ["Pressurized Ice", "Raw Ice"]
            if name == "Aluminum":
                aliases += ["Aluminium", "Aluminium (Ore)"]
            if name == "Quantainium":
                aliases += ["Quantanium", "Quantainium (Raw)", "Quantanium (Raw)"]
        elif set(fams) == {"fps_ore", "roc_ore"}:
            sub_family = "roc_fps"
            aliases = [name, "Carinite"]
        elif raw["family"] == "roc_ore":
            sub_family = "roc"
            aliases = [name]
        else:
            sub_family = "fps"
            aliases = [name, f"{name} (Ore)"]

        lgc_m = lgc_mats.get(low.replace(" (pure)", ""), {})
        rtdb_m = rtdb_props.get(low) or rtdb_props.get(low.replace(" (pure)", ""), {})
        locs_raw = lgc_m.get("locations") or []
        locs = []
        seen_l = set()
        for l in sorted(locs_raw, key=lambda x: -(x.get("chance") or 0)):
            ln = l.get("location")
            if ln and ln not in seen_l:
                seen_l.add(ln)
                locs.append({
                    "location": ln,
                    "system": l.get("system") or "",
                    "kind": l.get("kind") or "",
                    "chance": round(float(l["chance"]), 1) if l.get("chance") is not None else None,
                    "family": l.get("family") or "",
                })
        systems = sorted(set(l["system"] for l in locs if l["system"])) or def_sys

        bp_m = bp_usage.get(low) or bp_usage.get(low.replace(" (pure)", ""), {})
        w_trades = match_wikelo(aliases)
        ref_list = refineries.get(low, [])

        # Estimated mining window width in game physics units (higher thinness -> narrower green zone)
        thin = raw["optimal_window_thinness"]
        win_base = 0.1 if raw["family"] == "ship_ore" else (0.4 if raw["family"] == "roc_ore" else 0.5)
        est_win_pct = round(max(6.0, min(60.0, (win_base * (1.0 / (1.0 + max(0.0, thin) * 0.65))) * 220.0)), 1)

        entry = {
            "number": atomic_num,
            "symbol": ELEMENT_SYMBOLS.get(name, name[:2].title()),
            "name": name,
            "aliases": list(dict.fromkeys(aliases)),
            "family": raw["family"],
            "families": fams,
            "sub_family": sub_family,
            "rarity": rarity,
            "grid_row": row,
            "grid_col": col,
            "instability": raw["instability"],
            "resistance": raw["resistance"],
            "optimal_window_midpoint": raw["optimal_window_midpoint"],
            "optimal_window_thinness": thin,
            "est_window_pct": est_win_pct,
            "explosion_multiplier": raw["explosion_multiplier"],
            "cluster_factor": raw["cluster_factor"],
            "density_g_cm3": rtdb_m.get("density_g_cm3"),
            "volatile": bool(rtdb_m.get("volatile") or name == "Quantainium"),
            "health_decay_per_sec": rtdb_m.get("health_decay_per_sec"),
            "base_signature": base_sig,
            "max_cluster": max_clust,
            "systems": systems,
            "quality_bands": lgc_m.get("quality_bands") or [],
            "description": rtdb_m.get("description") or f"Mineable {raw['family'].replace('_', ' ')} resource extracted across {', '.join(systems)}.",
            "locations": locs[:10],
            "refineries": ref_list[:8],
            "crafting": {
                "blueprint_count": bp_m.get("count", 0) if isinstance(bp_m, dict) else 0,
                "top_stats": [s for s, _ in bp_m["stats"].most_common(5)] if isinstance(bp_m, dict) and bp_m.get("stats") else [],
                "samples": bp_m.get("samples", []) if isinstance(bp_m, dict) else [],
            },
            "wikelo": {
                "trade_count": len(w_trades),
                "trades": w_trades[:8],
            },
        }
        entry["rig_advisor"] = _build_rig_advisor(entry, hardware)
        atomic_num += 1
        return entry

    # Preserve exact Periodic Table ordering for Ship Ores then Ground/FPS
    ordered_names = [nm for nm, _, _ in SHIP_GRID_LAYOUT] + [nm for nm, _, _ in GROUND_FPS_LAYOUT]
    for nm in ordered_names:
        raw = mineable_raw.get(nm.lower())
        if raw:
            elements.append(build_mineable_entry(raw))

    # Build Harvestables Strip (Flora, Fungi & Fauna)
    for idx, spec in enumerate(HARVESTABLE_SPECS):
        name = spec["name"]
        stem = spec["stem"]
        desc = ""
        if rec:
            matches = list((rec / "entities" / "scitem" / "carryables").rglob(f"{stem}.json"))
            if matches:
                rv = json.loads(matches[0].read_text(encoding="utf-8")).get("_RecordValue_", {})
                attach = _get_comps(rv).get("SAttachableComponentParams", {}).get("AttachDef", {})
                dk = str((attach.get("Localization") or {}).get("Description") or "").lstrip("@")
                desc = gini.get(dk, "").replace("\\n", " ").strip()

        locs = []
        seen_hl = set()
        for l in harv_preset_locs.get(spec.get("preset", ""), []):
            if l["location"] not in seen_hl:
                seen_hl.add(l["location"])
                locs.append(l)
        for ln, lsys, lkind in spec.get("extra_locs", []):
            if ln not in seen_hl:
                seen_hl.add(ln)
                locs.append({"location": ln, "system": lsys, "kind": lkind, "chance": None})

        systems = sorted(set(l["system"] for l in locs if l["system"])) or ["Stanton", "Pyro"]
        w_trades = match_wikelo(spec["aliases"])
        bp_m = bp_usage.get(name.lower()) or (lgc_mats.get(name.lower()) or {})
        bp_cnt = bp_m.get("count", 0) if isinstance(bp_m, dict) and "count" in bp_m else (bp_m.get("blueprints", 0) if isinstance(bp_m, dict) else 0)

        h_entry = {
            "number": atomic_num,
            "symbol": ELEMENT_SYMBOLS.get(name, name[:2].title()),
            "name": name,
            "aliases": spec["aliases"],
            "family": "harvestable",
            "families": ["harvestable"],
            "sub_family": spec["kind"],
            "rarity": spec["rarity"],
            "grid_row": 6 + (idx // 10),
            "grid_col": 1 + (idx % 10),
            "instability": 0.0,
            "resistance": 0.0,
            "optimal_window_midpoint": 0.5,
            "optimal_window_thinness": 0.0,
            "est_window_pct": 100.0,
            "explosion_multiplier": 0.0,
            "cluster_factor": 0.0,
            "density_g_cm3": None,
            "volatile": False,
            "health_decay_per_sec": None,
            "base_signature": None,
            "max_cluster": None,
            "systems": systems,
            "quality_bands": (lgc_mats.get(name.lower()) or {}).get("quality_bands") or [],
            "description": desc or spec["method"],
            "harvest_method": spec["method"],
            "locations": locs[:8],
            "refineries": [],
            "crafting": {
                "blueprint_count": bp_cnt,
                "top_stats": [s for s, _ in bp_m["stats"].most_common(5)] if isinstance(bp_m, dict) and bp_m.get("stats") else [],
                "samples": bp_m.get("samples", []) if isinstance(bp_m, dict) else [],
            },
            "wikelo": {
                "trade_count": len(w_trades),
                "trades": w_trades[:8],
            },
        }
        h_entry["rig_advisor"] = _build_rig_advisor(h_entry, hardware)
        elements.append(h_entry)
        atomic_num += 1

    raw_gv = hardware.get("provenance", {}).get("game_version") or lmc.get("provenance", {}).get("build", "4.10")
    if isinstance(raw_gv, dict):
        game_ver = str(raw_gv.get("Version") or raw_gv.get("RequestedP4ChangeNum") or "4.10")
    else:
        game_ver = str(raw_gv)
    return {
        "schema": 1,
        "game_version": game_ver,
        "hardware": {
            "lasers": hardware["lasers"],
            "modules": hardware["modules"],
            "gadgets": hardware["gadgets"],
        },
        "counts": {
            "total": len(elements),
            "ship_ore": sum(1 for e in elements if e["family"] == "ship_ore"),
            "roc_ore": sum(1 for e in elements if e["family"] == "roc_ore"),
            "fps_ore": sum(1 for e in elements if e["family"] == "fps_ore"),
            "harvestable": sum(1 for e in elements if e["family"] == "harvestable"),
        },
        "elements": elements,
    }


def main() -> int:
    catalog = build_periodic_table()
    out_path = ROOT / "data" / "periodic_table.json"
    out_path.write_text(json.dumps(catalog, indent=1), encoding="utf-8")
    print(
        f"Wrote {out_path} ({catalog['counts']['total']} materials: "
        f"{catalog['counts']['ship_ore']} ship ores, "
        f"{catalog['counts']['roc_ore']} ROC, "
        f"{catalog['counts']['fps_ore']} FPS, "
        f"{catalog['counts']['harvestable']} harvestables)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
