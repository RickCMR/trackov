"""Everything about one thing: who needs it, what it is worth, how to get it and where it turns up."""

from __future__ import annotations

from collections import defaultdict

from .arms import Armoury
from .atlas import Atlas
from .catalog import MONEY, Catalog, kind, props
from .gear import Wardrobe
from .market import Market, hunted
from .progress import Progress, wanted

OVER = ("done", "failed", "other")
LIKELY = 4  # a container counts as a place to look if it holds the thing at least a quarter as often as the best one


def flat(some) -> list:
    """The ids in a list of lists, some of which come with a name."""
    if isinstance(some, list):
        return [x for part in some for x in flat(part)]
    return [some["id"] if isinstance(some, dict) else some]


class Lookup:
    def __init__(self, catalog: Catalog, progress: Progress, market: Market, atlas: Atlas, armoury: Armoury, wardrobe: Wardrobe):
        self.c, self.p, self.market, self.atlas, self.armoury, self.wardrobe = catalog, progress, market, atlas, armoury, wardrobe
        self.raw = catalog.raw["items"]["items"]
        self.sets = {}  # a thing as it is sold whole, and the bare thing inside
        for key in catalog.items:
            base = props(self.raw[key]).get("baseItem") if kind(self.raw[key]) == "Preset" else None
            if base in catalog.items and props(self.raw[base]).get("defaultPreset", key) == key:
                self.sets[key] = base
        # What an objective wants in your hands or on you while you do it.
        self.tools = {o["id"]: set(flat([o.get(k) or [] for k in ("usingWeapon", "wearing", "usingWeaponMods")]))
                      for t in catalog.raw["tasks"]["tasks"].values() for o in t["objectives"] if o["type"] == "shoot" and (o.get("usingWeapon") or o.get("wearing") or o.get("usingWeaponMods"))}
        self.asks = self._asks()

    def item(self, key: str) -> dict:
        item, flea = self.c.items[key], self.market.flea_open()
        quests = self.p.quests()
        ways = self.market.ways([key], self._inside(key))[key]
        uses = self._uses(key, flea)
        used = {key, *(u["makes"] for u in uses)}
        return {
            **{k: item[k] for k in ("id", "name", "short", "w", "h", "uses")},
            "weight": self.raw[key].get("weight"), "money": key in MONEY,
            "quote": self.market.quote(key, flea), "beats": self._beats(key, flea),
            "needs": self._needs(key, quests), "asked": self.asked(key, quests), "fits": self.c.slots.get(key),
            "rewards": [q for q, t in self.c.tasks.items() if quests[q]["status"] not in OVER and any(i == key for i, _ in t["rewards"]["items"])],
            "ways": sorted(ways, key=lambda w: (not w["open"], w["price"] or 1e9)), "uses": uses,
            **self._places(key), "page": self._page(key),
            "items": {i: {k: self.c.items[i][k] for k in ("id", "name", "short", "w", "h")} for i in used},
        }

    def _inside(self, key: str) -> dict:
        packs = {k: (r, n, {"pack": n}) for k, (r, n) in self.armoury.packs.items() if r == key}
        return packs | {k: (b, 1, {"whole": True}) for k, b in self.sets.items() if b == key}

    def _needs(self, key: str, quests: dict) -> list[dict]:
        return self._needs_of([key], quests)[key]

    def _needs_of(self, keys: list[str], quests: dict) -> dict[str, list[dict]]:
        rows = [({*r["items"]}, {k: r[k] for k in ("key", "fir", "need", "have", "extra", "when", "of", "for")}) for r in self.p.needs(quests, self.p.stations())["rows"]]
        return {key: [r for items, r in rows if key in items] for key in keys}

    def keep(self, keys: list[str]) -> dict[str, dict]:
        """For each thing, who still wants it: the short version of its card, for lists."""
        quests = self.p.quests()
        return {key: {"needs": rows, "asked": self.asked(key, quests)[:3]} for key, rows in self._needs_of(keys, quests).items()}

    def _asks(self) -> dict[str, list[dict]]:
        """Quests that want a thing used, worn or carried, or that need it as a key, without taking it away."""
        out: dict = defaultdict(list)
        for quest, t in self.c.tasks.items():
            keys = {k for n in t["keys"] for k in n["keys"]}
            taken = {i for o in wanted(t) for i in o["items"]}
            uses: dict = {}
            for o in t["objectives"]:
                own = {*o["items"]} - taken if o["type"] != "sellItem" else set()
                for i in (self.tools.get(o["id"], set()) | own) - keys:
                    uses.setdefault(i, o["text"])
            for i, why in {**dict.fromkeys(keys, "key"), **uses}.items():
                out[i].append({"quest": quest, "why": why})
        return dict(out)

    def asked(self, key: str, quests: dict) -> list[dict]:
        some = [a for a in self.asks.get(key, ()) if quests[a["quest"]]["status"] not in OVER]
        return sorted(some, key=lambda a: (quests[a["quest"]]["status"] != "open", self.c.tasks[a["quest"]]["opens_at"]))

    def _uses(self, key: str, flea: bool) -> list[dict]:
        out = []
        for how, deals, place in (("craft", self.market.crafts(flea), "station"), ("barter", self.market.barters(flea), "trader")):
            for d in deals:
                need = next((n for n in d["needs"] if n["item"] == key), None)
                if need:
                    out.append({"how": how, "from": d[place], "level": d["level"], "task": d.get("task"), "open": d["open"], "makes": d["makes"], "count": d["count"],
                                "takes": need["count"], "tool": need["tool"], "find": hunted(d), "profit": d["profit"] if d["known"] else None})
        return sorted(out, key=lambda u: (not u["open"], -(u["profit"] or -1e9)))

    def _value(self, key: str, flea: bool) -> float:
        item = self.c.items[key]
        return self.market.sell(key, flea)["net"] / (item["w"] * item["h"])

    def _beats(self, key: str, flea: bool) -> float | None:
        """The share of all the loot in the maps that is worth less than this per cell."""
        found = self.atlas.finds()
        loot = ({*found["loose"], *(i for _, inside in found["stock"].values() for i in inside)} & {*self.c.items}) - MONEY
        mine = self._value(key, flea)
        return round(sum(self._value(i, flea) < mine for i in loot) / len(loot), 3) if loot and mine else None

    def _places(self, key: str) -> dict:
        found = self.atlas.finds()
        held = sorted(((sort, inside[key], seen) for sort, (seen, inside) in found["stock"].items() if inside[key]), key=lambda h: -h[1] / h[2])
        held = [h for h in held if h[1] / h[2] >= held[0][1] / held[0][2] / LIKELY][:4]
        rows = [{"map": place, "loose": found["loose"][key][place] if key in found["loose"] else 0, "boxes": sum(found["boxes"][place][sort] for sort, _, _ in held)} for place in self.c.maps]
        rows = [r for r in rows if r["loose"] or r["boxes"]]
        return {
            "places": sorted(rows, key=lambda r: (-r["loose"], -r["boxes"])),
            "held": [[found["titles"][sort], n, seen] for sort, n, seen in held], "raids": found["raids"],
            "opens": [[place, n] for place, n in found["opens"][key].most_common() if place in self.c.maps] if key in found["opens"] else [],
        }

    def _page(self, key: str) -> dict | None:
        """The page of the app that compares it with others of its kind."""
        base = self.sets.get(key, key)
        if base in self.armoury.guns:
            return {"gun": base}
        if kind(self.raw[base]) == "Ammo":
            return {"round": base}
        if base in self.wardrobe.of:
            return {"gear": self.wardrobe.of[base]}
        return None
