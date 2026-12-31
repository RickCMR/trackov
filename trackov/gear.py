"""What to wear: armour, helmets, rigs and backpacks next to each other, and how much of it stops a boss."""

from __future__ import annotations

import re
from collections import defaultdict

from .catalog import Catalog, kind, props
from .market import Market, nearest

MASK = "Ballistic Mask"
FINISH = re.compile(r"\s*\([^()]*\)$")
SORTS = {
    "armor": "Body armor", "vests": "Armored rigs", "helmets": "Helmets", "masks": "Face masks", "plates": "Plates", "rigs": "Chest rigs", "packs": "Backpacks",
}
PARTS = {
    "front_plate": "Chest", "soft_armor_front": "Chest", "back_plate": "Back", "soft_armor_back": "Back",
    "left_side_plate": "Sides", "right_side_plate": "Sides", "soft_armor_left": "Sides", "soft_armor_right": "Sides",
    "collar": "Neck", "shoulder_l": "Arms", "shoulder_r": "Arms", "groin": "Groin", "groin_back": "Groin",
    "helmet_top": "Top", "helmet_back": "Nape", "helmet_ears": "Ears", "helmet_eyes": "Eyes", "helmet_jaw": "Jaw",
}
DRAG = 1_000_000  # being 1% slower counts as 10,000 roubles when two pieces stop the same
FACE = {"ParietalHead": "Top", "BackHead": "Nape", "Ears": "Ears", "Eyes": "Eyes", "Jaw": "Jaw"}  # what a visor or a mandible covers
PLACES = {"front": ("front_plate",), "back": ("back_plate",), "sides": ("left_side_plate", "right_side_plate")}


class Wardrobe:
    def __init__(self, catalog: Catalog, market: Market):
        self.c, self.market = catalog, market
        self.raw = catalog.raw["items"]["items"]
        self.sets = {}  # bare armour: the same with its usual plates, which shops sell as another thing
        for key in catalog.items:
            p = props(self.raw[key])
            if kind(self.raw[key]) == "Preset" and p.get("baseItem") in catalog.items:
                self.sets.setdefault(p["baseItem"], key)
        self.rows = self._rows()
        self.of = {i: r["id"] for r in self.rows for i in r["finishes"]}

    def _sort(self, key: str) -> str | None:
        raw, what = self.raw[key], kind(self.raw[key])
        if what == "Helmet":
            first = self.c.raw["items"]["itemCategories"][raw["categories"][0]]["name"]
            return "masks" if self.c.raw["items_en"].get(first) == MASK else "helmets"
        if what == "ChestRig":
            return "vests" if props(raw).get("class") else "rigs"
        if what == "ArmorAttachment":
            return "plates" if "armorPlate" in raw["types"] else None
        return {"Armor": "armor", "Backpack": "packs"}.get(what)

    def _stats(self, key: str, sort: str) -> dict:
        raw, p = self.raw[key], props(self.raw[key])
        whole = self.sets.get(key)
        usual = [x["item"] for x in (self.raw[whole].get("containsItems") or []) if x["item"] != key and x["item"] in self.raw] if whole else []
        covers: dict = {}
        cloth = 0  # what is left on the chest with the plates out
        fits = {name: [] for name in PLACES}
        for s in p.get("armorSlots") or []:
            name, plates = s["nameId"].lower(), s.get("allowedPlates")
            grade = s.get("class") or 0
            if plates:
                grade = max((props(self.raw[i])["class"] for i in usual if i in plates), default=0)
                for place, slots in PLACES.items():
                    if name in slots:
                        fits[place] = [i for i in plates if i in self.c.items]
            elif PARTS.get(name) == "Chest":
                cloth = grade
            if name in PARTS and grade:
                covers[PARTS[name]] = max(grade, covers.get(PARTS[name], 0))
        grade = covers.get("Chest") or covers.get("Top") or p.get("class") or 0
        # A mask is one piece and says itself what it covers; a helmet leaves that to its visor.
        for x in ([p] if sort == "masks" else []) + [props(self.raw[i]) for i in usual if sort in ("helmets", "masks")]:
            zones = {z.split()[-1] for z in x.get("zones") or []} if x.get("class") else ()
            for name in (part for zone, part in FACE.items() if zone in zones):  # always in the same order, or two finishes of one mask look different
                covers[name] = max(x["class"], covers.get(name, 0))
        # Without a plate the numbers are only those of the cloth, so the usual plates count in.
        load = [p, *(props(self.raw[i]) for i in usual)]
        total = lambda name: round(sum(x.get(name) or 0 for x in load), 3)
        return {
            "sort": sort, "class": grade, "durability": p.get("durability"), "covers": [[k, v] for k, v in covers.items()],
            "cloth": cloth, "usual": usual, "fits": {k: v for k, v in fits.items() if v}, "speed": total("speedPenalty"), "turn": total("turnPenalty"), "ergo": total("ergoPenalty"),
            "weight": round((self.raw[whole] if whole else raw).get("weight") or 0, 2), "hearing": p.get("deafening") if sort in ("helmets", "masks") else None,
            "headset": not p.get("blocksHeadset") if sort in ("helmets", "masks") else None,
            "cells": p.get("capacity"), "grids": [[g["width"], g["height"]] for g in p.get("grids") or []],
            "w": self.c.items[key]["w"], "h": self.c.items[key]["h"],
        }

    def _rows(self) -> list[dict]:
        """One row for each thing. The same one in other colours is not another thing."""
        alike: dict = defaultdict(list)
        for key in self.c.items:
            sort = self._sort(key)
            if sort:
                stats = self._stats(key, sort)
                name = FINISH.sub("", self.c.items[key]["name"])
                alike[name, repr({k: v for k, v in stats.items() if k not in ("weight", "fits")})].append((key, stats))
        shared = defaultdict(int)
        for name, _ in alike:
            shared[name] += 1
        return [{"id": some[0][0], "name": name if shared[name] == 1 and len(some) > 1 else self.c.items[some[0][0]]["name"], "finishes": [k for k, _ in some], **some[0][1]}
                for (name, _), some in alike.items()]

    def all(self) -> list[dict]:
        inside = {self.sets[k]: (k, 1, {"whole": True}) for r in self.rows for k in r["finishes"] if k in self.sets}
        ways = self.market.ways([k for r in self.rows for k in r["finishes"]], inside)
        out = []
        for r in self.rows:
            # The flea market sells a carrier empty; the one with its plates in comes first.
            mine = [{**w, "item": k, "bare": bool(r["fits"] or r["usual"]) and not w.get("whole")} for k in r["finishes"] for w in ways[k]]
            full, empty = nearest([w for w in mine if not w["bare"]]), nearest([w for w in mine if w["bare"]])
            out.append({**r, "now": full["now"] or empty["now"], "next": full["next"] or empty["next"]})
        return sorted(out, key=lambda r: (-r["class"], -(r["cells"] or 0), r["name"]))

    # Against someone -------------------------------------------------------------

    def wear(self, people: list[dict], rows: list[dict]) -> dict:
        """For each boss, what stops most of their shots: on the chest and on the head, today and later."""
        plates = {r["id"]: r for r in rows if r["sort"] == "plates"}
        chest = [x for r in rows if r["sort"] in ("armor", "vests") for x in self._chest(r, plates)]
        head = [{"id": r["id"], "name": r["name"], "class": r["class"], "price": r[when]["price"], "speed": r["speed"], "when": when, "plates": [], "find": bool(r[when].get("find"))}
                for r in rows if r["sort"] == "helmets" and r["class"] for when in ("now", "next") if r[when]]
        return {b["id"]: {"chest": self._rank(chest, b["pierce"], 3), "head": self._rank(head, b["pierce"], 2)} for b in people if b.get("pierce")}

    def _chest(self, r: dict, plates: dict) -> list[dict]:
        """The ways to wear one armour: as it comes, and with the best plates you can put in."""
        out = []
        for when in ("now", "next"):
            way = r[when]
            if not way:
                continue
            row = {"id": r["id"], "name": r["name"], "class": r["cloth"] if way["bare"] else r["class"], "price": way["price"], "speed": r["speed"], "when": when, "plates": [], "find": bool(way.get("find"))}
            out.append(row)
            if not r["fits"].get("front") or not way["price"]:
                continue
            pair = [self._plate(some, plates, when) for some in (r["fits"]["front"], r["fits"].get("back")) if some]
            if all(x and x["class"] > row["class"] for x, _ in pair):
                out.append({**row, "class": min(x["class"] for x, _ in pair), "price": way["price"] + sum(p for _, p in pair), "plates": [x["id"] for x, _ in pair]})
        return out

    def _plate(self, some: list, plates: dict, when: str) -> tuple:
        """The best plate for a slot, and its price. What is open today is good later as well."""
        rows = (plates[self.of[i]] for i in some if self.of.get(i) in plates)
        have = [(r, way["price"]) for r in rows for way in ((r["now"],) if when == "now" else (r["now"] or r["next"],)) if way and way["price"]]
        return max(have, key=lambda x: (x[0]["class"], x[0]["speed"], -x[1]), default=(None, 0))

    @staticmethod
    def _rank(some: list[dict], pierce: list, most: int) -> dict:
        stops = lambda x: round(1 - pierce[x["class"] - 1], 2) if x["class"] else 0.0
        order = sorted(({**x, "stops": stops(x)} for x in some if x["class"] and x["price"]), key=lambda x: (-round(x["stops"] * 20), x["find"], x["price"] - x["speed"] * DRAG))
        out: dict = {"now": [], "next": []}
        for x in order:
            row = out[x["when"]]
            if len(row) < most and not any(FINISH.sub("", y["name"]) == FINISH.sub("", x["name"]) for y in row):
                row.append({k: x[k] for k in ("id", "name", "class", "price", "plates", "find", "stops")})
        top = out["now"][0]["stops"] if out["now"] else 0
        out["next"] = [x for x in out["next"] if x["stops"] >= top + 0.1][:2]
        return out
