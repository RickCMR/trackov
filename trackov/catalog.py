"""Turns the raw public data into the shapes the app works with."""

from __future__ import annotations

from collections import defaultdict
from functools import lru_cache

from .tour import turn_of, way_to_map, way_to_trader

ROUBLES, DOLLARS, EUROS = (
    "5449016a4bdc2d6f028b456f", "5696686a4bdc2da3298b456a", "569668774bdc2da2298b4568",
)
MONEY = {ROUBLES, DOLLARS, EUROS}
# Variants the game keeps apart but a player plans as one place.
SAME_PLACE = {"night-factory": "factory", "ground-zero-21": "ground-zero"}
HIDDEN_MAPS = {"ground-zero-tutorial"}
HAND_IN = {"giveItem", "sellItem"}
LEAVE_BEHIND = {"plantItem", "mark"}
# Objectives that need no raid at all.
AT_BASE = {
    "giveItem", "giveQuestItem", "sellItem", "buildWeapon", "traderLevel", "traderStanding",
    "skill", "taskStatus", "globalVariable", "dialogue", "experience",
}


def props(raw: dict) -> dict:
    return raw.get("properties") or {}


def kind(raw: dict) -> str:
    return props(raw).get("propertiesType", "").removeprefix("ItemProperties")


class Catalog:
    def __init__(self, raw: dict):
        self.raw = raw
        self.items = self._items(raw["items"], raw["items_en"])
        self.quest_items = {
            key: {"id": key, "name": raw["tasks_en"].get(q["name"], "Quest item"),
                  "w": q.get("width") or 1, "h": q.get("height") or 1}
            for key, q in raw["tasks"]["questItems"].items()
        }
        self.traders = self._traders(raw["traders"], raw["traders_en"])
        self.maps, self.place_of = self._maps(raw["maps"]["maps"], raw["maps_en"])
        self.tasks = self._tasks(raw["tasks"]["tasks"], raw["tasks_en"])
        self.hideout = self._hideout(raw["hideout"], raw["hideout_en"])
        self.slots = self._slots(raw["hideout"])
        self.flea_level = raw["items"]["fleaMarket"]["minPlayerLevel"]
        self.flea_rates = (
            raw["items"]["fleaMarket"]["sellOfferFeeRate"],
            raw["items"]["fleaMarket"]["sellRequirementFeeRate"],
        )
        self.max_prestige = max((p["prestigeLevel"] for p in raw["tasks"].get("prestige") or []), default=0)
        self.max_level = len(raw["items"]["playerLevels"])
        self.scenes = {m["scenePath"]: m["normalizedName"] for m in raw["maps"]["maps"].values()}
        self.places = {m["nameId"].lower(): m["normalizedName"] for m in raw["maps"]["maps"].values()}

    # Items ---------------------------------------------------------------

    @staticmethod
    def _items(data: dict, en: dict) -> dict:
        out = {}
        for key, item in data["items"].items():
            types = item.get("types") or []
            out[key] = {
                "id": key,
                "name": en.get(item["name"], item["normalizedName"]),
                "short": en.get(item["shortName"], ""),
                "w": item.get("width") or 1,
                "h": item.get("height") or 1,
                "base": item.get("basePrice") or 0,
                "low": item.get("lastLowPrice"),
                "avg": item.get("avg24hPrice"),
                "flea": "noFlea" not in types and (item.get("minLevelForFlea") or 0) < 99,  # 99 is how the game says never
                "flea_level": item.get("minLevelForFlea") or 0,
                "types": types,
                "uses": (item.get("properties") or {}).get("uses"),
                # A few presets borrow the picture of another item.
                "art": (item.get("iconLink") or "").rsplit("/", 1)[-1].removesuffix("-icon.webp") or key,
                "sell": [(o["trader"], o["priceRUB"]) for o in item.get("sellToTrader") or []],
                "buy": [
                    {"trader": o["trader"], "price": o["priceRUB"], "level": o.get("minTraderLevel") or 1,
                     "task": o.get("taskUnlock")}
                    for o in item.get("buyFromTrader") or []
                ],
            }
        return out

    @staticmethod
    def _traders(data: dict, en: dict) -> dict:
        return {
            key: {"id": key, "name": en.get(t["name"], t["normalizedName"]), "slug": t["normalizedName"],
                  "levels": [level["requiredPlayerLevel"] for level in t["levels"]], "opens": way_to_trader(t["normalizedName"])}
            for key, t in data.items()
        }

    # Maps ----------------------------------------------------------------

    @staticmethod
    def _maps(data: dict, en: dict) -> tuple[dict, dict]:
        maps, place_of = {}, {}
        for key, m in data.items():
            slug = m["normalizedName"]
            place = SAME_PLACE.get(slug, slug)
            place_of[key] = place_of[slug] = place
            if slug in HIDDEN_MAPS or slug != place:
                continue
            maps[place] = {
                "id": place, "key": key, "name": en.get(m["name"], slug),
                "minutes": m.get("raidDuration"), "players": m.get("players"),
                "min": m.get("minPlayerLevel") or 0, "max": m.get("maxPlayerLevel") or 100,
                "access": m.get("accessKeys") or [], "wiki": m.get("wiki"), "opens": way_to_map(place), "turn": turn_of(place),
            }
        if "ground-zero" in maps:
            maps["ground-zero"]["max"] = 100
        return maps, place_of

    def places_for(self, ids) -> list[str]:
        found = dict.fromkeys(self.place_of.get(i) for i in ids or [])
        return [p for p in found if p in self.maps]

    # Quests --------------------------------------------------------------

    def _tasks(self, data: dict, en: dict) -> dict:
        stages = self._stages(data)
        tasks = {}
        for key, t in data.items():
            gates, notes = [], []
            for need in t.get("otherRequirements") or []:
                if need["type"] == "globalVariable":
                    gates.append({"value": need["value"], "stage": stages[need["variableId"]]})
                elif need["type"] == "dialogue":
                    notes += [self.traders[x]["name"] for x in need["traders"] if x in self.traders]
            tasks[key] = {
                "id": key,
                "name": en.get(t["name"], t["normalizedName"]).removesuffix(" [PVE ZONE]"),  # everything here is
                "trader": t["trader"],
                "level": t.get("minPlayerLevel") or 0,
                "faction": t.get("factionName") or "Any",
                "kappa": bool(t.get("kappaRequired")),
                "wiki": t.get("wikiLink"),
                "xp": t.get("experience") or 0,
                "after": [{"task": r["task"], "status": r["status"]} for r in t["taskRequirements"] if r["task"] in data],
                "loyalty": [
                    {"trader": r["trader"], "level": r["value"]}
                    for r in t["traderRequirements"] if r["requirementType"] == "level"
                ],
                "karma": [
                    {"trader": r["trader"], "value": r["value"], "compare": r["compareMethod"]}
                    for r in t["traderRequirements"] if r["requirementType"] == "reputation"
                ],
                "gates": gates,
                "prestige": None,
                "talk": notes,
                "keys": [
                    {"places": self.places_for([k.get("map")]), "keys": [x for x in k["keys"] if x in self.items]}
                    for k in t.get("neededKeys") or []
                ],
                "fails": [
                    f["task"] for f in t.get("failConditions") or []
                    if f["type"] == "taskStatus" and "complete" in f["status"] and f["task"] in data and f["task"] != key
                ],
                "can_fail": bool(t.get("failConditions")),
                "objectives": [self._objective(o, en) for o in t["objectives"]],
                "rewards": self._rewards(t["finishRewards"]),
                "starts": self._starts(t.get("startRewards") or {}),
            }
        self._link(tasks)
        # What a prestige asks for and no other does is a quest of the one before it.
        steps = [(p["prestigeLevel"], c["task"]) for p in self.raw["tasks"].get("prestige") or [] for c in p["conditions"] if c["type"] == "taskStatus"]
        asked = [quest for _, quest in steps]
        for level, quest in steps:
            if quest in tasks and asked.count(quest) == 1:
                tasks[quest]["prestige"] = level - 1
        return tasks

    def _stages(self, data: dict) -> dict:
        """Each trader has a few hidden counters that open quests. Their ids sort by creation,
        and each trader has as many as loyalty steps, so the order places them on the diagram."""
        by_trader = defaultdict(set)
        for t in data.values():
            for need in t.get("otherRequirements") or []:
                if need["type"] == "globalVariable":
                    by_trader[t["trader"]].add(need["variableId"])
        return {var: n for group in by_trader.values() for n, var in enumerate(sorted(group), 1)}

    def _objective(self, o: dict, en: dict) -> dict:
        items = o.get("items") or o.get("useAny") or ([o["item"]] if o.get("item") else [])
        if o["type"] == "mark" and o.get("markerItem"):
            items = [o["markerItem"]]
        spots = [z["map"] for z in o.get("zones") or []] + [p["map"] for p in o.get("possibleLocations") or []]
        return {
            "id": o["id"],
            "text": en.get(o["description"], o["description"]),
            "type": o["type"],
            "count": o.get("count") or 1,
            "optional": bool(o.get("optional")),
            "places": self.places_for((o.get("maps") or []) + spots),
            "items": [i for i in items if i in self.items],
            "fir": bool(o.get("foundInRaid")),
            "quest_item": o.get("questItem") if o.get("questItem") in self.quest_items else None,
            "raid": o["type"] not in AT_BASE,
        }

    def _starts(self, r: dict) -> list[str]:
        """What a trader sells, or a station makes, as soon as the quest is accepted."""
        some = [o.get("item") for o in r.get("offerUnlock") or []] + [o.get("productItem") or o.get("item") for o in r.get("craftUnlock") or [] if isinstance(o, dict)]
        return [i for i in ((x.get("item") if isinstance(x, dict) else x) for x in some) if i in self.items]

    def _rewards(self, r: dict) -> dict:
        return {
            "standing": [(s["trader"], s["standing"]) for s in r.get("traderStanding") or [] if s["trader"] in self.traders],
            "items": [(i["item"], i["count"]) for i in r.get("items") or [] if i["item"] in self.items],
            "offers": [
                o["item"]["item"] if isinstance(o.get("item"), dict) else o.get("item")
                for o in r.get("offerUnlock") or []
            ],
            "traders": [
                t.get("trader") if isinstance(t, dict) else t for t in r.get("traderUnlock") or []
            ],
        }

    def _link(self, tasks: dict) -> None:
        """Adds what each quest leads to, the player level it realistically opens at, and what
        finishing it costs: some quests shut the door on others."""
        leads = defaultdict(set)
        for t in tasks.values():
            for need in t["after"]:
                leads[need["task"]].add(t["id"])

        @lru_cache(None)
        def opens_at(key: str, counters: bool = True) -> int:
            t = tasks[key]
            floor = [t["level"], 1]
            for need in t["loyalty"]:
                levels = self.traders[need["trader"]]["levels"]
                floor.append(levels[min(need["level"], len(levels)) - 1])
            own = self.traders[t["trader"]]["levels"]
            if counters:
                floor += [own[min(g["stage"], len(own)) - 1] for g in t["gates"]]
            floor += [opens_at(need["task"], counters) for need in t["after"]]
            return max(floor)

        @lru_cache(None)
        def everything_after(key: str) -> frozenset:
            out = set(leads[key])
            for child in leads[key]:
                out |= everything_after(child)
            return frozenset(out)

        shuts = defaultdict(list)
        for key, t in tasks.items():
            for other in t["fails"]:
                shuts[other].append(key)

        def lost(key: str) -> list[str]:
            """What can never be done once this one is, besides the quests that fail on the spot."""
            failed, gone = set(shuts[key]), set()

            def out_of_reach(need: dict) -> bool:
                if need["task"] in gone:
                    return True
                if need["task"] in failed:
                    return "failed" not in need["status"]
                return need["task"] == key and need["status"] == ["failed"]

            while more := {k for k, t in tasks.items() if k not in gone | failed | {key} and any(map(out_of_reach, t["after"]))}:
                gone |= more
            return sorted(gone)

        for key, t in tasks.items():
            t["opens_at"] = opens_at(key)
            # Part of it is a guess when only the game's own counters hold it back.
            t["about"] = opens_at(key, False) < t["opens_at"]
            t["shuts"] = shuts[key]
            t["lost"] = lost(key) if shuts[key] else []
            t["leads"] = sorted(leads[key])
            t["reach"] = len(everything_after(key))

    # Hideout -------------------------------------------------------------

    def _slots(self, data: dict) -> dict:
        """What is put inside a station once it is built, like the graphics cards of the Bitcoin farm: item -> where and how many fit."""
        out: dict = {}
        for key, s in data.items():
            for bonus in (b for level in s["levels"] for b in level.get("bonuses") or [] if b["type"] == "AdditionalSlots"):
                for item in bonus.get("slotItems") or []:
                    if item in self.items:
                        out.setdefault(item, {"station": key, "room": 0})["room"] += int(bonus["value"])
        return out

    def _hideout(self, data: dict, en: dict) -> dict:
        out = {}
        for key, s in data.items():
            out[key] = {
                "id": key,
                "name": en.get(s["name"], s["normalizedName"]),
                "slug": s["normalizedName"],
                "levels": [
                    {
                        "level": level["level"],
                        "seconds": level["constructionTime"],
                        "items": [
                            {"item": i["item"], "count": i["count"],
                             "fir": bool((i.get("attributes") or {}).get("foundInRaid"))}
                            for i in level["itemRequirements"] if i["item"] in self.items
                        ],
                        "stations": [{"station": r["station"], "level": r["level"]} for r in level["stationLevelRequirements"]],
                        "loyalty": [
                            {"trader": r["trader"], "level": r.get("level") or r.get("value")}
                            for r in level["traderRequirements"]
                        ],
                        "skills": [
                            {"name": en.get(r.get("name") or r.get("skill"), r.get("name") or r.get("skill")), "level": r["level"]}
                            for r in level["skillRequirements"]
                        ],
                        "text": en.get(level.get("description"), ""),
                    }
                    for level in s["levels"]
                ],
            }
        return out
