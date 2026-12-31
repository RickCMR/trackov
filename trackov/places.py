"""What the game data does not say about its maps: the names players use, and their floors."""

# Drawn once for several maps that share their ground.
SAME = {"night-factory": "factory", "ground-zero-21": "ground-zero", "ground-zero-tutorial": "ground-zero"}

# The floor to show first, where it is not the one at ground level.
FRONT = {"interchange": 1}

FLOORS = {"interchange": {0: ("G", "Garage"), 1: ("1", "1st floor"), 2: ("2", "2nd floor")},
          "end-of-the-line": {0: ("L", "Laboratory"), -1: ("C", "Control rooms"), -2: ("D", "Depot"), -3: ("P", "Cargo parking")}}
USUAL = {-1: ("B", "Underground"), 0: ("1", "Ground floor"), 1: ("2", "2nd floor"), 2: ("3", "3rd floor"), 3: ("4", "4th floor"), 4: ("5", "5th floor")}


def floor_name(place: str, level: int) -> dict:
    short, name = FLOORS.get(place, {}).get(level) or USUAL[level]
    return {"level": level, "short": short, "name": name}


# Containers that hold the same sort of thing share a mark on the map.
CONTAINERS = (
    ("weapons", "Weapon boxes", ("weapon-box",)),
    ("ammo", "Ammo and grenades", ("wooden-ammo-box", "grenade-box")),
    ("medical", "Medical", ("medbag", "medcase", "medical-supply-crate")),
    ("tools", "Toolboxes", ("toolbox",)),
    ("supplies", "Crates", ("technical-supply-crate", "ration-supply-crate", "wooden-crate")),
    ("safes", "Safes", ("safe", "bank-safe")),
    ("caches", "Hidden caches", ("buried-barrel-cache", "ground-cache", "shturmans-stash")),
    ("bags", "Bags and suitcases", ("duffle-bag", "plastic-suitcase")),
    ("computers", "Computers", ("pc-block",)),
    ("registers", "Cash registers", ("cash-register", "bank-cash-register")),
    ("drawers", "Drawers and jackets", ("drawer", "jacket")),
    ("bodies", "Bodies", ("dead-scav", "scav-body", "pmc-body", "civilian-body", "lab-technician-body")),
)

# Sorts of container the data does not list, told by what the game calls the object.
LOOKALIKES = (
    (r"cashbox|pos_+money", "cash-register"), (r"weapon_box", "weapon-box"), (r"suitcase", "plastic-suitcase"), (r"medcase", "medcase"),
    (r"supplybox", "technical-supply-crate"), (r"^pc_", "pc-block"), (r"safe", "safe"), (r"corpse_(usec|bear|bd|ruaf)", "pmc-body"),
    (r"corpse_scav", "dead-scav"), (r"corpse_civ", "civilian-body"), (r"bag_?sport", "duffle-bag"), (r"toolbox", "toolbox"),
)

# Objectives the data gives no place for, and the names of their zones in the game. Where the names do
# not tell the first from the second, both have the two.
UNPLACED = {
    # Scope the Clearing: the two cameras of the platform, and the one at the way to Woods
    "6a763f75f576e81b8e6b8f67": ("lighthouse_leaveitem_platform_02", "lighthouse_leaveitem_platform_03"),
    "6a763f7f1ededcaf200ca692": ("lighthouse_leaveitem_platform_02", "lighthouse_leaveitem_platform_03"),
    "6a763f8ad239ab959b01b406": ("lighthouse_leaveitem_transit_woods",),
    # Ease the Move: the two stashes of the village, and the one of the grotto
    "6a7644d7cd5859d2bae67b94": ("lighthouse_ms_cache_01",),
    "6a7644e7e4bd2d87892d3cfb": ("lighthouse_ms_cache_02",),
    "6a7644f49281c8eb4d773659": ("lighthouse_ms_cache_03",),
    # Wiring the Vessel: the hacking device. Its three panels carry the id of their objective.
    "69e559bf4b53b554a2779130": ("install_device",),
    # Beneath The Streets: the passage to The Lab
    "66aba85403e0ee310104287a": ("Tour_10_transition_from_streets",),
}

# Landmarks: name, plan x, plan y (the same metres as every other mark) and, indoors, the floor.
# Placed by hand from the names the game itself uses in quests, keys and zones.
LANDMARKS: dict[str, tuple] = {
    "customs": (
        ("Two-story dorms", -231, 148), ("Three-story dorms", -180, 172), ("New gas station", -413, 33), ("Old gas station", -340, -158),
        ("Big Red", 210, -108), ("Garage complex", 285, -125), ("Trailer park", 225, -212), ("Industrial plant", -266, -58), ("Scav base", -203, -118),
        ("Med lab", -86, -152), ("Boiler room", -118, -66), ("Warehouse 4", -338, -52), ("Military checkpoint", -583, 22), ("Bridge", 68, 8), ("Bus park", -243, 52),
    ),
    "woods": (
        ("Sawmill", -60, 8), ("Sawmill docks", -24, 108), ("River village", 100, -690), ("Abandoned village", 487, -398), ("USEC camp", -305, -478),
        ("Mountain", 205, -300), ("Mountain bunker", 274, -413), ("Old sawmill", 528, -195), ("Railway depot", 655, 128), ("Scav base", 200, 205),
        ("Jaeger's camp", 256, 10), ("Lost convoy", -196, -596),
    ),
    "lighthouse": (
        ("Water treatment plant", 72, -600), ("Train station", 20, -905), ("Drug lab", 119, -841), ("Upper chalet", 125, 92), ("Lower chalet", 82, -82),
        ("Tennis court", 68, 126), ("Lighthouse", -442, 452), ("Radar station", -352, 545), ("Village", 125, -262), ("Old houses", 285, -335), ("Pier", -150, -160),
        ("Crashed helicopter", 127, 302), ("Rogue roadblock", -14, -455), ("Landing stage", -132, 285),
    ),
    "shoreline": (
        ("Health Resort", 255, -128), ("West wing", 170, -83), ("East wing", 333, -83), ("Power station", 238, 185), ("Gas station", 188, 382), ("Pier", 340, 512),
        ("Weather station", 510, 243), ("Abandoned village", -335, -112), ("Svetliy", -305, 118), ("Cottages", -120, 88), ("Smugglers' base", 632, -200),
        ("Bus station", 130, -12), ("Fisherman's island", -228, 437), ("Construction site", 640, 485), ("Crashed helicopter", 250, -46),
    ),
    "reserve": (
        ("White Bishop", 72, -13), ("Black Bishop", 137, 25), ("Black Pawn", 143, 97), ("White Pawn", 75, 115), ("King", 43, 28), ("Repair station", -105, 5),
        ("North garage", -74, -52), ("South garage", -12, -14), ("Train depot", -118, -185), ("Warehouses", 0, -118), ("Radar dome", -32, 170), ("Helicopter", 112, 68),
        ("Fuel depot", -18, 78), ("Fuel depot", -137, -145), ("Guard houses", -112, -263), ("Command bunker", 100, 64, -1), ("Storage bunker", -45, -130, -1),
    ),
    "interchange": (
        ("IDEA", 20, -250, 1), ("Goshan", 130, -75, 1), ("OLI", 20, 130, 1), ("Kiba Arms", 12, -28, 1), ("AVOKADO", 33, 26, 1), ("KOSTIN", 25, -104, 1), ("tRend", -64, -155, 1),
        ("DINO CLOTHES", -84, -121, 1), ("TOP BRAND", -84, 10, 1), ("BIZARRO", 62, -99, 1), ("Playground", -42, -216, 1), ("EMERCOM medical", -34, -108, 1),
        ("ULTRA medical", -68, 41, 2), ("NecrusPharm", -68, -255, 0), ("Power station", 238, -325), ("Smugglers' camp", -455, 130), ("Kart track", -160, -255),
        ("Car park", -160, 30), ("Container yard", -137, 272), ("Loading bay", 170, 135),
    ),
    "streets-of-tarkov": (
        ("Pinewood hotel", 70, 100), ("Rodina cinema", 185, 400), ("Car dealership", -62, 300), ("Concordia", -225, 390), ("Construction site", -210, 295),
        ("Cardinal apartments", -110, -45), ("TerraGroup office", -50, -66), ("Klimov mall", 145, -45), ("Stylobate building", 45, -45), ("MVD academy", 253, 142),
        ("Abandoned factory", 150, 270), ("Primorsky 46-48", -45, 152), ("Zmeisky 3", -103, 122), ("Zmeisky 5", -126, 148), ("Chekannaya 15", -110, 226),
        ("Financial institution", 180, 229), ("Tarbank", -60, 234), ("School", -208, 140), ("Clinic", -185, 100), ("Vet clinic", -225, 173), ("Post office", -40, 110),
        ("Sparja", -155, 303), ("Real estate fund", 60, 458), ("Primorsky Ave", -5, 345), ("Klimov St", 110, 18),
    ),
    "ground-zero": (
        ("TerraGroup complex", 40, 40), ("Emercom station", -150, -75), ("Courtyard park", -28, 80), ("Unity Credit Bank", -48, 172), ("Horse restaurant", -128, 149),
        ("Nakatani tower", 0, 350), ("Tartowers office", -192, 143), ("Liquor store", -122, 25), ("Mira Ave", -165, 64), ("Underground parking", -107, 51, -1),
    ),
    "factory": (
        ("Offices", 40, 26, 1), ("Offices", 38, 32, 2), ("Med lab", -32, 28, 1), ("Laboratory", -34, 28, 0), ("TerraGroup storage", 46, -22, -1), ("Tunnels", 3, 20, -1),
        ("Tanks", 11, 6, 0), ("Break room", 41, 42, 1), ("Courtyard", 66, 22, 0),
    ),
    "the-lab": (
        ("Server room", 309, 127, 0), ("Hazard dome", 371, 172, 0), ("Weapon testing", 313, 183, 0), ("Human experiments", 358, 132, 0), ("Parking", 405, 232, 0),
        ("Hangar", 262, 170, 0), ("Residential unit", 434, 105, 0), ("Control room", 283, 171, 1), ("Sanitar's office", 337, 132, 1), ("Manager's office", 347, 165, 1), ("Arsenal", 327, 251, 1),
    ),
    "the-labyrinth": (("Torture room", -17, 7), ("Observation room", -8, 11), ("Assembly workshop", 9, 28), ("Corpse room", -10, -11)),
    "terminal": (
        ("Marine station", -274, -243), ("Administration", -80, -160), ("Hangars", -130, -56), ("Warehouses", -130, -320), ("Cargo hangar", -84, -435), ("Coal yard", -22, -345),
        ("Oil storage", -163, 185), ("Pumping station", -155, 262), ("Container port", 130, 40), ("Container terminal", 172, 296), ("Substation", -165, -400), ("Patrol ship", -95, 190),
    ),
    "end-of-the-line": (
        ("Atomic foyer", -17, -10, 0), ("Security", -36, 14, 0), ("Server room", -40, 47, 0), ("Break room", -42, 32, 0), ("Laboratory", 23, 72, 0), ("Work zone", 23, 36, 0),
        ("Control cabin", -58, -5, -1), ("Train depot", 15, -5, -2), ("Warehouse", 94, 96, -3), ("Cargo parking", 11, 164, -3),
    ),
    "icebreaker": (("Engine hall", 0, -5, 0), ("Galley", 0, 47, 0), ("Reactor controls", -4, 27, 0)),
}
# The same building, seen from another side.
LANDMARKS["the-lab-dark"] = tuple((name, y, -x, floor) for name, x, y, floor in LANDMARKS["the-lab"])


# What the UN locks its rooms with, and how far from the edge of a zone the door that closes it can be.
BLOCKER, BESIDE = "6b1bdbf9af61112ed80abe09", 3

# Who a round is for, told by the names it has in the game. The rest are for the boss.
POSTS = ((r"scout", "scouts"), (r"attack", "assault guards"), (r"snipe", "snipers"), (r"alarm", "alarm"))


def lock_name(kind: str | None, thing: str) -> str:
    """What to call something that opens with a key, from its sort and its name in the game."""
    if kind == "KeycardDoor":
        return "Keycard door"
    if kind in ("Trunk", "trunk"):
        return "Safe" if thing.startswith("safe") else "Locked vehicle"
    if kind == "Switch":
        return "Blocked door" if thing == "Switch" else "Mechanism"
    return "Locked door"
