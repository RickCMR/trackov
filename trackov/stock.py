"""Counts what you own from screenshots of the game: waits for them, reads them one by one, and says what to keep.

Nothing is written until the player says so. The pictures are only looked at: they stay where the game left them.
"""

from __future__ import annotations

import io
import logging
import os
import queue
import threading
import time
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image

from .catalog import MONEY, Catalog
from .reader import CELL, Icons, Kit, NoPictures, Panel, Reader, join
from .source import Source

log = logging.getLogger("trackov.stock")
KINDS = (".png", ".jpg", ".jpeg", ".webp", ".bmp")
RECENT = 2 * 3600  # screenshots this new are offered when you start counting
LANGUAGES = ("es",)  # besides English, the names may be in any of these


@dataclass
class Shot:
    id: int
    name: str
    data: bytes | None
    path: Path | None = None
    state: str = "waiting"  # then reading, and read, empty, bad or offline
    panels: list[Panel] = field(default_factory=list)
    crops: dict[str, bytes] = field(default_factory=dict)


class Stock:
    def __init__(self, source: Source, folder: Path, install: Path | None, pictures: Path | None, send=lambda kind, data: None, afield=lambda name, at: False):
        self.source, self.folder, self.pictures, self.send = source, folder, pictures, send
        self.afield = afield  # whether a picture was taken in a raid to see where you are: there is nothing to count in it
        self.kit = Kit(folder, install)
        self.catalog: Catalog | None = None
        self.reader: Reader | None = None
        self.shots: list[Shot] = []
        self.open = False  # the player is counting right now, so new pictures are read as they come
        self.fresh: list[Path] = []
        self.step = {"what": None, "done": 0, "total": 0}
        self.queue: queue.Queue = queue.Queue()
        self.lock = threading.RLock()
        self.stopping = threading.Event()
        self.threads: list[threading.Thread] = []
        self.last = 0

    def start(self) -> None:
        for work in (self._read_all, self._watch) if self.pictures else (self._read_all,):
            thread = threading.Thread(target=work, daemon=True, name=work.__name__.strip("_"))
            thread.start()
            self.threads.append(thread)

    def stop(self) -> None:
        self.stopping.set()
        self.queue.put(None)

    def bring(self, install: Path) -> None:
        """The game was found later on."""
        with self.lock:
            self.kit, self.reader = Kit(self.folder, install), None

    def use(self, catalog: Catalog) -> None:
        with self.lock:
            self.catalog, self.reader = catalog, None
            Icons.picture.cache_clear()  # they would keep the old data in memory
            Reader._drawn.cache_clear()

    # New pictures ----------------------------------------------------------------------------------------

    def look(self) -> dict[Path, float]:
        try:
            with os.scandir(self.pictures) as files:  # it already brings the times: asking file by file is slow with thousands
                return {Path(f.path): f.stat().st_mtime for f in files if f.name.lower().endswith(KINDS)}
        except OSError:
            return {}

    def _watch(self) -> None:
        known = set(self.look())
        while not self.stopping.wait(1.2):
            new = {p: at for p, at in self.look().items() if p not in known}
            for path in sorted(new, key=new.get):
                known.add(path)
                log.info("new picture: %s", path.name)
                if self.afield(path.name, new[path]):
                    self.send("where", {})
                    continue
                with self.lock:
                    if self.open:
                        self.add(path.name, None, path)
                    else:
                        self.fresh.append(path)
                        self.send("picture", {"waiting": len(self.fresh)})

    def add(self, name: str, data: bytes | None, path: Path | None = None) -> int:
        with self.lock:
            if path and any(s.path == path for s in self.shots):
                return 0
            self.last += 1
            shot = Shot(self.last, name[:120], data, path)
            self.shots.append(shot)
            self.fresh = [p for p in self.fresh if p != path]
        self.queue.put(shot)
        self.send("stock", {})
        return shot.id

    def recent(self) -> list[Path]:
        """The ones of the last hours that were not read yet, nor counted before."""
        if not self.pictures:
            return []
        used, since = {s.path for s in self.shots}, max(time.time() - RECENT, self._counted())
        found = {p: at for p, at in self.look().items() if at > since and p not in used and not self.afield(p.name, at)}
        return sorted(found, key=found.get)

    def _counted(self) -> float:
        """When something was last counted: the pictures from before are spent."""
        try:
            return (self.folder / "counted").stat().st_mtime
        except OSError:
            return 0.0

    def done(self, at: float | None = None) -> None:
        """The pictures up to now, or up to then, are spent."""
        with self.lock:
            self.shots, self.fresh = [], []
            (self.folder / "counted").touch()
            if at:
                os.utime(self.folder / "counted", (at, at))

    def do(self, op: str, body: dict) -> None:
        with self.lock:
            if op in ("open", "close"):
                self.open = op == "open"
                if self.open:
                    self.fresh = []
            elif op == "recent":
                for path in self.recent()[-40:]:
                    self.add(path.name, None, path)
            elif op == "drop":
                self.shots = [s for s in self.shots if s.id != body.get("id")]
            elif op == "clear":
                self.shots = []
            else:
                raise ValueError(op)

    # Reading ---------------------------------------------------------------------------------------------

    def _read_all(self) -> None:
        while not self.stopping.is_set():
            shot = self.queue.get()
            if shot is None:
                return
            if shot not in self.shots:
                continue
            shot.state = "reading"
            self.send("stock", {})
            try:
                self._read(shot)
            except NoPictures:
                shot.state = "offline"
            except Exception:
                log.exception("the picture %s could not be read", shot.name)
                shot.state = "bad"
            shot.data = None
            self.step = {"what": None, "done": 0, "total": 0}
            self.send("stock", {})

    def _progress(self, what: str):
        def step(done: int, total: int) -> None:
            self.step = {"what": what, "done": done, "total": total}
            if done % 60 == 0 or done == total:
                self.send("stock", {})
        return step

    def ready(self) -> Reader:
        # They may have to be downloaded, and nobody should wait for that.
        others = None if self.reader else [self.source.words(language) for language in LANGUAGES]
        with self.lock:
            if not self.reader:
                raw = self.catalog.raw["items"]["items"]
                others = others or [{} for _ in LANGUAGES]
                names = {k: [item["short"], *(o.get(raw[k]["shortName"], "") for o in others)] for k, item in self.catalog.items.items()}
                self.reader = Reader(Icons(self.catalog, self.source, self.folder), self.kit, names)
            reader = self.reader
        reader.icons.load(self._progress("icons"))
        return reader

    def _read(self, shot: Shot) -> None:
        data = shot.data if shot.path is None else steady(shot.path)
        rgb = Reader.open(data)
        reader = self.ready()
        panels = reader.read(rgb)
        scale = reader.scale
        for n, panel in enumerate(panels):
            panel.shots = frozenset([shot.id])
            for f in panel.things:
                f.shot = shot.id
                f.id = f"{shot.id}-{n}-{f.at[0]}-{f.at[1]}"
                shot.crops[f.id] = crop(rgb, f, scale)
        shot.panels = panels
        shot.state = "read" if any(p.things for p in panels) else "empty"

    # What was found ------------------------------------------------------------------------------------

    def state(self) -> dict:
        with self.lock:
            panels = join([p for s in self.shots for p in s.panels])
            things = [
                {"id": f.id, "item": f.item or None, "count": f.count, "fir": f.fir, "sure": f.sure, "counted": f.counted, "others": f.others if not f.sure else [],
                 "w": f.w, "h": f.h, "stash": p.stash}
                for p in panels for f in p.things
            ]
            return {
                "parts": sum(p.stash for p in panels),  # more than one if some pictures of the stash show no rows in common
                "open": self.open, "step": self.step, "letters": self.kit.ready, "things": things,
                "watching": bool(self.pictures), "waiting": len(self.recent()),
                "shots": [{"id": s.id, "name": s.name, "state": s.state, "things": sum(len(p.things) for p in s.panels), "stash": any(p.stash for p in s.panels)} for s in self.shots],
            }

    def crop(self, key: str) -> bytes | None:
        shot = next((s for s in self.shots if str(s.id) == key.split("-")[0]), None)
        return shot.crops.get(key) if shot else None


def steady(path: Path) -> bytes:
    """The file once the game has finished writing it."""
    size = -1
    for _ in range(40):
        now = path.stat().st_size
        if now and now == size:
            break
        size = now
        time.sleep(.15)
    return path.read_bytes()


def crop(rgb: np.ndarray, f, scale: float) -> bytes:
    x, y = max(0, round(f.x * scale)), max(0, round(f.y * scale))
    part = Image.fromarray(rgb[y:round((f.y + f.h * CELL) * scale), x:round((f.x + f.w * CELL) * scale)])
    out = io.BytesIO()
    part.save(out, "WEBP", quality=88)
    return out.getvalue()


# Counting -------------------------------------------------------------------------------------------------


def after(have: dict, rows: list[dict], mode: str, clear: bool) -> dict:
    """The counts there would be: `have` as the store has them, `rows` as the player left them."""
    new = dict(have)
    if mode == "raid":
        for r in rows:
            key = f"{r['item']}:{int(r['fir'])}"
            new[key] = new.get(key, 0) + r["count"]
    else:
        counted = {r["item"] for r in rows}
        # What was counted by hand as "any of these" is among the things themselves now.
        new = {k: n for k, n in new.items() if not clear and not k.startswith("any:") and k[:-2] not in counted}
        for r in rows:
            key = f"{r['item']}:{int(r['fir'])}"
            new[key] = new.get(key, 0) + r["count"]
    return {k: n for k, n in new.items() if n > 0}


def weigh(progress, lookup, market, rows: list[dict], mode: str, clear: bool, flea: bool) -> dict:
    """For each thing: how many of the new ones to keep, for whom, and what the rest is worth."""
    before = progress.s.group("have:")
    now = after(before, rows, mode, clear)
    quests, stations = progress.quests(), progress.stations()
    owners: dict = defaultdict(list)
    result = progress.needs(quests, stations, have=now)
    for row in result["rows"]:
        for item in row["took"]:
            owners[item] += [{**f, "fir": row["fir"], "any": row["of"] > 1} for f in row["for"]]
    wanting = only_raid(result["rows"])
    old = progress.needs(quests, stations, have=before if mode == "raid" else {})
    total = lambda have, item: have.get(f"{item}:0", 0) + have.get(f"{item}:1", 0)
    kept = lambda have, spare, item: total(have, item) - sum(spare.get(item, (0, 0)))
    free = lambda left, item, asked: unasked(progress, sum(left.get(item, (0, 0))), item, asked)
    out = []
    for item in dict.fromkeys(r["item"] for r in rows):
        count = sum(r["count"] for r in rows if r["item"] == item)
        base = before if mode == "raid" else {}
        asked = lookup.asked(item, quests)
        # The same sum as in the stash: all that would not be free to sell afterwards.
        keep = min(count, max(0, count - free(result["spare"], item, asked) + free(old["spare"], item, asked)))
        owed = min(count, max(0, kept(now, result["spare"], item) - kept(base, old["spare"], item)))
        whom = sorted(owners[item], key=lambda f: f["when"])[:4] if owed else []
        if (slot := progress.c.slots.get(item)) and keep > owed + bool(asked):
            whom.append({"kind": "slot", "id": slot["station"], "count": slot["room"], "when": 2})
        sell = market.sell(item, flea)
        out.append({"item": item, "count": count, "keep": keep, "for": whom,
                    "asked": asked[:2] if keep else [], "raid": item in wanting, "sell": {"to": sell["to"], "net": sell["net"]}})
    lost = {k[:-2] for k in before if not k.startswith("any:")} - {r["item"] for r in rows}
    return {"rows": out, "missing": len(lost) if mode == "stash" else 0}


def only_raid(rows: list[dict]) -> set[str]:
    """What is still wanted, but only found in raid: having another one is no use."""
    return {r["items"][0] for r in rows if r["of"] == 1 and r["fir"] and r["have"] < r["need"]}


def unasked(progress, left: int, item: str, asked: list) -> int:
    """How many of the ones that nobody is owed are free: one stays if a quest wants it used, and some fill a station."""
    return max(0, left - bool(asked) - progress.c.slots.get(item, {"room": 0})["room"])


def spare(progress, lookup, market, flea: bool) -> list[dict]:
    """What you have and nobody asks for, the most valuable first."""
    quests = progress.quests()
    result, out = progress.needs(quests, progress.stations()), []
    wanting = only_raid(result["rows"])
    for item, left in result["spare"].items():
        if item not in progress.c.items or item in MONEY:
            continue
        count = unasked(progress, sum(left), item, lookup.asked(item, quests))
        if count:
            sell = market.sell(item, flea)
            out.append({"item": item, "count": count, "to": sell["to"], "net": sell["net"], "raid": item in wanting})
    return sorted(out, key=lambda r: -r["net"] * r["count"])
