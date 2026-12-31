"""Everything drawn on a map page: the terrain plan plus what the player looks for."""

from __future__ import annotations

import hashlib
import json
import re
import threading
import zlib
from collections import Counter, defaultdict
from pathlib import Path
from zipfile import BadZipFile

import numpy as np

from .catalog import Catalog
from .places import BESIDE, BLOCKER, CONTAINERS, FRONT, LANDMARKS, LOOKALIKES, POSTS, SAME, UNPLACED, floor_name, lock_name
from .source import write_atomic
from .terrain import project, survey

VERSION = 6  # raise it when the drawing changes, so old plans are redrawn
SIDES = {"pmc": "pmc", "scav": "scav", "shared": "shared"}


def worth(item: dict) -> float:
    return max([item.get("avg") or 0, *(price for _, price in item.get("sell") or [])])


def spawns(raw: list) -> dict:
    """Spawn points by who may appear there, without the repeated ones."""
    out: dict = {"pmc": {}, "scav": {}, "sniper": {}}
    for s in raw:
        who, sides = set(s["categories"]), set(s["sides"])
        spot = tuple(round(s["position"][k]) for k in "xyz")
        if "sniper" in who:
            out["sniper"][spot] = s
        elif "player" in who and sides & {"pmc", "all"}:
            out["pmc"][spot] = s
        elif who & {"bot", "all"} and sides & {"scav", "all"}:
            out["scav"][spot] = s
    return out


def shortest(stops: list) -> list:
    """Stops in an order that joins neighbours. The game does not say in which one they are walked."""
    apart = lambda a, b: ((a[0] - b[0]) ** 2 + (a[2] - b[2]) ** 2 + 9 * (a[1] - b[1]) ** 2) ** 0.5  # stairs are a long way
    best, least = stops, float("inf")
    for first in range(len(stops)):
        left, line, length = [s for i, s in enumerate(stops) if i != first], [stops[first]], 0.0
        while left:
            near = min(left, key=lambda s: apart(line[-1], s))
            length += apart(line[-1], near)
            left.remove(near)
            line.append(near)
        if length < least:
            best, least = line, length
    return best


def beside(at: list, zone: dict, margin: float) -> bool:
    """Whether a spot is inside a zone or next to it, on the same floor."""
    if not zone["zone"] or abs(at[1] - zone["at"][1]) > 4:
        return False
    corners = np.array(zone["zone"], float)
    here, sides = np.array([at[0], at[2]]), np.roll(corners, -1, axis=0) - corners
    way = here - corners
    turn = sides[:, 0] * way[:, 1] - sides[:, 1] * way[:, 0]
    if (turn >= 0).all() or (turn <= 0).all():
        return True
    along = np.clip((way * sides).sum(1) / np.maximum((sides**2).sum(1), 1e-9), 0, 1)
    return float(np.linalg.norm(way - sides * along[:, None], axis=1).min()) <= margin


def lying(raw: dict) -> list:
    """The loose loot of a map, without what the data sometimes brings from another one: that lies far from everything else."""
    rest = [t["position"] for kind in ("lootContainers", "spawns", "extracts", "locks") for t in raw.get(kind) or [] if t.get("position")]
    if len(rest) < 20:
        return raw.get("lootLoose") or []
    ends = [(min(p[k] for p in rest) - 60, max(p[k] for p in rest) + 60) for k in "xz"]
    return [t for t in raw.get("lootLoose") or [] if not t.get("position") or all(a <= t["position"][k] <= b for k, (a, b) in zip("xz", ends))]


class Drawing:
    """A map drawn from the game files by `trackov.cartography`."""

    def __init__(self, folder: Path, stamp: float):
        self.stamp = stamp
        self.info = json.loads((folder / "map.json").read_text("utf-8"))
        # A few huts with an attic do not make a second floor of the woods.
        self.info["sheets"] = [s for s in self.info["sheets"] if self.info["indoors"] or s["level"] < 1 or s["area"] >= 400]
        with np.load(folder / "floors.npz") as data:
            self.box, self.step = data["box"], float(data["step"])
            numbers = [s["level"] for s in self.info["sheets"] if s["look"] == "plan"]
            self.floors = {n: (data[f"floor{n}"], data[f"rooms{n}"]) for n in numbers}

    @classmethod
    def open(cls, folder: Path, stamp: float | None) -> Drawing | None:
        try:
            return cls(folder, stamp) if stamp else None
        except (OSError, EOFError, ValueError, KeyError, BadZipFile, zlib.error):
            return None

    def near(self, at: list, margin: float = 60) -> bool:
        x, y, w, h = self.box
        return x - margin < at[0] < x + w + margin and y - margin < at[1] < y + h + margin

    def whole(self, level: int) -> tuple | None:
        """The edges of a floor, where the map is a building."""
        r, c = np.nonzero(self.floors[level][1]) if self.info["indoors"] and level in self.floors else ((), ())
        if not len(r):
            return None
        x, y = self.box[0], self.box[1]
        return tuple(float(v) for v in (x + c.min() * self.step, y + r.min() * self.step, x + (c.max() + 1) * self.step, y + (r.max() + 1) * self.step))

    def level(self, at: list, height: float) -> int | None:
        """The floor something is on, or None out in the open."""
        c, r = int((at[0] - self.box[0]) / self.step), int((at[1] - self.box[1]) / self.step)
        around = (slice(max(0, r - 1), r + 2), slice(max(0, c - 1), c + 2))
        best, gap = None, np.inf
        for number, (floor, rooms) in self.floors.items():
            here = rooms[around]
            if here.any():
                # Things lie between the floor and a shelf, seldom right on it.
                off = float(np.abs(height - 0.6 - floor[around][here]).min())
                if off < gap:
                    best, gap = number, off
        if gap >= 3.5 or best == 0 and not self.floors[0][1][r : r + 1, c : c + 1].any():
            return None
        if best == 0 and not self.info["indoors"]:
            # A shed with nothing above or below it looks the same whichever floor is shown.
            wide = (slice(max(0, r - 4), r + 5), slice(max(0, c - 4), c + 5))
            if not any(rooms[wide].any() for n, (_, rooms) in self.floors.items() if n):
                return None
        return best

    def nearest(self, at: list, height: float, far: float = 12) -> tuple[int | None, int]:
        """The floor of something on a wall just outside what is drawn, and how many metres it is above the top one."""
        c, r, n = int((at[0] - self.box[0]) / self.step), int((at[1] - self.box[1]) / self.step), int(far / self.step) + 1
        around, best = (slice(max(0, r - n), r + n + 1), slice(max(0, c - n), c + n + 1)), []
        for number, (floor, rooms) in self.floors.items():
            y, x = np.nonzero(rooms[around] & (np.abs(height - 1.2 - floor[around]) < 1.8))
            if len(y):
                best.append((float(np.hypot(y + around[0].start - r, x + around[1].start - c).min()), number))
        if best:
            return min(best)[1], 0
        top = max(self.floors, default=None)
        over = height - 1.2 - float(np.nanmax(self.floors[top][0][self.floors[top][1]])) if top is not None and self.floors[top][1].any() else 0
        return (top, round(over)) if over > 1.8 else (None, 0)

    def off(self, at: list, height: float, level: int) -> float:
        """How far above or below the drawn floor of a level a height is."""
        c, r = int((at[0] - self.box[0]) / self.step), int((at[1] - self.box[1]) / self.step)
        around = (slice(max(0, r - 1), r + 2), slice(max(0, c - 1), c + 2))
        floor, rooms = self.floors[level]
        here = floor[around][rooms[around]]
        return float(np.abs(height - here).min()) if here.size else np.inf

    def sheet(self, place: str) -> dict:
        info = self.info
        return {
            **{k: info[k] for k in ("box", "scale", "tile", "depth", "across", "down")},
            "at": int(self.stamp), "game": info["stamp"], "place": SAME.get(place, place),
            "front": FRONT.get(place, 0),
            # Which squares each sheet has, by size (-1 is the rooms up close); None when it has them all.
            "looks": {
                look: {s["level"]: {"sheet": s["name"], "tiles": s["tiles"], "close": s.get("close")} for s in info["sheets"] if s["look"] == look}
                for look in dict.fromkeys(s["look"] for s in info["sheets"])
            },
            "floors": [floor_name(place, n) for n in sorted(self.floors)],
        }


def changed(file: Path) -> float | None:
    try:
        return file.stat().st_mtime
    except OSError:
        return None


def saved(file: Path) -> dict | None:
    try:
        return json.loads(file.read_text("utf-8"))
    except (OSError, ValueError):
        return None


class Atlas:
    def __init__(self, catalog: Catalog, folder: Path):
        self.c = catalog
        self.folder = folder
        self.folder.mkdir(parents=True, exist_ok=True)
        self.lock = threading.Lock()
        self.drawings = folder.parent / "maps"
        self.ready: dict[str, tuple] = {}
        self.found: tuple = (None, None)
        # The game files are the same for every mode, and the UN is only in the PvP season. It counts from
        # the day the data for PvE has its soldiers or its locks.
        maps = catalog.raw["maps"]["maps"].values()
        self.un = any(lock.get("key") == BLOCKER for m in maps for lock in m.get("locks") or []) or any(
            str(b.get("mob")).lower().startswith("untar") for m in maps for b in m.get("bosses") or [])

    def page(self, place: str) -> dict:
        folder = self.drawings / SAME.get(place, place)
        stamps = [changed(f) for f in (folder / "map.json", folder / "loot.json", folder / "rooms.json", folder / "scout.json", self.drawings / "held.json", self.drawings / "senses.json")]
        with self.lock:
            if place not in self.ready or self.ready[place][0] != stamps:
                # Not drawn yet: the relief plan takes its place.
                self.ready[place] = (stamps, self._load(place, Drawing.open(folder, stamps[0])))
            return self.ready[place][1]

    def stand(self, place: str, at: tuple, ahead: tuple | None) -> dict | None:
        """Where on a map someone is, and which way they look, from where the game says their eyes are."""
        rotation = self.c.raw["maps"]["maps"][self.c.maps[place]["key"]]["coordinateToCardinalRotation"] or 0
        spot, way = project(np.array([[at[0], at[2]], ahead or (0, 0)], dtype=float), rotation)
        folder = self.drawings / SAME.get(place, place)
        drawing = Drawing.open(folder, changed(folder / "map.json"))
        if drawing and not drawing.near(spot):
            return None
        return {"at": [round(float(v), 1) for v in spot], "level": drawing.level(spot, at[1] - .9) if drawing else None,
                "facing": round(float(np.arctan2(way[1], way[0])), 3) if ahead else None}

    def tile(self, place: str, sheet: str, zoom: str, spot: str) -> Path | None:
        """A picture tile. Every part of the path is checked by the caller."""
        path = self.drawings / SAME.get(place, place) / sheet / zoom / f"{spot}.webp"
        return path if path.is_file() else None

    def _load(self, place: str, drawing: Drawing | None) -> dict:
        raw = self.c.raw["maps"]["maps"][self.c.maps[place]["key"]]
        raw = {**raw, "lootLoose": lying(raw)}
        samples = self._samples(raw)
        rotation = raw["coordinateToCardinalRotation"] or 0
        page = self._marks(place, raw, rotation, drawing)
        if drawing:
            page["drawing"] = drawing.sheet(place)
            page["rooms"] = (saved(self.drawings / SAME.get(place, place) / "rooms.json") or {}).get("rooms", [])
            # The data puts a few exits of one map on another.
            for kind in ("exits", "transits"):
                page[kind] = [e for e in page[kind] if drawing.near(e["at"])]
        if len(samples) >= 40:
            digest = hashlib.sha1(samples.tobytes() + f"{rotation}/{VERSION}".encode()).hexdigest()[:16]
            cached = self.folder / f"{place}-{digest}.json"
            if cached.exists():
                plan = json.loads(cached.read_text("utf-8"))
            else:
                plan = survey(samples, rotation)
                for old in self.folder.glob(f"{place}-{'?' * 16}.json"):
                    old.unlink(missing_ok=True)
                write_atomic(cached, json.dumps(plan).encode())
            page.update(plan)
            page["box"] = self._frame(page, drawing.whole(FRONT.get(place, 0)) if drawing else None)
        return page

    @staticmethod
    def _frame(page: dict, floor: tuple | None) -> list:
        """The part of the plan to show: the terrain or the floor, plus the exits just outside it."""
        x, y, w, h = page["box"]
        left, top, right, bottom = x, y, x + w, y + h
        if floor:
            left, top, right, bottom = min(left, floor[0]), min(top, floor[1]), max(right, floor[2]), max(bottom, floor[3])
        for thing in page["exits"] + page["transits"]:
            a, b = thing["at"]
            if x - w * 0.2 < a < x + w * 1.2 and y - h * 0.2 < b < y + h * 1.2:
                left, top, right, bottom = min(left, a), min(top, b), max(right, a), max(bottom, b)
        return [round(v, 1) for v in (left, top, right - left, bottom - top)]

    @staticmethod
    def _samples(raw: dict) -> np.ndarray:
        spots = [
            thing["position"]
            for kind in ("lootContainers", "lootLoose", "spawns", "extracts", "locks", "transits", "stationaryWeapons", "btrStops")
            for thing in (lying(raw) if kind == "lootLoose" else raw.get(kind) or []) if thing.get("position")
        ]
        return np.array([[p["x"], p["y"], p["z"]] for p in spots], dtype=float).reshape(-1, 3)

    def _marks(self, place: str, raw: dict, rotation: float, drawing: Drawing | None) -> dict:
        en = self.c.raw["maps_en"]
        name = lambda key: en.get(key, key)

        def flat(points: list) -> list:
            if not points:
                return []
            plan = project(np.array([[p["x"], p["z"]] for p in points], dtype=float), rotation)
            return [[round(float(x), 1), round(float(y), 1)] for x, y in plan]

        def level(at: list, height: float) -> int | None:
            return drawing.level(at, height) if drawing else None

        def mark(thing: dict) -> dict:
            at = flat([thing["position"]])[0]
            return {"at": at, "level": level(at, thing["position"]["y"])}

        def rows(things: list) -> list:
            """[x, y, level] for each thing."""
            return [[*at, level(at, t["position"]["y"])] for at, t in zip(flat([t["position"] for t in things]), things)]

        opens = {s: name(e["name"]) for e in raw["extracts"] for s in e.get("switches") or [e.get("switch")] if s}
        guns = self.c.raw["maps"].get("stationaryWeapons") or {}
        mobs = self.c.raw["maps"]["mobs"]
        bosses: dict = {}
        homes: dict = defaultdict(dict)  # which bosses come up in each zone
        for boss in raw.get("bosses") or []:
            kind = boss.get("boss") or boss.get("name") or boss.get("mob")
            mob = mobs.get(kind) if isinstance(kind, str) else None
            if not mob:
                continue
            title = re.sub(r"^boss(?=[A-Z])", "", name(mob["name"]))  # new bosses arrive without a proper name
            for spot in boss.get("spawnLocations") or []:
                if kind.startswith("boss"):
                    homes[spot.get("spawnKey") or spot["name"]][kind] = title
                if spot.get("positions"):
                    middle = np.mean([[p["x"], p["y"], p["z"]] for p in spot["positions"]], axis=0)
                    # The spawn nearest to the middle, so that the mark never lands inside a wall.
                    near = min(spot["positions"], key=lambda p: (p["x"] - middle[0]) ** 2 + (p["z"] - middle[2]) ** 2)
                    row = bosses.setdefault((title, spot["name"]), {"name": title, "mob": kind, **mark({"position": near}), "chance": 0})
                    row["chance"] = max(row["chance"], round(boss["spawnChance"] * (spot.get("chance") or 1), 3))

        return {
            "id": place,
            "north": rotation % 360 == 180,  # checked against exits named after compass points
            "names": [{"name": n, "at": [x, y], "level": floor[0] if floor else None} for n, x, y, *floor in LANDMARKS.get(SAME.get(place, place), ())],
            "spawns": {kind: rows(list(spots.values())) for kind, spots in spawns(raw["spawns"]).items()},
            "guns": [[*row, name(guns.get(g["stationaryWeapon"], {}).get("name", "Mounted gun"))]
                     for row, g in zip(rows(raw["stationaryWeapons"]), raw["stationaryWeapons"])],
            "switches": [[*row, opens.get(s["id"], "")] for row, s in zip(rows(raw["switches"]), raw["switches"])],
            **self._loot(place, raw, rows, name),
            "exits": [
                {**mark(e), "name": name(e["name"]), "side": SIDES.get(e.get("faction"), "shared"), "zone": flat(e.get("outline"))}
                for e in raw["extracts"]
            ],
            "transits": [
                {**mark(t), "to": self.c.place_of.get(t.get("map")), "name": name(t.get("description"))}
                for t in raw["transits"]
            ],
            **self._locks(place, raw, rows),
            "hazards": [flat(h["outline"]) for h in raw["hazards"] if h.get("outline")],
            "bosses": list(bosses.values()),
            **self._ground(place, homes, rows, flat, drawing),
            "quests": self._quest_spots(place, flat, level),
        }

    def _doors(self, place: str) -> list | None:
        """What the game has under lock on a map, or None when it was not read."""
        doors = (saved(self.drawings / SAME.get(place, place) / "loot.json") or {}).get("doors")
        return doors if doors is None or self.un else [d for d in doors if d["key"] != BLOCKER]

    def _ground(self, place: str, homes: dict, rows, flat, drawing) -> dict:
        """Where bosses stop, what the UN watches, and the keypads with their clues."""
        folder = self.drawings / SAME.get(place, place)
        found = saved(folder / "scout.json") or {}
        thing = lambda at: {"position": dict(zip("xyz", at))}
        apart = lambda a, b: sum((p - q) ** 2 for p, q in zip(a, b)) ** 0.5
        rounds = []
        for r in found.get("rounds") or []:
            who = next((name for looks, name in POSTS if re.search(looks, f"{r['name']} {r['tag']}", re.I)), "boss")
            rounds += [{"mob": mob, "name": title, "who": who, "stops": rows([thing(s) for s in shortest(r["stops"])])} for mob, title in homes.get(r["zone"], {}).items()]
        if not self.un:
            found = {**found, "zones": [], "guarded": [], "checkpoints": []}
        blocked = [d["at"] for d in self._doors(place) or [] if d["key"] == BLOCKER]
        corners = lambda z: flat([{"x": x, "z": y} for x, y in z["zone"]])
        shelled = found.get("zones") or []
        guarded = [z for z in found.get("guarded") or [] if z["zone"]]
        # Most of the rooms a squad looks after are shelled too; the others stand on their own.
        alone = [g for g in guarded if not any(beside(g["at"], z, BESIDE) for z in shelled)]
        spot = lambda z: dict(zip(("at", "level"), next((row[:2], row[2]) for row in rows([thing(z["at"])]))))
        codes = list(dict.fromkeys(x["code"] for x in (found.get("clues") or []) + (found.get("pads") or [])))
        pads: list = []
        for p in found.get("pads") or []:
            # A door has one on each side.
            if not any(q["code"] == p["code"] and apart(q["at"], p["at"]) < 2.5 for q in pads):
                pads.append(p)

        def coded(some: list) -> list:
            """[x, y, level, which code, metres above the top floor drawn] for each."""
            out = []
            for (x, y, on), it in zip(rows([thing(s["at"]) for s in some]), some):
                over = 0
                if on is None and drawing and drawing.info["indoors"]:
                    on, over = drawing.nearest([x, y], it["at"][1])
                out.append([x, y, on, codes.index(it["code"]), over])
            return out

        eyes = (saved(self.drawings / "senses.json") or {}).get("people") or {}
        return {
            "rounds": rounds,
            "un": [{**spot(z), "zone": corners(z), "shelled": z not in alone, "squad": any(beside(g["at"], z, BESIDE) for g in guarded),
                    "blocked": any(beside(d, z, BESIDE) for d in blocked)} for z in shelled + alone],
            "checkpoints": [{**spot(z), "zone": corners(z)} for z in found.get("checkpoints") or []],
            "pads": coded(pads), "clues": coded(found.get("clues") or []),
            "codes": ["quest" if "quest" in c else "map" for c in codes],
            "sees": {name: eyes[mob][0] for name, mob in (("scav", "assault"), ("sniper", "marksman"), ("un", "untarpatrolman")) if mob in eyes},
        }

    def senses(self, people: list[str]) -> dict:
        """How far and how wide each of these sees, and how keenly it hears, next to a Scav; and how far sounds carry."""
        found = saved(self.drawings / "senses.json") or {"people": {}, "sounds": {}}
        return {"people": {p: found["people"][p.lower()] for p in people if p.lower() in found["people"]},
                "scav": found["people"].get("assault"), "sounds": found["sounds"]}

    def _boxes(self, place: str, raw: dict) -> list[tuple]:
        """Every container as (thing, sort, whether the sort is certain, key, [at least, of])."""
        kinds = self.c.raw["maps"].get("lootContainers") or {}
        found = saved(self.drawings / SAME.get(place, place) / "loot.json")
        if not found or not found.get("boxes"):
            return [(c, kinds[c["lootContainer"]]["normalizedName"], True, None, None) for c in raw["lootContainers"] or [] if c["lootContainer"] in kinds]
        size = Counter(b["group"] for b in found["boxes"])
        out = []
        for b in found["boxes"]:
            sort = next((kinds[i]["normalizedName"] for i in b["ids"] if i in kinds), None)
            guess = sort or next((kind for looks, kind in LOOKALIKES if re.search(looks, b["name"], re.I)), None)
            if not guess:
                continue
            share = None
            if b["group"] is not None:
                low, of = found["groups"][b["group"]][1], size[b["group"]]
                share = [low, of] if low < of else None
            key = next((i for i in b["ids"][:1] if i in self.c.items), None)
            out.append(({"position": dict(zip("xyz", b["at"]))}, guess, bool(sort), key, share))
        return out

    def _locks(self, place: str, raw: dict, rows) -> dict:
        """What opens with a key, as [x, y, level, key, what it is], and the keys of the map.
        The game wins: the data misses the doors of some maps, and names a key for trucks that have none."""
        items = self.c.items
        doors = self._doors(place)
        if doors is None:
            doors = [{"at": [k["position"][a] for a in "xyz"], "key": k.get("key"), "kind": k.get("lockType"), "name": ""} for k in raw["locks"]]
        doors = [d for d in doors if d["key"] in items]
        keys = {d["key"] for d in doors} | {b[3] for b in self._boxes(place, raw) if b[3]}
        return {
            "locks": [[*row, d["key"], lock_name(d["kind"], d["name"])] for row, d in zip(rows([{"position": dict(zip("xyz", d["at"]))} for d in doors]), doors)],
            "keys": {k: {"name": items[k]["name"], "short": items[k]["short"], "uses": items[k]["uses"],
                         "price": (items[k]["avg"] or items[k]["low"]) if items[k]["flea"] else None} for k in sorted(keys)},
        }

    def _held(self) -> tuple[dict, dict]:
        """What the practice raids had in each sort of container, and which raids those were."""
        kinds = self.c.raw["maps"].get("lootContainers") or {}
        found = saved(self.drawings / "held.json") or {"kinds": {}}
        sorts: dict = {}
        for template, row in found["kinds"].items():
            if template in kinds:
                seen, inside = sorts.setdefault(kinds[template]["normalizedName"], [0, Counter()])
                sorts[kinds[template]["normalizedName"]][0] = seen + row["seen"]
                inside.update({i: n for i, n in row["items"] if i in self.c.items})
        return sorts, {k: found.get(k) for k in ("raids", "from", "to")}

    def finds(self) -> dict:
        """Where each thing turns up over all the maps: loose, in which containers, and what each key opens."""
        with self.lock:
            stamps = [changed(self.drawings / "held.json"), *(changed(self.drawings / SAME.get(p, p) / "loot.json") for p in self.c.maps)]
            if self.found[0] != stamps:
                self.found = (stamps, self._finds())
            return self.found[1]

    def _finds(self) -> dict:
        kinds, en = self.c.raw["maps"].get("lootContainers") or {}, self.c.raw["maps_en"]
        group = {sort for _, _, names in CONTAINERS for sort in names}
        loose, opens, boxes = defaultdict(Counter), defaultdict(Counter), {}
        for place, m in self.c.maps.items():
            raw = self.c.raw["maps"]["maps"][m["key"]]
            for spot in lying(raw):
                for i in set(spot["items"]):
                    loose[i][place] += 1
            here = [b for b in self._boxes(place, raw) if b[1] in group]
            boxes[place] = Counter(sort for _, sort, sure, _, _ in here if sure)
            doors = self._doors(place)
            for key in [d["key"] for d in (raw["locks"] if doors is None else doors)] + [b[3] for b in here]:
                if key:
                    opens[key][place] += 1
        stock, source = self._held()
        return {
            "loose": loose, "opens": opens, "boxes": boxes, "stock": {k: v for k, v in stock.items() if k in group and v[0]}, "raids": source,
            "titles": {k["normalizedName"]: en.get(k["name"], k["name"]) for k in reversed(kinds.values())},
        }

    def _loot(self, place: str, raw: dict, rows, name) -> dict:
        """Containers by group, and loose loot with what may lie there, dearest first."""
        kinds = self.c.raw["maps"].get("lootContainers") or {}
        called = {k["normalizedName"]: name(k["name"]) for k in reversed(kinds.values())}
        group = {kind: i for i, (_, _, names) in enumerate(CONTAINERS) for kind in names}
        boxes = [b for b in self._boxes(place, raw) if b[1] in group]
        sorts = list(dict.fromkeys((b[1], b[2]) for b in boxes))
        stock, source = self._held()
        items = self.c.items
        dear = lambda some: sorted(some, key=lambda i: -worth(items[i]))
        loose = {i for spot in raw["lootLoose"] for i in spot["items"] if i in items}
        inside = {i for kind, sure in sorts if sure and kind in stock for i in stock[kind][1]}
        order = {i: n for n, i in enumerate(dear(loose) + dear(inside - loose))}
        return {
            "groups": [{"id": key, "name": title} for key, title, _ in CONTAINERS],
            "titles": [called[kind] for kind, _ in sorts],
            "containers": [[*row, group[kind], sorts.index((kind, sure)), share, key]
                           for row, (_, kind, sure, key, share) in zip(rows([b[0] for b in boxes]), boxes)],
            "held": [{"seen": stock[kind][0], "items": [[order[i], n] for i, n in stock[kind][1].most_common()]} if sure and kind in stock else None
                     for kind, sure in sorts],
            "raids": source,
            "goods": [[i, items[i]["name"], items[i]["short"]] for i in order],
            "loose": [[*row, sorted({order[i] for i in spot["items"] if i in order})] for row, spot in zip(rows(raw["lootLoose"]), raw["lootLoose"])],
        }

    def _quest_spots(self, place: str, flat, level) -> list:
        main = self.c.maps[place]["key"]
        known = (saved(self.drawings / SAME.get(place, place) / "loot.json") or {}).get("zones") or []
        out = []
        for key, t in self.c.raw["tasks"]["tasks"].items():
            for o in t["objectives"]:
                zones = [z for z in o.get("zones") or [] if self.c.place_of.get(z["map"]) == place]
                zones = [z for z in zones if z["map"] == main] or zones
                spots = [p for p in o.get("possibleLocations") or [] if self.c.place_of.get(p["map"]) == place]
                spots = [p for p in spots if p["map"] == main] or spots
                if not o.get("zones") and not o.get("possibleLocations") and any(self.c.place_of.get(m) == place for m in o.get("maps") or []):
                    # The game itself knows where a few more are.
                    names = {o["id"], *UNPLACED.get(o["id"], ())}
                    zones = [{"position": dict(zip("xyz", z["at"])), "outline": [{"x": x, "z": y} for x, y in z["zone"]]} for z in known if z["id"] in names]
                if zones or spots:
                    out.append({
                        "quest": key, "objective": o["id"],
                        "zones": [
                            {"at": at, "level": level(at, z["position"]["y"]), "zone": flat(z.get("outline"))}
                            for z in zones for at in flat([z["position"]])
                        ],
                        "spots": [[*at, level(at, p["y"])] for s in spots for p in s["positions"] for at in flat([p])],
                    })
        return out
