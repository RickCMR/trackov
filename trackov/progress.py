"""Works out what is open, what is needed and where to go next."""

from __future__ import annotations

import operator
from collections import defaultdict

from .catalog import AT_BASE, HAND_IN, LEAVE_BEHIND, MONEY, Catalog
from .store import Store
from .tour import STOP_OF_MAP, STOP_OF_TRADER, STOPS, passed

EDITIONS = {"Standard": 1, "Left Behind": 2, "Prepare for Escape": 3, "Edge of Darkness": 4, "The Unheard": 4}
COMPARE = {">=": operator.ge, "<=": operator.le, ">": operator.gt, "<": operator.lt}
GIVEN = HAND_IN | LEAVE_BEHIND | {"buildWeapon"}  # objectives that take things away from you
ANYWHERE = 5  # an objective valid on this many maps does not decide where to go


class Progress:
    def __init__(self, catalog: Catalog, store: Store):
        self.c = catalog
        self.s = store
        self.follows = False  # whether the game's logs tell which quests are accepted
        self.slugs = {t["slug"]: key for key, t in catalog.traders.items()}
        self._reach: tuple = (None, frozenset(), frozenset(), frozenset())

    # Profile -------------------------------------------------------------

    def profile(self) -> dict:
        get = self.s.get
        return {
            "level": get("profile:level", 1),
            "faction": get("profile:faction"),
            "edition": get("profile:edition"),
            "lights": get("profile:lights", True),
            "prestige": get("profile:prestige", 0),
            "prestiged": get("logs:prestige"),  # when the game says you did it, until you say so too
            "begun": get("logs:begun"),  # and when it says that you started over
            "ready": bool(get("profile:faction") and get("profile:edition")),
            "loyalty": {t: self.loyalty(t) for t in self.c.traders},
            "maps": {m: self.can_go(m) for m in self.c.maps},
            "next": [m for m in self.c.maps if self.is_next(m)],
        }

    def reach(self) -> tuple[frozenset, frozenset, frozenset]:
        """The stops of Tour that are behind you, and the maps and traders they opened. One thing that is
        known to be open says that all before it is open too."""
        if self._reach[0] != self.s.version:
            version, met, maps = self.s.version, self.s.group("trader:"), self.s.group("map:")
            here = {STOP_OF_MAP[m] for m, is_open in maps.items() if is_open and m in STOP_OF_MAP}
            here |= {STOP_OF_TRADER[self.c.traders[t]["slug"]] for t, n in met.items() if n and t in self.c.traders and self.c.traders[t]["slug"] in STOP_OF_TRADER}
            stops = passed(here)
            self._reach = (version, frozenset(stops), frozenset(m for s in stops for m in STOPS[s].maps),
                           frozenset(self.slugs[t] for s in stops for t in STOPS[s].traders if t in self.slugs))
        return self._reach[1:]

    def can_go(self, place: str) -> bool:
        return self.s.get(f"map:{place}", place in self.reach()[1])

    def is_next(self, place: str) -> bool:
        """A closed map with nothing else before it."""
        stop = STOP_OF_MAP.get(place)
        return not self.can_go(place) and stop is not None and all(self.can_go(m) for s in STOPS[stop].after for m in STOPS[s].maps)

    def loyalty(self, trader: str) -> int:
        """0 is somebody you have not met."""
        level = self.s.get(f"trader:{trader}")
        return int(trader in self.reach()[2]) if level is None else level

    def earned(self, trader: str) -> float:
        """The reputation that the finished quests gave."""
        return sum(n for q, mark in self.s.group("quest:").items() if mark == "done" and q in self.c.tasks and not self.for_others(q)
                   for t, n in self.c.tasks[q]["rewards"]["standing"] if t == trader)

    def standing(self, trader: str) -> float:
        """Reputation: what the quests gave, and the difference with the game that the player told us about."""
        return round(self.earned(trader) + self.s.get(f"standing:{trader}", 0), 2)

    def meets(self, karma: dict) -> bool:
        """Whether the reputation is what a quest asks for. With Fence some want it below zero."""
        return COMPARE[karma["compare"]](self.standing(karma["trader"]), karma["value"])

    def given(self, station: str) -> int:
        """The level it comes with: the edition decides how large the first stash is."""
        return EDITIONS.get(self.s.get("profile:edition"), 1) if self.c.hideout[station]["slug"] == "stash" else 0

    def station(self, station: str) -> int:
        return max(self.given(station), self.s.get(f"hideout:{station}", 0))

    # Quest status --------------------------------------------------------

    def for_others(self, quest: str) -> bool:
        """A quest that only the other side gets. The data still puts a few of them before quests of everybody."""
        side, mine = self.c.tasks[quest]["faction"], self.s.get("profile:faction") or ""
        return side != "Any" and bool(mine) and side.upper() != mine.upper()

    def quests(self) -> dict:
        marks = self.s.group("quest:")
        level, prestige = self.s.get("profile:level", 1), self.s.get("profile:prestige", 0)
        finished = defaultdict(int)
        for key, mark in marks.items():
            if mark == "done" and key in self.c.tasks and not self.for_others(key):
                finished[self.c.tasks[key]["trader"]] += 1
        out = {}

        def satisfied(need: dict) -> bool:
            if self.for_others(need["task"]):
                return True
            mark = marks.get(need["task"])
            if mark == "done":
                return "complete" in need["status"] or "active" in need["status"]
            if mark == "failed":
                return "failed" in need["status"]
            state = visit(need["task"])
            return "active" in need["status"] and state["status"] == "open" and not state.get("offer")

        def visit(key: str) -> dict:
            if key in out:
                return out[key]
            t = self.c.tasks[key]
            mark = marks.get(key)
            state = out[key] = {"status": "locked", "why": []}
            if self.for_others(key):  # whatever was noted before you chose a side
                state["status"] = "other"
                return state
            if mark in ("done", "failed"):
                state["status"] = mark
                return state
            if mark == "active":
                state.update(status="open", accepted=True)
                return state
            if t["prestige"] is not None and t["prestige"] < prestige:
                state["status"] = "other"
                return state
            why = state["why"]
            if t["prestige"] is not None and t["prestige"] > prestige:
                why.append({"kind": "prestige", "level": t["prestige"]})
            if level < t["level"]:
                why.append({"kind": "level", "level": t["level"]})
            why += [{"kind": "quest", "quest": n["task"], "want": n["status"][0]} for n in t["after"] if not satisfied(n)]
            why += [
                {"kind": "loyalty", "trader": n["trader"], "level": n["level"]}
                for n in t["loyalty"] if self.loyalty(n["trader"]) < n["level"]
            ]
            why += [{"kind": "karma", **k} for k in t["karma"] if not self.meets(k)]
            if not self.loyalty(t["trader"]) and not any(w["kind"] == "loyalty" and w["trader"] == t["trader"] for w in why):
                why.append({"kind": "meet", "trader": t["trader"]})
            if why:
                return state
            if t["gates"]:
                need = max(g["value"] for g in t["gates"])
                stage = max(g["stage"] for g in t["gates"])
                state["status"] = "hidden"
                state["likely"] = finished[t["trader"]] >= need and self.loyalty(t["trader"]) >= stage
                why.append({"kind": "counter", "trader": t["trader"]})
                return state
            state["status"] = "open"
            # The logs tell what you accept, so this one may be on offer, or the trader may not have it yet.
            if self.follows and accepting:
                state["offer"] = True
            return state

        accepting = any(mark == "active" for mark in marks.values())
        for key in self.c.tasks:
            visit(key)
        return out

    def gone(self, quests: dict) -> set[str]:
        """The quests that what you finished put out of reach for good."""
        return {lost for key, state in quests.items() if state["status"] == "done" for lost in self.c.tasks[key]["lost"]}

    # Changes -------------------------------------------------------------

    def set_quest(self, key: str, status: str | None, source: str = "you", with_earlier: bool = True, gifts: list | None = None, at: float | None = None) -> dict:
        """Marks a quest and everything that follows from it. Returns what moved.
        `gifts` are the things that came with it: (item, found in raid, how many)."""
        task = self.c.tasks[key]
        before = self.quests()
        values: dict = {}
        spent: dict = defaultdict(int)
        either: list[str] = []  # earlier quests that may have ended well or badly
        given = self.s.group("obj:")
        history = at is not None and at < self.s.born()  # the counts came after it, so it took nothing from them

        def mark(quest: str) -> str | None:
            return values.get(f"quest:{quest}") or self.s.get(f"quest:{quest}")

        def earlier(quest: str) -> None:
            for need in self.c.tasks[quest]["after"] if with_earlier else ():
                if mark(need["task"]) in ("done", "failed") or self.for_others(need["task"]):
                    continue
                if mark(need["task"]) == "active" and "active" in need["status"]:
                    continue  # accepted is all it takes, and it may still be under way
                if "failed" in need["status"] and "complete" in need["status"]:
                    either.append(need["task"])
                elif "active" in need["status"] and (status == "active" or "complete" not in need["status"]):
                    values[f"quest:{need['task']}"] = "active"  # accepted, and perhaps still under way
                    earlier(need["task"])
                elif "complete" in need["status"]:
                    finish(need["task"])
                else:  # it had to go wrong, and for that it was open once
                    values[f"quest:{need['task']}"] = "failed"
                    earlier(need["task"])

        def finish(quest: str) -> None:
            if mark(quest) == "done":
                return
            values[f"quest:{quest}"] = "done"
            t = self.c.tasks[quest]
            earlier(quest)
            for o in wanted(t) if quest == key and not history else ():  # when the earlier ones took their things, nobody knows
                if len(o["items"]) == 1:
                    spent[o["items"][0], o["fir"]] += o["count"] - (min(o["count"], given.get(o["id"], 0)) if o["type"] in GIVEN else 0)
            for trader in t["rewards"]["traders"]:
                if trader in self.c.traders and not self.loyalty(trader):
                    values[f"trader:{trader}"] = 1
            for other in self.c.tasks.values():
                # Only one of two rivals can end well. Your word goes before what was noted earlier.
                if quest in other["fails"] and (mark(other["id"]) != "done" or source == "you" and quest == key):
                    values[f"quest:{other['id']}"] = "failed"

        def settle() -> None:
            while either:
                quest = either.pop()
                if mark(quest) in ("done", "failed"):
                    continue
                if any(mark(rival) == "done" for rival in self.c.tasks[quest]["fails"]):
                    values[f"quest:{quest}"] = "failed"
                    earlier(quest)
                else:
                    finish(quest)

        if status == "done":
            finish(key)
            settle()
            label = f"Completed {task['name']}"
            left = self._hand_over(spent)
            values[f"took:{key}"] = {k: self.s.get(k, 0) - (n or 0) for k, n in left.items()} or None
            values.update(left)
        else:
            if status == "active":  # whoever accepts it has done what comes before. When, and with which things, nobody knows
                earlier(key)
                settle()
            elif status is None and self.s.get(f"quest:{key}") == "done":  # the quests that failed because of it are open again
                for other in self.c.tasks.values():
                    rivals = [r for r in other["fails"] if self.s.get(f"quest:{r}") == "done"]
                    if rivals == [key] and self.s.get(f"quest:{other['id']}") == "failed":
                        values[f"quest:{other['id']}"] = None
                for thing, count in self.s.get(f"took:{key}", {}).items():  # and what it took comes back
                    values[thing] = self.s.get(thing, 0) + count
                values[f"took:{key}"] = None
            values[f"quest:{key}"] = status
            label = {"failed": "Failed", "active": "Accepted"}.get(status, "Reopened") + f" {task['name']}"
        if status in ("active", "done"):  # nobody works for a trader they have not met, nor below the level it takes
            for quest in [q.removeprefix("quest:") for q, v in values.items() if q.startswith("quest:") and v in ("active", "done")]:
                if not self.loyalty(self.c.tasks[quest]["trader"]):
                    values.setdefault(f"trader:{self.c.tasks[quest]['trader']}", 1)
            if source == "game":  # what the quest asks for, you had
                if task["level"] > self.s.get("profile:level", 1):
                    values["profile:level"] = task["level"]
                for need in task["loyalty"]:
                    if need["trader"] in self.c.traders and self.loyalty(need["trader"]) < need["level"]:
                        values[f"trader:{need['trader']}"] = need["level"]
        for item, fir, count in gifts or ():
            thing = f"have:{item}:{int(fir)}"
            values[thing] = (values[thing] or 0 if thing in values else self.s.get(thing, 0)) + count
        change = self.s.change(label, values, source, at)
        after = self.quests()
        moved = [q for q in after if after[q]["status"] != before[q]["status"]]
        return {
            "change": change,
            "label": label,
            "done": [q for q in moved if after[q]["status"] == "done"],
            "opened": [q for q in moved if after[q]["status"] == "open"],
            "failed": [q for q in moved if after[q]["status"] == "failed"],
        }

    def tick(self, quest: str, objective: dict, count: int) -> dict:
        """How far an objective is. Things that are handed over leave the stash with it, and come back
        if it was a mistake: only as many as were taken."""
        ref, item = objective["id"], objective["items"][0] if len(objective["items"]) == 1 else None
        values: dict = {f"obj:{ref}": count or None}
        more = count - min(objective["count"], self.s.get(f"obj:{ref}", 0))
        if objective["type"] in GIVEN and objective in wanted(self.c.tasks[quest]):
            taken = dict(self.s.get(f"took:{ref}", {}))
            if more > 0:
                left = self._hand_over({(item, objective["fir"]): more}) if item else {f"have:any:{ref}": max(0, self.s.get(f"have:any:{ref}", 0) - more) or None}
                for key, now in left.items():
                    taken[key] = taken.get(key, 0) + self.s.get(key, 0) - (now or 0)
                values.update(left)
            else:
                back = -more
                for key in sorted(taken):
                    some = min(back, taken[key])
                    back, taken[key] = back - some, taken[key] - some
                    if some:
                        values[key] = self.s.get(key, 0) + some
            values[f"took:{ref}"] = {k: n for k, n in taken.items() if n} or None
        label = f"Progress on {self.c.tasks[quest]['name']}"
        return {"change": self.s.change(label, values), "label": label}

    def _hand_over(self, spent: dict) -> dict:
        """What is left after giving things away. Where any will do, the ones not found in raid go first."""
        left: dict = {}
        for (item, fir), count in sorted(spent.items(), key=lambda x: not x[0][1]):
            for key in (f"have:{item}:1",) if fir else (f"have:{item}:0", f"have:{item}:1"):
                have = left.get(key, self.s.get(key, 0))
                given = min(have, count)
                if given:
                    left[key], count = have - given, count - given
        return {key: n or None for key, n in left.items()}

    def holds(self, item: str, fir: bool) -> int:
        """How many there are for something that asks for it: found in raid ones are good for everything."""
        return self.s.get(f"have:{item}:1", 0) + (0 if fir else self.s.get(f"have:{item}:0", 0))

    def build(self, station: str, level: int) -> dict:
        s = self.c.hideout[station]
        level = max(self.given(station), min(level, len(s["levels"])))
        current = self.station(station)
        values: dict = {f"hideout:{station}": level}
        if level == current + 1:
            spent: dict = defaultdict(int)
            for need in s["levels"][level - 1]["items"]:
                spent[need["item"], need["fir"]] += need["count"]
            left = self._hand_over(spent)
            values.update(left)
            values[f"took:{station}:{level}"] = {k: self.s.get(k, 0) - (n or 0) for k, n in left.items()} or None
        elif level == current - 1:  # built by mistake: what it took comes back
            for key, count in self.s.get(f"took:{station}:{current}", {}).items():
                values[key] = self.s.get(key, 0) + count
            values[f"took:{station}:{current}"] = None
        label = f"{'Built' if level > current else 'Set'} {s['name']} {level}"
        return {"change": self.s.change(label, values), "label": label}

    # Hideout -------------------------------------------------------------

    def stations(self) -> dict:
        out = {}
        for key, s in self.c.hideout.items():
            current = self.station(key)
            row = {"level": current, "least": self.given(key), "max": len(s["levels"]), "status": "finished", "why": []}
            if current < len(s["levels"]):
                step = s["levels"][current]
                why = [
                    {"kind": "station", "station": r["station"], "level": r["level"]}
                    for r in step["stations"] if self.station(r["station"]) < r["level"]
                ]
                why += [
                    {"kind": "loyalty", "trader": r["trader"], "level": r["level"]}
                    for r in step["loyalty"] if self.loyalty(r["trader"]) < r["level"]
                ]
                missing = [
                    n for n in step["items"]
                    if n["item"] not in MONEY and self.holds(n["item"], n["fir"]) < n["count"]
                ]
                row["why"] = why
                row["missing"] = len(missing)
                row["status"] = "blocked" if why else "gather" if missing else "ready"
            out[key] = row
        return out

    # Items to keep -------------------------------------------------------

    def needs(self, quests: dict, stations: dict, have: dict | None = None) -> dict:
        """Every item still owed to a quest or the hideout. `when` is 0 now, 1 soon, 2 later.
        `have` is for trying other counts."""
        have = self.s.group("have:") if have is None else have
        level = self.s.get("profile:level", 1)
        objectives = self.s.group("obj:")
        rows: dict = {}
        cash: dict = defaultdict(int)

        def owe(items: tuple, fir: bool, count: int, source: dict) -> None:
            if not items or count <= 0:
                return
            if items[0] in MONEY:
                if source["when"] == 0:
                    cash[items[0]] += count
                return
            key = f"{items[0]}:{int(fir)}" if len(items) == 1 else f"any:{source['ref']}"
            row = rows.setdefault(key, {"key": key, "items": list(items), "of": len(items), "fir": fir, "need": 0, "for": []})
            row["need"] += count
            row["for"].append({**source, "count": count})

        gone = self.gone(quests)
        for key, state in quests.items():
            if state["status"] in ("done", "failed", "other") or key in gone:
                continue
            t = self.c.tasks[key]
            karma = [w for w in state["why"] if w["kind"] == "karma"]
            if any(w["value"] < 0 for w in karma):
                continue  # nobody saves up for the quests that Fence keeps for those who cross him
            when = 0 if state["status"] == "open" else 1 if t["opens_at"] <= level + 4 and not karma else 2
            for o in wanted(t):
                left = o["count"] - min(o["count"], objectives.get(o["id"], 0))
                owe(tuple(o["items"]), o["fir"], left, {"kind": "quest", "id": key, "ref": o["id"], "when": when})
        for key, s in self.c.hideout.items():
            current = stations[key]["level"]
            for step in s["levels"][current:]:
                when = 2 if step["level"] > current + 1 else 1 if stations[key]["status"] == "blocked" else 0
                for need in step["items"]:
                    owe((need["item"],), need["fir"], need["count"],
                        {"kind": "hideout", "id": key, "level": step["level"], "ref": key, "when": when})
        for row in rows.values():
            row["for"].sort(key=lambda f: (f["when"], self.c.tasks[f["id"]]["opens_at"] if f["kind"] == "quest" else 0))
            row["when"] = row["for"][0]["when"]
        order = sorted(rows.values(), key=lambda r: (r["when"], not r["fir"], -self._size(r), r["key"]))
        spare = share(order, have)
        return {"rows": order, "cash": dict(cash), "spare": spare}

    def _size(self, row: dict) -> int:
        item = self.c.items[row["items"][0]]
        return item["w"] * item["h"] if row["of"] == 1 else 1

    # Where to go ---------------------------------------------------------

    def plan(self, quests: dict) -> dict:
        level = self.s.get("profile:level", 1)
        objectives = self.s.group("obj:")
        trips = {key: {"id": key, "quests": [], "offers": [], "score": 0.0} for key in self.c.maps}
        anywhere, at_base, ready = [], [], []

        for key, state in quests.items():
            if state["status"] != "open":
                continue
            t = self.c.tasks[key]
            left = [
                o for o in t["objectives"]
                if not o["optional"] and objectives.get(o["id"], 0) < o["count"]
            ]
            raid = [o for o in left if o["raid"]]
            fixed = [o for o in raid if o["places"] and len(o["places"]) < ANYWHERE]
            loose = [o for o in raid if o not in fixed]
            if state.get("offer"):  # nothing counts until it is accepted
                for place in dict.fromkeys(p for o in fixed for p in o["places"]):
                    trips[place]["offers"].append({"quest": key, "objectives": [o["id"] for o in fixed if place in o["places"]]})
                    trips[place]["score"] += 0.2
                continue
            if loose:
                anywhere.append({"quest": key, "objectives": [o["id"] for o in loose]})
            if not left:
                ready.append(key)
            elif not raid:
                at_base.append(key)
            for place in dict.fromkeys(p for o in fixed for p in o["places"]):
                here = [o for o in fixed if place in o["places"]]
                finishes = len(here) == len(raid)
                trip = trips[place]
                keys = [k for n in t["keys"] if place in n["places"] or not n["places"] for k in n["keys"][:1]]
                missing = [k for k in keys if not self.holds(k, False)]
                trip["quests"].append({
                    "quest": key, "objectives": [o["id"] for o in here], "finishes": finishes,
                    "keys": keys,
                    "bring": [
                        {"items": o["items"][:8], "of": len(o["items"]), "count": o["count"] - objectives.get(o["id"], 0)}
                        for o in here if o["type"] in LEAVE_BEHIND | {"useItem"} and o["items"]
                    ],
                })
                trip["score"] += (
                    1 + 0.35 * (len(here) - 1) + (1.0 if finishes else 0)
                    + 0.12 * min(t["reach"], 12) + (0.4 if t["kappa"] else 0) - 0.3 * len(missing)
                )
        for trip in trips.values():
            place = self.c.maps[trip["id"]]
            trip["locked"] = not self.can_go(trip["id"])
            trip["open"] = not trip["locked"] and place["min"] <= level <= place["max"]
            trip["quests"].sort(key=lambda q: (not q["finishes"], -len(q["objectives"])))
            trip["score"] = round(trip["score"] - (0 if trip["open"] else 50 if self.is_next(trip["id"]) else 100), 2)
        order = sorted(trips.values(), key=lambda t: (-t["score"], self.c.maps[t["id"]]["name"]))
        return {"trips": order, "anywhere": anywhere, "base": at_base, "ready": ready}

    # Everything at once --------------------------------------------------

    def state(self) -> dict:
        quests = self.quests()
        stations = self.stations()
        needs = self.needs(quests, stations)
        return {
            "profile": self.profile(),
            "quests": quests,
            "objectives": self.s.group("obj:"),
            "have": self.s.group("have:"),
            "stations": stations,
            "needs": {"cash": needs["cash"], "rows": [{k: v for k, v in r.items() if k != "took"} for r in needs["rows"]]},
            "plan": self.plan(quests),
            "last": self.s.last_change(),
        }


def share(rows: list[dict], have: dict) -> dict:
    """Gives out what there is among those who want it, and returns what is left: item -> [any origin, found in raid].
    A row gets its own count and, as `extra`, what others can spare: things found in raid are good for everything,
    and a list of things of which any will do takes the ones that nobody asked for by name."""
    pool: dict = defaultdict(lambda: [0, 0])
    for key, count in have.items():
        item, _, origin = key.partition(":")
        if item != "any":
            pool[item][int(origin)] += count
    for row in sorted(rows, key=lambda r: (r["of"] > 1, not r["fir"])):
        own, short, extra, row["took"] = have.get(row["key"], 0), row["need"], 0, []
        if row["of"] == 1:
            left = pool[row["items"][0]]
            short -= min(short, own)
            left[row["fir"]] -= row["need"] - short
            row["took"] = row["items"][:1] if short < row["need"] else []
        else:
            short -= min(short, own)
        for item in row["items"]:
            for origin in (1,) if row["fir"] else (0, 1):
                taken = min(short, pool[item][origin]) if item in pool else 0
                if taken > 0:
                    pool[item][origin] -= taken
                    row["took"].append(item)
                    short, extra = short - taken, extra + taken
        row["have"], row["extra"] = own + extra, extra
    return {item: left for item, left in pool.items() if any(left)}


def wanted(task: dict) -> list[dict]:
    """Objectives that take items out of the stash. "Find X" is skipped when the same
    quest also asks to hand X over, so nothing is counted twice."""
    handed = {i for o in task["objectives"] if o["type"] in HAND_IN | LEAVE_BEHIND for i in o["items"]}
    return [
        o for o in task["objectives"]
        if o["items"] and not o["optional"] and (
            o["type"] in {"giveItem", "buildWeapon"} | LEAVE_BEHIND
            or (o["type"] == "findItem" and not handed & set(o["items"]))
        )
    ]


__all__ = ["AT_BASE", "EDITIONS", "Progress"]
