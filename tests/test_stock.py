"""What you own: sharing it out, counting it from pictures, and the folder the pictures come from."""

import io
import os
import time

import pytest
from PIL import Image

from tests.test_engine import by_name, catalog, needs_data, progress, site  # noqa: F401  (fixtures)
from tests.test_gear import item, lookup
from trackov.gamelogs import stood
from trackov.progress import share
from trackov.server import App
from trackov.atlas import Atlas
from trackov.stock import Stock, spare, weigh


def row(items, need, fir=False, key=None):
    return {"key": key or f"{items[0]}:{int(fir)}", "items": items, "need": need, "fir": fir, "of": len(items)}


def picture():
    out = io.BytesIO()
    Image.new("RGB", (64, 64), (20, 20, 20)).save(out, "PNG")
    return out.getvalue()


def until(true, seconds=6):
    end = time.time() + seconds
    while time.time() < end:
        if true():
            return True
        time.sleep(.05)
    return False


# Sharing out -----------------------------------------------------------------------


def test_found_in_raid_serves_everyone_once():
    rows = [row(["a"], 2, fir=True), row(["a"], 3)]
    left = share(rows, {"a:1": 4})
    # The first row shows all four, as they are counted there; the other gets the two it can spare.
    assert [(r["have"], r["extra"]) for r in rows] == [(4, 0), (2, 2)] and left == {}


def test_bought_things_do_not_count_as_found():
    rows = [row(["a"], 2, fir=True)]
    assert share(rows, {"a:0": 5}) == {"a": [5, 0]} and rows[0]["have"] == 0


def test_a_long_list_takes_what_nobody_asked_for():
    rows = [row(["a", "b"], 2, key="any:x"), row(["a"], 1)]
    left = share(rows, {"a:0": 1, "b:0": 4})
    assert [r["have"] for r in rows] == [2, 1] and rows[0]["took"] == ["b"] and left == {"b": [2, 0]}


def test_nothing_is_given_twice():
    rows = [row(["a"], 5), row(["a"], 5, fir=True), row(["a", "c"], 9, key="any:y")]
    left = share(rows, {"a:0": 4, "a:1": 6, "c:0": 1})
    assert [min(r["have"], r["need"]) for r in rows] == [5, 5, 1] and left == {}


# Keep or sell ----------------------------------------------------------------------


@needs_data
def test_weighing_says_for_whom_and_how_many(progress, catalog):
    cards, key = lookup(progress), item(catalog, "Gas analyzer")
    needed = sum(r["need"] for r in progress.needs(progress.quests(), progress.stations())["rows"] if r["items"] == [key] and r["of"] == 1)
    out = weigh(progress, cards, cards.market, [{"item": key, "fir": True, "count": needed + 30}], "stash", True, False)["rows"][0]
    assert needed <= out["keep"] <= needed + 30 and out["for"] and all(f["kind"] in ("quest", "hideout") for f in out["for"])
    assert not progress.s.group("have:")  # nothing is written yet


@needs_data
def test_a_raid_only_adds_what_was_still_missing(progress, catalog):
    cards, key = lookup(progress), item(catalog, "Gas analyzer")
    progress.s.change("rich", {f"have:{key}:1": 500})
    again = weigh(progress, cards, cards.market, [{"item": key, "fir": True, "count": 2}], "raid", False, False)["rows"][0]
    assert again["keep"] == 0
    assert spare(progress, cards, cards.market, False)[0]["count"] > 0


@needs_data
def test_the_desk_and_the_stash_agree_on_what_is_free(progress, catalog):
    cards = lookup(progress)
    rows = progress.needs(progress.quests(), progress.stations())["rows"]
    farm = next(i for i, slot in catalog.slots.items() if slot["room"] > 10)
    asked = next(i for i in catalog.items if cards.asked(i, progress.quests()) and f"{i}:0" not in {r["key"] for r in rows})
    for key in (farm, asked, *[r["items"][0] for r in rows if r["of"] == 1][::25]):
        for had, brought in ((0, 2), (3, 2), (70, 5)):
            have = {f"{key}:1": had} if had else {}
            progress.s.change("have", {**{f"have:{k}": None for k in progress.s.group("have:")}, **{f"have:{k}": n for k, n in have.items()}})
            free = lambda: next((r["count"] for r in spare(progress, cards, cards.market, False) if r["item"] == key), 0)
            before, picked = free(), [{"item": key, "fir": True, "count": brought}]
            told = weigh(progress, cards, cards.market, picked, "raid", False, False)["rows"][0]
            progress.s.change("more", {f"have:{key}:1": had + brought})
            assert free() - before == brought - told["keep"], (catalog.items[key]["name"], had)


@needs_data
def test_selling_leaves_out_what_is_asked_for(progress, catalog):
    cards = lookup(progress)
    rows = progress.needs(progress.quests(), progress.stations())["rows"]
    wanted = next(r for r in rows if r["of"] == 1 and r["fir"] and r["need"] > 1)
    progress.s.change("have", {f"have:{wanted['items'][0]}:1": wanted["need"]})
    assert wanted["items"][0] not in {r["item"] for r in spare(progress, cards, cards.market, False)}


# The folder of pictures ------------------------------------------------------------


@pytest.fixture
def desk(tmp_path, monkeypatch):
    told, shots = [], tmp_path / "shots"  # the game makes the folder with the first picture
    stock = Stock(None, tmp_path / "reader", None, shots, lambda kind, data: told.append((kind, data)))
    stock.folder.mkdir(exist_ok=True)

    def read(shot):
        assert Image.open(io.BytesIO(shot.path.read_bytes())).size == (64, 64)
        shot.state = "read"

    monkeypatch.setattr(stock, "_read", read)
    stock.start()
    time.sleep(.1)
    yield stock, shots, told
    stock.stop()


def test_a_new_screenshot_is_announced_and_then_read(desk):
    stock, shots, told = desk
    shots.mkdir()
    (shots / "one.png").write_bytes(picture())
    (shots / "notes.txt").write_text("not a picture")
    assert until(lambda: ("picture", {"waiting": 1}) in told)
    assert not stock.shots  # it waits for the player
    stock.do("open", {})
    stock.do("recent", {})
    assert until(lambda: stock.shots and stock.shots[0].state == "read")
    (shots / "two.png").write_bytes(picture())  # with the desk open they come by themselves
    assert until(lambda: len(stock.shots) == 2 and stock.shots[1].state == "read")
    assert (shots / "one.png").exists()


def test_counted_pictures_are_not_offered_again(desk):
    stock, shots, _ = desk
    shots.mkdir()
    (shots / "one.png").write_bytes(picture())
    old = shots / "old.png"
    old.write_bytes(picture())
    os.utime(old, (time.time() - 86400,) * 2)
    assert [p.name for p in stock.recent()] == ["one.png"]
    time.sleep(.05)
    stock.done()
    assert stock.recent() == [] and not stock.shots


def test_a_picture_that_cannot_be_read_does_not_stop_the_rest(desk):
    stock, shots, _ = desk
    shots.mkdir()
    (shots / "bad.png").write_bytes(b"this is no picture")
    stock.add("bad.png", None, shots / "bad.png")
    (shots / "good.png").write_bytes(picture())
    stock.add("good.png", None, shots / "good.png")
    assert until(lambda: [s.state for s in stock.shots] == ["bad", "read"])


def test_the_name_of_a_screenshot_says_where_you_were():
    at, ahead = stood("2026-09-04[18-33]_7.86, 38.06, -27.57_-0.03307, -0.13322, 0.00384, -0.99053_21.87 (0).png")
    assert at == (7.86, 38.06, -27.57) and ahead[1] > .9 and .2 < ahead[0] < .35  # some 15 degrees to the right of +z
    look = lambda *turn: [round(v, 2) for v in stood(f"a_1, 2, 3_{', '.join(map(str, turn))}_0 (0).png")[1]]
    assert look(0, .70711, 0, .70711) == [1, 0] and look(0, 1, 0, 0) == [0, -1]
    assert look(.70711, 0, 0, .70711) == look(-.70711, 0, 0, .70711) == [0, 1]  # at your feet, and at the sky
    assert stood("a_1,5, 2, -3,25_0, 0, 0, 1_0 (0).png")[0] == (1.5, 2, -3.25)
    assert stood("a_1, 2, 3_0, 0, 0, 0_0 (0).png") == ((1, 2, 3), None)
    assert stood("2026-09-04[18-33] (0).png") is None and stood("Captura de pantalla 2026-05-14 101010.png") is None


def test_a_screenshot_in_raid_is_not_for_counting(tmp_path, catalog, monkeypatch):
    app, told, now = App(tmp_path, follow_logs=False, pictures=tmp_path / "shots"), [], time.time()
    monkeypatch.setattr(app.stock, "send", lambda kind, data: told.append(kind))
    monkeypatch.setattr(app.stock, "_read_all", lambda: None)
    app.catalog, app.atlas = catalog, Atlas(catalog, tmp_path / "plans")
    raid = {"id": "r", "map": "customs", "started": now - 600, "ended": None}
    app.store.save_raid(raid)
    app.stock.start()
    time.sleep(.1)
    app.stock.pictures.mkdir()
    name = "2026-09-04[18-33]_{}, 1.6, 20_0, 0, 0, 1_21.87 (0).png"
    first = app.stock.pictures / name.format(100)
    first.write_bytes(picture())
    os.utime(first, (now - 60,) * 2)
    assert until(lambda: told == ["where"]) and app.stock.recent() == [] and not app.stock.fresh
    here = app.where()
    assert (here["raid"], here["map"], here["at"]) == ("r", "customs", [-100, 20]) and abs(here["facing"] - 1.571) < .01  # +z is the south of Customs
    (app.stock.pictures / name.format(130)).write_bytes(picture())
    assert app.where()["at"] == [-130, 20]
    app.store.save_raid({**raid, "ended": now + 5})
    assert app.where() is None and app.stock.recent() == []
    # Out of the raid it is one more picture of the stash, whatever its name says.
    late = app.stock.pictures / name.format(150)
    late.write_bytes(picture())
    os.utime(late, (now + 30,) * 2)
    assert until(lambda: "picture" in told) and app.stock.recent() == [late]
    app.stock.stop()


# Over http -------------------------------------------------------------------------


def test_counting_is_one_step_that_can_be_undone(site, catalog):
    key, other = item(catalog, "Gas analyzer"), item(catalog, "Graphics card")
    site.post("/api/change", json={"op": "have", "key": f"{other}:0", "count": 3})
    rows = [{"item": key, "fir": True, "count": 2}, {"item": key, "fir": False, "count": 1}]
    have = site.post("/api/change", json={"op": "stock", "mode": "stash", "rows": rows, "clear": True}).json()["state"]["have"]
    assert have == {f"{key}:1": 2, f"{key}:0": 1}
    have = site.post("/api/change", json={"op": "stock", "mode": "raid", "rows": rows[:1]}).json()["state"]["have"]
    assert have == {f"{key}:1": 4, f"{key}:0": 1}
    site.post("/api/change", json={"op": "undo"})
    assert site.post("/api/change", json={"op": "undo"}).json()["state"]["have"] == {f"{other}:0": 3}
    assert [r["item"] for r in site.get("/api/spare").json()["rows"]] in ([other], [])


@pytest.mark.parametrize("change", [{"mode": "shop"}, {"rows": [{"item": "nope", "fir": True, "count": 1}]}, {"rows": "all"},
                                    {"rows": [{"item": "57347ca924597744596b4e71", "fir": True, "count": "9"}]}])
def test_bad_counts_are_refused(site, change):
    assert site.post("/api/change", json={"op": "stock", "mode": "stash", "rows": [], "clear": True} | change).status_code == 400


def test_pictures_come_only_from_this_app(site):
    assert site.post("/api/stock/picture?name=x.png", content=picture(), headers={"origin": "https://example.com"}).status_code == 403
    assert site.get("/cut/../progress.db.webp").status_code == 404
    assert site.get("/cut/1-0-0-0.webp").status_code == 404
    assert site.get("/api/stock").json()["things"] == []


def test_owning_one_or_none(site, catalog):
    key = item(catalog, "Graphics card")
    assert site.post("/api/change", json={"op": "own", "id": key, "own": True}).json()["state"]["have"] == {f"{key}:0": 1}
    assert site.post("/api/change", json={"op": "own", "id": key, "own": False}).json()["state"]["have"] == {}


@needs_data
def test_what_goes_inside_the_hideout_is_not_for_sale(progress, catalog):
    cards, key = lookup(progress), item(catalog, "Graphics card")
    room = catalog.slots[key]["room"]
    assert catalog.hideout[catalog.slots[key]["station"]]["slug"] == "bitcoin-farm" and room == 50
    out = weigh(progress, cards, cards.market, [{"item": key, "fir": False, "count": room + 5}], "stash", True, False)["rows"][0]
    assert out["keep"] == room and out["for"][-1]["kind"] == "slot"
    progress.s.change("rich", {f"have:{key}:0": room})
    assert key not in {r["item"] for r in spare(progress, cards, cards.market, False)}
    progress.s.change("richer", {f"have:{key}:0": room + 5})
    assert next(r["count"] for r in spare(progress, cards, cards.market, False) if r["item"] == key) == 5
