"""Downloads public game data and keeps a local copy, so the app also works offline."""

from __future__ import annotations

import json
import logging
import os
import re
import ssl
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import certifi
import httpx

log = logging.getLogger("trackov.source")

BASE = "https://json.tarkov.dev"
ASSETS = "https://assets.tarkov.dev"
FILES = {
    "tasks": "pve/tasks",
    "tasks_en": "pve/tasks_en",
    "hideout": "pve/hideout",
    "hideout_en": "pve/hideout_en",
    "items": "pve/items",
    "items_en": "pve/items_en",
    "maps": "pve/maps",
    "maps_en": "pve/maps_en",
    "traders": "pve/traders",
    "traders_en": "pve/traders_en",
    "crafts": "pve/crafts",
    "barters": "pve/barters",
}
IMAGE_KEY = re.compile(r"^(?:[0-9a-z]{24}-(?:grid-image|base-image|icon|512)\.webp|station-[a-z-]{2,40}\.png)$")


def connect() -> httpx.Client:
    # The certificates that come with the libraries, and those of Windows: some antivirus programs
    # look into every connection, and only Windows knows the one they sign with.
    trusted = ssl.create_default_context(cafile=certifi.where())
    trusted.load_default_certs()
    how = {"verify": trusted, "timeout": httpx.Timeout(60, connect=10), "follow_redirects": False, "limits": httpx.Limits(max_connections=6)}
    try:
        return httpx.Client(**how)
    except Exception as error:  # a proxy set in this PC of a kind that it cannot use
        log.warning("going without the proxy: %s", error)
        return httpx.Client(**how, trust_env=False)


class Source:
    def __init__(self, folder: Path):
        self.raw = folder / "raw"
        self.images = folder / "images"
        self.raw.mkdir(parents=True, exist_ok=True)
        self.images.mkdir(parents=True, exist_ok=True)
        self.meta_path = self.raw / "_meta.json"
        self.arrived: dict[str, tuple[str | None, bytes]] = {}  # part of a download that did not end yet
        self.silent = 0.0  # until when not to ask for pictures: their server did not answer
        self.absent: set[str] = set()  # pictures that the host does not have
        self.fresh: dict[str, tuple[str | None, bytes]] = {}  # downloaded and not saved yet: name -> its tag and what came
        self.damaged: set[str] = set()  # saved files that cannot be read, to be asked for again
        self.client = connect()

    def meta(self) -> dict:
        try:
            return json.loads(self.meta_path.read_text("utf-8"))
        except (OSError, ValueError):
            return {}

    def complete(self) -> bool:
        return all((self.raw / f"{name}.json").exists() for name in FILES)

    def load(self) -> dict:
        """The saved data, with what was just downloaded in its place."""
        out = {}
        for name in FILES:
            try:
                out[name] = json.loads(self.fresh[name][1] if name in self.fresh else (self.raw / f"{name}.json").read_bytes())["data"]
            except (OSError, ValueError, KeyError, TypeError):
                self.damaged.add(name)
        if self.damaged:
            raise ValueError(f"damaged: {', '.join(sorted(self.damaged))}")
        return out

    def save(self) -> None:
        """Keeps what was downloaded. Only called once the app has managed to read all of it."""
        tags = self.meta().get("etags", {})
        for name, (tag, body) in self.fresh.items():
            write_atomic(self.raw / f"{name}.json", body)
            tags.pop(name, None)
            if tag:
                tags[name] = tag
        self.fresh.clear()
        self.damaged.clear()
        write_atomic(self.meta_path, json.dumps({"etags": tags, "synced": time.time()}).encode())

    def words(self, language: str) -> dict:
        """The names in another language: the game may be in one while the app stays in English. Kept for a week."""
        target = self.raw / f"items_{language}.json"
        if not target.exists() or time.time() - target.stat().st_mtime > 7 * 86400:
            try:
                response = self.client.get(f"{BASE}/pve/items_{language}")
                response.raise_for_status()
                if response.json().get("data"):
                    write_atomic(target, response.content)
            except (httpx.HTTPError, ValueError, OSError) as error:
                log.info("names in %s: %s", language, error)
        try:
            return json.loads(target.read_text("utf-8"))["data"]
        except (OSError, ValueError, KeyError):
            return {}

    def sync(self, progress=lambda done, total: None) -> bool:
        """Fetches whatever changed and holds on to it until `save`. Returns True when at least one file is new."""
        tags = self.meta().get("etags", {})
        done = 0

        def fetch(entry):
            nonlocal done
            name, path = entry
            target = self.raw / f"{name}.json"
            tag = self.arrived[name][0] if name in self.arrived else self.fresh[name][0] if name in self.fresh else tags.get(name) if target.exists() and name not in self.damaged else None
            response = self.client.get(f"{BASE}/{path}", headers={"If-None-Match": tag} if tag else {})
            if response.status_code != 304:
                response.raise_for_status()
                body = response.json()
                if not isinstance(body, dict) or not body.get("data"):
                    raise ValueError(f"{name}: unexpected answer")
                self.arrived[name] = (response.headers.get("etag"), response.content)
            done += 1
            progress(done, len(FILES))

        # All or nothing: half of an update would mix quests of today with traders of yesterday.
        # What did arrive waits here for the rest, so that the next try does not start from nothing.
        with ThreadPoolExecutor(3) as pool:
            for job in [pool.submit(fetch, entry) for entry in FILES.items()]:
                job.result()
        found, self.arrived = self.arrived, {}
        self.damaged -= found.keys()
        self.fresh.update(found)
        if not self.fresh and not self.damaged:
            self.save()  # nothing new, only the hour
        return bool(found)

    def image(self, key: str) -> Path | None:
        """A cached picture; fetched once, from the asset host only."""
        if not IMAGE_KEY.fullmatch(key):
            return None
        target = self.images / key
        if target.exists():
            return target
        if time.monotonic() < self.silent:
            return None
        try:
            response = self.client.get(f"{ASSETS}/{key}", timeout=httpx.Timeout(20, connect=4))
        except httpx.HTTPError as error:
            if isinstance(error, (httpx.ConnectError, httpx.ConnectTimeout)):
                self.silent = time.monotonic() + 60  # or everything would wait for it, one picture after another
            log.info("image %s: %s", key, error)
            return None
        kind = response.headers.get("content-type", "")
        if response.status_code != 200 or not kind.startswith("image/"):
            if response.status_code in (403, 404, 410):
                self.absent.add(key)  # there is none, and asking again will not help
            return None
        try:
            write_atomic(target, response.content)
        except PermissionError:  # two views asked at once, and Windows will not replace the copy that is being read
            if not target.exists():
                raise
        return target


def write_atomic(target: Path, content: bytes) -> None:
    temp = target.with_name(f"{target.name}.{os.getpid()}.{time.monotonic_ns()}.tmp")
    temp.write_bytes(content)
    try:
        os.replace(temp, target)
    except OSError:
        temp.unlink(missing_ok=True)
        raise
