"""Rounds, the weapons that fire them and the people to use them on: what each does, where to get it, what bosses wear."""

from __future__ import annotations

import os
import re
from collections import Counter, defaultdict
from math import ceil

from .catalog import Catalog, kind, props
from .market import Market, nearest, sellers

CLASSES = range(1, 7)
CALIBERS = {  # the ones whose rounds do not share the start of their name
    "Caliber26x75": "26x75mm flares", "Caliber762x35": ".300 Blackout", "Caliber40mmRU": "40mm VOG-25",
    "Caliber68x51": "6.8x51mm", "Caliber20x1mm": "20x1mm",
}
TOYS = {"Caliber26x75", "Caliber20x1mm"}
UNDER = {"Caliber40mmRU": "62e7e7bbe6da9612f743f1e0", "Caliber40x46": "6357c98711fb55120211f7e1"}  # launchers for a rail: the data has no rounds for them
LEADERS = {"followerBigPipe", "followerBirdEye", "sectantPriest"}  # bosses in all but the name the game gives them
GUARDS = {"bossBoarSniper"}
COMMON = 0.2  # armour worn less often than this does not decide what to bring


def through(power: float, armour: int) -> float:
    """Chance that a round goes through new armour of a class. The players' formula: the game does not publish its own."""
    if not armour:
        return 1.0
    wall = armour * 10 * (121 - 5000 / 245) / 100
    if power >= wall:
        return min(1.0, (100 + power / (0.9 * wall - power)) / 100)
    return 0.4 * (power - wall + 15) ** 2 / 100 if power > wall - 15 else 0.0


class Armoury:
    def __init__(self, catalog: Catalog, market: Market):
        self.c, self.market = catalog, market
        self.raw, self.en = catalog.raw["items"]["items"], catalog.raw["items_en"]
        self.rounds = [i for i in catalog.items if kind(self.raw[i]) == "Ammo"]
        self.packs = {}  # pack: (round, how many)
        for key in catalog.items:
            inside = self.raw[key].get("containsItems") or []
            if "ammoBox" in self.raw[key]["types"] and len(inside) == 1:
                self.packs[key] = (inside[0]["item"], int(inside[0]["count"]))
        self.guns = self._guns()
        self.calibers = self._calibers()
        self.people = self._people()

    def _guns(self) -> dict:
        """Every weapon with the rounds its own list allows. The caliber written on it is not enough: a few turn some rounds down."""
        out, known = {}, set(self.rounds)
        for key, item in self.c.items.items():
            p = props(self.raw[key])
            fits = [r for r in p.get("allowedAmmo") or [] if r in known]
            if kind(self.raw[key]) != "Weapon" or not fits:
                continue
            whole = p.get("defaultPreset")  # the weapon itself is only its receiver, so the picture is of the usual build
            out[key] = {"id": key, "label": item["short"], "caliber": Counter(props(self.raw[r])["caliber"] for r in fits).most_common(1)[0][0],
                        "rounds": fits, "photo": whole if whole in self.c.items else key}
        same = Counter((g["caliber"], g["label"]) for g in out.values())
        for g in out.values():
            finish = re.search(r"\(([^()]+)\)$", self.c.items[g["id"]]["name"])
            if same[g["caliber"], g["label"]] > 1 and finish:
                g["label"] += f" {finish[1]}"
        return out

    def _calibers(self) -> dict:
        rounds, guns = defaultdict(list), defaultdict(list)
        for key in self.rounds:
            rounds[props(self.raw[key])["caliber"]].append(self.c.items[key]["name"])
        for g in self.guns.values():
            guns[g["caliber"]].append(g)
        return {
            key: {"id": key, "name": CALIBERS.get(key) or " ".join(os.path.commonprefix([n.split() for n in names])) or key.removeprefix("Caliber"),
                  "guns": [g["id"] for g in sorted(guns[key], key=lambda g: g["label"].lower())], "under": UNDER.get(key) if UNDER.get(key) in self.c.items else None}
            for key, names in rounds.items()
        }

    # Rounds -----------------------------------------------------------------

    def ways(self) -> dict:
        """Every way to get each round, with what one costs."""
        return self.market.ways(self.rounds, {k: (r, n, {"pack": n}) for k, (r, n) in self.packs.items() if r in self.c.items and kind(self.raw[r]) == "Ammo"})

    def ammo(self) -> list[dict]:
        ways, rows = self.ways(), []
        for key in self.rounds:
            p, name = props(self.raw[key]), self.c.items[key]["name"]
            family, guns = self.calibers[p["caliber"]]["name"], self.calibers[p["caliber"]]["guns"]
            rows.append({
                "id": key, "caliber": p["caliber"], "name": name, "label": name.removeprefix(family).strip() or name,
                "sort": p["ammoType"], "damage": p["damage"], "pellets": p["projectileCount"] or 1, "power": p["penetrationPower"],
                "through": [round(through(p["penetrationPower"], k), 2) for k in CLASSES],
                "bits": p["fragmentationChance"] or 0, "recoil": p["recoilModifier"] or 0, "spread": p["accuracyModifier"] or 0,
                "speed": p["initialSpeed"], "tracer": bool(p["tracer"]), "refused": [g for g in guns if key not in self.guns[g]["rounds"]],
                **nearest(ways[key]), "ways": sellers(ways[key]),
            })
        return sorted(rows, key=lambda r: (-r["power"], -r["damage"] * r["pellets"]))

    # People -------------------------------------------------------------------

    def _people(self) -> dict:
        data, en = self.c.raw["maps"], self.c.raw["maps_en"]
        # New ones arrive without a proper name, and some places only have the name the map makers gave them.
        named = lambda key: re.sub(r"(?<=[a-z])(?=[A-Z][a-z])", " ", re.sub(r"^(boss|follower)(?=[A-Z])", "", en.get(key, key)))
        plain = lambda key: not re.search(r"[_\d]|[a-z][A-Z]", en.get(key, key))
        mobs, same = data["mobs"], {}
        out: dict = {}
        for key, mob in mobs.items():
            if key.startswith("pmc") and not mob.get("health"):
                continue
            title = named(mob["name"])
            # A few names belong to several entries: the first one with gear speaks for all.
            known = out.get(title)
            same[key] = title
            if known and (known["weapons"] or not mob.get("equipment")):
                continue
            out[title] = {"id": key, "name": title, "group": group(key), "health": {h["id"]: h["max"] for h in mob.get("health") or []},
                          "places": [], "guards": [], **self._gear(mob)}
        for raw in data["maps"].values():
            place = self.c.place_of.get(raw["id"])
            if place not in self.c.maps:
                continue
            for spawn in raw.get("bosses") or []:
                spots = [[named(s["name"]), s["chance"]] for s in spawn["spawnLocations"] if plain(s["name"])]
                self._lives(out, same.get(spawn["mob"]), place, spawn["spawnChance"], spots)
                for guard in spawn["escorts"]:
                    title = same.get(guard["mob"])
                    if not title:
                        continue
                    self._lives(out, title, place, spawn["spawnChance"], spots)
                    counts = [a["count"] for a in guard["amount"] if a["count"]]
                    boss = out.get(same.get(spawn["mob"]))
                    if boss and counts and title != boss["name"]:
                        row = next((g for g in boss["guards"] if g["name"] == title), None)
                        if not row:
                            boss["guards"].append(row := {"id": out[title]["id"], "name": title, "least": min(counts), "most": max(counts)})
                        row["least"], row["most"] = min(row["least"], *counts), max(row["most"], *counts)
        for person in out.values():
            person["places"].sort(key=lambda p: -p["chance"])
        return {p["id"]: p for p in out.values() if p["places"]}

    @staticmethod
    def _lives(out: dict, title: str | None, place: str, chance: float, spots: list) -> None:
        if title not in out or not chance:
            return
        rows = out[title]["places"]
        row = next((r for r in rows if r["map"] == place), None)
        if not row:
            rows.append(row := {"map": place, "chance": 0, "spots": []})
        row["chance"] = max(row["chance"], chance)
        row["spots"] += [s for s in spots if s[0] not in {title, *(k for k, _ in row["spots"])}]

    def _gear(self, mob: dict) -> dict:
        """What they wear and carry, counted over the sample loadouts, one after another in the list."""
        sets: list[dict] = []
        for thing in mob.get("equipment") or []:
            slot = thing["attributes"].get("slot")
            if slot == "FirstPrimaryWeapon":
                sets.append({})
            if sets and thing["item"] in self.c.items:
                sets[-1].setdefault(slot, thing["item"])
                if kind(self.raw[thing["item"]]) == "Ammo":
                    sets[-1].setdefault("rounds", set()).add(thing["item"])
        n = max(1, len(sets))
        grade = lambda key: (props(self.raw[key]).get("class") or 0) if key else 0
        share = lambda values: [[v, round(c / n, 2)] for v, c in Counter(v for v in values if v is not None).most_common()]
        chest = [grade(s.get("Front_plate")) or max(grade(s.get("ArmorVest")), grade(s.get("TacticalVest"))) for s in sets]
        worn = [k for s in sets for slot in ("ArmorVest", "TacticalVest", "Front_plate", "Headwear", "FaceCover", "mod_equipment") if grade(k := s.get(slot))]
        return {
            "chest": share(chest), "head": share(grade(s.get("Headwear")) for s in sets),
            "face": share(max(grade(s.get("FaceCover")), grade(s.get("mod_equipment"))) for s in sets),
            "weapons": share(w for s in sets for w in {s.get(k) for k in ("FirstPrimaryWeapon", "SecondPrimaryWeapon", "Holster")}),
            "rounds": share(r for s in sets for r in s.get("rounds", ())),
            "pierce": self._pierce(sets),
            "armour": [[k, grade(k), c] for k, c in share(worn)],
            "carries": [[i["id"], round(i["attributes"]["prevalence"] / 100, 3)] for i in sorted(mob.get("items") or [], key=lambda i: -i["attributes"]["prevalence"])
                        if i["id"] in self.c.items and i["attributes"].get("prevalence", 0) >= 0.1],
        }

    def _pierce(self, sets: list[dict]) -> list | None:
        """The chance that a shot from their main weapon goes through new armour of each class."""
        fire: Counter = Counter()
        for s in sets:
            gun, shots = self.guns.get(s.get("FirstPrimaryWeapon")), s.get("rounds", set())
            shots = shots & set(gun["rounds"]) if gun else set()
            for r in shots:
                fire[r] += 1 / len(shots)
        whole = sum(fire.values())
        return [round(sum(n * through(props(self.raw[r])["penetrationPower"], k) for r, n in fire.items()) / whole, 3) for k in CLASSES] if whole else None

    def bosses(self, ammo: list[dict]) -> list[dict]:
        out = []
        for person in self.people.values():
            hp = person["health"]
            out.append({**person, "total": sum(hp.values()), "wall": hardest(person["chest"]),
                        "cover": max(hardest(person["head"]), hardest(person["face"])),
                        "bring": bring(ammo, hp["Chest"], hardest(person["chest"])) if hp else {"now": [], "next": []}})
        order = {"boss": 0, "guard": 2, "other": 1}
        return sorted(out, key=lambda p: (order[p["group"]], -p["places"][0]["chance"], p["name"]))

    def all(self) -> dict:
        ammo = self.ammo()
        bosses = self.bosses(ammo)
        used = {r["id"] for r in ammo} | {*self.guns, *UNDER.values()} & {*self.c.items} | {k for b in bosses for field in ("weapons", "rounds", "armour", "carries") for k, *_ in b[field]}
        return {"calibers": self.calibers, "guns": self.guns, "ammo": ammo, "bosses": bosses, "items": {i: {k: self.c.items[i][k] for k in ("id", "name", "short", "w", "h")} for i in used}}


def group(key: str) -> str:
    if key in LEADERS or key.startswith("boss") and key not in GUARDS and "BlackDiv" not in key:
        return "boss"
    return "guard" if key.startswith("follower") or key in GUARDS else "other"


def hardest(shares: list) -> int:
    """The class to plan for: the hardest one that is not a rarity."""
    return max((grade for grade, share in shares if share >= COMMON), default=0)


def bring(ammo: list[dict], chest: int, armour: int) -> dict:
    """The rounds that need the fewest hits on the chest, one of each caliber: those within reach, and those still to come."""
    out = {}
    for name, least, limit in (("now", 0.1, 6), ("next", 0.5, 3)):
        best: dict = {}
        for r in ammo:
            chance = r["through"][armour - 1] if armour else 1
            if not r[name] or (name == "next" and r["now"]) or r["caliber"] in TOYS or r["sort"] not in ("bullet", "buckshot") or chance < least:
                continue
            hits = ceil(chest / (r["damage"] * r["pellets"]))
            rank = (round(hits / chance, 1), r[name]["price"] or 1e9)
            if r["caliber"] not in best or rank < best[r["caliber"]][0]:
                best[r["caliber"]] = (rank, {"id": r["id"], "hits": hits, "chance": chance})
        out[name] = [row for _, row in sorted(best.values(), key=lambda b: b[0])][:limit]
    return out
