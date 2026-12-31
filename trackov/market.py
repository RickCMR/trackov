"""Prices: where to sell, and which crafts and barters pay."""

from __future__ import annotations

from collections import defaultdict
from math import log10

from .catalog import Catalog
from .progress import Progress


def flea_fee(base: float, price: float, offer_rate: float = 0.05, ask_rate: float = 0.05) -> int:
    """The flea market's listing fee for one item: it grows fast above the base price."""
    if base <= 0 or price <= 0:
        return 0
    offer, ask = log10(base / price), log10(price / base)
    if price < base:
        offer **= 1.08
    else:
        ask **= 1.08
    return round(base * offer_rate * 4**offer + price * ask_rate * 4**ask)


def hunted(deal: dict) -> bool:
    """Whether a barter or craft takes something nobody sells you, so that you have to find it first."""
    return any(n.get("found") for n in deal["needs"])


def nearest(ways: list[dict]) -> dict:
    """The cheapest way that is open now, and the one to look forward to: a trader's price before anything else."""
    mine = sorted(ways, key=lambda w: w["price"] or 1e9)
    later = sorted((w for w in mine if not w["open"]), key=lambda w: (w["how"] != "buy", w.get("level") or 0, w["price"] or 1e9))
    return {"now": next((w for w in mine if w["open"]), None), "next": later[0] if later else None}


def sellers(ways: list[dict]) -> list[dict]:
    """Everyone who has it, once each at their best price: first what is open now, cheapest first, then what is to come."""
    best: dict = {}
    for w in sorted(ways, key=lambda w: w["price"] or 1e9):
        best.setdefault((w["how"], w.get("from"), w.get("level"), w.get("task")), w)
    return sorted(best.values(), key=lambda w: (not w["open"], not w["open"] and (w["how"] != "buy", w.get("level") or 0), w["price"] or 1e9))


class Market:
    def __init__(self, catalog: Catalog, progress: Progress):
        self.c, self.p = catalog, progress

    def flea_open(self, item: dict | None = None) -> bool:
        return self.p.s.get("profile:level", 1) >= (self.flea_level(item) if item else self.c.flea_level)

    def flea_level(self, item: dict) -> int:
        """The flea market opens at one level, and some kinds of goods in it only later."""
        return max(self.c.flea_level, item["flea_level"])

    def traded(self, item: dict) -> bool:
        """Whether you can trade it there. Before the market opens, whether you could on its first day."""
        return self.flea_level(item) <= max(self.c.flea_level, self.p.s.get("profile:level", 1))

    def flea_price(self, item: dict, selling: bool = False) -> int | None:
        """Cautious on both sides: buy at the day's average, sell at the lower of average and lowest."""
        prices = [p for p in (item["avg"], item["low"]) if p]
        if not item["flea"] or not prices:
            return None
        return min(prices) if selling else prices[0]

    def sell(self, key: str, flea: bool) -> dict:
        item = self.c.items[key]
        offers = [{"to": trader, "net": price} for trader, price in item["sell"] if self.met(trader)]
        price = self.flea_price(item, selling=True)
        if flea and price and self.traded(item):
            offers.append({"to": "flea", "net": price - flea_fee(item["base"], price, *self.c.flea_rates), "price": price})
        return max(offers, key=lambda o: o["net"], default={"to": None, "net": 0})

    def buy(self, key: str, flea: bool) -> dict | None:
        item = self.c.items[key]
        offers = [{"from": o["trader"], "price": o["price"]} for o in item["buy"] if self.ready(o["trader"], o["level"], o["task"], key)]
        price = self.flea_price(item)
        if flea and price and self.traded(item):
            offers.append({"from": "flea", "price": price})
        return min(offers, key=lambda o: o["price"], default=None)

    def met(self, trader: str) -> bool:
        return trader in self.c.traders and self.p.loyalty(trader) > 0

    def unlocked(self, task: str | None, item: str) -> bool:
        """Whether the quest that holds something back let go of it: when finished, or for some things when accepted."""
        if not task or self.p.s.get(f"quest:{task}") == "done":
            return True
        return task in self.c.tasks and item in self.c.tasks[task]["starts"] and self.p.quests()[task]["status"] == "open"

    def ready(self, trader: str, level: int, task: str | None, item: str) -> bool:
        """Whether a trader's offer is open to you."""
        return self.met(trader) and self.p.loyalty(trader) >= level and self.unlocked(task, item)

    def ways(self, keys, inside: dict | None = None) -> dict:
        """Every way to get each of these things, with what one costs. `inside` says what else counts
        as one of them, as {key: (thing, how many, what to note)}: a pack of rounds, armour with its plates."""
        inside, wanted, out = inside or {}, set(keys), defaultdict(list)
        flea_open = self.flea_open()

        def add(key: str, count: float, **way) -> None:
            if key in inside:
                key, more, note = inside[key]
                count, way = count * more, {**way, **note}
            if key in wanted:
                out[key].append({**way, "price": round(way["price"] / count, 1) if way["price"] else None})

        for key in (*wanted, *inside):
            item = self.c.items[key]
            for o in item["buy"]:
                if o["trader"] in self.c.traders:
                    add(key, 1, how="buy", **{"from": o["trader"]}, level=o["level"], task=o["task"], open=self.ready(o["trader"], o["level"], o["task"], key), price=o["price"])
            price = self.flea_price(item)
            if price:
                add(key, 1, how="flea", open=self.flea_open(item), level=self.flea_level(item), price=price)
        for b in self.barters(flea_open):
            add(b["makes"], b["count"], how="barter", **{"from": b["trader"]}, level=b["level"], task=b["task"], open=b["open"], find=hunted(b), price=b["cost"] if b["known"] else None)
        for c in self.crafts(flea_open):
            add(c["makes"], c["count"], how="craft", **{"from": c["station"]}, level=c["level"], task=c["task"], open=c["open"], find=hunted(c), price=c["cost"] if c["known"] else None)
        return out

    def _inputs(self, needs: list, flea: bool) -> tuple[list, int, bool]:
        rows, total, known = [], 0, True
        for need in needs:
            if need["item"] not in self.c.items:
                known = False
                continue
            tool = bool((need.get("attributes") or {}).get("tool"))
            price = self.buy(need["item"], flea)
            rows.append({"item": need["item"], "count": need["count"], "tool": tool, "price": price and price["price"]})
            if tool:
                continue
            if not price:
                # Nobody sells it to you, so it costs what you would get for the one you found.
                worth = self.sell(need["item"], flea)["net"]
                rows[-1].update(price=worth or None, found=True)
                price = {"price": worth} if worth else None
            if price:
                total += price["price"] * need["count"]
            else:
                known = False
        return rows, round(total), known

    def crafts(self, flea: bool) -> list[dict]:
        out = []
        for craft in self.c.raw["crafts"]:
            product = craft["productItem"]
            if product["item"] not in self.c.items or craft["station"] not in self.c.hideout or craft["duration"] <= 0:
                continue
            rows, cost, known = self._inputs(craft["requiredItems"], flea)
            sale = self.sell(product["item"], flea)
            income = sale["net"] * product["count"]
            task = craft.get("taskUnlock")
            out.append({
                "id": craft["id"], "station": craft["station"], "level": craft["level"], "task": task,
                "open": self.p.station(craft["station"]) >= craft["level"] and self.unlocked(task, product["item"]),
                "seconds": craft["duration"], "makes": product["item"], "count": product["count"],
                "needs": rows, "cost": cost, "known": known, "sell": sale["to"], "income": income,
                "profit": income - cost, "hourly": round((income - cost) / (craft["duration"] / 3600)),
            })
        return sorted(out, key=lambda c: (not c["known"], -c["hourly"]))

    def barters(self, flea: bool) -> list[dict]:
        out = []
        for barter in self.c.raw["barters"]:
            offer = barter["offeredItem"]
            if offer["item"] not in self.c.items or barter["trader"] not in self.c.traders:
                continue
            rows, cost, known = self._inputs(barter["requiredItems"], flea)
            sale = self.sell(offer["item"], flea)
            income = sale["net"] * offer["count"]
            task = barter.get("taskUnlock")
            out.append({
                "id": barter["id"], "trader": barter["trader"], "level": barter["minTraderLevel"], "task": task,
                "open": self.ready(barter["trader"], barter["minTraderLevel"], task, offer["item"]),
                "limit": barter.get("buyLimit"), "makes": offer["item"], "count": offer["count"],
                "needs": rows, "cost": cost, "known": known, "sell": sale["to"], "income": income, "profit": income - cost,
            })
        return sorted(out, key=lambda b: (not b["known"], -b["profit"]))

    def search(self, text: str, flea: bool, limit: int = 40) -> list[dict]:
        words = text.lower().split()
        if not words:
            return []
        hits = []
        for item in self.c.items.values():
            if "preset" in item["types"]:
                continue
            name, short = item["name"].lower(), item["short"].lower()
            if all(w in name or w in short for w in words):
                rank = (short != text.lower(), not name.startswith(words[0]), len(name))
                hits.append((rank, item["id"]))
        hits.sort()
        return [self.quote(key, flea) for _, key in hits[:limit]]

    def quote(self, key: str, flea: bool) -> dict:
        item = self.c.items[key]
        return {
            "id": key, "flea": self.flea_price(item), "banned": not item["flea"], "low": item["low"], "level": None if self.traded(item) else self.flea_level(item),
            "sell": self.sell(key, flea), "buy": self.buy(key, flea),
            "traders": sorted(({"to": t, "net": p} for t, p in item["sell"] if self.met(t)), key=lambda o: -o["net"])[:3],
        }
