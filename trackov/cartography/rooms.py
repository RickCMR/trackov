"""The numbers of the rooms: read off the plates by their doors, and where on the floor to print them.

The game builds each plate from loose digits, some of them fallen. Rooms without a plate can
still have a number in the name of their key.
"""

from __future__ import annotations

import json
import re
import struct
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

from ..atlas import Drawing
from ..source import write_atomic
from ..terrain import project
from .loot import words
from .scenes import Library, local_matrix

VERSION = 2  # raise it when the file below changes

DIGIT = re.compile(r"(?:number_apartment_)?(\d)(?: \(\d+\))?(?:_LOD0)?")
NUMBER = re.compile(r"\d{2,3}")
KEYS = (r"\b(?:room|apartment) (\d{1,3})\b", r"^(RB-[A-Z]+\d+)\b", r"^Object #(\w+)", r"^Compartment ([A-Z]-\d)\b")
HANGS = 1.9          # metres from the floor to a plate
REACH = 9.0          # metres around a door in which its room is looked for
LARGE = 150.0        # square metres: more than that is a yard or a hall, not a room


def pieces(library: Library, numbers: list[int]) -> tuple[list[tuple], list[np.ndarray]]:
    """Every digit of a plate as (digit, name of what holds it, its id, position, where it faces,
    whether it can be a number by itself), and the middle of every door in the same scenes."""
    digits, doors, scripts = [], [], {}
    for number in numbers:
        home = f"level{number}"
        objects = library.open(home)[1]

        def climb(owner: int) -> tuple[np.ndarray, bool, list]:
            """World matrix, whether it is switched on, and what it hangs from as (name, id, matrix)."""
            at = next(p for c in library.tree((home, owner))["m_Component"] if (p := c["component"]["m_PathID"]) in objects and objects[p].type.name == "Transform")
            chain = []
            while at:
                t = library.tree((home, at))
                chain.append((library.tree((home, t["m_GameObject"]["m_PathID"])), at, local_matrix(t)))
                at = t["m_Father"]["m_PathID"]
            matrix, above = np.eye(4), []
            for thing, key, local in reversed(chain):
                matrix = matrix @ local
                above.insert(0, (thing["m_Name"], key, matrix))
            return matrix, all(thing["m_IsActive"] for thing, _, _ in chain), above[1:]

        before = len(digits)
        for key, o in objects.items():
            if o.type.name != "GameObject":
                continue
            raw = o.get_raw_data()
            # Parts, layer and then the name: reading only that much is ten times faster.
            found = DIGIT.fullmatch(words(raw, 8 + 12 * struct.unpack_from("<i", raw)[0])[0])
            if not found:
                continue
            parts = {objects[p].type.name: p for c in library.tree((home, key))["m_Component"] if (p := c["component"]["m_PathID"]) in objects}
            if not {"Transform", "MeshFilter", "MeshRenderer"} <= parts.keys():
                continue
            matrix, on, above = climb(key)
            shape = library.shape(library.key(home, library.tree((home, parts["MeshFilter"]))["m_Mesh"]))
            holder = next((a[:2] for a in above if not DIGIT.fullmatch(a[0])), ("", 0))
            if on and shape and np.isfinite(matrix).all() and "Mailbox" not in holder[0]:
                # The digits have thickness, so their normals only say which of their own axes points out of the wall.
                axes = matrix[:3, :3] / np.linalg.norm(matrix[:3, :3], axis=0)
                axes = np.concatenate([axes.T, -axes.T])
                out = matrix[:3, :3] @ shape.normals.mean(axis=0)
                digits.append((found[1], *holder, matrix[:3, 3], max(axes, key=lambda a: a @ out - 9 * (abs(a[1]) > 0.4)), "apartment_number" in holder[0]))
        for o in objects.values() if len(digits) - before > 1 else ():
            if o.type.name != "MonoBehaviour":
                continue
            raw = o.get_raw_data()
            file, key = struct.unpack_from("<iq", raw, 16)
            spot = library.key(home, {"m_FileID": file, "m_PathID": key})
            if spot not in scripts:
                tree = library.tree(spot) if spot else None
                scripts[spot] = tree["m_ClassName"] if tree else ""
            if scripts[spot] in ("Door", "KeycardDoor"):
                matrix, on, above = climb(struct.unpack_from("<q", raw, 4)[0])
                if on:
                    doors.append((above[0][2] if above else matrix)[:3, 3])
        library.files.pop(home, None)
        library.trees.clear()
    return digits, doors


def plates(digits: list[tuple]) -> list[dict]:
    """Digits side by side make a number, read from the side they face."""
    left, out = list(digits), []
    named: dict = {}
    for d in digits:
        if NUMBER.fullmatch(re.sub(r" \(\d+\)$", "", d[1])):
            named.setdefault(d[2], []).append(d)
    for group in named.values():  # its holder says the number, so it does not matter if a digit fell
        best = max(group, key=lambda d: d[3][1])
        out.append({"text": re.sub(r" \(\d+\)$", "", best[1]), "at": best[3], "faces": best[4]})
    left = [d for d in left if d[2] not in named]
    while left:
        row = [left.pop()]
        for one in row:
            near = [d for d in left if abs(d[3][1] - one[3][1]) < 0.08 and np.linalg.norm(d[3] - one[3]) < 0.2]
            row += near
            left = [d for d in left if not any(d is n for n in near)]
        if len(row) in (2, 3) or len(row) == 1 and row[0][5]:
            faces = np.mean([d[4] for d in row], axis=0)
            right = np.cross((0, 1, 0), -faces)
            row.sort(key=lambda d: float(d[3] @ right))
            out.append({"text": "".join(d[0] for d in row), "at": np.mean([d[3] for d in row], axis=0), "faces": faces})
    return out


class Floor:
    """The walls of one floor, taken from its drawing."""

    def __init__(self, folder: Path, drawing: Drawing, level: int):
        self.folder, self.info, self.level, self.drawing = folder, drawing.info, level, drawing

    def around(self, at) -> tuple[np.ndarray, np.ndarray]:
        """Where you can walk near a spot, and the place of every cell."""
        scale, tile, (left, top) = self.info["scale"], self.info["tile"], self.info["box"][:2]
        x, y = round((at[0] - REACH - left) * scale), round((at[1] - REACH - top) * scale)
        side = round(2 * REACH * scale)
        sheet = Image.new("RGB", (side, side))
        for r in range(y // tile, (y + side) // tile + 1):
            for c in range(x // tile, (x + side) // tile + 1):
                for level in (0, self.level):
                    file = self.folder / f"plan{level}" / "0" / f"{c}_{r}.webp"
                    if file.is_file():
                        with Image.open(file) as image:
                            sheet.paste(image, (c * tile - x, r * tile - y))
        ink = np.asarray(sheet).astype(np.float32)
        light = ink @ (0.3, 0.59, 0.11)
        door = ink[:, :, 0] - ink[:, :, 2] > 42  # the only warm thing on the plan
        rows, columns = np.mgrid[0:side, 0:side]
        cells = np.stack([(columns + x + 0.5) / scale + left, (rows + y + 0.5) / scale + top], axis=2)
        return (light > 128) & ~door, cells

    def room(self, at: np.ndarray, foot: float, inward: np.ndarray | None, door: np.ndarray, rivals: tuple = (), taken: tuple = ()) -> tuple[np.ndarray, float, np.ndarray | None] | None:
        """The best spot of the room behind a door for its number, the area of the room, and another
        spot for when something is drawn on the first."""
        free, cells = self.around(at)
        scale, off = self.info["scale"], cells - at
        far = np.hypot(off[:, :, 0], off[:, :, 1])
        free &= far < REACH
        # A level can hold two storeys side by side, where one is broken open.
        floor, inside = self.drawing.floors[self.level]
        c, r = (((cells - self.drawing.box[:2]) / self.drawing.step).astype(int)[:, :, i].clip(0, floor.shape[1 - i] - 1) for i in (0, 1))
        free &= ~(inside[r, c] & (np.abs(floor[r, c] - foot) > 1.2))
        if inward is not None:
            free &= off @ inward > 0.12  # an open door does not let the room out
        labels, _ = ndimage.label(free)
        sizes = np.bincount(labels.ravel()) / scale**2
        if inward is not None:
            weight = np.exp(-np.square(cells - door - inward * 0.9).sum(axis=2) / 0.6)
            close = np.bincount(labels[free], weight[free], minlength=len(sizes)) / scale**2
            fits = [i for i in range(1, len(sizes)) if sizes[i] > 1.5 and close[i] > 0.02]
            pick = max(fits, key=lambda i: close[i], default=None)
        else:
            near = np.bincount(labels[free & (far < 1.3)], minlength=len(sizes)) / scale**2
            fits = [i for i in range(1, len(sizes)) if sizes[i] > 1.5 and near[i] > 0.15]
            pick = min(fits, key=lambda i: sizes[i], default=None)
        if pick is None:
            return None
        here = labels == pick
        # Two rooms open to each other share the floor: to each door, the part next to it.
        for rival in rivals:
            here = here & (np.hypot(*np.moveaxis(cells - door, 2, 0)) < np.hypot(*np.moveaxis(cells - rival, 2, 0)))
        for spot in taken:
            here = here & (np.abs(cells - spot) > (3.0, 1.8)).any(axis=2)
        # A number is wider than tall, so room to its sides counts for more. Past what it needs, it stays by the door.
        space = ndimage.distance_transform_edt(np.pad(here, 1), sampling=(1.0, 0.55))[1:-1, 1:-1] / scale
        ideal = door + (inward * 2.6 if inward is not None else 0)
        good = np.minimum(space, 1.2) - 0.07 * np.hypot(*np.moveaxis(cells - ideal, 2, 0))
        best = np.unravel_index(np.argmax(good), space.shape)
        if space[best] <= 0.45:  # no room for the number
            return None
        apart = np.abs(cells - cells[best])
        good[(apart < (2.4, 1.5)).all(axis=2) | (space <= 0.6)] = -np.inf
        spare = np.unravel_index(np.argmax(good), space.shape)
        return cells[best], float(sizes[pick]), cells[spare] if np.isfinite(good[spare]) else None


def rooms(folder: Path, drawing: Drawing, rotation: float, signs: list[dict], doors: list, locks: list[dict], names: dict) -> list:
    """[x, y, level, number, another x, y] for every numbered room of a map. doors: their middles; locks: what opens with a key."""
    out: list = []
    flat = lambda points: project(np.array(points, float).reshape(-1, 3)[:, [0, 2]], rotation)

    def put(text: str, level: int | None, foot: float, found: tuple | None) -> None:
        # Many doors in town are only painted on: behind them there is no floor.
        if not found or found[1] > LARGE or drawing.off(found[0], foot, level or 0) > 1.2:
            return
        x, y = (round(float(v), 1) for v in found[0])
        # A room with two doors, or a flat with several keys, says its number once.
        if not any(o[3] == text and o[2] == level and np.hypot(o[0] - x, o[1] - y) < 14 for o in out):
            out.append([x, y, level, text, *([] if found[2] is None else [round(float(v), 1) for v in found[2]])])

    spots, faces, ways = flat([s["at"] for s in signs]), flat([s["faces"] for s in signs]), flat(doors)
    feet, foot = np.array(doors, float).reshape(-1, 3)[:, 1], [s["at"][1] - HANGS for s in signs]
    behind: list = []  # for each plate: its floor, which way its room is, its door and the spot for the number
    for i in range(len(signs)):
        inward = -faces[i] / max(np.linalg.norm(faces[i]), 1e-6)
        # The plate hangs beside its door; without one, the room is whatever lies behind the plate.
        far = np.where(np.abs(feet - foot[i]) < 0.9, np.hypot(*(ways - spots[i]).T), np.inf)
        door = ways[np.argmin(far)] if len(far) and far.min() < 1.1 else spots[i]
        level = drawing.level(spots[i], foot[i] + 0.8)
        behind.append((level, inward, door, Floor(folder, drawing, level or 0).room(spots[i], foot[i], inward, door)))
    for i, (level, inward, door, found) in enumerate(behind):
        rivals = tuple(b[2] for b in behind if found and b[3] and b[2] is not door and b[0] == level and abs(b[3][0][0] - found[0][0]) < 2.4 and abs(b[3][0][1] - found[0][1]) < 1.2)
        taken = tuple(np.array(o[:2]) for o in out if found and o[2] == level and o[3] != signs[i]["text"] and np.hypot(*(o[:2] - found[0])) < 5)
        if rivals or taken:
            floor = Floor(folder, drawing, level or 0)
            found = floor.room(spots[i], foot[i], inward, door, rivals, taken) or floor.room(spots[i], foot[i], inward, door, (), taken)
        put(signs[i]["text"], level, foot[i], found)
    for lock in locks:
        text = next((m[1] for look in KEYS if (m := re.search(look, names.get(lock["key"], "")))), None)
        if text:
            spot = flat([lock["at"]])[0]
            level = drawing.level(spot, lock["at"][1] - 0.4)
            put(text, level, lock["at"][1] - 1.0, Floor(folder, drawing, level or 0).room(spot, lock["at"][1] - 1.0, None, spot))
    return sorted(out, key=lambda o: (o[2] or 0, o[3]))


def fresh(folder: Path) -> bool:
    try:
        old = json.loads((folder / "rooms.json").read_text("utf-8"))
        info = json.loads((folder / "map.json").read_text("utf-8"))
        return [old["stamp"], old["style"], old["version"]] == [info["stamp"], info["style"], VERSION]
    except (OSError, ValueError, KeyError):
        return False


def save(game: Path, preset: str, folder: Path, rotation: float, names: dict) -> str:
    """Writes the numbers of one map, once it has been drawn. names: what each key is called."""
    drawing = Drawing(folder, 0)
    library = Library(game)
    digits, doors = pieces(library, library.scenes_of(preset))
    locks = json.loads((folder / "loot.json").read_text("utf-8"))["doors"]
    found = rooms(folder, drawing, rotation, plates(digits), doors, locks, names)
    write_atomic(folder / "rooms.json", json.dumps({
        "stamp": drawing.info["stamp"], "style": drawing.info["style"], "version": VERSION, "rooms": found}, separators=(",", ":")).encode())
    return f"{len(found)} numbered rooms"
