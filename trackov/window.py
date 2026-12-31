"""The desktop window. The interface is a page, but it lives in its own frame."""

from __future__ import annotations

import ctypes
import json
import logging
import sys
from ctypes import wintypes
from pathlib import Path

import webview

log = logging.getLogger("trackov.window")
TITLE = "Trackov"
WIDE, HIGH, LEAST = 1500, 940, (1100, 700)  # the first size, and the smallest that shows everything
BAR = {True: "#14181d", False: "#07090b"}  # --k with the lights on and off


def room() -> dict:
    """The first size, for the main screen: what is left of a laptop with the texts enlarged may be less than usual."""
    try:
        screen = next((s for s in webview.screens if s.x == s.y == 0), webview.screens[0])
        area = screen.frame  # without the taskbar. In real points or in enlarged ones, depending on the moment
        scale = screen.scale if area.Width > screen.width or area.Height > screen.height else 1
        wide, high = int(area.Width / scale), int(area.Height / scale)
    except Exception as error:  # what a screen tells depends on the system
        log.info("the screen does not say its size: %s", error)
        return {"width": WIDE, "height": HIGH, "min_size": LEAST}
    least = min(LEAST[0], wide), min(LEAST[1], high)
    return {"width": min(WIDE, wide), "height": min(HIGH, high), "min_size": least, "maximized": wide < WIDE or high < HIGH}


def remembered(place: Path) -> dict:
    """Last size and place, unless that monitor is gone."""
    first = room()
    try:
        box = json.loads(place.read_text("utf-8"))
        box = {k: int(box[k]) for k in ("x", "y", "width", "height")}
    except (OSError, ValueError, KeyError, TypeError):
        return first
    least = first["min_size"]
    size = {"width": max(least[0], box["width"]), "height": max(least[1], box["height"]), "min_size": least}
    for screen in webview.screens:
        if screen.x <= box["x"] + 200 < screen.x + screen.width and screen.y <= box["y"] + 20 < screen.y + screen.height:
            return {**size, "x": box["x"], "y": box["y"]}
    return size


def paint_frame(window, lights: bool = True) -> None:
    """Colours the title bar like the menu below it (Windows 11). The menu already carries
    the name, so the one in the bar takes the same colour and disappears."""
    try:
        handle = window.native.Handle.ToInt32()
        red, green, blue = bytes.fromhex(BAR[lights][1:])
        colour = blue << 16 | green << 8 | red  # the order Windows wants
        for attribute in (34, 35, 36):  # border, bar, text
            ctypes.windll.dwmapi.DwmSetWindowAttribute(handle, attribute, ctypes.byref(ctypes.c_int(colour)), 4)
    except Exception as error:
        log.info("title bar stays plain: %s", error)


def bring_forward() -> bool:
    """Shows the window of a Trackov that is already running."""
    if sys.platform != "win32":
        return False
    user, found = ctypes.windll.user32, []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def look(handle, _):
        title, kind = ctypes.create_unicode_buffer(64), ctypes.create_unicode_buffer(64)
        user.GetWindowTextW(handle, title, 64)
        user.GetClassNameW(handle, kind, 64)
        # The class tells our window from an Explorer window on a folder of the same name.
        if title.value == TITLE and kind.value.startswith("WindowsForms"):
            found.append(handle)
        return True

    user.EnumWindows(look, 0)
    for handle in found[:1]:
        if user.IsIconic(handle):
            user.ShowWindow(handle, 9)
        user.SetForegroundWindow(handle)
    return bool(found)


class Missing(Exception):
    """Something that Windows has to bring. It is told with these same words."""


def engine() -> None:
    """Without the engine of Edge, pywebview falls back to the one of Internet Explorer, where the page stays empty."""
    from webview.platforms import winforms

    if not winforms.is_chromium:
        raise Missing("Trackov needs the WebView2 Runtime of Microsoft Edge, and this Windows does not have it.\n\n"
                      "Get it from developer.microsoft.com/microsoft-edge/webview2 and open Trackov again.")


def allow(window) -> None:
    """What the page may ask of its window, and no more: given an object, pywebview would let
    the page reach through it to everything it holds."""
    def lights(on):
        paint_frame(window, bool(on))

    def folder():
        """Lets the player point at a folder."""
        picked = window.create_file_dialog(webview.FileDialog.FOLDER)
        return picked[0] if picked else None

    window.expose(lights, folder)


def open_window(url: str, root: Path, data: Path) -> None:
    place = data / "window.json"
    if sys.platform == "win32":
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("trackov.tracker")
        engine()
    window = webview.create_window(TITLE, url, background_color=BAR[True], **remembered(place))
    allow(window)

    def remember() -> bool:
        try:
            if window.width > 400 and window.x > -30000:
                place.write_text(json.dumps({"x": window.x, "y": window.y, "width": window.width, "height": window.height}), "utf-8")
        except Exception as error:
            log.info("window place not saved: %s", error)
        return True

    window.events.closing += remember
    window.events.shown += lambda: paint_frame(window)
    icon = root / "trackov" / "ui" / "trackov.ico"
    # A profile folder of its own keeps small preferences such as the map layers.
    webview.start(private_mode=False, storage_path=str(data / "webview"), icon=str(icon) if icon.exists() else None)
