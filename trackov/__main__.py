"""Starts Trackov: the local server plus its own window."""

from __future__ import annotations

import argparse
import ctypes
import http.client
import json
import logging
import socket
import sqlite3
import sys
import threading
import time
import urllib.error
import urllib.request
from logging.handlers import RotatingFileHandler
from pathlib import Path

from . import DATA, ROOT  # the rest comes later, when there is somewhere to say that it is missing

PORT = 47218  # always the same address, so the page keeps its small preferences


def already_running(port: int, patience: float = 12) -> bool:
    """Whether what holds the port is another Trackov, whose window is then shown. It may have been
    started a moment ago, so its window and even its first answer can take a little."""
    from .window import bring_forward

    ours, until = False, time.monotonic() + patience
    while not bring_forward():
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/boot", timeout=2) as answer:
                ours = "ready" in json.load(answer)
        except (urllib.error.HTTPError, http.client.HTTPException, ValueError):
            return False  # somebody else's
        except OSError:
            if ours:
                return False  # it was closing, and now it is gone
        if time.monotonic() > until:
            return ours
        time.sleep(0.25)
    return True


class Notes(logging.Formatter):
    """The log may end up in a message to a friend, so it does not say how your Windows user is called."""

    def format(self, record: logging.LogRecord) -> str:
        home = str(Path.home())
        return super().format(record).replace(home, "~").replace(home.replace("\\", "\\\\"), "~").replace(home.replace("\\", "/"), "~")


def main() -> None:
    parser = argparse.ArgumentParser(prog="trackov")
    parser.add_argument("--serve", action="store_true", help="only the server, without a window")
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--data", type=Path, default=DATA, help="where progress and downloads are kept")
    parser.add_argument("--check", action="store_true", help="whether everything it needs is installed, and nothing else")
    args = parser.parse_args()
    if args.check:
        return check()

    args.data.mkdir(parents=True, exist_ok=True)
    handlers: list[logging.Handler] = [RotatingFileHandler(args.data / "trackov.log", maxBytes=500_000, backupCount=1, encoding="utf-8")]
    if sys.stderr:
        handlers.append(logging.StreamHandler())
    for handler in handlers:
        handler.setFormatter(Notes("%(asctime)s %(levelname)s %(name)s %(message)s"))
    logging.basicConfig(level=logging.INFO, handlers=handlers)
    logging.getLogger("httpx").setLevel(logging.WARNING)

    import uvicorn

    from .server import App, create

    listener = socket.socket()
    try:
        listener.bind(("127.0.0.1", args.port or (0 if args.serve else PORT)))
    except OSError:
        if args.port:
            raise
        if already_running(PORT):  # one Trackov at a time: they would share the same progress
            return
        try:
            listener.bind(("127.0.0.1", PORT))
        except OSError:
            listener.bind(("127.0.0.1", 0))
    port = listener.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(create(App(args.data)), log_config=None, access_log=False, timeout_graceful_shutdown=1))
    if args.serve:
        print(f"http://127.0.0.1:{port}", flush=True)
        server.run(sockets=[listener])
        return

    thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
    thread.start()
    while not server.started and thread.is_alive():
        time.sleep(0.02)
    if not server.started:
        raise RuntimeError("the local server did not start")

    from .window import open_window

    open_window(f"http://127.0.0.1:{port}/", ROOT, args.data)
    server.should_exit = True
    thread.join(3)


def check() -> None:
    try:
        import webview.platforms.winforms  # noqa: F401

        from . import server, window  # noqa: F401
        from .cartography import build  # noqa: F401
    except Exception as error:
        sys.exit(f"Not complete: {error}")


def tell(error: Exception) -> None:
    """There is no console to show why it did not start, so it goes to the log and to a message."""
    log = logging.getLogger("trackov")
    log.critical("Trackov could not start", exc_info=error)
    if type(error).__name__ == "Missing":
        said = str(error)
    elif isinstance(error, sqlite3.DatabaseError):
        said = f"Your progress cannot be read ({error}).\n\nIt is in data\\progress.db. If you keep a copy, delete the files there whose name starts with progress.db and put the copy in their place. To start from nothing, give it another name."
    else:
        said = f"Trackov could not start ({type(error).__name__}: {error}).\n\nRun Install again. If it goes on, data\\trackov.log says why."
    if sys.platform == "win32":
        ctypes.windll.user32.MessageBoxW(None, said, "Trackov", 0x10)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        if sys.stderr and "--serve" in sys.argv:
            raise
        tell(error)
        sys.exit(1)
