"""Reads what lies in the stash from a screenshot of the game.

The game draws every cell the same way: 63 points wide on a screen 1080 tall, a thin border, the picture of
the thing, its short name at the top and, at the bottom right, how many there are and a tick if it was found in
raid. So the work goes in that order: find the lines of the grid, compare each framed rectangle with the pictures
of everything of that size, and read the name and the number with the font of the game to settle what is left.
"""

from __future__ import annotations

import io
import logging
import zlib
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from functools import cached_property, lru_cache
from pathlib import Path
from zipfile import BadZipFile

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage

from .source import write_atomic

log = logging.getLogger("trackov.reader")

CELL = 63            # points of a cell on a screen 1080 tall
FINE = 3             # points that make one dot of the coarse pictures
DOTS = CELL // FINE
LINE = (73, 81, 84)  # the border of a thing
BACK = {             # what the game paints behind each kind of thing
    "default": (49, 49, 49), "grey": (20, 20, 20), "black": (12, 12, 12), "blue": (20, 31, 37), "green": (18, 25, 12),
    "orange": (30, 19, 12), "red": (41, 19, 17), "violet": (34, 24, 37), "yellow": (40, 39, 22),
}
TOP, LOW, SIDE = 17, 15, 18  # the name, the number, and the little marks of the bottom corners
SURE, MAYBE = 0.80, 0.62     # how alike two pictures have to be
PLAIN = 60                   # a grid this clear is at its right size, if that was the likely one
LARGEST = 40_000_000         # points a picture may have
TOGETHER = 6                 # downloads at a time


@dataclass
class Found:
    item: str
    x: int
    y: int
    w: int
    h: int
    score: float
    count: int = 1
    fir: bool = False
    turned: bool = False
    sure: bool = True     # that it is this thing
    counted: bool = True  # that there are so many
    others: list[str] = field(default_factory=list)
    at: tuple[int, int] = (0, 0)  # column and row in its panel
    shot: int = 0
    id: str = ""
    likes: dict[str, float] = field(default_factory=dict, repr=False)  # everything it might be, and how alike
    same: list = field(default_factory=list, repr=False)   # everything that looks about the same
    turn: int = 0


@dataclass
class Panel:
    x: int
    y: int
    columns: int
    rows: int
    things: list[Found]
    stash: bool = False
    shots: frozenset = frozenset()  # the pictures it was seen in


# What the game brings -----------------------------------------------------------------------------------


class Kit:
    """The font and the marks of the game, copied once from its installed files."""

    WANTED = {"Jovanny Lemonad - Bender": "font.ttf", "icon_foundinraid_small": "found.png"}

    def __init__(self, folder: Path, install: Path | None):
        self.folder, self.install = folder, install
        folder.mkdir(parents=True, exist_ok=True)

    @cached_property
    def ready(self) -> bool:
        if all((self.folder / name).exists() for name in self.WANTED.values()):
            return True
        places = [self.install / part / "EscapeFromTarkov_Data" / "resources.assets" for part in ("", "build")] if self.install else []
        source = next((p for p in places if p.exists()), None)
        if not source:
            return False
        try:
            self._copy(source)
        except Exception:
            log.exception("the font of the game could not be read")
        return all((self.folder / name).exists() for name in self.WANTED.values())

    def _copy(self, source: Path) -> None:
        import UnityPy  # only needed this once
        for thing in UnityPy.load(str(source)).objects:
            if thing.type.name in ("Font", "Sprite") and (name := self.WANTED.get(thing.peek_name() or "")):
                found = thing.read()
                if thing.type.name == "Font":
                    (self.folder / name).write_bytes(bytes(found.m_FontData))
                else:
                    found.image.save(self.folder / name)

    @lru_cache(32)
    def font(self, size: float) -> ImageFont.FreeTypeFont:
        return ImageFont.truetype(str(self.folder / "font.ttf"), size)

    @cached_property
    def tick(self) -> tuple[np.ndarray, np.ndarray]:
        rgba = np.asarray(Image.open(self.folder / "found.png").convert("RGBA"), np.float32)
        return rgba[..., :3].mean(2), rgba[..., 3] / 255


class Letters:
    """Short texts drawn as the game draws them, to look for them in a picture: light letters on a dark rim."""

    FINER = 4  # drawn larger and reduced, so that the letters keep their shape at any size, as in the game

    def __init__(self, kit: Kit, size: float, close: bool = False):
        """close: something else may be drawn right before the text, as the mark is before a number."""
        self.font, self.close = kit.font(size * self.FINER), close
        self.high, self.gap = round(size * 1.25), max(3, round(size * .4))
        self.made: dict[str, tuple] = {}

    def draw(self, text: str, tail: bool = False, off: tuple[int, int] = (0, 0)) -> tuple[np.ndarray, np.ndarray]:
        """The letters against their rim (positive and negative) and which points count. A tail may have more before it.
        off: how far down and left it falls between two points, in parts of a point."""
        if (text, tail, off) not in self.made:
            length = self.font.getlength(text)
            wide = int(np.ceil(length / self.FINER)) + self.gap + 2
            strip = Image.new("L", (wide * self.FINER, self.high * self.FINER))
            ImageDraw.Draw(strip).text(((wide - 1) * self.FINER - length - off[1], off[0]), text, font=self.font, fill=255)
            ink = np.asarray(strip, np.float32).reshape(self.high, self.FINER, wide, self.FINER).mean((1, 3)) / 255
            near = ndimage.maximum_filter(ink, 3)
            dark = np.clip(near - ink, 0, 1)
            # Nothing may be written just before the first letter, or a 2 would be found inside a 62.
            if not tail:
                dark[self.high // 5:-self.high // 5, (self.gap - 1) // 2 * self.close:self.gap - 1] = .6
            self.made[text, tail, off] = ink - dark, ((near > .12) | (dark > 0)).astype(np.float32)
        return self.made[text, tail, off]

    def fit(self, grey: np.ndarray, right: int, top: int, text: str, slack: tuple[int, int], most: int = 10 ** 6, tail: bool = False, off: tuple[int, int] = (0, 0)) -> np.ndarray:
        """How well a text that ends at `right` fits, from -1 to 1, for each shift down (rows) and across (columns)."""
        drawn, used = self.draw(text, tail, off)
        cuts = [(drawn[:, -most:], used[:, -most:])]
        if drawn.shape[1] > most - self.gap:  # it hardly fits in its cell, so it may be cut, at a letter or anywhere
            first, short = self.gap - 2, text
            while short and self.font.getlength(short) / self.FINER > most - self.gap:
                short = short[:-1]
            cuts += [self.draw(short), (drawn[:, first:first + most], used[:, first:first + most])]
        return np.maximum.reduce([self._fit(grey, right, top, *cut, slack) for cut in cuts])

    @staticmethod
    def _fit(grey, right, top, drawn, used, slack) -> np.ndarray:
        (h, w), (down, across) = drawn.shape, slack
        a, b = top - down, right - w - across
        out = np.zeros((2 * down + 1, 2 * across + 1), np.float32)
        if a < 0 or b < 0 or top + down + h > grey.shape[0] or right + across > grey.shape[1]:
            return out
        views = np.lib.stride_tricks.sliding_window_view(grey[a:top + down + h, b:right + across], (h, w)).reshape(out.size, -1)
        use = used.ravel() > 0
        views, signed = views[:, use], drawn.ravel()[use]
        signed = signed - signed.mean()
        spread = np.sqrt(np.maximum(((views - views.mean(1, keepdims=True)) ** 2).sum(1), 16 * len(signed)))
        return (views @ signed / (spread * max(float(np.linalg.norm(signed)), 1e-6))).reshape(out.shape)


# The pictures of everything -----------------------------------------------------------------------------


class NoPictures(Exception):
    """Too many could not be downloaded."""


class Icons:
    """Small versions of the picture of each thing, by size in cells. Made once and kept in a file."""

    def __init__(self, catalog, source, folder: Path):
        self.c, self.source, self.folder = catalog, source, folder
        folder.mkdir(parents=True, exist_ok=True)
        raw = catalog.raw["items"]["items"]
        self.colour = {key: BACK.get(raw[key].get("backgroundColor"), BACK["default"]) for key in catalog.items}
        self.stamp = f"{len(catalog.items)}-{sum(int(k[-6:], 16) for k in catalog.items) % 10 ** 9}"
        self.classes: dict[tuple[int, int], tuple[list[str], np.ndarray]] = {}  # empty until everything is there

    @property
    def file(self) -> Path:
        return self.folder / "icons.npz"

    def missing(self) -> list[str]:
        return [k for k in self.c.items if not (self.source.images / f"{k}-base-image.webp").exists()]

    def load(self, progress=lambda done, total: None) -> None:
        if self.classes:
            return
        kept: dict[str, tuple[tuple[int, int], np.ndarray]] = {}
        try:
            with np.load(self.file) as file:
                sizes = {tuple(map(int, n[2:].split("x"))): n[1:] for n in file.files if n.startswith("p_")}
                if str(file["stamp"]) == self.stamp:
                    self.classes = {size: (file["k" + n].tolist(), file["p" + n]) for size, n in sizes.items()}
                    return
                # The game has new things: only those have to be learnt, and what looks different now.
                for size, n in sizes.items():
                    colours = file["c" + n].tolist() if "c" + n in file.files else None
                    for i, (key, row) in enumerate(zip(file["k" + n].tolist(), file["p" + n])):
                        if key in self.c.items and (colours is None or tuple(colours[i]) == tuple(self.colour[key])):
                            kept[key] = size, row
        except (OSError, EOFError, KeyError, ValueError, BadZipFile, zlib.error):
            kept = {}
        todo, away = [k for k in self.c.items if k not in kept], set(self.missing())

        def learn(key: str):
            if key in away:
                self.source.image(f"{key}-base-image.webp")
            rgb = self._picture(key)
            return key, None if rgb is None else ((rgb.shape[1] // CELL, rgb.shape[0] // CELL), coarse(rgb))

        with ThreadPoolExecutor(TOGETHER) as pool:
            for n, (key, seen) in enumerate(pool.map(learn, todo), 1):
                if seen:
                    kept[key] = seen
                progress(n, len(todo))
        groups: dict = defaultdict(lambda: ([], []))
        for key in self.c.items:
            if key in kept:
                size, row = kept[key]
                groups[size][0].append(key)
                groups[size][1].append(row)
        lost = self.missing() if away else []
        if len(lost) > len(self.c.items) // 20:
            raise NoPictures  # with half of them, one thing would be taken for another
        self.classes = {size: (keys, np.stack(rows)) for size, (keys, rows) in groups.items()}
        # Those that failed on the way are asked for again the next time.
        whole = all(f"{key}-base-image.webp" in self.source.absent for key in lost)
        out = {"stamp": np.array(self.stamp if whole else "")}
        for (w, h), (keys, rows) in self.classes.items():
            out[f"p_{w}x{h}"], out[f"k_{w}x{h}"], out[f"c_{w}x{h}"] = rows, np.array(keys), np.array([self.colour[k] for k in keys])
        file = io.BytesIO()
        np.savez_compressed(file, **out)
        write_atomic(self.file, file.getvalue())

    @lru_cache(512)
    def picture(self, key: str) -> np.ndarray | None:
        return self._picture(key)

    def _picture(self, key: str) -> np.ndarray | None:
        """The thing as it looks in its cells, without texts: a whole number of cells, border on the top and left."""
        path = self.source.images / f"{key}-base-image.webp"
        try:
            with Image.open(path) as im:
                rgba = np.asarray(im.convert("RGBA"), np.float32)
        except (OSError, ValueError):
            return None
        h, w = round((rgba.shape[0] - 1) / CELL), round((rgba.shape[1] - 1) / CELL)
        if not (1 <= h <= 14 and 1 <= w <= 14) or abs(rgba.shape[0] - h * CELL - 1) > 2 or abs(rgba.shape[1] - w * CELL - 1) > 2:
            return None
        whole = np.zeros((h * CELL, w * CELL, 4), np.float32)
        part = rgba[: h * CELL, : w * CELL]
        whole[: part.shape[0], : part.shape[1]] = part
        solid = whole[..., 3:] / 255
        out = whole[..., :3] * solid + np.array(self.colour[key], np.float32) * (1 - solid)
        out[0], out[:, 0] = LINE, LINE
        return out


def coarse(rgb: np.ndarray) -> np.ndarray:
    h, w = rgb.shape[0] // FINE, rgb.shape[1] // FINE
    return rgb.reshape(h, FINE, w, FINE, 3).mean((1, 3)).round().astype(np.uint8)


@lru_cache(None)
def window(w: int, h: int, step: int, turn: int = 0) -> np.ndarray:
    """The part of a thing that no text or mark covers. `turn` is for things that lie on their side."""
    keep = np.ones((h * CELL // step, w * CELL // step), bool)
    keep[: TOP // step + 1], keep[-(LOW // step):] = False, False
    keep[-2 * LOW // step:, -(SIDE // step):] = False
    keep[-2 * LOW // step:, : SIDE // step] = False
    keep[:, 0] = keep[:, -1] = False
    return np.rot90(keep, turn)


# Reading --------------------------------------------------------------------------------------------------


class Reader:
    def __init__(self, icons: Icons, kit: Kit, names: dict[str, list[str]]):
        """names: the short names of each thing, one for each language it may be in."""
        self.icons, self.kit, self.names = icons, kit, names
        raw = icons.c.raw["items"]["items"]
        # A weapon with its parts on is another entry of the data, with its own picture, but it is the same thing.
        self.base = {k: (raw[k].get("properties") or {}).get("baseItem") or k for k in icons.c.items}
        self.stack = {k: raw[k].get("stackMaxSize") or 1 for k in icons.c.items}

    @staticmethod
    def open(data: bytes) -> np.ndarray:
        with Image.open(io.BytesIO(data), formats=["PNG", "JPEG", "WEBP", "BMP"]) as im:
            if im.width * im.height > LARGEST:
                raise ValueError("too large")
            return np.asarray(im.convert("RGB"))

    def read(self, rgb: np.ndarray) -> list[Panel]:
        """Every grid of cells in a picture, with what lies in it."""
        best: tuple = (0, None, None)
        for n, tall in enumerate(heights(rgb.shape)):
            grey = shrink(rgb, tall)
            grid = Grid(grey)
            if grid.clear > best[0] * 1.15:
                best = (grid.clear, grey, grid)
            if not n and grid.clear > PLAIN:  # it is a whole screen, as it seemed
                break
        if best[1] is None:
            return []
        self.icons.load()
        self.scale = rgb.shape[0] / best[1].shape[0]
        found = self._match(best[1], best[2])
        known = [f for f in found if f.item]
        if not (self.kit.ready and self._letters(best[1], rgb, known)):
            # Without names, things that look alike cannot be told apart: better to ask.
            for f in known:
                f.counted = f.counted and (self.kit.ready or self.stack.get(f.item, 1) == 1)
                f.sure = f.sure and not any(like > f.likes[f.item] - .03 and self.names[k][0] != self.names[f.item][0] for k, like in f.likes.items())
        for f in known:
            f.item, seen_ = self.base[f.item], set()
            f.others = [k for k in (self.base[k] for k in f.others) if k != f.item and not (k in seen_ or seen_.add(k))][:11]
        return arrange(found, best[2])

    # Pictures ------------------------------------------------------------------------------------------

    def _match(self, picture: np.ndarray, grid: Grid) -> list[Found]:
        # The whole picture made small once for each way of cutting it in threes.
        small = {(a, b): coarse(cut) for a in range(FINE) for b in range(FINE)
                 for cut in [picture[a:a + (picture.shape[0] - a) // FINE * FINE, b:b + (picture.shape[1] - b) // FINE * FINE]]}
        taken, out, blank = np.zeros(picture.shape[:2], bool), [], []
        sizes = sorted({*self.icons.classes, *((h, w) for w, h in self.icons.classes)})
        tries: list[tuple] = []
        for w, h in sizes:
            spots, whole = grid.frames(w, h)
            if len(spots):
                tops = np.where(whole, MAYBE - .12, SURE)
                tries += self._tries(small, spots, w, h, tops, blank, whole)
        self._settle(picture, tries, taken, out)
        # Papers and other pale things hide their own border. What is left of each grid is looked at without asking for one.
        tries = []
        for py, px, _ in grid.spots:
            mine = [f for f in out if (f.y - py) % CELL == 0 and (f.x - px) % CELL == 0]
            if len(mine) < 3:
                continue
            x0, x1 = min(f.x for f in mine), max(f.x + f.w * CELL for f in mine)
            y0, y1 = min(f.y for f in mine), max(f.y + f.h * CELL for f in mine)
            rows, cols = range(y0, y1, CELL), range(x0, x1, CELL)
            free = np.array([[not taken[y + 8:y + CELL - 8, x + 8:x + CELL - 8].any() and picture[y + TOP:y + CELL - LOW, x + 4:x + CELL - 4].std((0, 1)).max() > 4 for x in cols] for y in rows])
            if not free.any():
                continue
            for w, h in sizes:
                if w <= 4 and h <= 4 and h <= len(rows) and w <= len(cols):
                    fits = np.lib.stride_tricks.sliding_window_view(free, (h, w)).all((2, 3))
                    spots = np.array([(rows[a], cols[b]) for a, b in zip(*np.nonzero(fits))], int).reshape(-1, 2)
                    if len(spots):
                        tries += self._tries(small, spots, w, h, np.full(len(spots), SURE + .08))
        self._settle(picture, tries, taken, out)
        # Something is there, with its frame, and it looks like nothing known: say so.
        for x, y, w, h in sorted(blank, key=lambda b: -b[2] * b[3]):
            if not taken[y + 8:y + h * CELL - 8, x + 8:x + w * CELL - 8].any() and any((f.y - y) % CELL == 0 and (f.x - x) % CELL == 0 for f in out):
                taken[y:y + h * CELL, x:x + w * CELL] = True
                out.append(Found("", x, y, w, h, 0.0, sure=False))
        return out

    def _tries(self, small, spots, w, h, tops, blank=None, whole=None) -> list[tuple]:
        """What each framed rectangle might be, at a glance."""
        crops = np.stack([small[y % FINE, x % FINE][y // FINE:y // FINE + h * DOTS, x // FINE:x // FINE + w * DOTS] for y, x in spots])
        busy = crops[:, window(w, h, FINE)].std((1, 2), dtype=np.float32) > 3.2  # there is something in it
        out = []
        for turn in ((0,) if w == h else (0, 1, 3)):
            size = (h, w) if turn else (w, h)
            if size not in self.icons.classes or not busy.any():
                continue
            keys, pictures = self.icons.classes[size]
            keep = window(w, h, FINE, turn)
            likeness = alike(np.rot90(crops[busy], turn, (1, 2))[:, keep], pictures[:, keep])
            for likes, n in zip(likeness, np.nonzero(busy)[0]):
                top = float(likes.max())
                if top > tops[n]:
                    rank = top + .012 * min(w * h, 6) - (.1 if whole is not None and not whole[n] else 0)
                    out.append((rank, int(spots[n][1]), int(spots[n][0]), w, h, turn, keys, likes))
        if blank is not None:
            blank += [(int(x), int(y), w, h) for (y, x), b, all_ in zip(spots, busy, whole) if b and all_]
        return out

    def _settle(self, picture, tries, taken, out) -> None:
        """The best first, and nothing on top of anything else."""
        for _, x, y, w, h, turn, keys, likes in sorted(tries, key=lambda t: -t[0]):
            if taken[y + 8:y + h * CELL - 8, x + 8:x + w * CELL - 8].any():
                continue
            top = float(likes.max())
            # Many keys and boxes share one picture, so everything that looks the same goes on to the names.
            same = [keys[i] for i in np.nonzero(likes > top - .05)[0]][:400]
            keys = [keys[i] for i in np.argpartition(-likes, min(16, len(keys) - 1))[:16] if likes[i] > top - .16]
            close = self._closer(picture, x, y, w, h, turn, keys)
            if not close or close[0][0] < MAYBE:
                continue
            taken[y:y + h * CELL, x:x + w * CELL] = True
            score, key = close[0]
            out.append(Found(key, x, y, w, h, round(score, 3), turned=bool(turn), sure=score >= SURE, others=[k for s, k in close[1:] if s > score - .05],
                             likes={k: s for s, k in close}, same=same, turn=turn))

    def _closer(self, picture, x, y, w, h, turn, keys) -> list[tuple[float, str]]:
        """The finalists again, point by point and allowing for a grid that is a point off."""
        keep, out = window(w, h, 1, turn), []
        crops = []
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if 0 <= y + dy and y + dy + h * CELL <= picture.shape[0] and 0 <= x + dx and x + dx + w * CELL <= picture.shape[1]:
                    crops.append(np.rot90(picture[y + dy:y + dy + h * CELL, x + dx:x + dx + w * CELL], turn)[keep])
        if not crops:
            return []
        crops = np.stack(crops).astype(np.float32)
        for key in keys:
            sample = self.icons.picture(key)
            if sample is not None and sample.shape[:2] == keep.shape:
                out.append((float(alike(crops, sample[keep][None]).max()), key))
        return sorted(out, reverse=True)

    # Letters -------------------------------------------------------------------------------------------

    SIZES = (10, 10.5, 11, 11.5, 12, 12.5, 13, 13.5)

    @lru_cache(16)
    def _drawn(self, size: float, close: bool = False) -> Letters:
        return Letters(self.kit, size, close)

    def _letters(self, picture: np.ndarray, rgb: np.ndarray, found: list[Found]) -> bool:
        """Names, numbers and ticks, read on the picture as it came: there the letters are as sharp as they get.
        False if the names are in no language it knows."""
        if not found:
            return True
        k = rgb.shape[0] / picture.shape[0]
        grey = rgb.astype(np.float32).mean(2)
        place = self._learn_names(grey, found, k)
        for f in found:
            if place:
                self._name(picture, grey, f, k, *place)
            corner = picture[max(0, f.y + f.h * CELL - 44):f.y + f.h * CELL, max(0, f.x + f.w * CELL - 46):f.x + f.w * CELL]
            f.fir = seen(corner.astype(np.float32).mean(2), *self.kit.tick) > .58
        self._numbers(grey, [f for f in found if self.stack.get(f.item, 1) > 1], k)
        return bool(place)

    def _learn_names(self, grey, found, k) -> tuple | None:
        """The size of the letters, their exact spot and their language are the same all over a picture."""
        clear = sorted(found, key=lambda f: (len(f.same), -f.score))[:16]
        reach, seen_ = (round(4 * k), round(4 * k)), {}

        def judge(size, language):
            letters, total = self._drawn(size * k), np.zeros((2 * reach[0] + 1, 2 * reach[1] + 1), np.float32)
            for f in clear:
                text = self._called(f.item, language)
                if text:
                    total += np.maximum(letters.fit(grey, round((f.x + f.w * CELL) * k), round((f.y + 1) * k), text, reach, round(f.w * CELL * k)), 0)
            y, x = np.unravel_index(int(total.argmax()), total.shape)
            seen_[size, language] = float(total[y, x]) / len(clear), size, language, int(y) - reach[0], int(x) - reach[1]

        for size in self.SIZES:
            for language in range(max(map(len, self.names.values()))):
                judge(size, language)
        _, size, language, *_ = max(seen_.values())
        judge(size - .25, language), judge(size + .25, language)
        best = max(seen_.values())
        return best[1:] if best[0] > .45 else None  # otherwise the names are not where they should be: leave them out

    def _called(self, key: str, language: int) -> str:
        names = self.names[key]
        return names[language] if language < len(names) else ""

    def _name(self, picture, grey, f: Found, k: float, size: float, language: int, down: int, across: int) -> None:
        letters, right, top = self._drawn(size * k), round((f.x + f.w * CELL) * k) + across, round((f.y + 1) * k) + down
        said: dict[str, float] = {}
        for key in {*f.likes, *f.same}:
            text = self._called(key, language)
            if text not in said:
                said[text] = float(letters.fit(grey, right, top, text, (2, 2), round(f.w * CELL * k)).max()) if text else 0.0
        def heard(key):
            return said[self._called(key, language)]
        # Whatever has the right name among all the things with that same picture joins the finalists.
        more = sorted((key for key in f.same if key not in f.likes), key=heard, reverse=True)[:6]
        for score, key in self._closer(picture, f.x, f.y, f.w, f.h, f.turn, [key for key in more if heard(key) > .4]):
            f.likes[key] = score
        marks = {key: like + .4 * heard(key) for key, like in f.likes.items()}
        order = sorted(marks, key=lambda key: (-round(marks[key], 2), self.base[key] != key))
        first = order[0]
        full = self.icons.c.items[self.base[first]]["name"]
        near = [key for key in order[1:] if marks[key] > marks[first] - .1 and f.likes[key] > f.likes[first] - .06]
        rival = max((marks[key] for key in order[1:] if self.icons.c.items[self.base[key]]["name"] != full), default=-1)
        f.item, f.others, f.score = first, near, round(f.likes[first], 3)
        same = max((heard(key) for key, like in f.likes.items() if like > f.likes[first] - .02 and self.icons.c.items[self.base[key]]["name"] != full), default=None)
        f.sure = marks[first] - rival > .03 and (same is None or heard(first) > .55 or heard(first) - same > .2) and (f.likes[first] >= SURE or f.likes[first] >= MAYBE and heard(first) > .7)

    def _numbers(self, grey, stacks: list[Found], k: float) -> None:
        """How many there are in each heap: at the bottom right, always the same distance from the corner."""
        if not stacks:
            return
        reach, seen_ = (round(5 * k), round(4 * k)), {}

        def judge(size):
            letters, total = self._drawn(size * k, True), 0
            for f in stacks[:8]:
                right, top = round((f.x + f.w * CELL - 2) * k), round((f.y + f.h * CELL - 17) * k)
                total = total + np.max([letters.fit(grey, right, top, str(n), reach) for n in range(1, min(self.stack[f.item], 60) + 1)], 0)
            y, x = np.unravel_index(int(total.argmax()), total.shape)
            seen_[size] = float(total[y, x]) / len(stacks[:8]), size, int(y) - reach[0], int(x) - reach[1]

        for size in self.SIZES:
            judge(size)
        size = max(seen_.values())[1]
        judge(size - .25), judge(size + .25)
        best = max(seen_.values())
        if best[0] < .45:
            for f in stacks:
                f.counted = False
            return
        _, size, down, across = best
        letters = self._drawn(size * k, True)
        # On a small screen a letter is so few points that it matters where between two of them it falls.
        offs = [(0, 0)] if k > 1.2 else [(a, b) for a in (0, 2) for b in (0, 2)]
        for f in stacks:
            right, top = round((f.x + f.w * CELL - 2) * k) + across, round((f.y + f.h * CELL - 17) * k) + down
            fit = lambda text, tail=False: max(float(letters.fit(grey, right, top, text, (2, 2), tail=tail, off=off).max()) for off in offs)
            marks = {n: fit(str(n)) for n in range(1, min(self.stack[f.item], 100) + 1)}
            tails = [""] if self.stack[f.item] > 100 else []
            while tails and len(tails[0]) < len(str(self.stack[f.item])):  # longer ones, a digit at a time from the right
                longer = {digit + end: fit(digit + end, True) for end in tails for digit in "0123456789"}
                tails = sorted(longer, key=longer.get, reverse=True)[:8]
                marks.update({int(text): fit(text) for text in tails if len(text) > 2 and text[0] != "0" and int(text) <= self.stack[f.item]})
            order = sorted(marks, key=marks.get, reverse=True)
            clear = .02 if k > 1.2 else (.02 if k > .97 else .05) + .02 * f.fir  # the mark touches the first digit
            f.count = order[0] if marks[order[0]] > .5 else 1
            f.counted = marks[order[0]] > .5 and (len(order) < 2 or marks[order[0]] - marks[order[1]] > clear)


def alike(some: np.ndarray, others: np.ndarray) -> np.ndarray:
    """The likeness of each row of points to each other row: 1 is the same picture, whatever its brightness."""
    a, b = (x.reshape(len(x), -1).astype(np.float32) for x in (some, others))
    a, b = a - a.mean(1, keepdims=True), b - b.mean(1, keepdims=True)
    return (a / np.maximum(np.linalg.norm(a, axis=1, keepdims=True), 1)) @ (b / np.maximum(np.linalg.norm(b, axis=1, keepdims=True), 1)).T


def seen(corner: np.ndarray, mark: np.ndarray, solid: np.ndarray) -> float:
    """How clearly a small mark is somewhere in a corner."""
    h, w = mark.shape
    if corner.shape[0] < h or corner.shape[1] < w:
        return 0.0
    views = np.lib.stride_tricks.sliding_window_view(corner, (h, w)).reshape(-1, h * w)
    use = (solid > .5).ravel()
    return float(alike(views[:, use], mark.ravel()[use][None]).max())


# The lines ------------------------------------------------------------------------------------------------


def heights(shape: tuple) -> list[float]:
    """The heights that the screen may have had, the most likely first. A piece of a screenshot can have any shape."""
    h, w = shape[:2]
    usual = [1440, 1080, 2160, 1600, 1200, 900, 768]
    if h >= 720 and 1.45 < w / h < 3.7:
        by_width = w * 9 / 16
        first, second = (h, by_width) if w / h > 1.7 else (by_width, h)
        return [first, *(t for t in (second, *usual) if t >= h and t != first)]
    return usual


def shrink(rgb: np.ndarray, tall: float) -> np.ndarray:
    k = 1080 / tall
    if abs(k - 1) < 1e-3:
        return rgb
    size = (max(1, round(rgb.shape[1] * k)), max(1, round(rgb.shape[0] * k)))
    return np.asarray(Image.fromarray(rgb).resize(size, Image.Resampling.LANCZOS if k < 1 else Image.Resampling.BICUBIC))


class Grid:
    """Where the cells are. Lines are one point wide and lighter than what they part, and repeat every 63 points."""

    CLEAR = 5.0  # how much lighter, on the average of a side

    def __init__(self, rgb: np.ndarray):
        grey = rgb.astype(np.float32).mean(2)
        self.shape = grey.shape
        across, down = self._ridge(grey), self._ridge(grey.T).T
        self.across = np.cumsum(np.pad(across, ((1, 0), (0, 0))), 0, dtype=np.float64)  # standing lines, added up downwards
        self.down = np.cumsum(np.pad(down, ((0, 0), (1, 0))), 1, dtype=np.float64)      # lying lines, added up sideways
        self.spots, self.clear = self._phases()

    @staticmethod
    def _ridge(grey: np.ndarray) -> np.ndarray:
        """How much each point stands out from the ones two to its left and right. Strong edges count like any other."""
        soft = np.pad(grey, ((0, 0), (2, 2)), mode="edge")
        rise = grey - np.maximum(soft[:, :-4], soft[:, 4:])
        near = np.maximum(rise, np.maximum(np.pad(rise, ((0, 0), (1, 0)))[:, :-1], np.pad(rise, ((0, 0), (0, 1)))[:, 1:]) * .8)
        return np.clip(near, -6, 24)

    def frame(self, w: int, h: int) -> np.ndarray:
        """For each point, how clear a frame of that many cells starts there: the worst of its four sides."""
        high, wide = h * CELL, w * CELL
        rows, cols = self.shape[0] - high, self.shape[1] - wide
        if rows <= 0 or cols <= 0:
            return np.zeros((0, 0), np.float32)
        side = (self.across[high:, :] - self.across[:-high, :]) / high
        flat = (self.down[:, wide:] - self.down[:, :-wide]) / wide
        return np.minimum.reduce([side[:rows, :cols], side[:rows, wide:wide + cols], flat[:rows, :cols], flat[high:high + rows, :cols]]).astype(np.float32)

    def _phases(self) -> tuple[list[tuple[int, int, np.ndarray]], float]:
        """The places inside a cell where grids start: usually one for the stash and one for each open window."""
        votes = np.zeros((self.shape[0], self.shape[1]), np.float32)
        for w, h in ((1, 1), (2, 1), (1, 2), (2, 2)):
            frame = self.frame(w, h)
            if frame.size:
                votes[: frame.shape[0], : frame.shape[1]] = np.maximum(votes[: frame.shape[0], : frame.shape[1]], np.where(frame > self.CLEAR, frame, 0))
        soft = ndimage.maximum_filter(votes, 5)
        left, out, total = votes, [], 0.0
        ys, xs = np.indices(votes.shape, sparse=True)
        for _ in range(30):
            folded = np.zeros((CELL, CELL), np.float32)
            y, x = np.nonzero(left)
            if not len(y):
                break
            np.add.at(folded, (y % CELL, x % CELL), left[y, x])
            smooth = ndimage.uniform_filter(folded, 3, mode="wrap") * 9
            py, px = np.unravel_index(int(smooth.argmax()), smooth.shape)
            dy, dx = np.unravel_index(int(np.array([[folded[(py + a) % CELL, (px + b) % CELL] for b in (-1, 0, 1)] for a in (-1, 0, 1)]).argmax()), (3, 3))
            py, px = (py + dy - 1) % CELL, (px + dx - 1) % CELL
            near = np.minimum((ys - py) % CELL, (py - ys) % CELL) <= 2, np.minimum((xs - px) % CELL, (px - xs) % CELL) <= 2
            mine = near[0] & near[1] & (left > 0)
            cells = len({(int(b - py + 3) // CELL, int(a - px + 3) // CELL) for b, a in zip(*np.nonzero(mine))})
            # The top of a row of letters looks like a line too: a grid that only repeats a better one a little apart is not one.
            echo = False
            for qy, qx, _ in out:
                dy, dx = (py - qy + CELL // 2) % CELL - CELL // 2, (px - qx + CELL // 2) % CELL - CELL // 2
                if max(abs(dy), abs(dx)) <= 14:
                    y, x = np.nonzero(mine)
                    echo |= bool((soft[np.clip(y - dy, 0, soft.shape[0] - 1), np.clip(x - dx, 0, soft.shape[1] - 1)] > 0).mean() > .5)
            if cells < 2 or echo:
                left = np.where(mine, 0, left)
                continue
            out.append((int(py), int(px), mine))
            total += cells
            left = np.where(near[0] & near[1], 0, left)
        return out, total

    def frames(self, w: int, h: int) -> tuple[np.ndarray, np.ndarray]:
        """The corners (y, x) of every frame of that size that sits on a grid, and whether its four sides are clear.

        A pale thing that reaches its border hides that side, so one side may be missing."""
        high, wide, out, whole = h * CELL, w * CELL, [], []
        for py, px, _ in self.spots:
            rows, cols = np.arange(py or CELL, self.shape[0] - high - 1, CELL), np.arange(px or CELL, self.shape[1] - wide - 1, CELL)
            if not len(rows) or not len(cols):
                continue
            # Look a point around each side, for lines that fell between two points.
            stand = np.maximum.reduce([(self.across[np.ix_(rows + high, np.append(cols, cols + wide) + d)] - self.across[np.ix_(rows, np.append(cols, cols + wide) + d)]) / high for d in (-1, 0, 1)])
            lie = np.maximum.reduce([(self.down[np.ix_(np.append(rows, rows + high) + d, cols + wide)] - self.down[np.ix_(np.append(rows, rows + high) + d, cols)]) / wide for d in (-1, 0, 1)])
            sides = np.sort(np.stack([stand[:, :len(cols)], stand[:, len(cols):], lie[:len(rows)], lie[len(rows):]]), 0)
            y, x = np.nonzero(sides[1] > self.CLEAR)
            out += [(rows[a], cols[b]) for a, b in zip(y, x)]
            whole += (sides[0][y, x] > self.CLEAR).tolist()
        return np.array(out, int).reshape(-1, 2), np.array(whole, bool)


def arrange(found: list[Found], grid: Grid) -> list[Panel]:
    """Things on the same grid and near each other are in the same box."""
    out = []
    for py, px, mine in grid.spots:
        cells = np.zeros((grid.shape[0] // CELL + 2, grid.shape[1] // CELL + 2), bool)
        here = [f for f in found if (f.y - py) % CELL == 0 and (f.x - px) % CELL == 0]
        spot = lambda f: (slice((f.y - py) // CELL, (f.y - py) // CELL + f.h), slice((f.x - px) // CELL, (f.x - px) // CELL + f.w))
        for f in here:
            cells[spot(f)] |= bool(f.item)
        y, x = np.nonzero(mine)
        cells[np.maximum(0, (y - py + 3) // CELL), np.maximum(0, (x - px + 3) // CELL)] = True
        # Between two boxes there may seem to be a frame. What is in no list has to lie in one of them, or apart from both.
        parts, count = ndimage.label(cells)
        edges = ndimage.find_objects(parts)
        apart = lambda a, b: a.start < b.start or a.stop > b.stop
        here = [f for f in here if f.item or not any(apart(a, b) for n in set(parts[spot(f)].ravel()) - {0} for a, b in zip(spot(f), edges[n - 1]))]
        for f in here:
            cells[spot(f)] = True
        parts, count = ndimage.label(cells)
        for n in range(1, count + 1):
            r, c = np.nonzero(parts == n)
            things = [f for f in here if parts[(f.y - py) // CELL, (f.x - px) // CELL] == n]
            if not things:
                continue
            for f in things:
                f.at = ((f.x - px) // CELL - int(c.min()), (f.y - py) // CELL - int(r.min()))
            out.append(Panel(int(px + c.min() * CELL), int(py + r.min() * CELL), int(c.max() - c.min() + 1), int(r.max() - r.min() + 1), things))
    # Lines inside a picture can look like a grid of their own, a few points off the real one.
    def echo(p: Panel) -> bool:
        off = lambda a, b: min((a - b) % CELL, (b - a) % CELL) <= 1
        return len(p.things) < 2 and any(len(q.things) > len(p.things) and (off(p.x, q.x) or off(p.y, q.y)) and q.x - 9 <= p.x <= q.x + q.columns * CELL
                                         and q.y - 9 <= p.y <= q.y + q.rows * CELL for q in out)
    out = [p for p in out if not echo(p)]
    # The stash is ten cells wide and lies on the right.
    wide = [p for p in out if 9 <= p.columns <= 11 and p.rows >= 3 and p.x > grid.shape[1] * .5]
    if wide:
        max(wide, key=lambda p: p.rows).stash = True
    return out


# Several pictures ---------------------------------------------------------------------------------------


def join(panels: list[Panel]) -> list[Panel]:
    """The same box in several pictures, as when scrolling the stash, counts once."""
    out: list[Panel] = []
    for p in panels:
        found = True
        while found:  # a picture may be the missing piece between two others
            # Two boxes in one picture are two boxes, whatever they hold.
            found = next(((q, shift) for q in out if p.stash == q.stash and not p.shots & q.shots and abs(p.columns - q.columns) <= p.stash
                          and (shift := overlap(q, p)) is not None), None)
            if found:
                out.remove(found[0])
                p = merge(found[0], p, *found[1])
        # Too few to be compared, as in the pouches of a rig: what is still where it was is the same.
        if not p.stash and len(p.things) < 3:
            still = [f for q in out if not q.stash and not p.shots & q.shots for f in q.things]
            p = replace(p, things=[f for f in p.things if not any(max(abs(f.x - o.x), abs(f.y - o.y)) < 4 and (f.w, f.h) == (o.w, o.h) and akin(f, o) for o in still)])
            if not p.things:
                continue
        out.append(p)
    return out


def akin(a: Found, b: Found) -> bool:
    """Whether they may be the same thing, seen twice."""
    return a.item == b.item or a.item in b.others or b.item in a.others


def merge(q: Panel, p: Panel, across: int, down: int) -> Panel:
    cells = lambda f: [(f.at[0] + c, f.at[1] + r) for r in range(f.h) for c in range(f.w)]
    worth = lambda f: (f.w * f.h if f.item else 0, f.sure, f.counted)
    have = {at: f for f in q.things for at in cells(f)}
    for f in p.things:
        f = replace(f, at=(f.at[0] + across, f.at[1] + down))
        # What the edge of one picture cuts is whole in the next.
        there = {id(o): o for at in cells(f) if (o := have.get(at))}
        if all(worth(f) > worth(o) for o in there.values()):
            have = {at: o for at, o in have.items() if id(o) not in there} | {at: f for at in cells(f)}
    top = min(0, down)
    things = [replace(f, at=(f.at[0], f.at[1] - top)) for f in {id(f): f for f in have.values()}.values()]
    return Panel(q.x, q.y, q.columns, max(q.rows, down + p.rows) - top, things, q.stash, q.shots | p.shots)


def overlap(q: Panel, p: Panel) -> tuple[int, int] | None:
    """How far p is from q if they show some of the same rows: the shift with most things in common and none at odds."""
    mine, best = {f.at: f for f in q.things}, None
    # The first and the last row are often cut, and then little is recognised there: what they say against counts less.
    top, foot = min((f.at[1] for f in q.things), default=0), max((f.at[1] + f.h for f in q.things), default=0)
    for down in range(-p.rows + 1, q.rows):
        for across in ((-1, 0, 1) if p.stash else (0,)):
            same = odd = edge = 0
            for f in p.things:
                at = (f.at[0] + across, f.at[1] + down)
                if at[1] < top or at[1] + f.h > foot:
                    continue
                other = mine.get(at)
                if (other is None or other.item != f.item) and (at[1] == top or at[1] + f.h == foot):
                    edge += f.sure
                elif other is None:
                    odd += f.sure
                elif akin(other, f):
                    same += f.w * f.h if other.count == f.count else 0
                    odd += other.count != f.count and f.counted and other.counted
                else:
                    odd += f.sure and other.sure
            if same >= 3 and odd <= same * .15 and edge <= same * .45 and (best is None or same > best[0]):
                best = (same, (across, down))
    if best is None and not p.stash and [(f.at, f.item, f.count) for f in p.things] == [(f.at, f.item, f.count) for f in q.things] and p.things:
        return 0, 0
    return best[1] if best else None
