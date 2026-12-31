"""Starts Trackov: the local server plus its own window."""

from __future__ import annotations

import argparse
import http.client
import json
import logging
import socket
import sys
import threading
import time
import urllib.error
import urllib.request
from logging.handlers import RotatingFileHandler
from pathlib import Path

import uvicorn

from . import DATA, ROOT
from .server import App, create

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


def main() -> None:
    parser = argparse.ArgumentParser(prog="trackov")
    parser.add_argument("--serve", action="store_true", help="only the server, without a window")
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--data", type=Path, default=DATA, help="where progress and downloads are kept")
    args = parser.parse_args()

    args.data.mkdir(parents=True, exist_ok=True)
    handlers: list[logging.Handler] = [RotatingFileHandler(args.data / "trackov.log", maxBytes=500_000, backupCount=1, encoding="utf-8")]
    if sys.stderr:
        handlers.append(logging.StreamHandler())
    logging.basicConfig(level=logging.INFO, handlers=handlers, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)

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

    from .window import open_window

    open_window(f"http://127.0.0.1:{port}/", ROOT, args.data)
    server.should_exit = True
    thread.join(3)


if __name__ == "__main__":
    main()
