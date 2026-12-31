"""Draws the maps from the installed game: python -m trackov.cartography [customs woods ...]"""

from __future__ import annotations

import argparse
import ctypes
import json
import logging
import shutil
import sys
import zlib
from collections import deque
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from pathlib import Path
from zipfile import BadZipFile, ZipFile

import numpy as np

from .. import DATA
from ..atlas import Atlas
from ..catalog import Catalog
from ..gamelogs import find_install
from ..source import FILES, Source
from . import loot, rooms, scout
from .build import STYLE, draw, read
from .camera import card
from .hints import SAME


def main() -> None:
    parser = argparse.ArgumentParser(prog="trackov.cartography")
    parser.add_argument("places", nargs="*")
    parser.add_argument("--data", type=Path, default=DATA)
    parser.add_argument("--again", action="store_true", help="draw even if nothing changed")
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING, format="%(message)s")
    sys.stdout.reconfigure(line_buffering=True)

    game = find_install(args.data / "game.txt")
    if not game:
        sys.exit("Escape from Tarkov was not found. Open Trackov, and in Profile show it the folder of the game.")
    if not Source(args.data).complete():
        sys.exit("Open Trackov once first, so that it downloads the game data.")
    (args.data / "maps").mkdir(parents=True, exist_ok=True)
    held = alone(args.data / "maps")  # until this ends
    if not held:
        sys.exit("The maps are already being drawn in another window.")
    stamp = str(int((game / "EscapeFromTarkov_Data" / "globalgamemanagers").stat().st_mtime))
    catalog = Catalog({n: json.loads((args.data / "raw" / f"{n}.json").read_text("utf-8"))["data"] for n in FILES})
    names = {key: item["name"] for key, item in catalog.items.items()}
    failed = False
    todo, sheets, stock = [], [], {None: args.data / "maps" / "held.json"}
    for place in args.places or [p for p in catalog.maps if p not in SAME]:
        place = SAME.get(place, place)
        target = args.data / "maps" / place
        stock[catalog.raw["maps"]["maps"][catalog.maps[place]["key"]]["scenePath"]] = target / "loot.json"
        sheets.append((place, catalog.raw["maps"]["maps"][catalog.maps[place]["key"]], target))
        if args.again or not fresh(target, stamp):
            todo.append((place, catalog.raw["maps"]["maps"][catalog.maps[place]["key"]], target))
        else:
            print(f"{place}: already drawn")
    if todo and (wrong := card()):
        print(f"This graphics card cannot draw the maps: it takes OpenGL 4.3 ({wrong}). Loot and doors are read all the same.")
        todo, sheets, failed = [], [], True
    few = memory() < 12  # reading a large map takes about 2 GB
    with ProcessPoolExecutor(1 if few else 3) as readers:
        jobs = {f: readers.submit(loot.save, game, preset, f, stamp) for preset, f in stock.items() if args.again or not loot.fresh(f, stamp)}
        for file, job in jobs.items():
            try:
                print(f"{file.parent.name}: {job.result()}")
            except Exception as error:
                failed = True
                logging.exception("the loot of %s could not be read: %s", file.parent.name, error)
    ground = {preset: file.with_name("scout.json" if preset else "senses.json") for preset, file in stock.items()}
    with ProcessPoolExecutor(1 if few else 4, max_tasks_per_child=1) as readers:
        jobs = {f: readers.submit(scout.save, game, preset, f, stamp) for preset, f in ground.items() if args.again or not scout.fresh(f, stamp)}
        for file, job in jobs.items():
            try:
                print(f"{file.parent.name}: {job.result()}")
            except Exception as error:
                failed = True
                logging.exception("the ground of %s could not be scouted: %s", file.parent.name, error)

    def paint(job: tuple, reading) -> None:
        place, raw, target = job
        samples = trim(np.concatenate([Atlas._samples(raw), loot.spots(target / "loot.json")]), raw)
        draw(reading.result(), place, raw["coordinateToCardinalRotation"] or 0, samples, target, stamp)

    failed = not in_turn(todo, 1 if few else 3, lambda job: (read, game, job[1]["scenePath"]), paint) or failed

    # The numbers of the rooms need the walls, so they come last.
    with ProcessPoolExecutor(1 if few else 3, max_tasks_per_child=1) as readers:
        jobs = [(place, readers.submit(rooms.save, game, raw["scenePath"], target, raw["coordinateToCardinalRotation"] or 0, names))
                for place, raw, target in sheets if args.again or not rooms.fresh(target)]
        for done, (place, job) in enumerate(jobs, 1):
            try:
                print(f"{place}: {job.result()}  PROGRESS: {round(100 * done / len(jobs))}")
            except Exception as error:
                failed = True
                logging.exception("the rooms of %s could not be numbered: %s", place, error)
    if failed:  # the window stays open, so that it can be read
        sys.exit("Not everything could be done: the reason is above. What did come out is already in Trackov, and running this again only does the rest.")


def in_turn(todo: list, ahead: int, ask, paint, pool=ProcessPoolExecutor) -> bool:
    """Draws the maps. Reading takes longer than drawing, so a few are read ahead while one is drawn. Whether all came out."""
    waiting, again, done, good = deque(), set(), 0, True
    queue, readers = deque(todo), pool(ahead, max_tasks_per_child=1)
    while queue or waiting:
        try:
            while queue and len(waiting) < ahead:
                waiting.append((queue[0], readers.submit(*ask(queue[0]))))
                queue.popleft()
        except BrokenProcessPool:  # a reader died meanwhile: the ones waiting tell which
            if not waiting:
                ahead, readers = 1, pool(1, max_tasks_per_child=1)
                continue
        job, reading = waiting.popleft()
        place, _, target = job
        try:
            paint(job, reading)
        except BrokenProcessPool:  # Windows closed a reader, most likely for want of memory: one at a time then
            readers.shutdown(cancel_futures=True)
            queue.extendleft(job for job, _ in reversed(waiting))
            waiting.clear()
            ahead, readers = 1, pool(1, max_tasks_per_child=1)
            if place not in again:
                again.add(place)
                queue.appendleft(job)
                continue
            good = False
            print(f"{place} could not be read: it may need more memory. Close other programs and run this again.")
        except Exception as error:
            shutil.rmtree(target.with_name(f".{place}.new"), ignore_errors=True)
            good = False
            logging.exception("%s could not be drawn: %s", place, error)
        del reading
        done += 1
        print(f"PROGRESS: {round(100 * done / len(todo))}")
    readers.shutdown()
    return good


def alone(folder: Path):
    """Holds the maps for this window, as two at once would mix up their drawings. None if another one has them."""
    held = open(folder / "drawing.lock", "ab")
    try:
        if sys.platform == "win32":
            import msvcrt
            held.seek(0)
            msvcrt.locking(held.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        held.close()
        return None
    return held


def memory() -> float:
    """How many gigabytes this PC has."""
    if sys.platform != "win32":
        return 16
    status = (ctypes.c_ulonglong * 8)()  # MEMORYSTATUSEX: its size and the load, and then the total
    ctypes.cast(status, ctypes.POINTER(ctypes.c_ulong))[0] = ctypes.sizeof(status)
    return status[1] / 2**30 if ctypes.windll.kernel32.GlobalMemoryStatusEx(status) else 16


def fresh(target: Path, stamp: str) -> bool:
    try:
        old = json.loads((target / "map.json").read_text("utf-8"))
        with ZipFile(target / "floors.npz") as file:
            return old["stamp"] == stamp and old["style"] == STYLE and not file.testzip()
    except (OSError, EOFError, ValueError, KeyError, BadZipFile, zlib.error):
        return False


def trim(samples: np.ndarray, raw: dict) -> np.ndarray:
    """Leaves out the few spots far from everything else, as the relief plan does."""
    from ..terrain import mainland, project

    samples = samples[np.isfinite(samples).all(axis=1)]
    plan = project(samples[:, [0, 2]], raw["coordinateToCardinalRotation"] or 0)
    if len(samples) <= 40:
        return samples
    keep = mainland(plan)
    # An exit just past the edge still belongs on the sheet.
    ways = np.array([[t["position"][k] for k in "xyz"] for t in raw["extracts"] + raw["transits"]], float).reshape(-1, 3)
    lo, hi = plan[keep].min(0) - 60, plan[keep].max(0) + 60
    out = project(ways[:, [0, 2]], raw["coordinateToCardinalRotation"] or 0)
    return np.concatenate([samples[keep], ways[((out > lo) & (out < hi)).all(axis=1)]])


if __name__ == "__main__":
    main()
