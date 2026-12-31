"""The app's local server: serves the interface, answers it, and pushes live news."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import subprocess
import sys
import threading
import time
import webbrowser
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit

from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response, StreamingResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from . import DATA, ROOT, UI
from .arms import Armoury
from .atlas import Atlas
from .catalog import MONEY, Catalog
from .gamelogs import Watcher, find_install, find_logs, find_pictures, game_in, stood
from .gear import Wardrobe
from .gunsmith import Bench
from .ladder import Ladder
from .lookup import Lookup
from .market import Market
from .places import SAME
from .progress import EDITIONS, Progress
from .source import Source
from .stock import Stock, after, spare, weigh
from .store import Store
from .tour import STOPS, TALKS, heard

log = logging.getLogger("trackov.server")
REFRESH = 30 * 60
JUST_NOW = 10 * 60  # a raid that ended less than this ago is worth a word
LONGEST = 90 * 60  # no raid lasts more: one without an end after this was cut
HEAVIEST = 40_000_000  # bytes of a picture
UNSAVED = "The game data could not be saved. Is the disk full?"
UNREADABLE = "The newest game data could not be read. Trackov keeps the last that could."
LINKS = {"escapefromtarkov.fandom.com", "tarkov.dev"}
LOCAL = {"127.0.0.1", "localhost"}
DRAW = ROOT / "Draw maps.cmd"
SHEET, ZOOM, SPOT = re.compile(r"(plan|aerial|inside)-?\d"), re.compile(r"-1|\d"), re.compile(r"\d{1,3}_\d{1,3}")


class BadRequest(ValueError):
    pass


class App:
    def __init__(self, data: Path = DATA, logs: Path | None = None, follow_logs: bool = True, pictures: Path | None = None):
        self.source = Source(data)
        self.store = Store(data / "progress.db")
        if not self.store.facts and not self.store.last_change():
            self.store.keep({"logs:born": time.time()})  # a new player: what the logs tell of before is history
        self.chosen = data / "game.txt"  # where you say the game is, when it cannot be found
        self.game = install = find_install(self.chosen)
        self.drawing: subprocess.Popen | None = None
        self.draws = data.resolve() == DATA and sys.platform == "win32" and DRAW.exists()
        self.logs = logs or find_logs(install)
        self.stock = Stock(self.source, data / "reader", install, pictures or (find_pictures() if follow_logs else None), self.send, lambda name, at: bool(self.taken(name, at)))
        self.follow_logs = follow_logs
        self.catalog: Catalog | None = None
        self.progress: Progress | None = None
        self.market: Market | None = None
        self.atlas: Atlas | None = None
        self.armoury: Armoury | None = None
        self.bench: Bench | None = None
        self.wardrobe: Wardrobe | None = None
        self.ladder: Ladder | None = None
        self.lookup: Lookup | None = None
        self.watcher: Watcher | None = None
        self.unsaved = False
        self.sync_state = {"busy": False, "done": 0, "total": 0, "error": None, "at": None}
        self.listeners: set[asyncio.Queue] = set()
        self.loop: asyncio.AbstractEventLoop | None = None
        self.stopping = threading.Event()
        self.work = threading.RLock()

    # Life cycle ----------------------------------------------------------

    def start(self) -> None:
        threading.Thread(target=self._keep_fresh, daemon=True, name="data").start()
        threading.Thread(target=self._keep_safe, daemon=True, name="safe").start()
        self.stock.start()

    def _keep_safe(self) -> None:
        while not self.stopping.wait(5):
            try:
                self.store.settle()
            except Exception as error:  # the file may be in use: later, then
                log.info("not settled: %s", error)

    def stop(self) -> None:
        self.stopping.set()
        try:
            self.store.settle()
        except Exception as error:
            log.warning("not settled: %s", error)
        self.stock.stop()
        if self.watcher:
            self.watcher.stopping.set()

    def _keep_fresh(self) -> None:
        if self.source.complete():
            self._open_catalog()
        while not self.stopping.is_set():
            try:
                self.sync()
            except Exception:  # whatever it was, there is another round
                log.exception("sync")
                self.sync_state["busy"] = False
            self.stopping.wait(REFRESH if self.catalog else 20)

    def _open_catalog(self) -> None:
        """Puts new data to use, all of it or none: with something odd in it, the last good data stays."""
        self.unsaved = False
        try:
            catalog = Catalog(self.source.load())
            progress = Progress(catalog, self.store)
            progress.follows = self.follow_logs and bool(self.logs)
            market = Market(catalog, progress)
            atlas = Atlas(catalog, self.source.raw.parent / "plans")
            armoury, bench = Armoury(catalog, market), Bench(catalog, market)
            wardrobe, ladder = Wardrobe(catalog, market), Ladder(catalog, progress, market)
            lookup = Lookup(catalog, progress, market, atlas, armoury, wardrobe)
            progress.state()
        except Exception:
            log.exception("the game data could not be read")
            self.sync_state["error"] = UNREADABLE
            return
        before = self.catalog and self._shape()
        with self.work:
            self.progress, self.market, self.atlas, self.armoury, self.bench = progress, market, atlas, armoury, bench
            self.wardrobe, self.ladder, self.lookup = wardrobe, ladder, lookup
            self.stock.use(catalog)
            self.catalog = catalog  # last, because having it means that the rest is there
            self.store.move_raids({old: new for old, new in SAME.items() if old not in catalog.maps and new in catalog.maps})
        if self.source.fresh:
            self._keep()
        self.sync_state["at"] = self.source.meta().get("synced")
        # Most of the time only prices moved, and then nobody has to be taken away from what they were doing.
        self.send("prices" if before == self._shape() else "catalog", {})
        self._follow()
        threading.Thread(target=self._draw_plans, daemon=True, name="plans").start()

    def _keep(self) -> None:
        """Saves the data in use. If the disk is full, it is still in use, and saved another time."""
        try:
            self.source.save()
            self.unsaved = False
        except OSError as error:
            log.warning("the game data could not be saved: %s", error)
            self.unsaved = True
            self.sync_state["error"] = UNSAVED

    def _follow(self) -> None:
        if self.follow_logs and self.logs and not self.watcher:
            # Read again when there are more talks to look for. The "read:" marks of before are not to be trusted:
            # launches were out of order, and one in the middle of its raids could be taken for finished.
            done = lambda name: f"whole:{len(TALKS)}:{name}"
            self.watcher = Watcher(self.logs, self.from_game, skimmed=lambda name: self.store.seen(done(name)), finished=lambda name: self.store.first_time(done(name)), first=self.look_back)
            self.watcher.start()

    def look_back(self) -> None:
        """The logs of a new player may go back further than their character, and what an earlier one did is not theirs."""
        if "logs:since" in self.store.facts or not self.store.get("logs:born"):
            return
        past = self.watcher.characters(self.store.born())
        with self.work:
            prestige = min(sum(kind == "prestige" for kind, _ in past), self.catalog.max_prestige)
            self.store.keep({"logs:since": past[-1][1] if past else 0, "profile:prestige": max(prestige, self.store.get("profile:prestige", 0))})
        self.send("progress", {})

    def settle(self, folder: str) -> dict:
        """Where you say the game is: its folder, the one above or one inside."""
        try:
            place = Path(folder)
            near = [place, *place.parents[:2], *(p for p in place.iterdir() if p.is_dir())] if place.is_absolute() and place.is_dir() else []
            game = next((g for p in near if (g := game_in(p))), None)
        except (OSError, ValueError):
            game = None
        if not game:
            raise BadRequest("Escape from Tarkov is not in that folder.")
        self.chosen.write_text(str(game), "utf-8")
        self.game, self.logs = game, find_logs(game)
        self.stock.bring(game)
        if self.watcher:
            self.watcher.stopping.set()
            self.watcher = None
        self.progress.follows = self.follow_logs
        self._follow()
        self.send("catalog", {})
        return {}

    def undrawn(self) -> int:
        """How many maps are still without a drawing of their own."""
        return sum(not (self.atlas.drawings / place / "map.json").exists() for place in {SAME.get(m, m) for m in self.catalog.maps})

    def draw(self) -> dict:
        """Opens the window that draws the maps. It goes on by itself, even with Trackov closed."""
        if not (self.draws and self.game):
            raise BadRequest("The maps cannot be drawn from here.")
        if not self.drawing or self.drawing.poll() is not None:
            self.drawing = subprocess.Popen([str(DRAW)], cwd=ROOT, env={**os.environ, "TRACKOV_OPEN": "1"}, creationflags=subprocess.CREATE_NEW_CONSOLE)
            threading.Thread(target=lambda job: (job.wait(), self.send("catalog", {})), args=(self.drawing,), daemon=True, name="drawing").start()
        return {}

    def _shape(self) -> str:
        """All that the interface is told at the start."""
        return json.dumps({k: v for k, v in self.boot().items() if k != "sync"}, sort_keys=True)

    def _draw_plans(self) -> None:
        atlas = self.atlas
        for place in list(self.catalog.maps):
            if self.stopping.is_set() or atlas is not self.atlas:
                return
            try:
                atlas.page(place)
            except Exception:
                log.exception("plan of %s", place)

    def sync(self) -> None:
        if self.sync_state["busy"]:
            return
        self.sync_state.update(busy=True, done=0, error=None)
        self.send("sync", self.sync_state)

        def step(done: int, total: int) -> None:
            self.sync_state.update(done=done, total=total)
            self.send("sync", self.sync_state)

        try:
            changed = self.source.sync(step)
            if self.unsaved and not changed:
                self._keep()
                self.sync_state["at"] = self.source.meta().get("synced")
            elif self.source.fresh and not changed:
                self.sync_state["error"] = UNREADABLE  # still the same that could not be read
            elif not changed:
                self.sync_state["at"] = self.source.meta().get("synced")
        except Exception as error:
            log.warning("sync failed: %s", error)
            changed = False
            self.sync_state["error"] = UNSAVED if isinstance(error, OSError) else "Could not reach the game data service."
        self.sync_state["busy"] = False
        if changed or (self.catalog is None and not self.source.fresh and self.source.complete()):
            self._open_catalog()
        self.send("sync", self.sync_state)

    # News for the interface ----------------------------------------------

    def send(self, kind: str, data) -> None:
        if self.loop and not self.loop.is_closed():
            text = f"event: {kind}\ndata: {json.dumps(data)}\n\n"
            for queue in list(self.listeners):
                self.loop.call_soon_threadsafe(queue.put_nowait, text)

    def from_game(self, kind: str, event: dict) -> None:
        with self.work:
            since = self.store.get("logs:since", 0)
            if kind == "raid":
                if event["started"] < since:
                    return
                place = self.catalog.scenes.get(event["scene"]) or self.catalog.places.get((event["place"] or "").lower())
                place = SAME.get(place, place)  # by night, or for higher levels: still the same place
                raid = {k: event[k] for k in ("id", "started", "ended", "side", "fate")} | {"map": place}
                self.store.save_raid(raid)
                self.send("raid", {**raid, "side": raid["side"] or event["looks"]})
                # A PMC that went there from the map screen can go there. After a transit, or as a Scav, who knows.
                if raid["side"] == "pmc" and event["fresh"] and place in self.catalog.maps and not self.progress.can_go(place) and self.store.first_time(f"went:{place}:{since}"):
                    self.unlock(f"{self.catalog.maps[place]['name']} is open", {f"map:{place}": True}, raid["started"])
                if raid["ended"] and raid["fate"] != "cut" and not event.get("moved_on") and time.time() - raid["ended"] < JUST_NOW and self.store.first_time(f"back:{raid['id']}"):
                    self.send("back", raid)
            elif kind in ("prestige", "begun") and event["at"] > max(since, self.store.born(), self.store.get(f"logs:{kind}", 0)):
                self.store.keep({f"logs:{kind}": event["at"]})
                self.send("progress", {})
            elif kind == "talk" and event["at"] >= since and (stop := heard(event["line"])) and self.store.first_time(f"heard:{stop}:{since}"):
                # Traders open the maps by talking. Only once, in case you know better.
                places = [m for m in STOPS[stop].maps if m in self.catalog.maps and not self.progress.can_go(m)]
                if places:
                    self.unlock(f"{self.catalog.maps[places[0]]['name']} is open", {f"map:{m}": True for m in places}, event["at"])
            elif kind == "trader" and event["trader"] in self.catalog.traders and event["at"] >= since:
                # Whoever sees their goods has met them. Only once, in case you know better.
                if not self.progress.loyalty(event["trader"]) and self.store.first_time(f"met:{event['trader']}:{since}"):
                    self.unlock(f"Met {self.catalog.traders[event['trader']]['name']}", {f"trader:{event['trader']}": 1}, event["at"])
            elif kind == "quest" and event["quest"] in self.catalog.tasks and event["at"] >= since:
                if self.store.seen_quest(event["quest"], event["status"], event["at"]):
                    return
                if self.store.get(f"quest:{event['quest']}") == "done" and event["status"] == "active":
                    return
                # What came before Trackov was sold or used long ago, for all it knows.
                sent = event.get("gifts", ()) if event["at"] >= self.store.born() else ()
                gifts = [(i, fir, n) for i, fir, n in sent if i in self.catalog.items and i not in MONEY]
                moved = self.progress.set_quest(event["quest"], event["status"], source="game", gifts=gifts, at=event["at"])
                self.send("progress", moved)

    def taken(self, name: str, at: float) -> tuple | None:
        """The raid a screenshot was taken in and where the player stood, if it says so."""
        spot = stood(name)
        raid = spot and next((r for r in self.store.raids() if r["started"] <= at <= (r["ended"] or r["started"] + LONGEST)), None)
        return (raid, spot) if raid else None

    def where(self) -> dict | None:
        """Where the player is in the raid going on, as of their last screenshot."""
        raid = next(iter(self.store.raids()), None)
        if not raid or raid["ended"] or raid["map"] not in self.catalog.maps or not self.stock.pictures:
            return None
        shots = self.stock.look()
        for path in sorted(shots, key=shots.get, reverse=True):
            if shots[path] < raid["started"]:
                break
            if (seen := self.taken(path.name, shots[path])) and (spot := self.atlas.stand(raid["map"], *seen[1])):
                return {"raid": raid["id"], "map": raid["map"], "taken": shots[path], **spot}
        return None

    def unlock(self, label: str, values: dict, at: float) -> None:
        before = self.progress.quests()
        self.store.change(label, values, source="game", at=at)
        self.send("progress", {"label": label, **opened(before, self.progress.quests())})

    # Requests ------------------------------------------------------------

    def boot(self) -> dict:
        c = self.catalog
        if not c:
            return {"ready": False, "sync": self.sync_state}
        used = {i for t in c.tasks.values() for o in t["objectives"] for i in o["items"]}
        used |= {k for t in c.tasks.values() for n in t["keys"] for k in n["keys"]}
        used |= {i for t in c.tasks.values() for i, _ in t["rewards"]["items"]} | {i for t in c.tasks.values() for i in t["rewards"]["offers"]}
        used |= {i["item"] for s in c.hideout.values() for step in s["levels"] for i in step["items"]}
        used |= {k for m in c.maps.values() for k in m["access"]}
        for deal in c.raw["crafts"]:
            used |= {deal["productItem"]["item"], *(n["item"] for n in deal["requiredItems"])}
        for deal in c.raw["barters"]:
            used |= {deal["offeredItem"]["item"], *(n["item"] for n in deal["requiredItems"])}
        for m in c.raw["maps"]["maps"].values():
            used |= {k["key"] for k in m["locks"] if k.get("key")}
        return {
            "ready": True, "sync": self.sync_state, "logs": bool(self.logs) and self.follow_logs,
            "undrawn": self.undrawn() if self.draws and self.game else 0,
            "editions": list(EDITIONS), "maxLevel": c.max_level, "maxPrestige": c.max_prestige, "fleaLevel": c.flea_level,
            "traders": c.traders, "maps": c.maps, "tasks": c.tasks, "hideout": c.hideout, "slots": c.slots, "questItems": c.quest_items,
            "items": {i: brief(c.items[i]) for i in used if i in c.items},
            "bosses": {b["id"]: b["name"] for b in self.armoury.people.values() if b["group"] != "guard"},
            "guns": {g: {"photo": x["photo"], **{k: self.catalog.items[g][k] for k in ("name", "short")}} for g, x in self.armoury.guns.items()},
        }

    def change(self, body: dict) -> dict:
        c, p, s = self.catalog, self.progress, self.store
        op = body.get("op")
        moved: dict = {}
        if op == "quest":
            quest, status = known(body.get("id"), c.tasks), body.get("status")
            if status not in ("done", "failed", "active", None):
                raise BadRequest("status")
            moved = p.set_quest(quest, status)
        elif op == "objective":
            quest = known(body.get("quest"), c.tasks)
            objective = next((o for o in c.tasks[quest]["objectives"] if o["id"] == body.get("id")), None)
            if not objective:
                raise BadRequest("objective")
            count = whole(body.get("count"), 0, objective["count"])
            moved = p.tick(quest, objective, count)
        elif op == "have":
            key = str(body.get("key"))
            first, _, rest = key.partition(":")
            if not (first in c.items and rest in ("0", "1")) and not (first == "any" and len(rest) == 24):
                raise BadRequest("item")
            count = whole(body.get("count"), 0, 99999)
            name = c.items[first]["short"] if first in c.items else "items"
            s.change(f"{name}: {count}", {f"have:{key}": count or None})
        elif op == "own":  # one or none, wherever it came from
            item = known(body.get("id"), c.items)
            s.change(f"{c.items[item]['short']}: {'got it' if body.get('own') else 'none'}", {f"have:{item}:0": 1 if body.get("own") else None, f"have:{item}:1": None})
        elif op == "stock":
            mode, rows, clear = counted(body, c.items)
            have = s.group("have:")
            now = after(have, rows, mode, clear)
            total = sum(r["count"] for r in rows)
            label = f"{'Counted the stash' if mode == 'stash' else 'Back from the raid'}: {total:,} {'thing' if total == 1 else 'things'}"
            s.change(label, {f"have:{k}": now.get(k) for k in {*have, *now}})
            self.stock.done()
            moved = {"label": label}
        elif op == "hideout":
            moved = p.build(known(body.get("id"), c.hideout), whole(body.get("level"), 0, 99))
        elif op == "trader":
            trader = known(body.get("id"), c.traders)
            level = whole(body.get("level"), 0, len(c.traders[trader]["levels"]))
            before = p.quests()
            s.change(f"{c.traders[trader]['name']} loyalty {level}", {f"trader:{trader}": level})
            moved = opened(before, p.quests())
        elif op == "map":
            place, is_open = known(body.get("id"), c.maps), bool(body.get("open"))
            before = p.quests()
            label = f"{c.maps[place]['name']} is {'open' if is_open else 'locked'}"
            s.change(label, {f"map:{place}": is_open})
            moved = {"label": label, **opened(before, p.quests())}
        elif op == "standing":
            trader, value = known(body.get("id"), {*self.ladder.steps, self.ladder.fence}), body.get("value")
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not -20 <= value <= 20:
                raise BadRequest("reputation")
            off = round(value - p.earned(trader), 2)
            before = p.quests()
            s.change(f"{c.traders[trader]['name']} reputation {value:g}", {f"standing:{trader}": off or None})
            moved = opened(before, p.quests())
        elif op == "profile":
            values = {}
            if "level" in body:
                values["profile:level"] = whole(body["level"], 1, c.max_level)
            if "faction" in body:
                values["profile:faction"] = known(body["faction"], {"USEC", "BEAR"})
            if "edition" in body:
                values["profile:edition"] = known(body["edition"], EDITIONS)
            if "prestige" in body:
                values["profile:prestige"] = whole(body["prestige"], 0, c.max_prestige)
            if "lights" in body:
                s.keep({"profile:lights": bool(body["lights"])})
            before = p.quests()
            label = f"Level {values['profile:level']}" if "profile:level" in values else "Profile"
            if {"faction", "edition"} & body.keys() and not (s.get("profile:faction") and s.get("profile:edition")):
                s.keep(values)  # the first answers are where it all starts: there is nothing before them to go back to
            else:
                s.change(label, values)
            moved = opened(before, p.quests())
        elif op == "undo":
            moved = {"undone": s.undo()}
        elif op in ("prestige", "reset"):
            level = s.get("profile:prestige", 0) + 1 if op == "prestige" else 0
            if level > c.max_prestige:
                raise BadRequest("prestige")
            # A new character since the moment the game says, and what you did with it already is told again.
            said = s.get("logs:prestige" if level else "logs:begun")
            at, label = said or time.time(), f"Prestige {level}" if level else "Started over"
            values = {k: None for k in list(s.facts) if k not in ("profile:faction", "profile:edition", "profile:lights", "logs:born")}
            moved = {"label": label, "change": s.change(label, {**values, "profile:prestige": level or None, "logs:since": at})}
            if said or level:
                self.stock.done(at)
            if self.watcher:
                s.forget(at, self.watcher.after(at))
                self.watcher.anew.set()
        else:
            raise BadRequest("op")
        return {"moved": moved, "state": p.state()}


def opened(before: dict, after: dict) -> dict:
    return {"opened": [q for q in after if after[q]["status"] == "open" and before[q]["status"] != "open"]}


def counted(body: dict, items: dict) -> tuple[str, list[dict], bool]:
    """What the player says there is, after looking it over."""
    rows = body.get("rows")
    if not isinstance(rows, list) or len(rows) > 5000 or not all(isinstance(r, dict) for r in rows):
        raise BadRequest("rows")
    rows = [{"item": known(r.get("item"), items), "fir": bool(r.get("fir")), "count": whole(r.get("count"), 0, 99999)} for r in rows]
    return known(body.get("mode"), {"stash", "raid"}), [r for r in rows if r["count"] and r["item"] not in MONEY], bool(body.get("clear"))


def brief(item: dict) -> dict:
    return {k: item[k] for k in ("id", "name", "short", "w", "h")}


def known(value, options):
    if not isinstance(value, str) or value not in options:
        raise BadRequest(f"unknown value {value!r}")
    return value


def whole(value, low: int, high: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise BadRequest("expected a whole number")
    return max(low, min(high, value))


# Only our own files run as programs, whatever a name in the data says, and no other page can show this one
# inside itself. The window needs `eval` to hand its answers over.
RULES = (b"content-security-policy", b"script-src 'self' 'unsafe-eval'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")


class OnlyFromHere:
    """Refuses other websites: the page must be ours and must be opened on this computer."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            headers = {k.decode("latin-1"): v.decode("latin-1") for k, v in scope["headers"]}
            host = headers.get("host", "")
            origin = headers.get("origin")
            if host.rsplit(":", 1)[0] not in LOCAL or (origin and urlsplit(origin).netloc != host):
                return await Response("Not allowed", 403)(scope, receive, send)

        async def ruled(message):
            if message["type"] == "http.response.start":
                message = {**message, "headers": [*message.get("headers", []), RULES]}
            await send(message)

        await self.app(scope, receive, ruled)


def create(app: App) -> Starlette:
    def needs_data(handler):
        async def wrapped(request: Request) -> Response:
            if not app.catalog:
                return JSONResponse({"error": "The game data is still loading."}, 503)
            try:
                return JSONResponse(await run_in_threadpool(locked, handler, request, await body_of(request)))
            except BadRequest as error:
                return JSONResponse({"error": str(error)}, 400)
        return wrapped

    def locked(handler, request, body):
        with app.work:
            return handler(request, body)

    async def body_of(request: Request) -> dict:
        if request.method != "POST":
            return {}
        try:
            body = await request.json()
        except ValueError:
            raise BadRequest("expected JSON") from None
        if not isinstance(body, dict):
            raise BadRequest("expected an object")
        return body

    def flea(request: Request) -> bool:
        choice = request.query_params.get("flea")
        return app.market.flea_open() if choice not in ("0", "1") else choice == "1"

    def place(request: Request):
        return app.atlas.page(known(request.path_params["place"], app.catalog.maps))

    def items(request: Request, _):
        rows = app.market.search(request.query_params.get("q", "")[:80], flea(request))
        keep = app.lookup.keep([r["id"] for r in rows])
        return {"rows": [{**r, **keep[r["id"]]} for r in rows], "items": {r["id"]: brief(app.catalog.items[r["id"]]) for r in rows}}

    def arms(*_):
        found = app.armoury.all()
        rows = app.wardrobe.all()
        worn = {i for r in rows for i in (r["id"], *r["finishes"], *r["usual"])}
        return {
            **found, "gear": [{k: v for k, v in r.items() if k != "fits"} | {"plated": bool(r["fits"])} for r in rows],
            "senses": app.atlas.senses([b["id"] for b in found["bosses"]]),
            "wear": app.wardrobe.wear(found["bosses"], rows), "items": found["items"] | {i: brief(app.catalog.items[i]) for i in worn if i in app.catalog.items},
        }

    async def build(request: Request) -> Response:
        """Finding a build takes a second or two, so the rest of the app does not wait for it."""
        if not app.catalog:
            return JSONResponse({"error": "The game data is still loading."}, 503)
        order, now = request.query_params.get("order"), request.query_params.get("now") != "0"

        def work() -> dict:
            with app.work:
                bench = app.bench
                answer = bench.ask(known(order, bench.orders), now)
            answer = answer() if callable(answer) else answer
            return {**answer, **bench.names(answer)}
        try:
            return JSONResponse(await run_in_threadpool(work))
        except BadRequest as error:
            return JSONResponse({"error": str(error)}, 400)

    def names(some) -> dict:
        return {i: brief(app.catalog.items[i]) for i in some if i in app.catalog.items}

    def stock(_, body):
        if body:
            try:
                app.stock.do(str(body.get("op")), body)
            except ValueError:
                raise BadRequest("op") from None
        state = app.stock.state()
        return {**state, "items": names({i for t in state["things"] for i in (t["item"], *t["others"]) if i})}

    def weighed(request, body):
        mode, rows, clear = counted(body, app.catalog.items)
        return weigh(app.progress, app.lookup, app.market, rows, mode, clear, flea(request))

    def left_over(request, _):
        rows = spare(app.progress, app.lookup, app.market, flea(request))
        return {"rows": rows, "items": names(r["item"] for r in rows)}

    async def new_picture(request: Request) -> Response:
        data = b""
        async for part in request.stream():
            data += part
            if len(data) > HEAVIEST:
                return JSONResponse({"error": "That picture is too large."}, 413)
        if not app.catalog or not data:
            return JSONResponse({"error": "The game data is still loading." if data else "That picture is empty."}, 400)
        return JSONResponse({"id": app.stock.add(request.query_params.get("name", "Pasted picture"), data)})

    async def cut_out(request: Request) -> Response:
        data = app.stock.crop(request.path_params["key"])
        return Response(data, media_type="image/webp", headers={"cache-control": "no-store"}) if data else Response(status_code=404)

    def raid(_, body):
        if isinstance(body.get("gone"), bool):
            app.store.remove_raid(str(body.get("id")), body["gone"])
            return {"raids": app.store.raids()}
        outcome, side = body.get("outcome"), body.get("side")
        if outcome not in (None, "survived", "died", "ran", "cut"):
            raise BadRequest("outcome")
        if side not in (None, "pmc", "scav"):
            raise BadRequest("side")
        app.store.annotate_raid(str(body.get("id")), outcome, str(body.get("note") or "")[:500], side)
        return {"raids": app.store.raids()}

    def link(_, body):
        url = str(body.get("url"))
        parts = urlsplit(url)
        if parts.scheme != "https" or parts.netloc not in LINKS:
            raise BadRequest("link")
        webbrowser.open(url)
        return {}

    async def boot(_: Request) -> Response:
        return JSONResponse(await run_in_threadpool(app.boot))

    async def sync(_: Request) -> Response:
        threading.Thread(target=app.sync, daemon=True).start()
        return JSONResponse({})

    async def picture(request: Request) -> Response:
        key = request.path_params["key"]
        item = app.catalog.items.get(key[:24]) if app.catalog else None
        path = await run_in_threadpool(app.source.image, item["art"] + key[24:] if item else key)
        if not path:
            return Response(status_code=404)
        return FileResponse(path, headers={"cache-control": "max-age=31536000, immutable"})

    async def tile(request: Request) -> Response:
        part = request.path_params
        good = app.atlas and part["place"] in app.catalog.maps and SHEET.fullmatch(part["sheet"]) and ZOOM.fullmatch(part["zoom"]) and SPOT.fullmatch(part["spot"])
        path = app.atlas.tile(part["place"], part["sheet"], part["zoom"], part["spot"]) if good else None
        if not path:
            return Response(status_code=404)
        return FileResponse(path, headers={"cache-control": "max-age=31536000, immutable"})

    async def events(request: Request) -> Response:
        queue: asyncio.Queue = asyncio.Queue()
        app.listeners.add(queue)

        async def stream():
            try:
                yield ": hello\n\n"
                while not app.stopping.is_set():
                    try:
                        yield await asyncio.wait_for(queue.get(), 15)
                    except asyncio.TimeoutError:
                        yield ": still here\n\n"
            finally:
                app.listeners.discard(queue)

        return StreamingResponse(stream(), media_type="text/event-stream", headers={"cache-control": "no-store"})

    async def page(_: Request) -> Response:
        return FileResponse(UI / "index.html", headers={"cache-control": "no-store"})

    class Fresh(StaticFiles):
        def file_response(self, *args, **kwargs):
            response = super().file_response(*args, **kwargs)
            response.headers["cache-control"] = "no-cache"
            return response

    @asynccontextmanager
    async def life(_):
        app.loop = asyncio.get_running_loop()
        app.start()
        yield
        app.stop()

    routes = [
        Route("/", page),
        Route("/api/boot", boot),
        Route("/api/state", needs_data(lambda r, b: app.progress.state())),
        Route("/api/change", needs_data(lambda r, b: app.change(b)), methods=["POST"]),
        Route("/api/maps/{place}", needs_data(lambda r, b: place(r))),
        Route("/api/crafts", needs_data(lambda r, b: app.market.crafts(flea(r)))),
        Route("/api/barters", needs_data(lambda r, b: app.market.barters(flea(r)))),
        Route("/api/items", needs_data(items)),
        Route("/api/item/{id}", needs_data(lambda r, b: app.lookup.item(known(r.path_params["id"], app.catalog.items)))),
        Route("/api/traders", needs_data(lambda r, b: app.ladder.all())),
        Route("/api/arms", needs_data(arms)),
        Route("/api/builds", needs_data(lambda r, b: {"orders": app.bench.list(), "items": {i: brief(app.catalog.items[i]) for o in app.bench.orders.values() for i in (o["weapon"], *o["all"])}})),
        Route("/api/build", build),
        Route("/api/stock", needs_data(stock), methods=["GET", "POST"]),
        Route("/api/stock/picture", new_picture, methods=["POST"]),
        Route("/api/stock/weigh", needs_data(weighed), methods=["POST"]),
        Route("/api/spare", needs_data(left_over)),
        Route("/cut/{key}.webp", cut_out),
        Route("/api/raids", needs_data(lambda r, b: {"raids": app.store.raids()})),
        Route("/api/raid", needs_data(raid), methods=["POST"]),
        Route("/api/where", needs_data(lambda r, b: {"where": app.where()})),
        Route("/api/history", needs_data(lambda r, b: app.store.history("game"))),
        Route("/api/open", needs_data(link), methods=["POST"]),
        Route("/api/draw", needs_data(lambda r, b: app.draw()), methods=["POST"]),
        Route("/api/game", needs_data(lambda r, b: app.settle(str(b.get("folder")))), methods=["POST"]),
        Route("/api/sync", sync, methods=["POST"]),
        Route("/api/events", events),
        Route("/img/{key}", picture),
        Route("/map/{place}/{sheet}/{zoom}/{spot}.webp", tile),
        Mount("/ui", Fresh(directory=UI)),
    ]
    site = Starlette(routes=routes, lifespan=life)
    site.add_middleware(OnlyFromHere)
    return site
