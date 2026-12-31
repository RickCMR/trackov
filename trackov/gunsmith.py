"""Gunsmith orders: the cheapest way to turn a weapon you can buy into the one a quest asks for.

A weapon is a tree of parts, and every part may bring more slots. Choosing them is a small
integer programme: one yes or no per part, the limits of the order as linear sums (each part adds
its ergonomics, its share of recoil and its weight), and the money to spend as what to minimise.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict

import numpy as np

from .catalog import Catalog, kind, props
from .market import Market, hunted

PENALTY = 400_000  # a part out of reach is used only if nothing else will do
TOUCH = 40         # taking off a part that came with the weapon is work, so it costs a little
PLAIN = {"55818b164bdc2ddc698b456c": "tactical device"}
SIDES = ("left", "right", "up", "down")
SECONDS = 15


class NoBuild(Exception):
    """No choice of parts meets the order."""


class Bench:
    def __init__(self, catalog: Catalog, market: Market):
        self.c, self.market = catalog, market
        self.raw = catalog.raw["items"]["items"]
        self.found: dict = {}
        # Players list weapons plain or as they come; the other versions hardly ever show up on the flea market.
        self.rare = {p for i in catalog.items if kind(self.raw[i]) == "Weapon" for p in props(self.raw[i]).get("presets") or [] if p != props(self.raw[i]).get("defaultPreset")}
        self.orders = {
            o["id"]: {"id": o["id"], "quest": key, "weapon": o["item"], "all": o["containsAll"], "kinds": o["containsCategory"],
                      "wants": {name: (w["compareMethod"], w["value"]) for name, w in o["buildAttributes"].items()
                                if w["value"] or w["compareMethod"] != ">="}}
            for key, t in catalog.raw["tasks"]["tasks"].items() for o in t["objectives"]
            if o["type"] == "buildWeapon" and o["item"] in self.raw
        }

    # What things cost -------------------------------------------------------

    def prices(self, now: bool) -> dict:
        """The cheapest offer for each item: {price, from, open, level, task, barter}."""
        best: dict = {}
        done = self.market.p.s.get

        def offer(key: str, **o) -> None:
            old = best.get(key)
            if not old or (now and o["open"], -o["price"]) > (now and old["open"], -old["price"]):
                best[key] = o

        for key, item in self.c.items.items():
            for o in item["buy"]:
                if o["trader"] in self.c.traders:
                    ready = self.market.p.loyalty(o["trader"]) >= o["level"] and (not o["task"] or done(f"quest:{o['task']}") == "done")
                    offer(key, price=o["price"], **{"from": o["trader"]}, open=ready, level=o["level"], task=o["task"])
            price = self.market.flea_price(item)
            if price and key not in self.rare:
                offer(key, price=price, **{"from": "flea"}, open=self.market.flea_open(item), level=self.market.flea_level(item))
        # What a barter takes is worth the same either way; whether you can buy it today is another question.
        find = {b["id"] for b in self.market.barters(self.market.flea_open()) if hunted(b)}
        for b in self.market.barters(True):
            if b["known"] and b["cost"] > 0:
                offer(b["makes"], price=round(b["cost"] / b["count"]), **{"from": b["trader"]}, open=b["open"] and b["id"] not in find,
                      level=b["level"], task=b["task"], barter=b["id"], find=b["open"] and b["id"] in find)
        return best

    # The choice ---------------------------------------------------------------

    def list(self) -> list[dict]:
        kinds, en = self.c.raw["items"]["itemCategories"], self.c.raw["items_en"]
        return [{**o, "kinds": [PLAIN.get(k) or en.get(kinds[k]["name"], kinds[k]["normalizedName"]) for k in o["kinds"]]} for o in self.orders.values()]

    def ask(self, order: str, now: bool):
        """The answer if it is known, or the work to do for it: that takes a while and needs nothing else."""
        prices = self.prices(now)
        job = self.orders[order]
        mark = hash((order, now, tuple(sorted((k, o["price"], o["open"]) for k, o in prices.items() if k in self.reach(job["weapon"])))))
        if self.found.get((order, now), (None,))[0] == mark:
            return self.found[order, now][1]
        puzzle = Puzzle(self, job, prices, now)

        def work() -> dict:
            try:
                answer = puzzle.solve()
            except NoBuild:
                answer = {"order": order, "none": True}
            self.found[order, now] = (mark, answer)
            return answer
        return work

    def build(self, order: str, now: bool) -> dict:
        answer = self.ask(order, now)
        return answer() if callable(answer) else answer

    def names(self, answer: dict) -> dict:
        """Slots as the game calls them, and the items to show."""
        en = self.c.raw["items_en"]
        used = {r["item"] for r in answer.get("parts", [])} | set(answer.get("off", [])) | ({answer["start"]["item"]} if "start" in answer else set())
        slots = {r["slot"]: en.get(r["slot"].upper()) or re.sub(r"_?\d+$", "", r["slot"].removeprefix("mod_")).replace("_", " ").capitalize() for r in answer.get("parts", [])}
        return {"slots": slots, "items": {i: {k: self.c.items[i][k] for k in ("id", "name", "short", "w", "h")} for i in used if i in self.c.items}}

    def reach(self, weapon: str) -> set:
        """Everything that can end up on a weapon, itself and its ready-made versions included."""
        if ("reach", weapon) not in self.found:
            seen, todo = {weapon}, [weapon]
            while todo:
                for slot in props(self.raw[todo.pop()]).get("slots") or []:
                    fresh = {i for i in self.allowed(slot) if i not in seen}
                    seen |= fresh
                    todo += fresh
            self.found["reach", weapon] = seen | {p for p in props(self.raw[weapon]).get("presets") or [] if p in self.raw}
        return self.found["reach", weapon]

    def allowed(self, slot: dict) -> list:
        return [i for i in slot["filters"]["allowedItems"] if i in self.raw and kind(self.raw[i]) != "Preset"]


class Puzzle:
    def __init__(self, bench: Bench, job: dict, prices: dict, now: bool):
        self.b, self.job, self.prices, self.now = bench, job, prices, now
        self.raw, self.weapon = bench.raw, job["weapon"]
        gun = props(self.raw[self.weapon])
        # Ready-made weapons, and the bare one, with what comes on each.
        self.starts = [(p, Counter({c["item"]: int(c["count"]) for c in self.raw[p]["containsItems"] if c["item"] != self.weapon}))
                       for p in gun["presets"] if p in prices and p in self.raw]
        if self.weapon in prices or not self.starts:
            self.starts.append((self.weapon, Counter()))
        came = set().union(*(c for _, c in self.starts))
        must = set(job["all"])
        self.parts = [i for i in bench.reach(self.weapon) if i != self.weapon and kind(self.raw[i]) != "Preset"
                      and (i in prices or i in came or i in must) and (i in must or not self.raw[i]["conflictingSlotIds"])]
        if "magazineCapacity" in job["wants"]:
            sign, rounds = job["wants"]["magazineCapacity"]
            fits = lambda n: n >= rounds if sign == ">=" else n <= rounds
            self.parts = [i for i in self.parts if kind(self.raw[i]) != "Magazine" or fits(props(self.raw[i])["capacity"])]
        self.at = {i: n for n, i in enumerate(self.parts)}

    def solve(self) -> dict:
        from scipy.optimize import Bounds, LinearConstraint, milp
        from scipy.sparse import csr_array

        parts, at, raw, job, wants = self.parts, self.at, self.raw, self.job, self.job["wants"]
        gun, n = props(raw[self.weapon]), len(parts)
        if any(i not in at for i in job["all"]):
            raise NoBuild
        # Slots that take the same parts are alike: only how many there are matters.
        slots, alike = defaultdict(Counter), {}
        for i in (self.weapon, *parts):
            for slot in props(raw[i]).get("slots") or []:
                inside = tuple(sorted(at[x] for x in self.b.allowed(slot) if x in at))
                if inside or slot["required"]:
                    slots[inside, slot["required"]][i] += 1
        places = [(sort, c) for sort in slots for c in sort[0]]
        # Columns: part used, part bought, part taken off, start chosen, part in a sort of slot, size steps.
        buy, off, pick, put = n, 2 * n, 3 * n, 3 * n + len(self.starts)
        steps = [(side, k) for side in SIDES for k in range(1, 1 + max([s for i in parts for d, s in self.growth(i, False) if d == side], default=0))]
        grow = put + len(places)
        width = grow + len(steps)
        rows, cols, vals, lows, highs = [], [], [], [], []

        def rule(terms, low=-np.inf, high=np.inf) -> None:
            for col, val in terms:
                rows.append(len(lows)); cols.append(col); vals.append(val)
            lows.append(low); highs.append(high)

        cost, top = np.zeros(width), np.ones(width)
        for i, x in at.items():
            offer = self.prices.get(i)
            cost[buy + x] = self.cost(offer)
            if not offer and i not in job["all"]:
                top[buy + x] = 0
            cost[off + x] = TOUCH
            came = [(pick + s, 1) for s, (_, with_) in enumerate(self.starts) if i in with_]
            rule([(x, 1), (buy + x, -1), *((c, -1) for c, _ in came)], high=0)        # used: bought, or it came with it
            if came:
                rule([*came, (x, -1), (off + x, -1)], high=0)                         # it came with it and is not used
        for s, (item, _) in enumerate(self.starts):
            cost[pick + s] = self.cost(self.prices.get(item))
        rule([(pick + s, 1) for s in range(len(self.starts))], 1, 1)
        by_sort, by_part = defaultdict(list), defaultdict(list)
        for p, (sort, c) in enumerate(places):
            by_sort[sort].append(put + p); by_part[c].append(put + p)
        for sort, owners in slots.items():
            own = owners[self.weapon]
            terms = [(p, 1) for p in by_sort[sort]] + [(at[i], -k) for i, k in owners.items() if i != self.weapon]
            rule(terms, own if sort[1] else -np.inf, own)
        for x in range(n):
            rule([(p, 1) for p in by_part[x]] + [(x, -1)], 0, 0)
        for i in job["all"]:
            rule([(at[i], 1)], 1, 1)
        for group in job["kinds"]:
            rule([(x, 1) for i, x in at.items() if group in raw[i]["categories"]], low=1)
        for i in (self.weapon, *parts):
            foes = {at[f] for f in raw[i]["conflictingItems"] if f in at and f != i}
            foes |= {x for f, x in at.items() if f != i and set(raw[i]["conflictingCategories"]) & set(raw[f]["categories"])} if raw[i]["conflictingCategories"] else set()
            if i == self.weapon:
                for f in foes:
                    top[f] = 0
            elif foes:
                rule([(f, 1) for f in foes] + [(at[i], len(foes))], high=len(foes))

        # The limits of the order.
        each = lambda field: [(x, props(raw[i]).get(field) or 0) for i, x in at.items() if props(raw[i]).get(field)]
        for name, (sign, value) in wants.items():
            low, high = (value, np.inf) if sign == ">=" else (-np.inf, value)
            if name == "ergonomics":
                rule(each("ergonomics"), low - gun["ergonomics"], high - gun["ergonomics"])
            elif name == "recoil":
                kick = gun["recoilVertical"] + gun["recoilHorizontal"]
                rule([(x, v * kick) for x, v in each("recoilModifier")], low - kick, high - kick - 1)  # the game rounds both halves
            elif name == "weight":
                own = raw[self.weapon]["weight"]
                rule([(x, raw[i]["weight"]) for i, x in at.items()], low - own, high - own - 0.005)
            elif name == "magazineCapacity":  # those that do not fit were left out
                rule([(x, 1) for i, x in at.items() if kind(raw[i]) == "Magazine"], low=1)
            elif name == "effectiveDistance" and value > gun["sightingRange"]:
                rule([(x, 1) for i, x in at.items() if (props(raw[i]).get("sightingRange") or 0) >= value], low=1)
            elif name in ("width", "height"):
                pair = SIDES[:2] if name == "width" else SIDES[2:]
                own = raw[self.weapon][name]
                terms = [(grow + s, 1) for s, (side, _) in enumerate(steps) if side in pair]
                terms += [(x, k) for i, x in at.items() for side, k in self.growth(i, True) if side in pair]
                rule(terms, low - own, high - own)
        if {"width", "height"} & set(wants):
            for s, (side, k) in enumerate(steps):
                far = [x for i, x in at.items() if any(d == side and size >= k for d, size in self.growth(i, False))]
                rule([(grow + s, 1), *((x, -1) for x in far)], high=0)
                rule([(x, 1) for x in far] + [(grow + s, -len(far))], high=0)

        for _ in range(12):
            table = csr_array((vals, (rows, cols)), shape=(len(lows), width))
            answer = milp(cost / 1000, integrality=np.ones(width), bounds=Bounds(np.zeros(width), top), constraints=LinearConstraint(table, lows, highs),
                          options={"time_limit": SECONDS, "mip_rel_gap": 0.002})
            if answer.x is None:
                raise NoBuild
            chosen = np.round(answer.x).astype(bool)
            used = {parts[x] for x in np.flatnonzero(chosen[:n])}
            tree, lost = self.assemble({sort: [parts[places[p - put][1]] for p in ps if chosen[p]] for sort, ps in by_sort.items()})
            if not lost:
                break
            # Parts holding each other in the air: one of them must hang from something outside the ring.
            holders = [at[i] for i in self.parts if i not in lost and any(set(self.b.allowed(s)) & lost for s in props(raw[i]).get("slots") or [])]
            for i in lost:
                rule([(at[i], 1), *((h, -1) for h in holders)], high=0)
        else:
            raise NoBuild
        start = next(s for s in range(len(self.starts)) if chosen[pick + s])
        return self.report(used, tree, start, float(answer.mip_gap or 0))

    def cost(self, offer: dict | None) -> float:
        if not offer:
            return 3 * PENALTY
        return offer["price"] + (PENALTY if self.now and not offer["open"] else 0)

    def growth(self, item: str, forced: bool) -> list:
        p = props(self.raw[item])
        return list((p.get("increaseSize") or {}).items()) if bool(p.get("increaseSizeForced")) == forced else []

    def assemble(self, chosen: dict) -> tuple[list, set]:
        """Hangs the chosen parts from the weapon: [part, slot, depth], and those left in the air."""
        left = {sort: list(items) for sort, items in chosen.items()}
        out = []

        def hang(item: str, depth: int) -> None:
            for slot in props(self.raw[item]).get("slots") or []:
                sort = (tuple(sorted(self.at[x] for x in self.b.allowed(slot) if x in self.at)), slot["required"])
                if left.get(sort):
                    part = left[sort].pop()
                    out.append((part, slot["nameId"], depth))
                    hang(part, depth + 1)

        hang(self.weapon, 0)
        return out, {i for items in left.values() for i in items}

    def report(self, used: set, tree: list, start: int, gap: float) -> dict:
        item, came = self.starts[start]
        base = self.prices.get(item)
        rows, total, later = [], base["price"] if base else 0, []
        for part, slot, depth in tree:
            offer = None if part in came else self.prices.get(part)
            rows.append({"item": part, "slot": slot, "depth": depth, "with": part in came, "offer": offer})
            total += offer["price"] if offer else 0
        for part, offer, comes in [(item, base, False), *((r["item"], r["offer"], r["with"]) for r in rows)]:
            if not comes and (not offer or not offer["open"]):
                later.append(part)
        return {
            "order": self.job["id"], "start": {"item": item, "offer": base, "bare": item == self.weapon}, "parts": rows,
            "off": sorted(i for i in came if i not in used), "total": round(total), "later": later,
            "stats": self.stats(used), "sure": gap < 0.02,
        }

    def stats(self, used) -> dict:
        return measure(self.raw, self.weapon, used)


def measure(raw: dict, weapon: str, used) -> dict:
    """What the game shows for a weapon with these parts."""
    gun, used = props(raw[weapon]), list(used)
    total = lambda field: sum(props(raw[i]).get(field) or 0 for i in used)
    size = {}
    for side in SIDES:
        grown = [(props(raw[i]).get("increaseSize", {}).get(side, 0), props(raw[i]).get("increaseSizeForced")) for i in used if props(raw[i]).get("increaseSize")]
        size[side] = max([k for k, forced in grown if not forced], default=0) + sum(k for k, forced in grown if forced)
    kick = 1 + total("recoilModifier")
    return {
        "ergonomics": round(gun["ergonomics"] + total("ergonomics"), 1),
        "recoil": round(gun["recoilVertical"] * kick) + round(gun["recoilHorizontal"] * kick),
        "weight": round(raw[weapon]["weight"] + sum(raw[i]["weight"] for i in used), 3),
        "width": raw[weapon]["width"] + size["left"] + size["right"], "height": raw[weapon]["height"] + size["up"] + size["down"],
        "magazineCapacity": max([props(raw[i])["capacity"] for i in used if kind(raw[i]) == "Magazine"], default=0),
        "effectiveDistance": max([gun["sightingRange"], *(props(raw[i]).get("sightingRange") or 0 for i in used)]),
    }
