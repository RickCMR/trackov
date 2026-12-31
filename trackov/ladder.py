"""The way up with each trader: what the next loyalty level takes, which quests pay the reputation, and what it opens."""

from __future__ import annotations

from collections import defaultdict
from functools import cached_property

from .catalog import Catalog, kind, props
from .market import Market
from .progress import Progress

OVER = ("done", "failed", "other")
SHELVES = (  # what a trader sells, in the order it is shown
    ("rounds", "Ammo", {"Ammo"}), ("weapons", "Weapons", {"Weapon"}),
    ("gear", "Armor and gear", {"Armor", "ChestRig", "Helmet", "ArmorAttachment", "Backpack", "Headphone", "Glasses", "NightVision"}),
    ("parts", "Weapon parts", {"WeaponMod", "Scope", "Magazine", "Barrel"}),
    ("supplies", "Medicine and food", {"MedKit", "MedicalItem", "Stim", "Painkiller", "SurgicalKit", "FoodDrink"}),
    ("other", "Everything else", set()),
)


class Ladder:
    def __init__(self, catalog: Catalog, progress: Progress, market: Market):
        self.c, self.p, self.market = catalog, progress, market
        self.raw = catalog.raw["items"]["items"]
        # Fence goes by what you do as a scav, and the rest have a single level.
        self.fence = next(k for k, t in catalog.raw["traders"].items() if t["normalizedName"] == "fence")
        self.steps = {
            key: [{"level": s["level"], "player": s["requiredPlayerLevel"], "standing": s["requiredReputation"]} for s in t["levels"]]
            for key, t in catalog.raw["traders"].items() if len(t["levels"]) > 1 and t["normalizedName"] != "fence"
        }

    # Quests -------------------------------------------------------------------

    @cached_property
    def before(self) -> dict:
        """For each quest, all the ones that have to be finished first."""
        out: dict = {}

        def visit(key: str) -> frozenset:
            if key not in out:
                out[key] = frozenset()
                direct = [n["task"] for n in self.c.tasks[key]["after"] if "complete" in n["status"]]
                out[key] = frozenset(direct).union(*(visit(k) for k in direct))
            return out[key]

        for key in self.c.tasks:
            visit(key)
        return out

    @cached_property
    def asks(self) -> dict:
        """For each quest, the loyalty with each trader that it takes to get there."""
        out = {}
        for key in self.c.tasks:
            need: dict = defaultdict(int)
            for k in (key, *self.before[key]):
                t = self.c.tasks[k]
                for n in t["loyalty"]:
                    need[n["trader"]] = max(need[n["trader"]], n["level"])
                for g in t["gates"]:
                    need[t["trader"]] = max(need[t["trader"]], g["stage"])
            out[key] = dict(need)
        return out

    def path(self, trader: str, step: int, quests: dict) -> dict:
        """The quests that bring the reputation for a level, nearest first, with what you would have after each."""
        goal, total = self.steps[trader][step - 1]["standing"], self.p.standing(trader)
        rows, taken = [], set()
        pays = {q: sum(n for t, n in task["rewards"]["standing"] if t == trader) for q, task in self.c.tasks.items()}
        gone = self.p.gone(quests)
        order = sorted((q for q, n in pays.items() if n > 0 and q not in gone and quests[q]["status"] not in OVER and self.asks[q].get(trader, 0) < step),
                       key=lambda q: (quests[q]["status"] != "open", self.c.tasks[q]["opens_at"], len(self.before[q])))
        for q in order:
            if total >= goal - 1e-9:
                break
            # Some quests shut the door on others: only one of them can count.
            if any(q in self.c.tasks[k]["fails"] or k in self.c.tasks[q]["fails"] for k in taken):
                continue
            taken.add(q)
            total = round(total + pays[q], 3)
            rows.append({"quest": q, "gain": pays[q], "total": total, "waits": len([k for k in self.before[q] if quests[k]["status"] not in OVER and k not in taken])})
        return {"rows": rows, "reached": total >= goal - 1e-9, "ends": total}

    # Goods --------------------------------------------------------------------

    def shelf(self, key: str) -> str:
        raw = self.raw[key]
        what = kind(self.raw.get(props(raw).get("baseItem")) or raw) if kind(raw) == "Preset" else kind(raw)
        if "ammoBox" in raw["types"]:
            what = "Ammo"
        return next((name for name, _, kinds in SHELVES if what in kinds), "other")

    def _goods(self) -> dict:
        """What each trader has at each level, and whether you can already get it somewhere."""
        flea = self.market.flea_open()
        barters = self.market.barters(flea)
        have = {i for i, item in self.c.items.items() if self.market.buy(i, flea)} | {b["makes"] for b in barters if b["open"]}
        out: dict = defaultdict(dict)
        for b in barters:
            out[b["trader"], b["level"]].setdefault(b["makes"], {"id": b["makes"], "how": "barter", "price": b["cost"] if b["known"] else None, "task": b["task"]})
        for key, item in self.c.items.items():
            for o in item["buy"]:
                out[o["trader"], o["level"]][key] = {"id": key, "how": "buy", "price": o["price"], "task": o["task"]}
        shelves: dict = {}
        for spot, goods in out.items():
            rows: dict = defaultdict(list)
            for key, row in goods.items():
                rows[self.shelf(key)].append({**row, "new": key not in have})
            worth = lambda r: (not r["new"], -(props(self.raw[r["id"]]).get("penetrationPower") or 0), -self.c.items[r["id"]]["base"])
            shelves[spot] = [{"id": name, "title": title, "rows": sorted(rows[name], key=worth)} for name, title, _ in SHELVES if rows[name]]
        return shelves

    def karma(self) -> dict:
        """Fence is a line of its own: it runs both ways from zero, and some quests wait along it."""
        tasks = self.c.tasks
        return {
            "id": self.fence, "standing": self.p.standing(self.fence), "told": self.p.s.get(f"standing:{self.fence}") is not None,
            "quests": sorted(({"quest": q, **k} for q, t in tasks.items() for k in t["karma"]), key=lambda k: (k["value"], tasks[k["quest"]]["name"])),
            "bands": [{
                "from": b["minimumReputation"], "cooldown": b["scavCooldownModifier"], "price": b["priceModifier"], "extract": b["extractPriceModifier"],
                "exits": b["availableScavExtracts"], "bosses": b["hostileBosses"], "scavs": b["hostileScavs"], "btr": b["btrEnabled"],
            } for b in sorted(self.c.raw["traders"][self.fence]["reputationLevels"], key=lambda b: b["minimumReputation"])],
        }

    def all(self) -> dict:
        quests, goods, level = self.p.quests(), self._goods(), self.p.s.get("profile:level", 1)
        out, used = [], set()
        for key, steps in self.steps.items():
            now, standing = self.p.loyalty(key), self.p.standing(key)
            rows = []
            for s in steps:
                n = s["level"]
                shelves = goods.get((key, n), [])
                used |= {r["id"] for g in shelves for r in g["rows"]}
                rows.append({
                    **s, "goods": shelves, "met": level >= s["player"] and standing >= s["standing"] - 1e-9,
                    "path": self.path(key, n, quests) if n > now else None,
                    "quests": [q for q, t in self.c.tasks.items() if quests[q]["status"] not in OVER and any(x["trader"] == key and x["level"] == n for x in t["loyalty"])],
                    "stations": [[h["id"], step["level"]] for h in self.c.hideout.values() for step in h["levels"]
                                 if step["level"] > self.p.station(h["id"]) and any(x["trader"] == key and x["level"] == n for x in step["loyalty"])],
                })
            out.append({"id": key, "now": now, "standing": standing, "told": self.p.s.get(f"standing:{key}") is not None, "steps": rows})
        return {"traders": out, "fence": self.karma(), "items": {i: {k: self.c.items[i][k] for k in ("id", "name", "short", "w", "h")} for i in used}}
