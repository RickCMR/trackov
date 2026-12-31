"""The screenshot reader, tried on pictures painted with the pieces of the game: no real screenshot is needed."""

import io
import json
import random
import time
from dataclasses import replace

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


@needs_data
@needs_kit
def test_heaps_with_the_mark_keep_their_first_digit(reader):
    p = painter(reader, 1920, 1080, 2)
    raw = reader.icons.c.raw["items"]["items"]
    heaps = sorted(k for k in reader.icons.classes[1, 1][0] if 20 <= (raw[k].get("stackMaxSize") or 1) <= 100)
    p.fill(random.Random(2).sample(heaps, 100), 1264, 74, 10, 10)
    found = [f for q in reader.read(p.pixels) for f in q.things]
    wrong = [(t["count"], f.count) for t in p.truth for f in found if abs(f.x - t["x"]) < 4 and abs(f.y - t["y"]) < 4 and f.count != t["count"] and f.counted]
    assert len(p.truth) == 100 and sum(t["fir"] for t in p.truth) > 25
    assert not wrong and sum(not f.counted for f in found) <= 8


@needs_data
@needs_kit
def test_what_cannot_be_read_is_asked(reader, monkeypatch):
    p = painter(reader, 1920, 1080, 3)
    raw = reader.icons.c.raw["items"]["items"]
    heaps = sorted(k for k in reader.icons.classes[1, 1][0] if (raw[k].get("stackMaxSize") or 1) >= 20)
    p.fill(random.Random(3).sample(heaps, 12), 1264, 74, 10, 3)
    def doubts():
        return sum(not f.counted for q in reader.read(p.pixels) for f in q.things)
    with monkeypatch.context() as m:
        m.setattr(reader, "_numbers", lambda grey, stacks, k: [setattr(f, "counted", False) for f in stacks])
        m.setattr(reader, "_learn_names", lambda *_: None)
        assert doubts() == 12                                 # neither names nor numbers
    monkeypatch.setitem(reader.kit.__dict__, "ready", False)  # the game is not on this computer
    assert doubts() == 12


@needs_data
@needs_kit
def test_reads_a_grid_that_starts_right_at_the_edge(reader):
    """Scrolling leaves the cells at any height, also at a whole number of them from the top."""
    p = painter(reader, 1920, 1080, 6)
    p.fill(some(reader, 6, 60), 20 * CELL, CELL, 10, 12)
    result = compare(reader, p.truth, reader.read(p.pixels))
    assert result["right"] > .95 and not result["lies"]


@needs_data
@needs_kit
def test_reads_a_wide_piece_of_a_picture(reader):
    p = painter(reader, 2560, 1440, 8)
    p.fill(some(reader, 8, 90), 1264, 137, 10, 12)
    result = compare(reader, p.truth, reader.read(p.pixels[100:1300, 700:2560]), (525, 75))  # 1860 x 1200: it could be a whole screen
    assert result["right"] > .95 and not result["lies"]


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


def test_a_scrolled_stash_links_over_a_cut_row():
    """The row at the edge shows half of its things: there is no telling what they are, and that is not against it."""
    rows = [[f"{r}{c}" for c in range(10)] for r in range(26)]
    above, below = box(rows[:14]), box(rows[11:26])
    above.things = [f for f in above.things if f.at[1] < 13 or f.at[0] < 4]              # most of the last row is not seen
    above.things += [Found("", 0, 0, 1, 1, 0, sure=False, at=(c, 13)) for c in (5, 6)]  # or not recognised
    whole = join([above, below])
    assert len(whole) == 1 and len(whole[0].things) == 260 and all(f.item for f in whole[0].things)
    assert len(join([box(rows[:10]), box(rows[10:20])])) == 2  # nothing in common


def test_two_boxes_with_the_same_are_two():
    def case(shot):
        return replace(box([["ammo"] * 4] * 3, stash=False), columns=4, shots=frozenset([shot]))
    assert sum(len(p.things) for p in join([case(1), case(1)])) == 24
    assert sum(len(p.things) for p in join([case(1), case(1), case(2), case(2)])) == 24
    assert sum(len(p.things) for p in join([case(1), case(2)])) == 12


def test_a_pouch_seen_again_counts_once():
    def pouch(shot, item, x, others=()):
        return Panel(x, 40, 1, 1, [Found(item, x, 40, 1, 1, .9, others=list(others))], shots=frozenset([shot]))
    seen = join([pouch(1, "salewa", 700), pouch(1, "bandage", 770), pouch(2, "ifak", 701, ["salewa"]), pouch(2, "splint", 770)])
    assert [f.item for p in seen for f in p.things] == ["salewa", "bandage", "splint"]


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
    source.image = lambda key: source.absent.add(key)  # there is nothing to download
    icons, steps = Icons(whole.c, source, tmp_path), []
    icons.load(lambda done, total: steps.append((done, total)))
    assert steps[-1] == (21 + len(icons.missing()), 21 + len(icons.missing()))
    assert all(np.array_equal(icons.classes[size][1], rows_) and icons.classes[size][0] == some_ for size, (some_, rows_) in whole.classes.items())
    again = Icons(whole.c, source, tmp_path)
    again.load(lambda *_: pytest.fail("they were learnt already"))


@needs_data
@needs_kit
def test_pictures_that_failed_are_asked_for_again(reader, tmp_path):
    """A few may be missing, but not for ever: they are not the same as those that do not exist."""
    whole, gone = reader.icons, "one that failed"
    (tmp_path / "icons.npz").write_bytes((DATA / "reader" / "icons.npz").read_bytes())
    asked = []
    def load(answer):
        source = Source(DATA)
        source.image = lambda key: (asked.append(key), answer(source, key))
        icons = Icons(whole.c, source, tmp_path)
        icons.stamp = gone  # something changed, so it looks at what it lacks
        icons.load()
    if not whole.missing():
        pytest.skip("every picture is here")
    load(lambda source, key: None)
    first, asked[:] = len(asked), []
    load(lambda source, key: source.absent.add(key))
    assert first and len(asked) == first
    asked.clear()
    load(lambda source, key: pytest.fail("those do not exist"))
