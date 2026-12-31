from collections import Counter

import pytest

from tests.test_engine import catalog, needs_data, progress, site  # noqa: F401  (fixtures)
from trackov.arms import Armoury, through
from trackov.gunsmith import Bench, kind, measure, props
from trackov.market import Market, sellers


def grown(progress, level, loyalty=4):
    progress.s.change("grown", {"profile:level": level, **{f"trader:{t}": min(loyalty, len(v["levels"])) for t, v in progress.c.traders.items()}})
    return Market(progress.c, progress)


# Flea market levels ----------------------------------------------------------

@needs_data
def test_goods_open_on_the_flea_market_level_by_level(catalog, progress):
    item = next(i for i in catalog.items.values() if i["flea"] and i["flea_level"] == 30 and i["avg"] and not i["buy"])
    early = grown(progress, 20)
    assert early.buy(item["id"], True) is None and early.sell(item["id"], True)["to"] != "flea"
    assert early.quote(item["id"], True)["level"] == 30
    later = grown(progress, 30)
    assert later.buy(item["id"], True)["from"] == "flea" and later.quote(item["id"], True)["level"] is None


# Rounds ------------------------------------------------------------------------

def test_chance_to_go_through():
    assert through(20, 0) == 1
    for power in range(1, 120, 3):
        chances = [through(power, k) for k in range(1, 7)]
        assert chances == sorted(chances, reverse=True) and all(0 <= c <= 1 for c in chances)
    for k in range(1, 7):
        chances = [through(power, k) for power in range(0, 120)]
        assert chances == sorted(chances)
        assert through(10 * k - 15, k) == 0 and 0.8 < through(10 * k, k) < 0.95


@needs_data
def test_rounds_know_where_they_come_from(catalog, progress):
    start = Armoury(catalog, Market(catalog, progress)).ammo()
    end = Armoury(catalog, grown(progress, 60)).ammo()
    within = lambda rows: {r["id"] for r in rows if r["now"]}
    assert len(start) == len(end) > 150 and within(start) < within(end)
    assert all(r["now"]["how"] != "flea" for r in start if r["now"])
    for r in end:
        assert not r["now"] or r["now"]["open"]
        assert not r["next"] or not r["next"]["open"]
    pack = next(r for r in end if r["now"] and r["now"]["how"] == "flea")
    assert pack["now"]["pack"] > 1 and pack["now"]["price"] < 20_000


def test_every_seller_is_named_once_at_their_best_price():
    way = lambda how, by, level, price, open_, task=None: {"how": how, "from": by, "level": level, "task": task, "open": open_, "price": price}
    found = sellers([way("buy", "a", 2, 90, False), way("flea", None, 25, 40, False), way("buy", "b", 1, 80, True), way("buy", "b", 1, 70, True), way("craft", "c", 1, None, True), way("buy", "a", 2, 95, False, "q")])
    assert [(w["from"], w["price"], w["open"]) for w in found] == [("b", 70, True), ("c", None, True), ("a", 90, False), ("a", 95, False), (None, 40, False)]


@needs_data
def test_rounds_list_everyone_who_has_them(catalog, progress):
    for r in Armoury(catalog, grown(progress, 20, 2)).ammo():
        assert bool(r["ways"]) == bool(r["now"] or r["next"])
        assert not r["now"] or r["ways"][0] == r["now"]
        assert [w["open"] for w in r["ways"]] == sorted((w["open"] for w in r["ways"]), reverse=True)


# Bosses -------------------------------------------------------------------------

@needs_data
def test_bosses_wear_what_the_game_says(catalog, progress):
    armoury = Armoury(catalog, grown(progress, 60))
    people = {b["name"]: b for b in armoury.all()["bosses"]}
    killa, reshala = people["Killa"], people["Reshala"]
    assert killa["total"] == sum(killa["health"].values()) and len(killa["health"]) == 7
    assert killa["wall"] == 5 and killa["cover"] == 6 and reshala["wall"] == 0
    assert "Reshala Guard" in {g["name"] for g in reshala["guards"]}
    for b in people.values():
        assert b["places"] and all(p["map"] in catalog.maps and 0 < p["chance"] <= 1 for p in b["places"])
        assert all(0 < share <= 1 for field in ("chest", "weapons", "rounds", "carries") for _, share in b[field])
        assert not b["total"] or b["weapons"]


@needs_data
def test_what_to_bring(catalog, progress):
    armoury = Armoury(catalog, grown(progress, 60))
    data = armoury.all()
    rounds = {r["id"]: r for r in data["ammo"]}
    for b in data["bosses"]:
        for name in ("now", "next"):
            rows = b["bring"][name]
            assert len({rounds[r["id"]]["caliber"] for r in rows}) == len(rows)
            assert [r["hits"] / r["chance"] for r in rows] == pytest.approx(sorted(r["hits"] / r["chance"] for r in rows), abs=0.1)
            for r in rows:
                shot = rounds[r["id"]]
                assert shot[name] and r["hits"] * shot["damage"] * shot["pellets"] >= b["health"]["Chest"]
        assert all(not rounds[r["id"]]["now"] for r in b["bring"]["next"])


# Gunsmith -----------------------------------------------------------------------

@needs_data
def test_sums_match_the_versions_the_game_ships(catalog):
    raw = catalog.raw["items"]["items"]
    right = wrong = 0
    for item in raw.values():
        base = props(item).get("baseItem")
        if kind(item) != "Preset" or base not in raw or kind(raw[base]) != "Weapon" or any(c["item"] not in raw for c in item["containsItems"]):
            continue
        parts = [c["item"] for c in item["containsItems"] if c["item"] != base for _ in range(int(c["count"]))]
        got, p = measure(raw, base, parts), props(item)
        same = (abs(got["ergonomics"] - p["ergonomics"]) <= 0.6 and abs(got["recoil"] - p["recoilVertical"] - p["recoilHorizontal"]) <= 2
                and abs(got["weight"] - item["weight"]) < 0.02 and (got["width"], got["height"]) == (item["width"], item["height"]))
        right, wrong = right + same, wrong + (not same)
    assert right > 350 and wrong / (right + wrong) < 0.05


def check(bench, order, answer):
    """Puts the weapon together again from the answer alone."""
    raw, weapon = bench.raw, order["weapon"]
    free = {(-1, s["nameId"]): s for s in props(raw[weapon]).get("slots") or []}
    path = []
    for n, part in enumerate(answer["parts"]):
        del path[part["depth"]:]
        slot = free.pop((path[-1] if path else -1, part["slot"]))
        assert part["item"] in slot["filters"]["allowedItems"]
        free |= {(n, s["nameId"]): s for s in props(raw[part["item"]]).get("slots") or []}
        path.append(n)
    assert not [k for k, s in free.items() if s["required"]], "a slot that cannot stay empty is empty"
    used = [p["item"] for p in answer["parts"]]
    for item in (weapon, *used):
        assert not set(raw[item]["conflictingItems"]) & (set(used) - {item})
    assert set(order["all"]) <= set(used)
    for group in order["kinds"]:
        assert any(group in raw[i]["categories"] for i in used)
    for name, (sign, value) in order["wants"].items():
        if name in answer["stats"]:
            assert answer["stats"][name] >= value if sign == ">=" else answer["stats"][name] <= value
    assert answer["stats"] == measure(raw, weapon, used)
    offers = [answer["start"]["offer"], *(p["offer"] for p in answer["parts"] if not p["with"])]
    assert answer["total"] == sum(o["price"] for o in offers if o)
    came = Counter(c["item"] for c in raw[answer["start"]["item"]].get("containsItems") or [])
    assert all(came[p["item"]] for p in answer["parts"] if p["with"])
    assert bool(answer["later"]) == any(not o or not o["open"] for o in offers)


@needs_data
@pytest.mark.parametrize("level,loyalty,now", [(60, 4, True), (12, 1, True), (12, 1, False)])
def test_every_order_has_a_build_that_fits(catalog, progress, level, loyalty, now):
    bench = Bench(catalog, grown(progress, level, loyalty))
    assert len(bench.orders) >= 25
    for order in bench.orders.values():
        answer = bench.build(order["id"], now)
        assert not answer.get("none"), catalog.tasks[order["quest"]]["name"]
        check(bench, order, answer)
        assert set(bench.names(answer)["slots"]) == {p["slot"] for p in answer["parts"]}


@needs_data
def test_a_barter_for_things_nobody_sells_is_not_within_reach(catalog, progress):
    found = {}
    for level, loyalty in ((12, 1), (60, 4)):
        bench = Bench(catalog, grown(progress, level, loyalty))
        deals = {b["id"]: b for b in bench.market.barters(bench.market.flea_open())}
        offers = [o for o in bench.prices(True).values() if o.get("barter")]
        assert not any(o["open"] and any(n.get("found") for n in deals[o["barter"]]["needs"]) for o in offers)
        found[level] = (any(o["find"] for o in offers), any(o["open"] for o in offers))
    assert found[12][0] and found[60][1]


@needs_data
def test_a_build_prefers_what_you_can_buy(catalog, progress):
    bench = Bench(catalog, grown(progress, 60, 1))
    for order in list(bench.orders)[:8]:
        assert len(bench.build(order, True)["later"]) <= len(bench.build(order, False)["later"])
        assert bench.build(order, True)["total"] >= bench.build(order, False)["total"] * 0.99
        assert not callable(bench.ask(order, True)), "the same question is not worked out twice"


def test_the_page_gets_its_answers(site):
    arms, builds = site.get("/api/arms").json(), site.get("/api/builds").json()
    assert arms["ammo"] and set(site.get("/api/boot").json()["bosses"]) <= {b["id"] for b in arms["bosses"]}
    order = builds["orders"][0]
    answer = site.get("/api/build", params={"order": order["id"], "now": 1}).json()
    assert answer["order"] == order["id"] and answer["start"]["item"] in answer["items"]
    assert site.get("/api/build", params={"order": "nope"}).status_code == 400


# Weapons and what they fire -------------------------------------------------------

@needs_data
def test_weapons_fire_what_their_own_list_says(catalog, progress):
    armoury = Armoury(catalog, Market(catalog, progress))
    raw, rounds = armoury.raw, set(armoury.rounds)
    for key, item in catalog.items.items():
        fits = {r for r in props(raw[key]).get("allowedAmmo") or [] if r in rounds} if kind(raw[key]) == "Weapon" else set()
        assert fits == set(armoury.guns[key]["rounds"] if key in armoury.guns else ())
    assert len(armoury.guns) > 150
    named = {g["label"]: g for g in armoury.guns.values()}
    pstm = next(r for r in rounds if catalog.items[r]["name"] == "9x18mm PMM PstM gzh")
    assert pstm in named["PP-9 Klin"]["rounds"] and pstm not in named["PP-91 Kedr"]["rounds"]


@needs_data
def test_rounds_and_weapons_agree(catalog, progress):
    data = Armoury(catalog, Market(catalog, progress)).all()
    listed = [g for c in data["calibers"].values() for g in c["guns"]]
    assert sorted(listed) == sorted(data["guns"]), "every weapon is under one caliber"
    for r in data["ammo"]:
        family = data["calibers"][r["caliber"]]["guns"]
        assert {g for g in family if r["id"] in data["guns"][g]["rounds"]} == set(family) - set(r["refused"])
    for c in data["calibers"].values():
        labels = [data["guns"][g]["label"] for g in c["guns"]]
        assert len(set(labels)) == len(labels), "two weapons with the same label cannot be told apart"
        assert c["guns"] or c["under"]
    assert all(g["photo"] in catalog.items and g["id"] in data["items"] for g in data["guns"].values())


@needs_data
def test_weapons_can_be_reached_from_everywhere(catalog, progress, site):
    data, names = site.get("/api/arms").json(), site.get("/api/boot").json()["guns"]
    assert set(names) == set(data["guns"])
    assert {o["weapon"] for o in site.get("/api/builds").json()["orders"]} <= set(names)
    assert {w for b in data["bosses"] for w, _ in b["weapons"]} <= set(names)
