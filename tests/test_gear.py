import pytest

from tests.test_arms import grown
from tests.test_engine import by_name, catalog, needs_data, progress, site  # noqa: F401  (fixtures)
from trackov import DATA
from trackov.arms import Armoury
from trackov.atlas import Atlas
from trackov.catalog import props
from trackov.gear import Wardrobe
from trackov.ladder import Ladder
from trackov.lookup import Lookup
from trackov.market import Market


def item(catalog, name):
    return next(i for i in catalog.items if catalog.items[i]["name"] == name)


def lookup(progress, market=None):
    c = progress.c
    market = market or Market(c, progress)
    return Lookup(c, progress, market, Atlas(c, DATA / "plans"), Armoury(c, market), Wardrobe(c, market))


# The card of one thing -------------------------------------------------------

@needs_data
def test_every_thing_has_a_card(progress, catalog):
    cards = lookup(grown(progress, 20, 2).p)
    for key in list(catalog.items)[::23]:
        card = cards.item(key)
        assert card["id"] == key and {u["makes"] for u in card["uses"]} <= set(card["items"])
        assert all(w["price"] is None or w["price"] > 0 for w in card["ways"])


@needs_data
def test_a_card_says_who_needs_it_and_where_it_lies(progress, catalog):
    card = lookup(progress).item(item(catalog, "Graphics card"))
    assert {f["kind"] for r in card["needs"] for f in r["for"]} <= {"quest", "hideout"} and card["needs"]
    assert card["places"][0]["loose"] >= card["places"][-1]["loose"]
    assert 0.5 < card["beats"] < 1
    # Selling anything at all is not a reason to keep it.
    assert not any(o["type"] == "sellItem" for a in card["asked"] for o in catalog.tasks[a["quest"]]["objectives"])


@needs_data
def test_cards_count_what_you_have(progress, catalog):
    key = item(catalog, "Graphics card")
    row = next(r for r in lookup(progress).item(key)["needs"] if r["of"] == 1)
    progress.s.change("found one", {f"have:{row['key']}": 1})
    assert next(r for r in lookup(progress).item(key)["needs"] if r["key"] == row["key"])["have"] == 1


@needs_data
def test_weapons_and_clothes_a_quest_wants_on_you(progress, catalog):
    asked = lookup(progress).item(item(catalog, "PACA Soft Armor"))["asked"]
    assert any("PACA" in a["why"] for a in asked)


@needs_data
def test_keys_say_what_they_open(progress, catalog):
    card = lookup(progress).item(item(catalog, "Dorm room 206 key"))
    assert card["opens"][0][0] == "customs" and any(a["why"] == "key" for a in card["asked"])


# Reputation and loyalty --------------------------------------------------------

@needs_data
def test_reputation_adds_up_and_can_be_corrected(progress, catalog):
    quest = next(t for t in catalog.tasks.values() if not t["after"] and t["rewards"]["standing"] and t["rewards"]["standing"][0][1] > 0)
    trader, gain = quest["rewards"]["standing"][0]
    before = progress.standing(trader)
    progress.set_quest(quest["id"], "done")
    assert progress.standing(trader) == pytest.approx(before + gain)
    progress.s.change("as in game", {f"standing:{trader}": 0.5})
    assert progress.standing(trader) == pytest.approx(before + gain + 0.5)


@needs_data
def test_the_way_up_reaches_the_level_and_only_that(progress, catalog):
    ladder = Ladder(catalog, progress, Market(catalog, progress))
    for t in ladder.all()["traders"]:
        for s in t["steps"]:
            path = s["path"]
            if not path or not path["rows"]:
                continue
            totals = [r["total"] for r in path["rows"]]
            assert totals == sorted(totals)
            if path["reached"]:
                assert totals[-1] >= s["standing"] - 1e-9 and (len(totals) == 1 or totals[-2] < s["standing"])
            # Nothing on the way may ask for the very loyalty it leads to.
            assert all(ladder.asks[r["quest"]].get(t["id"], 0) < s["level"] for r in path["rows"])


@needs_data
def test_new_goods_are_those_out_of_reach(progress, catalog):
    ladder = Ladder(catalog, progress, Market(catalog, progress))
    prapor = next(t for t in ladder.all()["traders"] if catalog.traders[t["id"]]["slug"] == "prapor")
    first, second = prapor["steps"][0], prapor["steps"][1]
    fresh = lambda s: sum(r["new"] for g in s["goods"] for r in g["rows"])
    assert fresh(first) < fresh(second) and prapor["now"] == 1 and prapor["steps"][0]["path"] is None


# What to wear ----------------------------------------------------------------------

@needs_data
def test_an_empty_carrier_is_not_sold_as_plated(progress, catalog):
    market = grown(progress, 40)
    wardrobe = Wardrobe(catalog, market)
    rows = wardrobe.all()
    assert len({r["id"] for r in rows}) == len(rows) and all(r["durability"] for r in rows if r["class"])
    plates = {r["id"]: r for r in rows if r["sort"] == "plates"}
    by_id = {r["id"]: r for r in rows}
    wear = wardrobe.wear(Armoury(catalog, market).bosses(Armoury(catalog, market).ammo()), rows)
    checked = 0
    for person in wear.values():
        for x in person["chest"]["now"] + person["chest"]["next"]:
            row = by_id[x["id"]]
            if x["plates"]:
                assert x["class"] <= min(plates[p]["class"] for p in x["plates"]) and x["price"] > min(w["price"] for w in (row["now"], row["next"]) if w)
            elif row["now"] and row["now"]["bare"] and x["price"] == row["now"]["price"]:
                assert x["class"] == row["cloth"]
            checked += 1
    assert checked > 20


@needs_data
def test_better_armor_stops_more(progress, catalog):
    market = grown(progress, 40)
    people = Armoury(catalog, market).people.values()
    for p in people:
        if p["pierce"]:
            assert p["pierce"] == sorted(p["pierce"], reverse=True) and all(0 <= n <= 1 for n in p["pierce"])
    assert sum(bool(p["pierce"]) for p in people) > 15


@needs_data
def test_a_visor_covers_the_eyes(progress, catalog):
    rows = Wardrobe(catalog, Market(catalog, progress)).rows
    altyn = next(r for r in rows if r["name"].startswith("Altyn"))
    assert dict(altyn["covers"])["Eyes"] == 5 and altyn["class"] == props(catalog.raw["items"]["items"][altyn["id"]])["class"]


@needs_data
def test_every_mask_covers_something(progress, catalog):
    masks = [r for r in Wardrobe(catalog, Market(catalog, progress)).rows if r["sort"] == "masks"]
    assert masks and all({k for k, _ in r["covers"]} & {"Eyes", "Jaw"} and {v for _, v in r["covers"]} == {r["class"]} for r in masks)
    assert len(masks) == 5  # the finishes of one mask share its row


# Over HTTP ----------------------------------------------------------------------------

def test_new_pages_over_http(site, catalog):
    card = site.get(f"/api/item/{item(catalog, 'Graphics card')}").json()
    assert card["name"] == "Graphics card" and site.get("/api/item/nope").status_code == 400
    traders = site.get("/api/traders").json()["traders"]
    prapor = traders[0]["id"]
    answer = site.post("/api/change", json={"op": "standing", "id": prapor, "value": 0.8})
    assert answer.status_code == 200 and site.get("/api/traders").json()["traders"][0]["standing"] == 0.8
    for bad in ("0.8", None, True, 99):
        assert site.post("/api/change", json={"op": "standing", "id": prapor, "value": bad}).status_code == 400
    arms = site.get("/api/arms").json()
    assert arms["gear"] and arms["wear"] and {r["id"] for r in arms["gear"]} <= set(arms["items"])
    assert set(arms["senses"]) == {"people", "scav", "sounds"}


# Who wants what ------------------------------------------------------------------------------------


def named(catalog, name, trader=None):
    return next(k for k, t in catalog.tasks.items() if t["name"] == name and (not trader or catalog.traders[t["trader"]]["slug"] == trader))


@needs_data
def test_fence_quests_go_by_reputation(progress, catalog):
    fence = next(k for k, t in catalog.traders.items() if t["slug"] == "fence")
    way_back, contact = named(catalog, "Compensation for Damage - Barkeep"), named(catalog, "Establish Contact")
    quests = progress.quests()
    assert quests[way_back]["status"] == "locked" and quests[way_back]["why"][0]["kind"] == "karma"
    assert quests[contact]["status"] == "locked"
    asked = {f["id"] for r in progress.needs(quests, progress.stations())["rows"] for f in r["for"]}
    assert way_back not in asked  # nobody should save whiskey for having killed Scavs
    progress.s.change("karma", {f"standing:{fence}": -1.5})
    quests = progress.quests()
    assert quests[way_back]["status"] == "open" and quests[contact]["status"] == "locked"
    assert way_back in {f["id"] for r in progress.needs(quests, progress.stations())["rows"] for f in r["for"]}
    progress.s.change("karma", {f"standing:{fence}": 4})
    quests = progress.quests()
    assert quests[way_back]["status"] == "locked" and quests[contact]["status"] == "open"


@needs_data
def test_quests_that_shut_the_door_on_each_other(progress, catalog):
    one, other = named(catalog, "Supply Plans"), named(catalog, "Kind of Sabotage")
    assert catalog.tasks[one]["shuts"] == [other] and catalog.tasks[other]["shuts"] == [one]
    marker, buyout = named(catalog, "Chemical - Part 4"), named(catalog, "Loyalty Buyout")
    assert buyout in catalog.tasks[marker]["lost"]  # it only opens for those who failed the other
    assert buyout not in catalog.tasks[named(catalog, "Big Customer")]["lost"]
    for key, t in catalog.tasks.items():
        assert key not in t["shuts"] and key not in t["lost"]
        assert all(key in catalog.tasks[k]["fails"] for k in t["shuts"])
    moved = progress.set_quest(one, "done")
    assert moved["failed"] == [other]


@needs_data
def test_lists_say_who_wants_each_thing(progress, catalog, site):
    rows = site.get("/api/items?q=salewa").json()["rows"]
    salewa = next(r for r in rows if catalog.items[r["id"]]["name"] == "Salewa first aid kit")
    alone = next(r for r in salewa["needs"] if r["of"] == 1)
    assert alone["fir"] and [catalog.tasks[f["id"]]["name"] for f in alone["for"] if f["kind"] == "quest"][0] == "Shortage"
    whens = [[f["when"] for f in r["for"]] for row in rows for r in row["needs"]]
    assert all(w == sorted(w) for w in whens)


@needs_data
def test_quests_say_when_their_level_is_a_guess(catalog):
    assert not catalog.tasks[named(catalog, "Collector")]["about"]
    assert any(t["about"] for t in catalog.tasks.values())
    assert all(t["gates"] or t["after"] for t in catalog.tasks.values() if t["about"])


@needs_data
def test_fence_has_a_line_of_his_own(progress, catalog, site):
    found = site.get("/api/traders").json()["fence"]
    assert [b["from"] for b in found["bands"]] == list(range(-7, 7)) and len(found["quests"]) >= 8
    answer = site.post("/api/change", json={"op": "standing", "id": found["id"], "value": -1.5}).json()
    assert len(answer["moved"]["opened"]) == 4
    assert site.get("/api/traders").json()["fence"]["standing"] == -1.5
