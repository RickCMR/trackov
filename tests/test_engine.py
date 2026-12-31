import json
import sqlite3
import time

import httpx
import numpy as np
import pytest
from starlette.testclient import TestClient

from trackov import DATA
from trackov.catalog import Catalog
from trackov.gamelogs import Session, Watcher, find_install, find_logs, gifts, quest_change
from trackov.market import Market, flea_fee
from trackov.progress import Progress, wanted
from trackov.server import App, create
from trackov.source import FILES, IMAGE_KEY, Source
from trackov.store import Store
from trackov.terrain import contour, project, survey
from trackov.tour import STOPS, TALKS, heard

have_data = all((DATA / "raw" / f"{name}.json").exists() for name in FILES)
needs_data = pytest.mark.skipif(not have_data, reason="run the app once to download the game data")


@pytest.fixture(scope="session")
def catalog():
    if not have_data:
        pytest.skip("run the app once to download the game data")
    return Catalog({n: json.loads((DATA / "raw" / f"{n}.json").read_text("utf-8"))["data"] for n in FILES})


@pytest.fixture
def progress(catalog):
    store = Store(":memory:")
    store.change("start", {"profile:faction": "USEC", "profile:edition": "Standard"})
    store.keep({f"map:{m}": True for m in catalog.maps})  # Tour is over
    return Progress(catalog, store)


@pytest.fixture
def novice(catalog):
    return Progress(catalog, Store(":memory:"))


def by_slug(catalog, slug):
    return next(t["id"] for t in catalog.traders.values() if t["slug"] == slug)


def by_name(catalog, name):
    return next(t for t in catalog.tasks.values() if t["name"] == name)


# Storage -------------------------------------------------------------------

def test_undo_restores_previous_values():
    s = Store(":memory:")
    s.change("one", {"a": 1})
    s.change("two", {"a": 2, "b": 5})
    assert s.undo() == "two"
    assert s.facts == {"a": 1}
    s.undo()
    assert s.facts == {} and s.undo() is None


def test_a_copy_of_the_file_is_a_whole_copy(tmp_path):
    """The last changes live beside the file until they are put into it, and people copy only the file."""
    s = Store(tmp_path / "p.db")
    for n in range(30):
        s.change("more", {"a": n})
    s.settle()
    (tmp_path / "copy.db").write_bytes((tmp_path / "p.db").read_bytes())
    assert Store(tmp_path / "copy.db").facts == {"a": 29} and (tmp_path / "p.db-wal").stat().st_size == 0


def test_same_value_is_not_a_change():
    s = Store(":memory:")
    s.change("one", {"a": 1})
    assert s.change("again", {"a": 1}) is None
    assert len(s.history()) == 1


def test_a_busy_file_does_not_spoil_undo(tmp_path):
    s = Store(tmp_path / "p.db")
    s.db.execute("PRAGMA busy_timeout = 50")
    s.change("one", {"a": 1})
    s.change("two", {"a": 2})
    other = sqlite3.connect(tmp_path / "p.db", isolation_level=None)
    other.execute("BEGIN IMMEDIATE")
    with pytest.raises(sqlite3.OperationalError):
        s.undo()
    assert s.facts == {"a": 2}
    other.execute("ROLLBACK")
    assert s.undo() == "two" and s.facts == {"a": 1}


def test_a_removed_raid_stays_out_and_can_come_back():
    s = Store(":memory:")
    raid = {"id": "r1", "map": "night-factory", "started": 1.0, "ended": 2.0}
    s.save_raid(raid)
    s.move_raids({"night-factory": "factory"})
    assert s.raids()[0]["map"] == "factory"
    s.remove_raid("r1")
    s.save_raid(raid)  # the logs are read again at every start
    assert s.raids() == []
    s.remove_raid("r1", False)
    assert len(s.raids()) == 1


def test_your_word_about_a_raid_goes_before_the_logs(tmp_path):
    old = sqlite3.connect(tmp_path / "p.db")  # a file from before sides were kept
    old.execute("CREATE TABLE raids (id TEXT PRIMARY KEY, map TEXT, started REAL NOT NULL, ended REAL, outcome TEXT, note TEXT NOT NULL DEFAULT '')")
    old.execute("INSERT INTO raids VALUES ('r1', 'customs', 1, 2, 'ran', 'kept')")
    old.commit()
    old.close()
    s = Store(tmp_path / "p.db")
    raid = {"id": "r1", "map": "customs", "started": 1.0, "ended": 2.0}
    assert not s.seen("read:x") and s.first_time("read:x") and s.seen("read:x")
    s.save_raid({**raid, "side": "scav", "fate": "survived"})
    assert [(r["side"], r["outcome"], r["note"]) for r in s.raids()] == [("scav", "ran", "kept")]
    s.annotate_raid("r1", None, "", "pmc")
    s.save_raid({**raid, "side": "scav", "fate": None})
    assert [(r["side"], r["outcome"]) for r in s.raids()] == [("pmc", "survived")]


def test_progress_survives_a_restart(tmp_path):
    Store(tmp_path / "p.db").change("one", {"quest:x": "done"})
    assert Store(tmp_path / "p.db").get("quest:x") == "done"


# Quests --------------------------------------------------------------------

@needs_data
def test_finishing_a_quest_opens_the_next(progress, catalog):
    first, second = by_name(catalog, "The Punisher - Part 1"), by_name(catalog, "The Punisher - Part 2")
    assert progress.quests()[second["id"]]["status"] == "locked"
    moved = progress.set_quest(first["id"], "done")
    assert first["id"] in moved["done"] and second["id"] in moved["opened"]
    progress.s.undo()
    assert progress.quests()[second["id"]]["status"] == "locked"


@needs_data
def test_finishing_a_late_quest_finishes_the_earlier_ones(progress, catalog):
    last = by_name(catalog, "The Punisher - Part 4")
    moved = progress.set_quest(last["id"], "done")
    assert {by_name(catalog, f"The Punisher - Part {n}")["id"] for n in (1, 2, 3, 4)} <= set(moved["done"])


@needs_data
def test_accepting_a_late_quest_finishes_the_earlier_ones(progress, catalog):
    progress.set_quest(by_name(catalog, "The Punisher - Part 4")["id"], "active", source="game")
    status = progress.quests()
    assert [status[by_name(catalog, f"The Punisher - Part {n}")["id"]]["status"] for n in (1, 2, 3, 4)] == ["done", "done", "done", "open"]


@needs_data
def test_rivals_are_never_both_finished(progress, catalog):
    progress.set_quest(by_name(catalog, "Another Shipping Delay")["id"], "done")
    done = {k for k, m in progress.s.group("quest:").items() if m == "done"}
    assert not [t["name"] for t in catalog.tasks.values() if t["id"] in done and done & {*t["fails"]}]
    for key in done:  # what had to go wrong went wrong
        for need in catalog.tasks[key]["after"]:
            assert need["status"] != ["failed"] or progress.s.get(f"quest:{need['task']}") == "failed"


@needs_data
def test_reopening_a_quest_reopens_its_rivals(progress, catalog):
    first, rival = by_name(catalog, "Supply Plans"), by_name(catalog, "Kind of Sabotage")
    progress.set_quest(first["id"], "active")
    before = dict(progress.s.facts)
    progress.set_quest(first["id"], "done")
    assert progress.s.get(f"quest:{rival['id']}") == "failed"
    progress.set_quest(first["id"], None)
    assert progress.s.get(f"quest:{rival['id']}") is None
    assert {k for k in before if k.startswith("quest:")} - {f"quest:{first['id']}"} <= set(progress.s.facts)


@needs_data
def test_part_of_a_hand_in_leaves_the_stash_once(progress, catalog):
    task, o = next((t, o) for t in catalog.tasks.values() if t["faction"] == "Any" for o in wanted(t)
                   if len(o["items"]) == 1 and o["type"] == "giveItem" and o["count"] >= 5 and len(wanted(t)) == 1 and not t["after"])
    item, key = o["items"][0], f"have:{o['items'][0]}:{int(o['fir'])}"
    progress.s.change("found", {key: o["count"] + 6})
    progress.tick(task["id"], o, 3)
    assert progress.holds(item, o["fir"]) == o["count"] + 3
    progress.tick(task["id"], o, 1)  # two of them were a slip
    assert progress.holds(item, o["fir"]) == o["count"] + 5
    progress.tick(task["id"], o, 0)
    assert progress.holds(item, o["fir"]) == o["count"] + 6 and progress.s.get(f"took:{o['id']}") is None
    progress.tick(task["id"], o, 3)
    progress.set_quest(task["id"], "done")
    assert progress.holds(item, o["fir"]) == 6


@needs_data
def test_quests_with_nothing_left_wait_to_be_handed_in(progress, catalog):
    key = progress.plan(progress.quests())["trips"][0]["quests"][0]["quest"]
    for o in catalog.tasks[key]["objectives"]:
        progress.tick(key, o, o["count"])
    plan = progress.plan(progress.quests())
    assert key in plan["ready"] and key not in {q["quest"] for t in plan["trips"] for q in t["quests"]}


@needs_data
@pytest.mark.parametrize("side", ["USEC", "BEAR"])
def test_every_quest_can_be_finished(progress, catalog, side):
    progress.s.change("max", {"profile:level": 79, "profile:faction": side, **{f"trader:{t}": 4 for t in catalog.traders}})
    for key, task in catalog.tasks.items():
        if task["faction"] in ("Any", side) and progress.s.get(f"quest:{key}") not in ("done", "failed"):
            progress.set_quest(key, "done")
    assert not [q for q in progress.s.group("quest:") if catalog.tasks[q]["faction"] not in ("Any", side)]
    left = {q["status"] for q in progress.quests().values()}
    assert left <= {"done", "failed", "other"}
    assert not [r for r in progress.state()["needs"]["rows"] for f in r["for"] if f["kind"] == "quest"]


@needs_data
def test_handing_in_uses_up_the_items(progress, catalog):
    task = next(t for t in catalog.tasks.values() if t["faction"] == "Any" and not t["after"]
                and any(len(o["items"]) == 1 and o["type"] == "giveItem" and o["count"] >= 2 for o in wanted(t)))
    o = next(o for o in wanted(task) if len(o["items"]) == 1 and o["type"] == "giveItem" and o["count"] >= 2)
    key = f"have:{o['items'][0]}:{int(o['fir'])}"
    progress.s.change("found", {key: o["count"] + 3})
    progress.set_quest(task["id"], "done")
    assert progress.s.get(key) == 3
    progress.s.undo()
    assert progress.s.get(key) == o["count"] + 3


@needs_data
def test_find_and_hand_in_are_counted_once(catalog):
    for task in catalog.tasks.values():
        given = [i for o in wanted(task) if o["type"] == "giveItem" for i in o["items"]]
        found = [i for o in wanted(task) if o["type"] == "findItem" for i in o["items"]]
        assert not set(given) & set(found), task["name"]


@needs_data
def test_jaeger_is_met_through_introduction(progress, catalog):
    jaeger = next(t for t in catalog.traders.values() if t["slug"] == "jaeger")
    assert progress.loyalty(jaeger["id"]) == 0
    progress.set_quest(by_name(catalog, "Introduction")["id"], "done")
    assert progress.loyalty(jaeger["id"]) == 1


# Tour ----------------------------------------------------------------------

def test_every_stop_of_tour_can_be_reached():
    for stop in STOPS.values():
        assert stop.maps and all(s in STOPS for s in stop.after)


@needs_data
def test_a_new_player_has_two_traders_and_one_map(novice, catalog):
    slugs = {catalog.traders[t]["slug"] for t in catalog.traders if novice.loyalty(t)}
    assert slugs == {"therapist", "ragman", "fence"}
    assert [m for m in catalog.maps if novice.can_go(m)] == ["ground-zero"]
    assert {m for m in catalog.maps if novice.is_next(m)} == {"streets-of-tarkov", "interchange"}
    quests = novice.quests()
    assert all(catalog.traders[catalog.tasks[q]["trader"]]["slug"] in slugs for q, x in quests.items() if x["status"] in ("open", "hidden"))
    trips = novice.plan(quests)["trips"]
    assert trips[0]["id"] == "ground-zero" and {t["id"] for t in trips if t["open"]} == {"ground-zero"}
    assert all(m["opens"] for m in catalog.maps.values()  if m["id"] != "ground-zero")


@needs_data
def test_what_is_open_tells_what_came_before(novice, catalog):
    novice.s.change("met", {f"trader:{by_slug(catalog, 'mechanic')}": 2})
    assert {m for m in catalog.maps if novice.can_go(m)} == {"ground-zero", "interchange", "customs", "factory"}
    assert novice.is_next("streets-of-tarkov")  # paid for on its own, whenever you want
    assert novice.loyalty(by_slug(catalog, "skier")) == 1 and not novice.loyalty(by_slug(catalog, "prapor"))
    novice.s.change("no", {"map:customs": False})  # you know better
    assert not novice.can_go("customs") and novice.can_go("factory")
    novice.s.undo()
    novice.s.undo()
    assert not novice.loyalty(by_slug(catalog, "skier"))


def test_the_lines_of_the_traders_open_the_maps():
    assert set(TALKS.values()) <= set(STOPS)
    lines = {"customs_unlock_start_obizhaesh": "interchange", "customs_unlock_done_ty_eto": "customs", "baraholschik_customs_unlock_done_ty_eto": "customs",
             "customs_unlock_not_done_ty_menya_za_duraka": None, "unlock_woods_and_prapor_end_zapovednik_u_nas": "woods",
             "unlock_woods_and_prapor_end_aha_odin_is_dvuh": None, "unlock_lighthouse_ostav'_ih_zdes'": "lighthouse", "unlock_lighthouse_esli_ti_i_pravda": None,
             "steerts_unlock_ya_rada": "streets", "steerts_unlock_vy_mozhete_vernutsya": None, "Greetings_2": None, "": None}
    assert {line: heard(line) for line in lines} == lines


@needs_data
def test_a_talk_opens_a_map_only_once(tmp_path, catalog, monkeypatch):
    app = App(tmp_path, follow_logs=False)
    app.catalog, app.progress = catalog, Progress(catalog, app.store)
    monkeypatch.setattr(app, "send", lambda kind, data: None)
    say = lambda line, at=100.0: app.from_game("talk", {"line": line, "at": at})
    say("customs_unlock_start_obizhaesh")
    assert app.progress.can_go("interchange") and not app.progress.can_go("customs")
    app.store.change("no", {"map:interchange": False})  # you know better
    say("customs_unlock_start_obizhaesh")
    assert not app.progress.can_go("interchange")
    app.store.keep({"logs:since": 200.0})
    say("customs_unlock_done_ty_eto")  # from before the wipe
    assert not app.progress.can_go("customs")
    say("customs_unlock_done_ty_eto", 300.0)
    assert app.progress.can_go("customs") and app.progress.loyalty(by_slug(catalog, "skier")) == 1
    app.stop()


@needs_data
def test_a_quest_of_a_trader_means_you_have_met(novice, catalog):
    task = by_name(catalog, "Debut")
    assert novice.quests()[task["id"]]["why"] == [{"kind": "meet", "trader": task["trader"]}]
    novice.set_quest(task["id"], "active", source="game", gifts=[(next(iter(catalog.items)), True, 3)])
    assert novice.loyalty(task["trader"]) == 1 and novice.can_go("woods")
    assert novice.s.get(f"have:{next(iter(catalog.items))}:1") == 3


@needs_data
def test_quests_the_logs_have_not_seen_accepted_are_only_on_offer(progress, catalog):
    progress.follows = True
    assert not any(x.get("offer") for x in progress.quests().values())  # the logs have not said a word yet
    mine = by_name(catalog, "Operation Aquarius")["id"]
    progress.set_quest(mine, "active", source="game")
    state = progress.state()
    assert not state["quests"][mine].get("offer") and state["quests"][by_name(catalog, "Debut")["id"]]["offer"]
    assert {q["quest"] for t in state["plan"]["trips"] for q in t["quests"]} == {mine}
    assert any(t["offers"] for t in state["plan"]["trips"])


@needs_data
def test_plan_only_sends_you_where_open_quests_are(progress):
    state = progress.state()
    for trip in state["plan"]["trips"]:
        for quest in trip["quests"]:
            assert state["quests"][quest["quest"]]["status"] == "open"
    scores = [t["score"] for t in state["plan"]["trips"]]
    assert scores == sorted(scores, reverse=True) and scores[0] > 0


@needs_data
def test_hideout_steps(progress, catalog):
    vents = next(s for s in catalog.hideout.values() if s["slug"] == "vents")
    rest = next(s for s in catalog.hideout.values() if s["slug"] == "rest-space")
    assert progress.stations()[rest["id"]]["status"] == "blocked"
    progress.build(vents["id"], 1)
    assert progress.stations()[rest["id"]]["status"] == "gather"


@needs_data
def test_edition_sets_the_stash(progress, catalog):
    stash = next(s["id"] for s in catalog.hideout.values() if s["slug"] == "stash")
    assert progress.station(stash) == 1
    progress.s.change("edition", {"profile:edition": "Edge of Darkness"})
    assert progress.station(stash) == 4


# Market --------------------------------------------------------------------

def test_flea_fee_grows_above_base_price():
    assert flea_fee(10_000, 10_000) == 1000
    assert flea_fee(10_000, 40_000) > 4 * flea_fee(10_000, 10_000)
    assert flea_fee(0, 100) == 0


@needs_data
def test_market_numbers_add_up(progress, catalog):
    market = Market(catalog, progress)
    for flea in (True, False):
        for deal in market.crafts(flea) + market.barters(flea):
            assert deal["profit"] == deal["income"] - deal["cost"]
    assert all(r["sell"]["to"] != "flea" for r in market.search("salewa", False))
    assert market.search("salewa", True)[0]["id"] == "544fb45d4bdc2dee738b4568"


@needs_data
def test_what_a_quest_holds_back_is_not_on_offer(progress, catalog):
    progress.s.change("rich", {"profile:level": 60, **{f"trader:{t}": 4 for t in catalog.traders}, **{f"hideout:{s}": 9 for s in catalog.hideout}})
    market = Market(catalog, progress)
    held = [c for c in market.crafts(False) if c["task"] and c["makes"] not in catalog.tasks[c["task"]]["starts"]]
    assert held and not any(c["open"] for c in held)
    progress.set_quest(held[0]["task"], "done")
    assert next(c for c in market.crafts(False) if c["id"] == held[0]["id"])["open"]
    # Some things are sold from the moment you accept, because the quest needs them.
    camera = next(i for i, x in catalog.items.items() if x["name"] == "WI-FI Camera")
    quest = by_name(catalog, "Informed Means Armed")["id"]
    deal = lambda: next(w for w in market.ways([camera])[camera] if w["how"] == "buy" and w["task"] == quest)
    progress.set_quest(quest, "active")
    assert deal()["open"]


@needs_data
def test_nothing_is_sold_to_a_trader_you_have_not_met(progress, catalog):
    market = Market(catalog, progress)
    strangers = {t for t in catalog.traders if not progress.loyalty(t)}
    assert strangers and not {market.sell(i, False)["to"] for i in catalog.items} & strangers


@needs_data
def test_a_quest_under_way_is_not_finished_by_the_one_it_opened(progress, catalog):
    first, then = (by_name(catalog, f"The Tarkov Shooter - Part {n}")["id"] for n in (5, 6))
    for quest, status in ((first, "active"), (then, "active"), (then, "done")):
        progress.set_quest(quest, status, source="game")
    assert progress.quests()[first]["status"] == "open" and progress.quests()[then]["status"] == "done"


@needs_data
def test_a_quest_takes_its_own_things_and_gives_them_back(progress, catalog):
    from trackov.progress import wanted

    quest = by_name(catalog, "The Punisher - Part 4")
    earlier = [by_name(catalog, f"The Punisher - Part {n}") for n in (1, 2, 3)]
    keys = {f"have:{o['items'][0]}:1" for t in (quest, *earlier) for o in wanted(t) if len(o["items"]) == 1}
    own = {f"have:{o['items'][0]}:1" for o in wanted(quest) if len(o["items"]) == 1}
    progress.s.change("counted", {k: 40 for k in keys})
    progress.set_quest(quest["id"], "done")
    assert own and keys - own and {k for k in keys if progress.s.get(k) != 40} == own
    progress.set_quest(quest["id"], None)
    assert all(progress.s.get(k) == 40 for k in keys)
    progress.set_quest(quest["id"], "done", source="game", at=time.time() - 40 * 86400)  # long before the counting
    assert all(progress.s.get(k) == 40 for k in keys)


@needs_data
def test_only_one_of_two_rivals_ends_well(progress, catalog):
    kept, slip = by_name(catalog, "Chemical - Part 4")["id"], by_name(catalog, "Big Customer")["id"]
    for quest, status in ((slip, "done"), (kept, None), (kept, "done")):
        progress.set_quest(quest, status)
    marks = progress.quests()
    assert marks[kept]["status"] == "done" and marks[slip]["status"] == "failed"


@needs_data
def test_nothing_is_kept_for_what_can_no_longer_be_done(progress, catalog):
    done, shut = by_name(catalog, "Inevitable Response")["id"], by_name(catalog, "Half-Empty")["id"]
    asks = lambda: any(f["id"] == shut for row in progress.needs(progress.quests(), progress.stations())["rows"] for f in row["for"])
    assert asks()
    progress.set_quest(done, "done")
    assert not asks()


@needs_data
def test_what_the_game_accepts_says_how_far_you_are(progress, catalog):
    quest, jaeger = by_name(catalog, "Cease Fire!"), by_slug(catalog, "jaeger")
    progress.set_quest(quest["id"], "active", source="game")
    assert progress.loyalty(jaeger) == 2 and progress.s.get("profile:level") == quest["level"]


@needs_data
def test_the_journal_knows_when_it_happened(tmp_path, catalog, monkeypatch):
    app = App(tmp_path, follow_logs=False)
    monkeypatch.setattr(app, "send", lambda *_: None)
    app.catalog, app.progress = catalog, Progress(catalog, app.store)
    before = time.time() - 3 * 86400
    app.from_game("quest", {"quest": QUEST, "status": "done", "at": before, "gifts": ()})
    app.store.change("by hand", {"obj:x": 1})
    assert [h["at"] for h in app.store.history("game")] == [before] and app.store.born() > before


@needs_data
def test_the_first_answers_are_nothing_to_undo(tmp_path, catalog):
    app = App(tmp_path, follow_logs=False)
    app.catalog, app.progress = catalog, Progress(catalog, app.store)
    app.change({"op": "profile", "faction": "BEAR", "edition": "Standard", "level": 3})
    app.change({"op": "undo"})
    assert app.progress.profile()["ready"] and app.store.get("profile:level") == 3


# Game data -----------------------------------------------------------------


class Service:
    """Stands in for the data service: `files` are its answers, `asked` counts the full ones."""

    def __init__(self, files):
        self.files, self.asked = files, 0

    def get(self, url, headers=None, **_):
        name = next(n for n, path in FILES.items() if url.endswith(f"/{path}"))
        body, tag = self.files[name], str(hash(self.files[name]))
        if (headers or {}).get("If-None-Match") == tag:
            return httpx.Response(304, request=httpx.Request("GET", url))
        self.asked += 1
        return httpx.Response(200, content=body, headers={"etag": tag}, request=httpx.Request("GET", url))


@pytest.fixture
def service():
    return Service({name: json.dumps({"data": {"name": name}}).encode() for name in FILES})


def test_downloads_are_kept_only_after_they_were_understood(tmp_path, service):
    source = Source(tmp_path)
    source.client = service
    assert source.sync() and not source.complete()
    assert source.load()["tasks"] == {"name": "tasks"}
    assert not source.sync()  # it is still there, waiting to be saved
    source.save()
    assert source.complete() and not Source(tmp_path).fresh and service.asked == len(FILES)
    service.files["tasks"] = b'{"data": {"name": "something odd"}}'
    assert source.sync()
    assert Source(tmp_path).load()["tasks"] == {"name": "tasks"}  # never saved: the next start has the good one


def test_a_download_goes_on_where_it_was(tmp_path, service):
    source, good = Source(tmp_path), service.files["barters"]
    source.client, service.files["barters"] = service, b"{}"
    for _ in range(3):
        with pytest.raises(ValueError):
            source.sync()
    assert not source.fresh and service.asked == len(FILES) - 1 + 3
    service.files["barters"] = good
    assert source.sync() and source.load()["barters"] == {"name": "barters"} and service.asked == len(FILES) + 3


def test_pictures_do_not_hold_the_app_when_their_server_is_gone(tmp_path):
    class Gone:
        asked = 0

        def get(self, url, **_):
            self.asked += 1
            raise httpx.ConnectTimeout("nobody there")

    source = Source(tmp_path)
    source.client = Gone()
    assert [source.image(f"{n:024x}-icon.webp") for n in range(5)] == [None] * 5 and Gone.asked == 0 and source.client.asked == 1


def test_a_damaged_file_is_asked_for_again(tmp_path, service):
    source = Source(tmp_path)
    source.client = service
    source.sync()
    source.save()
    (tmp_path / "raw" / "crafts.json").write_bytes(bytes(40))
    with pytest.raises(ValueError):
        source.load()
    assert source.sync() and source.load()["crafts"] == {"name": "crafts"}
    source.save()
    assert Source(tmp_path).load()["crafts"] == {"name": "crafts"}


@needs_data
def test_a_full_disk_does_not_keep_the_data_from_being_used(tmp_path, monkeypatch, service, catalog):
    import trackov.source as source
    from trackov.server import UNSAVED

    app, told = App(tmp_path, follow_logs=False), []
    app.source.client = service
    monkeypatch.setattr(app, "send", lambda kind, data: told.append(kind))
    monkeypatch.setattr(app, "_draw_plans", lambda: None)
    monkeypatch.setattr("trackov.server.Catalog", lambda raw: catalog)
    write, full = source.write_atomic, OSError(28, "No space left on device")

    def refuse(*_):
        raise full

    monkeypatch.setattr(source, "write_atomic", refuse)
    app.sync()
    assert app.catalog and told[-2:] == ["catalog", "sync"] and app.sync_state["error"] == UNSAVED and not app.sync_state["busy"]
    monkeypatch.setattr(source, "write_atomic", write)
    app.sync()  # nothing new to download, and now there is room
    assert app.source.complete() and app.sync_state["error"] is None and app.sync_state["at"]


@needs_data
def test_odd_data_leaves_the_app_as_it_was(tmp_path, monkeypatch, catalog):
    app, told = App(tmp_path, follow_logs=False), []
    monkeypatch.setattr(app.source, "load", lambda: None)
    monkeypatch.setattr(app, "send", lambda kind, data: told.append(kind))
    monkeypatch.setattr(app, "_draw_plans", lambda: None)
    monkeypatch.setattr("trackov.server.Catalog", lambda raw: catalog)
    app._open_catalog()
    assert told == ["catalog"]
    good = app.market

    def broken(*_):
        raise TypeError("a price that is not a number")

    monkeypatch.setattr("trackov.server.Armoury", broken)
    app._open_catalog()
    assert app.market is good and app.sync_state["error"] and told == ["catalog"]
    monkeypatch.undo()
    monkeypatch.setattr(app.source, "load", lambda: None)
    monkeypatch.setattr(app, "send", lambda kind, data: told.append(kind))
    monkeypatch.setattr(app, "_draw_plans", lambda: None)
    monkeypatch.setattr("trackov.server.Catalog", lambda raw: catalog)
    app._open_catalog()  # the same quests and maps: nobody has to look up from what they were doing
    assert told == ["catalog", "prices"]
    app.stop()


# Game logs -----------------------------------------------------------------

QUEST = "5936d90786f7742b1420ba5b"
APP = """2026-05-14 19:52:54.286|1.4.0.0.49581|Info|application|Session mode: {mode}
2026-05-14 19:57:23.493|1.4.0.0.49581|Info|application|scene preset path:maps/customs_preset.bundle rcid:x
2026-05-14 19:57:36.837|1.4.0.0.49581|Info|application|[Transit] Flag:None, RaidId:6a00000000000000000000aa, Count:0, Locations:bigmap -> 
2026-05-14 19:58:45.752|1.4.0.0.49581|Info|application|GameStarted:73.46(0) real:82.96(0) diff:9.5
2026-05-14 20:21:11.621|1.4.0.0.49581|Debug|application|GC mode switched to Enabled
2026-05-14 20:21:12.837|1.4.0.0.49581|Info|application|PrepareSelectedProfileLocally ProfileId:x AccountId:1
"""
PUSH = """2026-05-14 20:30:00.000|1.4.0.0.49581|Info|push-notifications|Got notification | ChatMessageReceived
{{
  "type": "new_message",
  "message": {{ "type": {kind}, "templateId": "{quest} successMessageText" }}
}}
2026-05-14 20:30:00.100|1.4.0.0.49581|Info|push-notifications|Something else
"""


def write_session(folder, name, mode="Pve", kind=12):
    session = folder / f"log_{name}"
    session.mkdir()
    (session / f"{name} application_000.log").write_text(APP.format(mode=mode), "utf-8")
    (session / f"{name} push-notifications_000.log").write_text(PUSH.format(kind=kind, quest=QUEST), "utf-8")
    return session


def raid_logs(session, side, wait):
    """The two logs that say which side a raid was on and how it ended."""
    name = session.name.removeprefix("log_")
    lines = ["2026-05-14 19:57:20.000|1.4.0.0.49581|Info|output|something"]
    if side == "pmc":
        lines.append("2026-05-14 19:58:45.708|1.4.0.0.49581|Info|output|[exfiltration] PMC scav exits applied (x): mask is 0, no scav exits")
    lines.append("2026-05-14 20:00:00.000|1.4.0.0.49581|Info|output|something else")
    if side == "scav":
        lines.append("2026-05-14 20:21:06.000|1.4.0.0.49581|Error|output|Quest with id 5936d90786f7742b1420ba5b wasn't found! Side = Pmc")
    (session / f"{name} output_000.log").write_text("\n".join(lines) + "\n", "utf-8")
    (session / f"{name} backend_000.log").write_text(
        "2026-05-14 19:55:00.000|1.4.0.0.49581|Info|backend|---> Request HTTPS, id [1]: URL: https://x/client/trading/api/getTraderAssort/54cb57776803fa99248b456e. \n"
        "2026-05-14 19:55:01.000|1.4.0.0.49581|Info|backend|---> Request HTTPS, id [2]: URL: https://x/client/trading/api/getTraderAssort/54cb57776803fa99248b456e. \n"
        "2026-05-14 20:21:05.000|1.4.0.0.49581|Info|backend|---> Request HTTPS, id [3]: URL: https://x/v2/client/match/local/end. \n"
        f"2026-05-14 20:21:{11.62 - wait:06.3f}|1.4.0.0.49581|Info|backend|<--- Response HTTPS, id [3]: URL: https://x/v2/client/match/local/end, DownloadSeconds: 0.4\n", "utf-8")


@pytest.mark.parametrize("side, wait, fate", [("pmc", .01, "survived"), ("pmc", 5.0, "died"), ("scav", 5.0, "died"), (None, .01, "survived")])
def test_logs_tell_the_side_and_how_it_ended(tmp_path, side, wait, fate):
    raid_logs(write_session(tmp_path, "2026.05.14_19-52-33_1.4.0.0.49581"), side, wait)
    seen = []
    Watcher(tmp_path, lambda kind, event: seen.append((kind, event))).scan()
    last = [e for k, e in seen if k == "raid"][-1]
    assert (last["side"], last["looks"], last["fate"], last["fresh"]) == (side, side or "scav", fate, True)
    assert [e["trader"] for k, e in seen if k == "trader"] == ["54cb57776803fa99248b456e"]


def crash(folder, name, hosted=True):
    """A game that closed in the middle of a raid: no goodbye anywhere."""
    session = folder / f"log_{name}"
    session.mkdir()
    (session / f"{name} application_000.log").write_text(APP.format(mode="Pve").split("2026-05-14 20:21:11")[0], "utf-8")
    (session / f"{name} output_000.log").write_text("2026-05-14 19:58:45.708|x|Info|output|[exfiltration] PMC\n2026-05-14 20:10:45.752|x|Warn|output|flying\n  at Somewhere\n", "utf-8")
    if hosted:
        (session / f"{name} backend_000.log").write_text("2026-05-14 19:57:36.000|x|Info|backend|---> Request HTTPS, id [9]: URL: https://x/client/match/local/start. \n", "utf-8")


@pytest.mark.parametrize("hosted, fate", [(True, "cut"), (False, None)])
def test_a_raid_cut_short_never_was(tmp_path, hosted, fate):
    crash(tmp_path, "2026.05.14_19-52-33_1.4.0.0.49581", hosted)
    write_session(tmp_path, "2026.05.15_19-52-33_1.4.0.0.49581", mode="Regular")
    seen = []
    Watcher(tmp_path, lambda kind, event: seen.append(event) if kind == "raid" else None).scan()
    last = [e for e in seen if e["id"] == seen[0]["id"]][-1]
    assert last["fate"] == fate and last["side"] == "pmc" and round(last["ended"] - last["started"]) == 720  # until the last word


def test_talks_are_heard_and_a_launch_is_read_whole_only_once(tmp_path):
    crash(tmp_path, "2026.05.14_19-52-33_1.4.0.0.49581")
    log = next(tmp_path.glob("*/*output*"))
    with log.open("a", encoding="utf-8") as more:
        more.write("2026-05-14 20:11:00.000|x|Info|output|[AnimSeqPlayer] Run lipSync at time 0s: customs_unlock_start_obizhaesh, start: 0s, end: 9.9992s, volume: 1\n"
                   "2026-05-14 20:11:09.000|x|Info|output|[AnimSeqPlayer] Run animation at time 0s: TabletListen1, start: 0s, end: 5.2s, speed: 1\n")
    write_session(tmp_path, "2026.05.15_19-52-33_1.4.0.0.49581")
    seen, read = [], set()
    follow = lambda: Watcher(tmp_path, lambda kind, event: seen.append((kind, event)), skimmed=read.__contains__, finished=read.add).scan()
    follow()
    assert [e["line"] for k, e in seen if k == "talk"] == ["customs_unlock_start_obizhaesh"] and len(read) == 1
    seen.clear()
    follow()
    assert not [e for k, e in seen if k == "talk"]
    assert [e["fate"] for k, e in seen if k == "raid" and e["ended"]][0] == "cut"  # still known without the longest log


def test_the_launch_being_written_is_followed_even_if_the_clock_went_back(tmp_path):
    import os

    evening = write_session(tmp_path, "2026.05.14_14-16-18_1.4.0.1.49629")
    played = write_session(tmp_path, "2026.05.14_13-50-18_1.4.0.1.49629")
    (tmp_path / "log_backup").mkdir()  # not one of the game's
    for path in evening.iterdir():
        os.utime(path, (time.time() - 900,) * 2)
    done = []
    watcher = Watcher(tmp_path, lambda kind, event: None, finished=done.append)
    watcher.scan()
    assert done == [] and set(watcher.sessions) == {evening.name, played.name} and watcher.after(0) == [played.name, evening.name]


def test_launches_go_by_time_and_not_by_name(tmp_path):
    """The game writes 9-50-18, without a zero, and the raids of the afternoon were lost."""
    morning = write_session(tmp_path, "2026.05.14_9-50-18_1.4.0.1.49629")
    write_session(tmp_path, "2026.05.14_14-16-18_1.4.0.1.49629")
    done, seen = [], []
    watcher = Watcher(tmp_path, lambda kind, event: seen.append(kind), finished=done.append)
    watcher.scan()
    assert done == [morning.name] and list(watcher.sessions) == ["log_2026.05.14_14-16-18_1.4.0.1.49629"]
    with next(tmp_path.glob("*14-16-18*/*application*")).open("a", encoding="utf-8") as log:
        log.write("2026-05-14 21:00:00.000|x|Info|application|GameStarted:73.46(0) real:82.96(0) diff:9.5\n")
    seen.clear()
    watcher.scan()
    assert seen and set(seen) == {"raid"}


def test_a_scav_raid_may_take_a_minute_to_close(tmp_path):
    session = write_session(tmp_path, "2026.05.14_19-52-33_1.4.0.0.49581")
    (session / "x output_000.log").write_text("2026-05-14 20:20:20.000|x|Error|output|Quest with id x wasn't found! Side = Pmc\n2026-05-14 20:21:12.000|x|Info|output|menu\n", "utf-8")
    seen = []
    Watcher(tmp_path, lambda kind, event: seen.append(event) if kind == "raid" else None).scan()
    assert seen[-1]["side"] == "scav"


def test_the_side_may_be_written_after_the_start(tmp_path):
    session = write_session(tmp_path, "2026.05.14_19-52-33_1.4.0.0.49581")
    seen = []
    watcher = Watcher(tmp_path, lambda kind, event: seen.append(event) if kind == "raid" else None)
    watcher.scan()
    assert seen[-1]["side"] is seen[-1]["looks"] is None
    raid_logs(session, "pmc", 5.0)
    watcher.scan()
    assert (seen[-1]["side"], seen[-1]["fate"]) == ("pmc", "died") and seen[-1]["id"] == seen[0]["id"]
    count = len(seen)
    watcher.scan()
    assert len(seen) == count


def test_what_a_trader_sends_along():
    data = [{"_tpl": "a", "parentId": "s", "upd": {"StackObjectsCount": 2, "SpawnedInSession": True}}, {"_tpl": "part", "parentId": "a"}, {"_tpl": "b", "parentId": "s"}, None]
    assert gifts({"message": {"items": {"stash": "s", "data": data}}}) == [("a", True, 2), ("b", False, 1)]
    assert gifts({"message": {}}) == gifts({"message": {"items": {"data": 3}}}) == []


def test_logs_become_raids_and_quests(tmp_path):
    write_session(tmp_path, "2026.05.14_19-52-33_1.4.0.0.49581")
    seen = []
    watcher = Watcher(tmp_path, lambda kind, event: seen.append((kind, event)))
    watcher.scan()
    raids = [e for k, e in seen if k == "raid"]
    assert raids[0]["ended"] is None and round(raids[-1]["ended"] - raids[-1]["started"]) == 1346
    assert raids[0]["id"] == raids[-1]["id"] and raids[-1]["scene"] == "maps/customs_preset.bundle"
    assert [(e["quest"], e["status"]) for k, e in seen if k == "quest"] == [(QUEST, "done")]
    count = len(seen)
    watcher.scan()
    assert len(seen) == count


def test_pvp_sessions_are_ignored(tmp_path):
    write_session(tmp_path, "2026.05.14_10-00-00_1.4.0.0.49581", mode="Regular")
    seen = []
    Watcher(tmp_path, lambda *a: seen.append(a)).scan()
    assert seen == []


def test_a_quest_belongs_to_the_mode_it_was_finished_in(tmp_path):
    for first, then, told in (("Regular", "Pve", []), ("Pve", "Regular", [(QUEST, "done")])):
        folder = tmp_path / first
        folder.mkdir()
        session = write_session(folder, "2026.05.14_19-52-33_1.4.0.0.49581", mode=first)
        with next(session.glob("*application*")).open("a", encoding="utf-8") as log:
            log.write(f"2026-05-14 21:00:00.000|1.4.0.0.49581|Info|application|Session mode: {then}\n")
        seen = []
        Watcher(folder, lambda kind, event: seen.append((kind, event))).scan()
        assert [(e["quest"], e["status"]) for k, e in seen if k == "quest"] == told


def test_a_transit_ends_one_raid_and_starts_another(tmp_path):
    session = write_session(tmp_path, "2026.05.14_19-52-33_1.4.0.0.49581")
    log = next(session.glob("*application*"))
    start, end = APP.format(mode="Pve").rsplit("2026-05-14 20:21:12", 1)[0], "2026-05-14 20:25:00.000|1.4.0.0.49581|Info|application|GameStarted:73.46(0) real:82.96(0) diff:9.5\n"
    log.write_text(start + end, "utf-8")
    seen = []
    Watcher(tmp_path, lambda kind, event: seen.append(event) if kind == "raid" else None).scan()
    first, over, second = seen[:3]
    assert round(over["ended"] - first["started"]) == 1346 and over["moved_on"]  # not the wait for the next map
    # That was long ago and nothing was written since, so the second one is over too.
    assert second["ended"] is None and seen[-1]["id"] == second["id"] and seen[-1]["ended"] is not None and not seen[-1]["moved_on"]


def test_one_folder_that_cannot_be_read_does_not_hide_the_rest(tmp_path, monkeypatch):
    write_session(tmp_path, "2026.05.13_10-00-00_1.4.0.0.49581")
    write_session(tmp_path, "2026.05.14_19-52-33_1.4.0.0.49581")
    read = Session.feed

    def feed(self, path):
        if "05.13" in str(path):
            raise PermissionError(path)
        read(self, path)

    monkeypatch.setattr(Session, "feed", feed)
    seen = []
    Watcher(tmp_path, lambda kind, event: seen.append(kind)).scan()
    assert "quest" in seen


def test_half_written_lines_wait_for_the_rest(tmp_path):
    path = tmp_path / "x application_000.log"
    seen = []
    session = Session("x", lambda *a: seen.append(a))
    text = APP.format(mode="Pve").encode()
    cut = text.index(b"GameStarted") + 4
    path.write_bytes(text[:cut])
    session.feed(path)
    assert seen == []
    path.write_bytes(text)
    session.feed(path)
    session.settle()
    assert len(seen) == 2


@pytest.mark.parametrize("body", [{}, [], {"message": None}, {"message": {"type": 12, "templateId": "nope"}},
                                  {"message": {"type": 4, "templateId": QUEST + " 0"}}])
def test_other_messages_are_not_quests(body):
    assert quest_change(body) is None


# Maps ----------------------------------------------------------------------

def test_projection_follows_the_compass():
    south = project(np.array([[0.0, 10.0]]), 180)[0]
    east = project(np.array([[-10.0, 0.0]]), 180)[0]
    assert south[1] == pytest.approx(10) and east[0] == pytest.approx(10)


def test_contour_of_a_hill_is_one_closed_ring():
    y, x = np.mgrid[-20:21, -20:21]
    lines = contour(-np.hypot(x, y).astype(float), -10.5)
    assert len(lines) == 1 and np.allclose(lines[0][0], lines[0][-1])
    assert np.allclose(np.hypot(*(lines[0] - 20).T), 10.5, atol=0.2)


def test_far_away_points_do_not_shrink_the_map():
    rng = np.random.default_rng(1)
    points = np.c_[rng.uniform(0, 400, 500), rng.uniform(0, 9, 500), rng.uniform(0, 300, 500)]
    far = np.vstack([points, [[4000, 0, 4000]] * 3])
    assert survey(far, 0)["box"][2] < 520


@needs_data
def test_named_exits_lie_where_their_names_say(catalog, tmp_path):
    from trackov.atlas import Atlas
    page = Atlas(catalog, tmp_path).page("lighthouse")
    at = {e["name"]: e["at"] for e in page["exits"]}
    assert at["UN Checkpoint North"][1] < at["Southern Road"][1]


# Server --------------------------------------------------------------------

@pytest.fixture
def site(tmp_path, monkeypatch, catalog):
    if not have_data:
        pytest.skip("needs the game data")
    app = App(tmp_path, follow_logs=False)
    app.source.raw = DATA / "raw"
    monkeypatch.setattr(app, "sync", lambda: None)
    monkeypatch.setattr("trackov.server.Catalog", lambda raw: catalog)  # read once for all tests
    with TestClient(create(app), base_url="http://127.0.0.1:9") as client:
        for _ in range(200):
            if client.get("/api/boot").json()["ready"]:
                break
            time.sleep(0.05)
        yield client


def test_changes_over_http(site, catalog):
    quest = by_name(catalog, "The Punisher - Part 1")["id"]
    answer = site.post("/api/change", json={"op": "quest", "id": quest, "status": "done"}).json()
    assert answer["state"]["quests"][quest]["status"] == "done"
    assert site.post("/api/change", json={"op": "undo"}).json()["moved"]["undone"].startswith("Completed")


@pytest.mark.parametrize("body", [{}, {"op": "quest", "id": "nope", "status": "done"}, {"op": "profile", "level": "9"},
                                  {"op": "have", "key": "../x:0", "count": 1}, {"op": "profile", "faction": "SCAV"}])
def test_bad_changes_are_refused(site, body):
    assert site.post("/api/change", json=body).status_code == 400


def test_the_lights_are_kept_but_are_nothing_to_undo(site):
    site.post("/api/change", json={"op": "profile", "level": 7})
    assert site.post("/api/change", json={"op": "profile", "lights": False}).json()["state"]["profile"]["lights"] is False
    after = site.post("/api/change", json={"op": "undo"}).json()
    assert after["moved"]["undone"] == "Level 7" and after["state"]["profile"]["lights"] is False


def test_the_title_bar_is_as_dark_as_the_page():
    from trackov.server import UI
    from trackov.window import BAR

    light, dark = (UI / "css/base.css").read_text("utf-8").split(':root[data-lights="off"]')[:2]
    assert f"--k: {BAR[True]};" in light and f"--k: {BAR[False]};" in dark


def test_other_websites_are_refused(site):
    assert site.post("/api/change", json={"op": "undo"}, headers={"origin": "https://example.com"}).status_code == 403
    for path in ("/", "/api/boot", "/ui/js/letters.js"):  # nobody frames the app, and nothing written in the data runs
        rules = site.get(path).headers["content-security-policy"]
        assert "frame-ancestors 'none'" in rules and "script-src 'self'" in rules and "unsafe-inline" not in rules
    assert site.get("/api/state", headers={"host": "evil.example"}).status_code == 403
    assert site.post("/api/open", json={"url": "https://example.com/"}).status_code == 400
    assert site.post("/api/open", json={"url": "file:///C:/Windows"}).status_code == 400
    assert site.post("/api/open", json={"url": "https://example.com\\@tarkov.dev/"}).status_code == 400


def test_the_log_does_not_say_who_you_are():
    import logging
    from pathlib import Path

    from trackov.__main__ import Notes

    home = Path.home()
    said = Notes("%(message)s").format(logging.LogRecord("x", 20, "x", 1, f"in {home / 'a'} and {str(home / 'b')!r}, or {(home / 'c').as_posix()}", None, None))
    assert home.name not in said and said.count("~") == 3


def test_the_page_can_ask_its_window_two_things_only():
    from types import SimpleNamespace

    from trackov import window

    given = []
    window.allow(SimpleNamespace(expose=lambda *what: given.extend(what)))
    assert [f.__name__ for f in given] == ["lights", "folder"]


def test_image_names_are_strict():
    assert IMAGE_KEY.fullmatch(f"{QUEST}-icon.webp") and IMAGE_KEY.fullmatch("station-rest-space.png")
    for bad in ("../progress.db", f"{QUEST}-icon.webp/../x", "station-..png", f"{QUEST}-evil.webp", f"{QUEST}-icon.webp\n"):
        assert not IMAGE_KEY.fullmatch(bad)


def test_starting_over_can_be_undone(site):
    site.post("/api/change", json={"op": "profile", "level": 20, "faction": "USEC", "edition": "Standard"})
    assert site.post("/api/change", json={"op": "reset"}).json()["state"]["profile"]["level"] == 1
    assert site.post("/api/change", json={"op": "undo"}).json()["state"]["profile"]["level"] == 20


@needs_data
def test_prestige_starts_over_from_when_the_game_says(tmp_path, catalog):
    """Two quests done before it and one accepted after, all read with the old character still in the books."""
    logs = tmp_path / "logs"
    logs.mkdir()
    old, late = "2026.05.14_9-52-33_1.4.0.1.49629", "2026.05.14_19-52-33_1.4.0.1.49629"
    write_session(logs, old)
    folder = write_session(logs, late)
    push = next(folder.glob("*push*"))
    later = PUSH.format(kind=10, quest=QUEST).replace("20:30", "20:50").replace("2026-05-14 20:50:00.100", "2026-05-14 20:50:01.100")
    push.write_text(PUSH.format(kind=12, quest=QUEST) + later, "utf-8")
    line = "2026-05-14 20:40:54.{}|x|Info|backend|{} HTTPS, id [3]: URL: https://x/client/prestige/obtain. \n"
    (folder / f"{late} backend_000.log").write_text(line.format(223, "---> Request") + line.format(641, "<--- Response"), "utf-8")
    at = time.mktime((2026, 5, 14, 20, 40, 54, 0, 0, -1)) + .641

    (tmp_path / "data").mkdir()
    app = App(tmp_path / "data", follow_logs=False)
    app.store.keep({"logs:born": at - 9999})
    app.catalog, app.progress = catalog, Progress(catalog, app.store)
    done = lambda name: f"whole:12:{name}"
    app.watcher = Watcher(logs, app.from_game, skimmed=lambda name: app.store.seen(done(name)), finished=lambda name: app.store.first_time(done(name)))
    app.store.change("start", {"profile:faction": "BEAR", "profile:edition": "Standard", "profile:level": 15, "profile:lights": False,
                               "map:woods": True, "have:5449016a4bdc2d6f028b456f:0": 3, "hideout:5d484fcd654e7668ec2ec322": 1})
    app.watcher.scan()
    assert app.store.get(f"quest:{QUEST}") == "done" and app.progress.profile()["prestiged"] == pytest.approx(at, abs=.01)

    raids = app.store.raids()
    state = app.change({"op": "prestige"})["state"]
    now = state["profile"]
    assert (now["prestige"], now["prestiged"], now["level"], now["faction"], now["edition"], now["lights"]) == (1, None, 1, "BEAR", "Standard", False)
    assert not state["have"] and not now["maps"]["woods"] and app.store.raids() == raids and app.store.get(f"quest:{QUEST}") is None
    assert app.store.seen(done(f"log_{old}"))  # nothing in it is of now
    app.watcher.scan()
    assert app.store.get(f"quest:{QUEST}") == "active" and app.progress.profile()["prestiged"] is None
    app.watcher.scan()
    assert app.change({"op": "undo"})["moved"]["undone"].startswith("Accepted")
    back = app.change({"op": "undo"})
    assert back["moved"]["undone"] == "Prestige 1" and back["state"]["profile"]["level"] == 15 and back["state"]["profile"]["prestiged"]


@needs_data
def test_a_new_player_starts_from_the_last_character_in_the_logs(tmp_path, catalog):
    """Months of logs from before Trackov: what an earlier character did is not yours any more."""
    logs = tmp_path / "logs"
    logs.mkdir()
    first, last = write_session(logs, "2026.05.14_19-52-33_1.4.0.1.49629"), "2026.05.15_19-52-33_1.4.0.1.49629"
    assert first
    folder = write_session(logs, last)
    line = "2026-05-15 {}|x|Info|backend|<--- Response HTTPS, id [3]: URL: https://x/client/{}. \n"
    (folder / f"{last} backend_000.log").write_text(line.format("20:40:54.000", "prestige/obtain") + line.format("20:41:20.000", "game/profile/create"), "utf-8")
    other = next(q for q in catalog.tasks if q != QUEST)
    next(folder.glob("*push*")).write_text((PUSH.format(kind=12, quest=QUEST) + PUSH.format(kind=10, quest=other).replace("20:30", "20:50")).replace("05-14", "05-15"), "utf-8")
    (tmp_path / "data").mkdir()
    app = App(tmp_path / "data", follow_logs=False)
    app.catalog, app.progress = catalog, Progress(catalog, app.store)
    app.store.change("by hand, before the logs were found", {"trader:x": 3, "have:y:0": 2})
    for _ in "today", "the day after":
        app.watcher = Watcher(logs, app.from_game)
        app.look_back()
        app.watcher.scan()
        now = app.progress.profile()
        assert (now["prestige"], now["prestiged"], now["begun"], now["ready"]) == (1, None, None, False)
        assert app.store.get(f"quest:{QUEST}") is None and app.store.get(f"quest:{other}") == "active"
        assert (app.store.get("trader:x"), app.store.get("have:y:0")) == (3, 2)


@needs_data
def test_starting_over_in_the_game_is_noticed(tmp_path, catalog):
    name = "2026.05.14_19-52-33_1.4.0.1.49629"
    folder = write_session(tmp_path, name)
    (folder / f"{name} backend_000.log").write_text("2026-05-14 20:10:00.000|x|Info|backend|<--- Response HTTPS, id [3]: URL: https://x/client/game/profile/create. \n", "utf-8")
    at = time.mktime((2026, 5, 14, 20, 10, 0, 0, 0, -1))
    (tmp_path / "data").mkdir()
    app = App(tmp_path / "data", follow_logs=False)
    app.catalog, app.progress = catalog, Progress(catalog, app.store)
    app.store.keep({"logs:born": at - 9999, "logs:since": 0})
    app.store.change("old", {"map:the-lab": True, "profile:prestige": 2, "profile:faction": "BEAR"})
    app.watcher = Watcher(tmp_path, app.from_game)
    app.watcher.scan()
    assert app.progress.profile()["begun"] == pytest.approx(at)
    app.change({"op": "reset"})
    app.watcher.scan()
    now = app.progress.profile()
    assert (now["begun"], now["prestige"], now["maps"]["the-lab"], now["faction"]) == (None, 0, False, "BEAR")
    assert app.store.get(f"quest:{QUEST}") == "done"  # what you did since then, even if you say it days later


@needs_data
def test_presents_from_before_trackov_are_not_counted(tmp_path, catalog):
    thing = next(iter(catalog.items))
    app = App(tmp_path, follow_logs=False)
    app.catalog, app.progress = catalog, Progress(catalog, app.store)
    born = app.store.born()
    first, second = list(catalog.tasks)[:2]
    app.from_game("quest", {"quest": first, "status": "active", "at": born - 9000, "gifts": [(thing, True, 2)]})
    assert app.store.get(f"quest:{first}") == "active" and not app.store.group("have:")
    app.from_game("quest", {"quest": second, "status": "active", "at": born + 9000, "gifts": [(thing, True, 2)]})
    assert app.store.group("have:") == {f"{thing}:1": 2}


def test_another_time_zone_does_not_repeat_anything(tmp_path):
    store = Store(tmp_path / "a.db")
    raid = {"id": "abc-1000000", "map": "woods", "started": 1000000.123, "ended": None}
    store.save_raid(raid)
    store.save_raid({**raid, "id": "abc-1003600", "started": 1003600.123, "ended": 1005000.0})
    store.save_raid({**raid, "id": "abc-1001234", "started": 1001234.5})  # the next one of a transit
    assert [r["id"] for r in store.raids()] == ["abc-1001234", "abc-1000000"] and store.raids()[1]["ended"]
    assert not store.seen_quest("q", "done", 1000000.123) and store.seen_quest("q", "done", 1000000.123)
    assert store.seen_quest("q", "done", 1000000.123 - 5400) and not store.seen_quest("q", "done", 1000777.123)


def test_the_game_is_found_where_you_say(site, tmp_path):
    game = tmp_path / "Juegos y más" / "Tarkov" / "build"
    assert site.post("/api/game", json={"folder": str(tmp_path)}).status_code == 400
    assert site.post("/api/game", json={"folder": "nowhere"}).status_code == 400
    (game / "EscapeFromTarkov_Data").mkdir(parents=True)
    for folder in (game, game.parent, game / "EscapeFromTarkov_Data"):
        assert site.post("/api/game", json={"folder": str(folder)}).status_code == 200
    chosen = tmp_path / "game.txt"
    chosen.write_text(str(game.parent), "utf-8")
    assert find_install(chosen) == game and find_logs(game) == game / "Logs"


def test_prestige_without_the_logs_is_from_now_and_has_an_end(site, catalog):
    site.post("/api/change", json={"op": "profile", "level": 20, "faction": "USEC", "edition": "Standard"})
    for level in range(1, catalog.max_prestige + 1):
        assert site.post("/api/change", json={"op": "prestige"}).json()["state"]["profile"]["prestige"] == level
    assert site.post("/api/change", json={"op": "prestige"}).status_code == 400
    assert site.post("/api/change", json={"op": "reset"}).json()["state"]["profile"]["prestige"] == 0


def test_each_prestige_has_its_own_new_beginning(progress, catalog):
    first, second = sorted((t["id"] for t in catalog.tasks.values() if t["prestige"] is not None), key=lambda q: catalog.tasks[q]["prestige"])
    assert [catalog.tasks[q]["name"] for q in (first, second)] == ["New Beginning"] * 2
    told = lambda q: (progress.quests()[q]["status"], [w["level"] for w in progress.quests()[q]["why"] if w["kind"] == "prestige"])
    assert told(first) == ("locked", [1]) and told(second) == ("locked", [2])
    progress.s.change("prestige", {"profile:prestige": 1})
    assert told(first) == ("locked", []) and told(second) == ("locked", [2])
    progress.s.change("prestige", {"profile:prestige": 2})
    assert told(first) == ("other", []) and told(second) == ("locked", [])


def test_every_item_has_a_picture_the_server_may_fetch(catalog):
    from trackov.source import IMAGE_KEY

    assert not [k for k, i in catalog.items.items() if not IMAGE_KEY.match(f"{i['art']}-icon.webp")][:5]


def test_a_picture_asked_for_twice_at_once_is_served_twice(tmp_path, monkeypatch):
    """On Windows the second copy cannot replace the first while that one is being read."""
    import trackov.source as source

    key, src = f"{'a' * 24}-icon.webp", source.Source(tmp_path)

    class Client:
        def get(self, url, timeout):
            (src.images / key).write_bytes(b"first")  # the other request finishes in the meantime
            return source.httpx.Response(200, headers={"content-type": "image/webp"}, content=b"second")

    def busy(*_):
        raise PermissionError("in use")

    monkeypatch.setattr(source.os, "replace", busy)
    src.client = Client()
    assert src.image(key).read_bytes() == b"first"
    assert [p.name for p in src.images.iterdir()] == [key]


def test_one_trackov_at_a_time(monkeypatch):
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer

    from trackov import window
    from trackov.__main__ import already_running

    def serve(status, body):
        class Answer(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(status)
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *_):
                pass

        server = HTTPServer(("127.0.0.1", 0), Answer)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        return server

    ours, other, page = serve(200, b'{"ready": true}'), serve(404, b""), serve(200, b"<html>")
    try:
        shows = iter([False, False, True])  # its window takes a moment to be there
        monkeypatch.setattr(window, "bring_forward", lambda: next(shows))
        assert already_running(ours.server_port)
        monkeypatch.setattr(window, "bring_forward", lambda: False)
        assert already_running(ours.server_port, patience=0.3)
        assert not already_running(other.server_port)
        assert not already_running(page.server_port)
    finally:
        for server in (ours, other, page):
            server.shutdown()
            server.server_close()


def test_a_level_built_by_mistake_gives_things_back(progress):
    p = progress
    station = next(k for k, s in p.c.hideout.items() if p.station(k) == 0 and s["slug"] != "stash" and s["levels"][0]["items"])
    need = next(n for n in p.c.hideout[station]["levels"][0]["items"])
    key = f"have:{need['item']}:{int(need['fir'])}"
    p.s.change("Counted", {key: need["count"] + 3})
    p.build(station, 1)
    assert p.s.get(key, 0) == 3
    p.build(station, 0)
    assert p.s.get(key) == need["count"] + 3 and not p.s.get(f"took:{station}:1")
    stash = next(k for k, s in p.c.hideout.items() if s["slug"] == "stash")
    p.s.change("Edition", {"profile:edition": "The Unheard"})
    assert p.state()["stations"][stash]["least"] == p.station(stash) > 0
    p.build(stash, 0)
    assert p.station(stash) == p.given(stash)


def test_reopening_a_quest_gives_things_back(progress):
    p, c = progress, progress.c
    task, o = next((t, o) for t in c.tasks.values() for o in t["objectives"] if not t["after"] and o["type"] == "giveItem" and len(o["items"]) == 1 and not o["optional"])
    key = f"have:{o['items'][0]}:{int(o['fir'])}"
    p.s.change("Counted", {key: o["count"] + 2})
    p.set_quest(task["id"], "done")
    assert p.s.get(key, 0) == 2
    p.set_quest(task["id"], None)
    assert p.s.get(key) == o["count"] + 2 and p.s.get(f"took:{task['id']}") is None
    assert not [k for k in p.state() if k.startswith("took")]
