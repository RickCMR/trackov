"""Decides what a surface is from the names the level designers gave it."""

from __future__ import annotations

import re

SKIP = 0
GROUND, GRASS, WOODS, SAND, ROCK, GRAVEL = 1, 2, 3, 4, 5, 6      # the terrain itself
ROAD, RAIL, WATER, PAVED = 10, 11, 12, 13                       # paved: painted on the terrain
BUILDING, WALL, GLASS, DOOR = 20, 21, 22, 23
CONTAINER, VEHICLE, PROP, FENCE = 30, 31, 32, 33
TREE, BUSH = 40, 41

NOT_THERE = re.compile(
    r"decal|shadow|puddle|leak|dirt_|dust|paint_?crack|crack_|broken_tiles|web_atlas|spider|graffit|"
    r"light_?(cone|shaft|beam|ray)|volumetric|flare|glow|fog|god_?ray|skybox|cloud|particle|smoke|occlu|blocker|"
    r"culling|trigger|occluder|(^|[/_ ])(wires?|cables?|provoda?)([/_ ]|$)|lod_?billboard|raindrop|bullethole|sound|projection", re.I)
WET = re.compile(r"(lake|sea|river)_(water|cascade|\d)|water_?(circle_)?plane|^water$|^swamp$|watered_water|flotator_plane", re.I)
SOIL = [
    (WOODS, r"forest|leaves|needle|moss"), (GRAVEL, r"gravel|pebble|road|asphalt|concrete|stone_ground|rubble|path"),
    (SAND, r"sand|beach|mud|clay|dirt"), (ROCK, r"rock|cliff|stone"), (GRASS, r"grass|meadow|field|lawn"),
]
THINGS = [
    (TREE, r"(^|[/_ ])(pine|tree|birch|spruce|oak|ash|fir|willow|poplar|larch)(s|_|\d|$)|speedtree"),
    (BUSH, r"filbert|bush|brush_|shrub|(^|[/ ])plant_|fern|grass|reed|weed|ivy|hedge(?!hog)|vines?_|stump|branch|flower|nettle|burdock|leaves"),
    (ROCK, r"rock|boulder|cliff|stone_?\d|mountain"),
    (RAIL, r"rail_?(way|road|s_|_)|railway|relsy|shpal|train_?track|rails?\b|sleepers?_"),
    (VEHICLE, r"\bcar_|_car(_|$)|cars?_|vehicle|truck|kamaz|ural_|gaz_?\d|uaz|bus_|_bus|van_|trailer|tractor|liaz|ikarus|typhoon|pickup|ambulance|minivan|tanker|cistern_truck|"
              r"locomotive|wagon|vagon|train_|tank_?t|btr|bmp|brdm|humvee|lav_|sedan|cruze|forklift|excavator|boat|ship_|helicopter|mi_?8|crane_auto|loader"),
    (CONTAINER, r"container|cargo_?box|konteiner|conteiner"),
    (FENCE, r"fence|zabor|ograda|barbed|bruno|railing|perila|handrail|gate_|_gate|grid_wire|chainfence|barrier|blockpost_block"),
    (ROAD, r"road|asphalt|porebrick|curb|sidewalk|pavement|parking|crosswalk|bordur"),
    (PROP, r"crane|kran_|(^|[/_ ])pipes?([/_ \d]|$)|_pipes?_|truss|(^|[/_ ])(lamp|fonar|pole|stolb|antenna|mast)|streetlight|billboard|duct|lesa_|scaffold|camo_?(tent|net)|(^|[/_ ])tent([/_ \d]|$)|sandbag"),
    (DOOR, r"(^|_)door|dver"),
    (GLASS, r"glass|window|okno"),
]
SOIL = [(kind, re.compile(rule, re.I)) for kind, rule in SOIL]
THINGS = [(kind, re.compile(rule, re.I)) for kind, rule in THINGS]


# City maps have no terrain: their streets and yards are ordinary models.
LAND = re.compile(r"(^|/)(cort?t?y+ards?|courtyards?|roads?)/|terrain|courtyard", re.I)
NOT_LAND = re.compile(r"decal|puddle|debris|pile|flowerbed|fence|wire|prop|bench|tree|bush|plant_|curb_stone", re.I)


def is_land(path: str) -> bool:
    end = "/".join(path.split("/")[-3:])
    return bool(LAND.search(end)) and not NOT_LAND.search(end)


def land(material: str) -> int:
    if re.search(r"asphalt|road|curb|sidewalk|tile|concrete|pave|marble|slab", material, re.I):
        return ROAD
    return GRASS if re.search(r"grass|leaves", material, re.I) else GROUND


def soil(name: str) -> int:
    return next((kind for kind, rule in SOIL if rule.search(name)), GROUND)


def thing(name: str, material: str, shader: str) -> int:
    """The kind of one surface, or SKIP when it is only an effect."""
    if WET.search(name) and not re.search(r"foam|puddle|decal|collider|ballistic", name, re.I):
        return WATER
    if "SoftCutout Decal" in shader and re.search(r"road|asphalt", name + material, re.I):
        return GRAVEL if re.search(r"sand|dirt|mud|ground", material, re.I) else PAVED
    if "Decal" in shader or "Fog/" in shader and "Transparent" not in shader or shader in ("shadow", "Custom/RainDrops"):
        return SKIP
    if NOT_THERE.search(name) or NOT_THERE.search(material):
        return SKIP
    if "SpeedTree" in shader or "Tree Billboard" in shader:
        return TREE if re.search(r"pine|tree|birch|spruce|oak|ash|fir|poplar|willow", name + material, re.I) else BUSH
    if "Transparent Reflective" in shader:
        return GLASS
    for text in (name, material):
        for kind, rule in THINGS:
            if rule.search(text):
                return kind
    return BUILDING
