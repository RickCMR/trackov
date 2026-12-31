"""What a scout would tell before a raid: where the bosses stop on their rounds, which rooms the UN
watches, where the clue to a keypad is, and how far everyone sees and hears.

All of it is laid down by the designers and is the same in every raid. Nothing here says where
anybody is in yours.
"""

from __future__ import annotations

import json
import re
import struct
from pathlib import Path

import numpy as np

from ..source import write_atomic
from .loot import HEADER, footprint, words
from .scenes import Library, local_matrix

VERSION = 1  # raise it when the files below change

BOSS = 2  # the sort of round that only the zones of bosses have
STOP = "PatrolPoint"
ROUNDS = {"PatrolWay", "PatrolWayWithName"}
SPOTS = {  # things that are only a place
    "InteractiveArtilleryZone": "zones", "AIPlaceInfoUntarQrfRestrictZone": "guarded", "AIPlaceInfoUntarSecurityCheckpoint": "checkpoints",
    "PasscodeTerminal": "pads", "HintGroup": "clues",
}
CODE = re.compile(rb"[A-Za-z]+_passcode\w*")  # keypads and clues share the name of their code
SETTINGS = re.compile(r"normal_(\w+?)(_PvE)?_BotGlobalSettings", re.I)
SOUNDS = {"shot": "GUNSHOT_SPREAD", "silenced": "GUNSHOT_SPREAD_SILENCE", "breach": "SOUND_DOOR_BREACH_METERS", "door": "SOUND_DOOR_OPEN_METERS"}


def round_(raw: bytes) -> tuple[int, list[int], str]:
    """The sort of a round, its stops as ids, and the name some have, which says who it is for."""
    _, sort, count = struct.unpack_from("<iii", raw, HEADER)
    at = HEADER + 12
    if not 0 <= count <= 500 or at + 12 * count + 8 > len(raw):
        raise ValueError("not a round")
    stops = [struct.unpack_from("<iq", raw, at + 12 * i) for i in range(count)]
    at += 12 * count + 8
    return sort, [key for file, key in stops if file == 0 and key], words(raw, at)[0] if at < len(raw) else ""


def ground(library: Library, numbers: list[int]) -> dict:
    """Rounds as their zone, name and stops; the rooms and checkpoints of the UN with their corners; keypads and clues with their code."""
    out: dict = {"rounds": [], **{name: [] for name in SPOTS.values()}}
    scripts: dict = {}
    for number in numbers:
        home = f"level{number}"
        objects = library.open(home)[1]
        found, stops = [], {}

        def sort(raw: bytes) -> str:
            file, key = struct.unpack_from("<iq", raw, 16)
            if (home, file, key) not in scripts:
                spot = library.key(home, {"m_FileID": file, "m_PathID": key})
                scripts[home, file, key] = ((library.tree(spot) or {}).get("m_ClassName", "") if spot else "")
            return scripts[home, file, key]

        def stand(owner: int) -> tuple[np.ndarray, bool, list[str], dict | None]:
            """Where a thing is, whether it is there at all, its name and those above it, and its box."""
            parts = [c["component"]["m_PathID"] for c in library.tree((home, owner))["m_Component"]]
            box = next((library.tree((home, p)) for p in parts if objects[p].type.name == "BoxCollider"), None)
            at = next(p for p in parts if objects[p].type.name in ("Transform", "RectTransform"))
            matrix, on, names = np.eye(4), True, []
            while at:
                t = library.tree((home, at))
                thing = library.tree((home, t["m_GameObject"]["m_PathID"]))
                on = on and bool(thing["m_IsActive"])
                names.append(thing["m_Name"])
                matrix, at = local_matrix(t) @ matrix, t["m_Father"]["m_PathID"]
            return matrix, on and bool(np.isfinite(matrix).all()), names, box

        for o in objects.values():
            if o.type.name != "MonoBehaviour":
                continue
            raw = o.get_raw_data()
            kind = sort(raw) if len(raw) >= HEADER else ""
            if kind == STOP:
                stops[o.path_id] = raw
            elif (kind in ROUNDS or kind in SPOTS) and raw[12]:
                found.append((kind, raw))
        owner = lambda raw: struct.unpack_from("<q", raw, 4)[0]
        for kind, raw in found:
            if kind in ROUNDS:
                try:
                    what, ids, tag = round_(raw)
                except (ValueError, UnicodeDecodeError, struct.error):
                    continue
                if what != BOSS or not any(i in stops for i in ids):
                    continue
                _, on, names, _ = stand(owner(raw))
                if on and len(names) > 1:
                    spots = [stand(owner(stops[i]))[0][:3, 3] for i in ids if i in stops]
                    out["rounds"].append({"zone": names[1], "name": names[0], "tag": tag, "stops": [[round(float(v), 2) for v in s] for s in spots]})
                continue
            matrix, on, names, box = stand(owner(raw))
            if not on:
                continue
            middle, corners = footprint(matrix, box) if box and kind not in ("PasscodeTerminal", "HintGroup") else ([round(float(v), 2) for v in matrix[:3, 3]], [])
            row = {"at": middle, "zone": corners, "name": names[0]}
            if kind in ("PasscodeTerminal", "HintGroup"):
                code = CODE.search(raw)
                if not code:
                    continue
                row = {"at": middle, "code": code.group().decode()}
            out[SPOTS[kind]].append(row)
        library.files.pop(home, None)  # a map has dozens of scenes, and none is needed twice
        library.trees.clear()
    return out


def senses(library: Library) -> dict:
    """How far and how wide each sort of enemy sees, in metres and degrees, and how keenly it hears; and how
    far sounds carry. With the changes for PvE, where there are some."""
    plain, pve, sounds = {}, {}, {}
    for o in library.open("resources.assets")[1].values():
        if o.type.name != "TextAsset":
            continue
        raw = o.get_raw_data()
        try:
            name, at = words(raw, 0)
        except (ValueError, UnicodeDecodeError, struct.error):
            continue
        one = SETTINGS.fullmatch(name)
        if not one and name != "__BotGlobalSettings":
            continue
        try:
            data = json.loads(re.sub(r",(\s*[}\]])", r"\1", words(raw, at)[0].lstrip("\ufeff")))  # some end their lists with a comma
        except (ValueError, UnicodeDecodeError, struct.error):
            continue
        if one:
            (pve if one[2] else plain)[one[1].lower()] = data.get("Core") or {}
        else:
            sounds = {k: data[field] for k, field in SOUNDS.items() if field in data}
    people = {}
    for who, core in plain.items():
        core = {**core, **pve.get(who, {})}
        if all(core.get(k) for k in ("VisibleDistance", "VisibleAngle", "HearingSense")):
            people[who] = [core["VisibleDistance"], core["VisibleAngle"], core["HearingSense"]]
    return {"people": people, "sounds": sounds}


def fresh(file: Path, stamp: str) -> bool:
    try:
        old = json.loads(file.read_text("utf-8"))
        return old["stamp"] == stamp and old["version"] == VERSION
    except (OSError, ValueError, KeyError):
        return False


def save(game: Path, preset: str | None, file: Path, stamp: str) -> str:
    """Writes what there is to know of one map or, without a map, of the enemies."""
    library = Library(game)
    data = ground(library, library.scenes_of(preset)) if preset else senses(library)
    file.parent.mkdir(parents=True, exist_ok=True)
    write_atomic(file, json.dumps({"stamp": stamp, "version": VERSION, **data}, separators=(",", ":")).encode())
    return (f"{len(data['rounds'])} rounds of bosses, {len(data['zones'])} UN zones, {len(data['pads'])} keypads" if preset
            else f"{len(data['people'])} sorts of enemies")
