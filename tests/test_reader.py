"""The screenshot reader, tried on pictures painted with the pieces of the game: no real screenshot is needed."""

import io
import json
import random
import time

import numpy as np
import pytest
from PIL import Image

from tests.stash_picture import Painter
from tests.test_engine import by_name, catalog, needs_data, progress  # noqa: F401  (fixtures)
from trackov import DATA
from trackov.reader import CELL, Found, Icons, Kit, Panel, Reader, join
from trackov.source import Source
from trackov.stock import after

needs_kit = pytest.mark.skipif(not (DATA / "reader" / "icons.npz").exists() or not (DATA / "reader" / "font.ttf").exists(), reason="the reader has not been used yet")


@pytest.fixture(scope="module")
def reader(catalog):
    source = Source(DATA)
    spanish = json.loads((DATA / "raw" / "items_es.json").read_text("utf-8"))["data"] if (DATA / "raw" / "items_es.json").exists() else {}
    raw = catalog.raw["items"]["items"]
    names = {k: [i["short"], spanish.get(raw[k]["shortName"], i["short"])] for k, i in catalog.items.items()}
    icons = Icons(catalog, source, DATA / "reader")
    icons.load()
    return Reader(icons, Kit(DATA / "reader", None), names)


def some(reader, seed, count, widest=4):
    """Things to put in a stash. Boxes for events are left out: many are the same thing twice."""
    items = reader.icons.c.items
    raw = reader.icons.c.raw["items"]["items"]
    have = sorted(k for keys, _ in reader.icons.classes.values() for k in keys if "preset" not in raw[k]["types"] and items[k]["w"] <= widest and "Twitch" not in items[k]["name"])
    return random.Random(seed).sample(have, count)


def painter(reader, wide, tall, seed):
    return Painter(reader.kit, reader.icons.source, reader.icons.c, reader.names, wide, tall, seed)


def compare(reader, truth, panels, off=(0, 0)):
    got = [f for p in panels for f in p.things]
    right = lies = wrong_count = wrong_mark = 0
    for t in truth:
        f = next((f for f in got if abs(f.x + off[0] - t["x"]) < 4 and abs(f.y + off[1] - t["y"]) < 4), None)
        name = lambda k: reader.icons.c.items[k]["name"]
        good = bool(f) and bool(f.item) and name(f.item) == name(reader.base[t["item"]])
        right += good
        lies += bool(f) and f.sure and not good
        wrong_count += good and f.sure and f.count != t["count"]
        wrong_mark += good and f.fir != t["fir"]
    return {"right": right / len(truth), "lies": lies, "count": wrong_count, "mark": wrong_mark, "extra": len(got) - len(truth)}


@needs_data
@needs_kit
@pytest.mark.parametrize("wide, tall, language", [(1920, 1080, 0), (2560, 1440, 1), (3840, 2160, 0)])
def test_reads_a_stash_at_any_size(reader, wide, tall, language):
    p = painter(reader, wide, tall, tall)
    p.fill(some(reader, tall, 260), 1264, 74, 10, 15, language=language)
    panels = reader.read(p.pixels)
    result = compare(reader, p.truth, panels)
    assert result["right"] > .95 and not result["lies"] and result["count"] <= 1 and not result["mark"] and not result["extra"]
    stash = next(q for q in panels if q.stash)
    assert stash.columns == 10 and stash.rows == 15


@needs_data
@needs_kit
def test_reads_a_compressed_piece_of_a_picture(reader):
    p = painter(reader, 2560, 1440, 5)
    p.fill(some(reader, 5, 120, widest=2), 1264, 74, 10, 8)
    data = io.BytesIO()
    p.im.crop((1600, 40, 2560, 960)).save(data, "JPEG", quality=85)
    result = compare(reader, p.truth, reader.read(Reader.open(data.getvalue())), (1200, 30))
    assert result["right"] > .9 and not result["lies"]


@needs_data
@needs_kit
def test_finds_nothing_where_there_is_nothing(reader):
    assert reader.read(np.full((1440, 2560, 3), 28, np.uint8)) == []
    noise = np.random.default_rng(1).integers(0, 255, (1080, 1920, 3), dtype=np.uint8)
    assert not [f for p in reader.read(noise) for f in p.things if f.sure]


@needs_data
@needs_kit
def test_what_you_carry_is_told_from_the_stash(reader):
    p = painter(reader, 2560, 1440, 9)
    keys = some(reader, 9, 200, widest=2)
    p.fill(keys[:80], 1264, 74, 10, 12)
    stash = len(p.truth)
    small = [k for k in keys if reader.icons.c.items[k]["w"] == reader.icons.c.items[k]["h"] == 1]
    p.fill(small[:4], 640, 300, 4, 1)                          # the pockets
    p.fill(keys[80:140], 640, 700, 5, 5)                       # the backpack
    for n, key in enumerate(small[4:8]):                       # the pouches of a rig, a little apart
        p.fill([key], 640 + n * (CELL + 6), 420, 1, 2)
    panels = reader.read(p.pixels)
    result = compare(reader, p.truth, panels)
    carried = sum(len(q.things) for q in panels if not q.stash)
    assert not result["lies"] and result["right"] > .93
    assert abs(carried - (len(p.truth) - stash)) <= 1


# Several pictures ----------------------------------------------------------------


def box(rows, stash=True, top=0):
    things = [Found(item, 0, 0, 1, 1, .9, at=(c, r - top)) for r, row in enumerate(rows) for c, item in enumerate(row) if item and r >= top]
    return Panel(0, 0, 10, len(rows) - top, things, stash)


def test_a_scrolled_stash_counts_once():
    rows = [[f"{r}{c}" for c in range(10)] for r in range(30)]
    parts = [box(rows[:14]), box(rows[20:30]), box(rows[10:24])]  # out of order, and the last one links the others
    whole = join(parts)
    assert len(whole) == 1 and len(whole[0].things) == 300
    assert {f.item: f.at for f in whole[0].things}["295"] == (5, 29)


def test_the_same_picture_twice_counts_once():
    rows = [["a", "a", "b", None], ["c", None, "a", "d"]]
    assert sum(len(p.things) for p in join([box(rows), box(rows)])) == 6
    pockets = Panel(0, 0, 4, 1, [Found("a", 0, 0, 1, 1, .9, at=(0, 0))])
    assert len(join([pockets, pockets])) == 1


def test_different_boxes_add_up():
    assert sum(len(p.things) for p in join([box([["a", "b", "c", "d"]]), box([["e", "f", "g", "h"]])])) == 8


# Counts ----------------------------------------------------------------------------


def test_counting_the_stash_and_coming_back_from_a_raid():
    have = {"a:0": 3, "a:1": 1, "b:0": 5, "any:x": 2}
    rows = [{"item": "a", "fir": True, "count": 4}, {"item": "c", "fir": False, "count": 1}]
    assert after(have, rows, "stash", clear=True) == {"a:1": 4, "c:0": 1}
    assert after(have, rows, "stash", clear=False) == {"a:1": 4, "b:0": 5, "c:0": 1}
    assert after(have, rows, "raid", clear=True) == {"a:0": 3, "a:1": 5, "b:0": 5, "any:x": 2, "c:0": 1}


@needs_data
@needs_kit
def test_only_new_things_are_learnt(reader, tmp_path):
    """The game gets new things now and then: the pictures already learnt are kept."""
    whole = reader.icons
    keys, rows = whole.classes[1, 1]
    kept = {"stamp": np.array("before the patch"), "p_1x1": rows[20:], "k_1x1": np.array(keys[20:]), "c_1x1": np.array([whole.colour[k] for k in keys[20:]])}
    for (w, h), (some_, rows_) in whole.classes.items():
        if (w, h) != (1, 1):
            kept[f"p_{w}x{h}"], kept[f"k_{w}x{h}"] = rows_, np.array(some_)
    kept["c_1x1"][0] = 1, 2, 3  # and this one has another colour behind it now
    np.savez(tmp_path / "icons.npz", **kept)
    source = Source(DATA)
    source.image = lambda key: None  # nothing to download in a test
    icons, steps = Icons(whole.c, source, tmp_path), []
    icons.load(lambda done, total: steps.append((done, total)))
    assert steps[-1] == (21 + len(icons.missing()), 21 + len(icons.missing()))
    assert all(np.array_equal(icons.classes[size][1], rows_) and icons.classes[size][0] == some_ for size, (some_, rows_) in whole.classes.items())
    again = Icons(whole.c, source, tmp_path)
    again.load(lambda *_: pytest.fail("they were learnt already"))
