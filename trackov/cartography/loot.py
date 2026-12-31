"""Where the containers of a map stand, which of them come and go, what they have held, what opens
with a key, and the spots quests watch.

The scenes keep every container the designers placed, and groups of which only some show up in
a raid. What a container may hold is decided by the servers; the nearest thing on disk is a set
of practice raids, already filled in, that comes with the game.
"""

from __future__ import annotations

import json
import re
import struct
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from ..source import write_atomic
from .scenes import Library, local_matrix

VERSION = 3  # raise it when the files below change

HEADER = 28  # owner, switched on, script
TEMPLATE = re.compile(rb"\x18\x00\x00\x00([0-9a-f]{24})")
LOCKS = {"Door", "DoorSwitch", "KeycardDoor", "Trunk", "Switch"}  # the only id in them is their key
ZONES = {"PlaceItemTrigger", "ExperienceTrigger"}  # boxes, with the name quests know them by
PANEL = "HandlerCompleteQuestCondition"  # something to use, with the ids of its quest and its objective


def words(raw: bytes, at: int) -> tuple[str, int]:
    """A string inside a component, and where the next field starts."""
    size = struct.unpack_from("<i", raw, at)[0]
    if not 0 <= size <= len(raw) - at - 4:
        raise ValueError("not a string")
    return raw[at + 4 : at + 4 + size].decode("utf-8"), at + 4 + (size + 3) // 4 * 4


def limits(raw: bytes) -> tuple[str, int, int]:
    """The name of a group and how many of its containers show up, at least and at most."""
    name, at = words(raw, words(raw, HEADER)[1])
    low, high = struct.unpack_from("<ii", raw, at)
    if at + 8 != len(raw) or not 0 <= low <= high < 1000:
        raise ValueError("not a group")
    return name, low, high


def watched(kind: str, raw: bytes) -> str | None:
    """What a quest calls this spot: the name of the zone or, for a panel, the id of the objective."""
    if kind == PANEL:
        ids = TEMPLATE.findall(raw)
        return ids[1].decode() if len(ids) == 2 else None
    try:
        return words(raw, words(raw, HEADER)[1])[0].strip() or None
    except (ValueError, UnicodeDecodeError, struct.error):
        return None


def footprint(matrix: np.ndarray, box: dict) -> tuple[list, list]:
    """The middle of a box and its four corners on the ground."""
    (x, y, z), (w, _, d) = (tuple(box[k][a] for a in "xyz") for k in ("m_Center", "m_Size"))
    spot = lambda dx, dz: matrix @ np.array([x + dx * w, y, z + dz * d, 1.0])
    return ([round(float(v), 2) for v in spot(0, 0)[:3]],
            [[round(float(p[0]), 2), round(float(p[2]), 2)] for p in (spot(-.5, -.5), spot(-.5, .5), spot(.5, .5), spot(.5, -.5))])


def containers(library: Library, numbers: list[int]) -> dict:
    """Groups as [name, low, high]; boxes with their place, the group they are in, and ids: the
    key first if it is locked, then the sort of container; doors and the like that need a key;
    and zones, the spots quests watch, with their corners on the ground."""
    groups, boxes, doors, zones, scripts = [], [], [], [], {}

    def script(home: str, raw: bytes) -> str:
        file, key = struct.unpack_from("<iq", raw, 16)
        spot = library.key(home, {"m_FileID": file, "m_PathID": key})
        if spot not in scripts:
            tree = library.tree(spot) if spot else None
            scripts[spot] = tree["m_ClassName"] if tree else ""
        return scripts[spot]

    for number in numbers:
        home = f"level{number}"
        # Most scenes have neither containers nor locks, and opening one takes a while.
        if home not in library.files and not TEMPLATE.search((library.data / home).read_bytes()):
            continue
        objects = library.open(home)[1]
        found, of_node = [], {}

        def node(owner: int) -> int:
            parts = [c["component"]["m_PathID"] for c in library.tree((home, owner))["m_Component"]]
            return next(p for p in parts if objects[p].type.name in ("Transform", "RectTransform"))

        for o in objects.values():
            if o.type.name != "MonoBehaviour":
                continue
            raw = o.get_raw_data()
            kind = script(home, raw)
            owner = struct.unpack_from("<q", raw, 4)[0]
            if kind == "LootableContainer" or kind in ZONES or kind == PANEL or kind in LOCKS and TEMPLATE.search(raw):
                found.append((owner, raw, kind))
            elif kind == "LootableContainersGroup":
                try:
                    of_node[node(owner)] = len(groups)
                    groups.append(list(limits(raw)))
                except (ValueError, UnicodeDecodeError):
                    of_node.pop(node(owner), None)
        for owner, raw, kind in found:
            matrix, group, on, at = np.eye(4), None, raw[12] != 0, node(owner)
            while at:
                t = library.tree((home, at))
                group = of_node.get(at) if group is None else group
                on = on and bool(library.tree((home, t["m_GameObject"]["m_PathID"]))["m_IsActive"])
                matrix, at = local_matrix(t) @ matrix, t["m_Father"]["m_PathID"]
            if not on or not np.isfinite(matrix).all():
                continue
            if kind in ZONES or kind == PANEL:
                name = watched(kind, raw)
                parts = [c["component"]["m_PathID"] for c in library.tree((home, owner))["m_Component"]]
                box = next((library.tree((home, p)) for p in parts if objects[p].type.name == "BoxCollider"), None)
                if name:
                    middle, corners = footprint(matrix, box) if box and kind != PANEL else ([round(float(v), 2) for v in matrix[:3, 3]], [])
                    zones.append({"id": name, "at": middle, "zone": corners})
                continue
            ids = [i.decode() for i in TEMPLATE.findall(raw)][:2]
            if not ids:
                continue
            thing = {"at": [round(float(v), 2) for v in matrix[:3, 3]], "name": library.tree((home, owner))["m_Name"]}
            if kind in LOCKS:
                doors.append({**thing, "kind": kind, "key": ids[0]})
            else:
                boxes.append({**thing, "ids": ids, "group": group})
    return {"groups": groups, "boxes": boxes, "doors": doors, "zones": zones}


def raids(library: Library):
    """The practice raids: what lies where in each, as (name, [spot])."""
    for o in library.open("resources.assets")[1].values():
        if o.type.name != "TextAsset" or o.byte_size < 50_000:
            continue
        name, at = words(o.get_raw_data(), 0)
        if name.startswith("Test"):
            continue
        try:
            data = json.loads(words(o.get_raw_data(), at)[0].lstrip("\ufeff"))
            yield name, data.get("Location", data)["Loot"]
        except (ValueError, KeyError, TypeError, AttributeError):
            continue


def held(library: Library) -> dict:
    """For each sort of container, how many the practice raids have and in how many each item lies."""
    seen, inside, days, count = Counter(), {}, [], 0
    for _, loot in raids(library):
        count += 1
        for spot in loot:
            things = spot.get("Items") or []
            root = next((t for t in things if t["_id"] == spot["Root"]), None)
            if not root or not (spot.get("IsContainer") or spot.get("IsStatic")):
                continue
            days.append(int(root["_id"][:8], 16))  # these ids start with the time they were made
            seen[root["_tpl"]] += 1
            inside.setdefault(root["_tpl"], Counter()).update({t["_tpl"] for t in things if t.get("parentId") == root["_id"]})
    day = lambda s: datetime.fromtimestamp(s, timezone.utc).strftime("%Y-%m")
    return {
        "raids": count, "from": day(min(days)) if days else None, "to": day(max(days)) if days else None,
        "kinds": {k: {"seen": n, "items": inside[k].most_common()} for k, n in seen.items()},
    }


def fresh(file: Path, stamp: str) -> bool:
    try:
        old = json.loads(file.read_text("utf-8"))
        return old["stamp"] == stamp and old["version"] == VERSION
    except (OSError, ValueError, KeyError):
        return False


def spots(file: Path) -> np.ndarray:
    """Where the containers of a map stand: more places that must be on its drawing."""
    try:
        return np.array([b["at"] for b in json.loads(file.read_text("utf-8"))["boxes"]], float).reshape(-1, 3)
    except (OSError, ValueError, KeyError):
        return np.empty((0, 3))


def save(game: Path, preset: str | None, file: Path, stamp: str) -> str:
    """Writes the containers of one map or, without a map, what the practice raids held."""
    library = Library(game)
    data = containers(library, library.scenes_of(preset)) if preset else held(library)
    file.parent.mkdir(parents=True, exist_ok=True)
    write_atomic(file, json.dumps({"stamp": stamp, "version": VERSION, **data}, separators=(",", ":")).encode())
    return f"{len(data['boxes'])} containers, {len(data['doors'])} locks, {len(data['zones'])} quest zones" if preset else f"{data['raids']} practice raids"
