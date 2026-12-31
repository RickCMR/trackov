"""Paints a screenshot of the stash with the pieces of the game itself, so the reader can be tried without the game."""

import random

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from trackov.reader import BACK, CELL, LINE

PALE = (176, 186, 190)


def scaled(im: Image.Image, k: float, box: tuple) -> Image.Image:
    return im.resize((max(1, round(box[0] * k)), max(1, round(box[1] * k))), Image.Resampling.BILINEAR)


class Painter:
    def __init__(self, kit, source, catalog, names, wide=2560, tall=1440, seed=1):
        self.kit, self.source, self.c, self.names, self.k, self.chance = kit, source, catalog, names, tall / 1080, random.Random(seed)
        noise = np.random.default_rng(seed).normal(0, 3, (tall // 8, wide // 8, 1)) + np.linspace(14, 30, wide // 8)[None, :, None] * np.array([.9, 1, 1.05])
        self.im = Image.fromarray(np.clip(noise, 0, 255).astype(np.uint8)).resize((wide, tall), Image.Resampling.BICUBIC)
        self.raw = catalog.raw["items"]["items"]
        self.truth = []

    def paste(self, im, x, y, box):
        part = scaled(im, self.k, box)
        self.im.paste(part, (round(x * self.k), round(y * self.k)), part if part.mode == "RGBA" else None)

    def text(self, text, right, top, size=12.25, room=None):
        """Light letters with a soft dark rim, at any fraction of a point, as the game draws them."""
        font = self.kit.font(size * self.k * 4)
        while room and font.getlength(text) / 4 > room * self.k:
            text = text[:-1]
        length = font.getlength(text) / 4
        x, y = right * self.k - length, top * self.k
        left, high = int(x) - 6, int(y) - 6
        box = (int(length) + 14, int(26 * self.k))
        big, rim = Image.new("L", (box[0] * 4, box[1] * 4)), Image.new("L", (box[0] * 4, box[1] * 4))
        at = ((x - left) * 4, (y - high) * 4)
        ImageDraw.Draw(big).text(at, text, font=font, fill=255)
        ImageDraw.Draw(rim).text(at, text, font=font, fill=255, stroke_width=4)
        self.im.paste((0, 0, 0), (left, high), rim.resize(box, Image.Resampling.BOX).filter(ImageFilter.GaussianBlur(.6)))
        self.im.paste(PALE, (left, high), big.resize(box, Image.Resampling.BOX))

    def cell(self):
        """An empty cell: the tile of the game over what is behind."""
        tile = Image.new("RGBA", (CELL, CELL), (16, 17, 18, 176))
        ImageDraw.Draw(tile).rectangle((0, 0, CELL - 1, CELL - 1), outline=(54, 56, 56, 205))
        return tile

    def grid(self, x, y, columns, rows):
        for r in range(rows):
            for c in range(columns):
                self.paste(self.cell(), x + c * CELL, y + r * CELL, (CELL + 1, CELL + 1))

    def thing(self, key, x, y, count=1, fir=False, turned=False, language=0, above=False):
        with Image.open(self.source.images / f"{key}-base-image.webp") as im:
            icon = im.convert("RGBA")
        if turned:
            icon = icon.transpose(Image.Transpose.ROTATE_270)
        w, h = round((icon.width - 1) / CELL), round((icon.height - 1) / CELL)
        box = (w * CELL + 1, h * CELL + 1)
        back = Image.new("RGBA", box, (*BACK.get(self.raw[key].get("backgroundColor"), BACK["default"]), 255))
        ImageDraw.Draw(back).rectangle((0, 0, box[0] - 1, box[1] - 1), outline=(*LINE, 255))
        back.alpha_composite(icon.resize(box) if icon.size != box else icon)
        self.paste(back, x, y, box)
        right, foot = x + w * CELL, y + h * CELL
        self.text(self.names[key][language % len(self.names[key])], right - 2, y + 1, room=w * CELL - 4)
        most = self.raw[key].get("stackMaxSize") or 1
        if fir:
            mark = Image.open(self.kit.folder / "found.png").convert("RGBA")
            self.paste(mark, right - 15 - (0 if above or most == 1 else 8 * len(str(count)) + 2), foot - (28 if above and most > 1 else 14), mark.size)
        if most > 1:
            self.text(str(count), right - 3, foot - 17)
        self.truth.append({"item": key, "x": x, "y": y, "w": w, "h": h, "count": count, "fir": fir, "turned": turned})
        return w, h

    def fill(self, keys, x, y, columns, rows, turn=.2, language=0, **more):
        """Packs things in a grid as they come, some on their side."""
        self.grid(x, y, columns, rows)
        taken = np.zeros((rows, columns), bool)
        for key in keys:
            with Image.open(self.source.images / f"{key}-base-image.webp") as im:
                w, h = round((im.width - 1) / CELL), round((im.height - 1) / CELL)
            turned = w != h and self.chance.random() < turn
            w, h = (h, w) if turned else (w, h)
            spot = next(((r, c) for r in range(rows - h + 1) for c in range(columns - w + 1) if not taken[r:r + h, c:c + w].any()), None)
            if not spot:
                continue
            taken[spot[0]:spot[0] + h, spot[1]:spot[1] + w] = True
            most = min(self.raw[key].get("stackMaxSize") or 1, 999)
            self.thing(key, x + spot[1] * CELL, y + spot[0] * CELL, self.chance.randint(1, most), self.chance.random() < .4, turned, language, **more)
        return taken

    @property
    def pixels(self):
        return np.asarray(self.im)
