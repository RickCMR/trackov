"""Follows the text logs the game writes. Read-only: it never touches the game process."""

from __future__ import annotations

import json
import logging
import math
import re
import threading
import time
from datetime import datetime
from pathlib import Path

log = logging.getLogger("trackov.gamelogs")

LINE = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\.\d{3})\|[^|]*\|[^|]*\|([^|]*)\|(.*)$")
SCENE = re.compile(r"scene preset path:(\S+\.bundle)")
TRANSIT = re.compile(r"\[Transit\].*RaidId:([0-9a-f]{24})(?:.*?Count:(\d+))?.*Locations:(\S*)")
SHOP = re.compile(r"/trading/api/getTraderAssort/([0-9a-f]{24})\b")
OVER = re.compile(r"^<--- Response .*/client/match/local/end\b")
PRESTIGE = re.compile(r"^<--- Response .*/client/prestige/obtain\b")
BEGUN = re.compile(r"^<--- Response .*/client/game/profile/create\b")
HOSTED = re.compile(r"^---> Request .*/client/match/local/start\b")
STAMP = re.compile(rb"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\.\d{3}")
TALK = re.compile(rb"\[AnimSeqPlayer\] Run lipSync at time [^:\n]*: ([\w' -]+), start:")
# The longest log says two things about the side: a PMC gets their exits just before the raid starts,
# and after a Scav raid the game misses the quests of the PMC.
PMC_EXITS, SCAV_BACK = b"[exfiltration] PMC", b"wasn't found! Side = Pmc"
QUEST_TEMPLATE = re.compile(r"^([0-9a-f]{24})\b")
QUEST_MESSAGE = {10: "active", 11: "failed", 12: "done"}
SILENT = 90 * 60  # no raid is this long, so by then the game crashed
RENEWAL = 15 * 60  # prestige makes a new character too, moments later
FAREWELL = 3  # seconds: who dies looks at the screen for five before the raid closes, who gets out leaves at once


def game_in(folder: Path) -> Path | None:
    """The folder with the game's files, which some installs keep one step down."""
    return next((f for f in (folder, folder / "build") if (f / "EscapeFromTarkov_Data").is_dir()), None)


def find_install(chosen: Path | None = None) -> Path | None:
    """Where the game lives: where you said (a text file with the path), or where the launcher or Steam say."""
    try:
        if chosen and (game := game_in(Path(chosen.read_text("utf-8").strip()))):
            return game
    except (OSError, ValueError):
        pass
    try:
        import winreg
    except ImportError:
        return None
    found = []
    for name in ("EscapeFromTarkov", "Steam App 3932890"):
        for branch in (r"SOFTWARE\WOW6432Node", "SOFTWARE"):
            try:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, rf"{branch}\Microsoft\Windows\CurrentVersion\Uninstall\{name}", 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as key:
                    if game := game_in(Path(winreg.QueryValueEx(key, "InstallLocation")[0])):
                        found.append(game)
            except OSError:
                continue
    return max(found, key=played, default=None)


def played(game: Path) -> float:
    """When it was last opened: who has both keeps the one in use."""
    try:
        return find_logs(game).stat().st_mtime
    except OSError:
        return 0.0


def find_logs(install: Path | None) -> Path | None:
    """The folder appears the first time the game is opened."""
    return install / "Logs" if install else None


NUMBER = r"(-?\d+(?:[.,]\d+)?(?:[eE][-+]?\d+)?)"
STOOD = re.compile("_" + ", ".join([NUMBER] * 3) + "_" + ", ".join([NUMBER] * 4) + r"(?![\d.,])")


def stood(name: str) -> tuple | None:
    """Where the player was and which way they looked, from the name the game gives to a screenshot of a raid:
    "2026-09-04[18-33]_x, y, z_qx, qy, qz, qw_…". As (x, y, z) and the (x, z) of what is ahead, or None for that."""
    if not (found := STOOD.search(name)):
        return None
    x, y, z, *turn = (float(n.replace(",", ".")) for n in found.groups())
    size = math.hypot(*turn)
    if not .9 < size < 1.1:
        return (x, y, z), None
    a, b, c, d = (n / size for n in turn)
    ahead, rise = (2 * (a * c + b * d), 1 - 2 * (a * a + b * b)), 2 * (b * c - a * d)
    if abs(rise) > .995:  # straight up or down: the top of the head says it better
        side = -1 if rise > 0 else 1
        ahead = side * 2 * (a * b - c * d), side * 2 * (b * c + a * d)
    return (x, y, z), ahead


def find_pictures() -> Path | None:
    """Where the game leaves its screenshots. The folder appears with the first one."""
    try:
        import ctypes
        import uuid
        path = ctypes.c_wchar_p()
        documents = uuid.UUID("{FDD39AD0-238F-46AF-ADB4-6C85480369C7}").bytes_le
        if ctypes.windll.shell32.SHGetKnownFolderPath(documents, 0, None, ctypes.byref(path)):
            return None
        folder = Path(path.value) / "Escape from Tarkov" / "Screenshots"
        ctypes.windll.ole32.CoTaskMemFree(path)
        return folder
    except (AttributeError, OSError):
        return None


LAUNCH = re.compile(r"log_\d{4}\.\d+\.\d+_\d+-\d+-\d+")  # and not a copy that somebody keeps there


def written(folder: Path) -> float:
    """When something was last written in a launch."""
    try:
        return max((p.stat().st_mtime for p in folder.glob("*.log")), default=0.0)
    except OSError:
        return 0.0


def launched(folder: Path) -> list[int]:
    """When a launch began, to put them in order. The game writes hours without a leading zero, so 9-50 sorts after 14-16."""
    return [int(n) for n in re.findall(r"\d+", folder.name)]


def stamp(text: str) -> float:
    return datetime.strptime(text, "%Y-%m-%d %H:%M:%S.%f").timestamp()


class Session:
    """One game launch. Turns its lines into raids, quest changes and talks with the traders."""

    def __init__(self, name: str, emit, skimmed: bool = False):
        self.name = name
        self.emit = emit
        self.skimmed = skimmed  # its longest log was read to the end another day, and what it said is known
        self.offsets: dict[Path, int] = {}
        self.tails: dict[Path, str] = {}
        self.modes: list[tuple[float, str]] = []  # since when it was in each mode
        self.scene = self.place = self.raid_id = None
        self.loaded, self.fresh = 0.0, False
        self.raid = None
        self.raids: list[dict] = []
        self.news: list[tuple[dict, dict]] = []  # what to tell once the other logs were read too
        self.shops: set[str] = set()
        self.over: list[float] = []  # when the game closed each raid
        self.hosted: list[float] = []  # when a raid was asked for that runs on this computer
        self.renewed = 0.0  # when it last reached a prestige
        self.exits: list[float] = []
        self.missed: list[float] = []
        self.told = 0.0  # how far the longest log goes
        self.quiet_at = None
        self.last = 0.0
        self.notice = None

    def fresh_lines(self, path: Path) -> bytes:
        size = path.stat().st_size
        start = self.offsets.get(path, 0)
        if size <= start:
            return b""
        with path.open("rb") as handle:
            handle.seek(start)
            chunk = handle.read(size - start)
        # Keep an unfinished last line (and a split UTF-8 character) for the next read.
        cut = chunk.rfind(b"\n") + 1
        self.offsets[path] = start + cut
        return chunk[:cut]

    def feed(self, path: Path) -> None:
        kind = next((k for k in ("push", "backend") if k in path.name), "app")
        read = {"push": self.push_line, "backend": self.backend_line, "app": self.app_line}[kind]
        for line in self.fresh_lines(path).decode("utf-8", "replace").splitlines():
            read(line)
        if kind == "push":
            self.flush_notice(final=False)

    def backend_line(self, line: str) -> None:
        """Only addresses, never what was sent: which trader you visit, when a raid opens and closes, prestige and new characters."""
        if not any(part in line for part in ("/getTraderAssort/", "/match/local/", "/prestige/obtain", "/profile/create")):
            return
        match = LINE.match(line)
        if not match:
            return
        at, _, text = match.groups()
        now = stamp(at)
        if OVER.search(text):
            self.over.append(now)
        elif HOSTED.search(text):
            self.hosted.append(now)
        elif PRESTIGE.search(text) and self.is_pve(now):
            self.renewed = now
            self.shops.clear()  # a new character meets them all again
            self.emit("prestige", {"at": now})
        elif BEGUN.search(text) and self.is_pve(now) and now - self.renewed > RENEWAL:
            self.shops.clear()
            self.emit("begun", {"at": now})
        elif (shop := SHOP.search(text)) and shop[1] not in self.shops and self.is_pve(now):
            self.shops.add(shop[1])
            self.emit("trader", {"trader": shop[1], "at": now})

    def skim(self, path: Path) -> None:
        """The longest log, for the few lines that matter. It takes tens of megabytes, so it is not read line by line."""
        chunk = self.fresh_lines(path)
        for line in TALK.finditer(chunk):
            if (match := STAMP.match(chunk, chunk.rfind(b"\n", 0, line.start()) + 1)) and self.is_pve(at := stamp(match[0].decode())):
                self.emit("talk", {"line": line[1].decode(), "at": at})
        for what, seen in ((PMC_EXITS, self.exits), (SCAV_BACK, self.missed)):
            at = chunk.find(what)
            while at >= 0:
                if match := STAMP.match(chunk, chunk.rfind(b"\n", 0, at) + 1):
                    seen.append(stamp(match[0].decode()))
                at = chunk.find(what, at + 1)
        self.told = last_word(chunk) or self.told

    def app_line(self, line: str) -> None:
        match = LINE.match(line)
        if not match:
            return
        at, _, text = match.groups()
        self.last = now = stamp(at)
        if text.startswith("Session mode:"):
            self.modes.append((now, text.split(":", 1)[1].strip().lower()))
        elif scene := SCENE.search(text):
            self.scene, self.place, self.raid_id, self.loaded, self.fresh = scene[1], None, None, now, False
        elif transit := TRANSIT.search(text):
            self.raid_id = transit[1]
            self.fresh = transit[2] == "0"  # picked on the map screen, not reached by a transit
            self.place = transit[3] or self.place
        elif text.startswith("GameStarted:"):
            self.finish(self.quiet_at or now, moved_on=True)
            self.quiet_at = None
            self.raid = {
                "id": f"{self.raid_id or self.name}-{int(now)}",
                "scene": self.scene, "place": self.place, "started": now, "ended": None,
                "fresh": self.fresh, "side": None, "fate": None, "moved_on": False,
                "loaded": min(self.loaded or now, now), "quiet": None,
            }
            self.raids.append(self.raid)
            self.report()
        elif text.startswith("GC mode switched to Enabled"):
            self.quiet_at = now
        elif self.raid and text.startswith(("PrepareSelectedProfileLocally", "SelectProfile")):
            self.finish(self.quiet_at or now)

    def finish(self, at: float, moved_on: bool = False) -> None:
        """`moved_on`: another raid follows at once, as when leaving by a transit."""
        if self.raid:
            self.raid.update(ended=max(at, self.raid["started"]), quiet=self.quiet_at, moved_on=moved_on)
            self.report()
            self.raid = None

    def check(self, now: float, folder: Path | None = None) -> None:
        """A game that crashed writes nothing more, and its raid would never end."""
        if self.raid and now - max(self.last, self.raid["started"]) > SILENT:
            self.leave(folder)

    def leave(self, folder: Path | None) -> None:
        """The game closed with a raid still open. One that runs on this computer is only handed in at the
        end, so if that did not happen, for the game you never went."""
        if not self.raid:
            return
        since, until = self.raid["loaded"] - 60, self.raid["started"]
        if not self.quiet_at and any(since <= at <= until for at in self.hosted) and not any(at > until for at in self.over):
            self.raid["fate"] = "cut"
        self.finish(self.quiet_at or max([self.last, *(tail(path) for path in (folder.glob("*output_*.log") if folder else ()))]))

    def is_pve(self, at: float) -> bool:
        """What was being played at that moment: one launch may visit both modes."""
        mode = next((m for since, m in reversed(self.modes) if since <= at), self.modes[0][1] if self.modes else "pve")
        return mode == "pve"

    def close(self, folder: Path | None = None) -> None:
        """A newer launch exists, so a raid still open here ended with the last line."""
        self.flush_notice(final=True)
        self.leave(folder)

    def report(self) -> None:
        if self.is_pve(self.raid["started"]):
            self.news.append((self.raid, dict(self.raid)))

    def settle(self, folder: Path | None = None) -> None:
        """Tells what happened, with what the other logs add: the side, and whether you came back alive."""
        if folder and not self.skimmed:
            for path in sorted(folder.glob("*output_*.log")):
                self.skim(path)
        for raid in self.raids:
            if raid["side"] is None:
                raid["side"], raid["looks"] = self.side_of(raid)
            if raid["ended"] and raid["fate"] is None:
                raid["fate"] = self.fate_of(raid)
        news, self.news = self.news, []
        for raid, then in news:
            self.tell(raid, then)
        for raid in self.raids:  # learnt later, with nothing else to say
            if raid.get("said") not in (None, self.about(raid)):
                self.tell(raid, raid)

    @staticmethod
    def about(raid: dict) -> dict:
        return {k: raid[k] for k in ("side", "looks", "fate")}

    def tell(self, raid: dict, then: dict) -> None:
        raid["said"] = self.about(raid)
        self.emit("raid", {k: then[k] for k in ("id", "scene", "place", "started", "ended", "fresh", "moved_on")} | self.about(raid))

    def side_of(self, raid: dict) -> tuple[str | None, str | None]:
        """What it was for sure, and what it looks like meanwhile."""
        if any(raid["loaded"] <= at <= raid["started"] + 5 for at in self.exits):
            return "pmc", "pmc"
        if self.told < raid["started"] + 1:
            return None, None  # not written yet
        # No exits for a PMC, so a Scav. Sure if this version of the game does write them, or if it missed the quests.
        # It misses them as the raid closes, up to a minute before you are back in the menu.
        missed = raid["ended"] and any(raid["started"] < at < raid["ended"] + 30 for at in self.missed)
        return "scav" if self.exits or missed else None, "scav"

    def fate_of(self, raid: dict) -> str | None:
        if raid["moved_on"]:
            return "survived"
        closed = [at for at in self.over if raid["quiet"] and raid["started"] < at <= raid["quiet"]]
        if not closed or raid["quiet"] - closed[-1] > 30:
            return None
        return "died" if raid["quiet"] - closed[-1] > FAREWELL else "survived"

    def push_line(self, line: str) -> None:
        match = LINE.match(line)
        if not match:
            if self.notice:
                self.notice["body"].append(line)
            return
        self.flush_notice(final=True)
        at, _, text = match.groups()
        if text.startswith("Got notification |"):
            self.notice = {"at": stamp(at), "kind": text.split("|", 1)[1].strip(), "body": []}

    def flush_notice(self, final: bool) -> None:
        if not self.notice or not self.notice["body"]:
            if final:
                self.notice = None
            return
        try:
            body = json.loads("\n".join(self.notice["body"]))
        except ValueError:
            if final:
                self.notice = None
            return
        notice, self.notice = self.notice, None
        change = quest_change(body)
        if change and self.is_pve(notice["at"]):
            self.emit("quest", {"quest": change[0], "status": change[1], "at": notice["at"], "gifts": gifts(body)})


def last_word(chunk: bytes) -> float:
    """When the last line of a piece of a log was written."""
    return next((stamp(match[0].decode()) for line in reversed(chunk[-50_000:].splitlines()) if (match := STAMP.match(line))), 0.0)


def tail(path: Path) -> float:
    with path.open("rb") as handle:
        handle.seek(max(0, path.stat().st_size - 50_000))
        return last_word(handle.read().partition(b"\n")[2])


def quest_change(body) -> tuple[str, str] | None:
    """Quest news arrives as a trader message whose template starts with the quest id."""
    message = body.get("message") if isinstance(body, dict) else None
    if not isinstance(message, dict):
        return None
    template = QUEST_TEMPLATE.match(str(message.get("templateId") or ""))
    status = QUEST_MESSAGE.get(message.get("type"))
    return (template[1], status) if template and status else None


def gifts(body: dict) -> list[tuple[str, bool, int]]:
    """What the trader sends along: (item, found in raid, how many). Parts of a thing are not things."""
    sent = body["message"].get("items")
    if not isinstance(sent, dict) or not isinstance(sent.get("data"), list):
        return []
    out = []
    for thing in sent["data"]:
        if isinstance(thing, dict) and isinstance(thing.get("_tpl"), str) and thing.get("parentId") == sent.get("stash"):
            more = thing.get("upd") if isinstance(thing.get("upd"), dict) else {}
            count = more.get("StackObjectsCount", 1)
            if isinstance(count, int) and count > 0:
                out.append((thing["_tpl"], bool(more.get("SpawnedInSession")), count))
    return out


class Watcher(threading.Thread):
    def __init__(self, folder: Path, emit, every: float = 2.0, skimmed=lambda name: False, finished=lambda name: None, first=lambda: None):
        """`skimmed` says whether a launch was read to the end another day, and `finished` is told when one is.
        `first` is called once, before anything is told."""
        super().__init__(daemon=True, name="game-logs")
        self.first = first
        self.folder, self.emit, self.every, self.skimmed, self.finished = folder, emit, every, skimmed, finished
        self.sessions: dict[str, Session] = {}
        self.closed: set[str] = set()
        self.unread: set[str] = set()  # folders that Windows would not let us read, to say it only once
        self.stopping = threading.Event()
        self.anew = threading.Event()

    def launches(self) -> list[Path]:
        return sorted((p for p in self.folder.glob("log_*") if LAUNCH.match(p.name) and p.is_dir()), key=launched)

    def after(self, at: float) -> list[str]:
        """The launches with something in them from then on: the one under way, and those that followed."""
        began = [(datetime(*launched(p)[:6]).timestamp(), p.name) for p in self.launches()]
        return [name for (_, name), later in zip(began, [*(b for b, _ in began[1:]), math.inf]) if later > at]

    def characters(self, until: float) -> list[tuple[str, float]]:
        """When each character began, up to a moment: ("begun" or "prestige", when)."""
        found: list[tuple[str, float]] = []
        for folder in self.launches():
            session = Session(folder.name, lambda kind, event: found.append((kind, event["at"])) if kind in ("begun", "prestige") else None)
            try:
                for pattern in ("*application_*.log", "*backend_*.log"):
                    for path in sorted(folder.glob(pattern)):
                        session.feed(path)
            except OSError:
                continue
        return [f for f in found if f[1] < until]

    def scan(self) -> None:
        if self.anew.is_set():  # tell everything again
            self.anew.clear()
            self.sessions, self.closed = {}, set()
        folders = self.launches()
        # The one being written is the one being played, also when the clock of the PC went back since the one before.
        playing = max((f for f in folders if f.name not in self.closed), key=written, default=None)
        for index, folder in enumerate(folders):
            if folder.name in self.closed:
                continue
            if not (session := self.sessions.get(folder.name)):
                session = self.sessions[folder.name] = Session(folder.name, self.emit, self.skimmed(folder.name))
            try:
                # The application log first: it says when this session was in PvE.
                for pattern in ("*application_*.log", "*backend_*.log", "*push-notifications_*.log"):
                    for path in sorted(folder.glob(pattern)):
                        session.feed(path)
                session.check(time.time(), folder)
                over = index < len(folders) - 1 and folder != playing
                if over:
                    session.close(folder)
                session.settle(folder)
            except OSError as error:  # the other launches can still be read
                if folder.name not in self.unread:
                    self.unread.add(folder.name)
                    log.warning("could not read %s: %s", folder.name, error)
                continue
            if over:
                self.closed.add(folder.name)
                self.finished(folder.name)
                self.sessions.pop(folder.name)

    def run(self) -> None:
        try:
            self.first()
        except Exception:
            log.exception("could not look back in the game logs")
        while not self.stopping.is_set():
            try:
                self.scan()
            except Exception:
                log.exception("could not read the game logs")
            self.stopping.wait(self.every)
