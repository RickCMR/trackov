"""Draws a map from the installed game into picture tiles the app can show."""

from __future__ import annotations

import json
import logging
import shutil
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

from ..terrain import ground as ground_from_points, project
from . import kinds
from .camera import Camera, Look
from .hints import DECKS, SLABS
from .ink import Ink
from .scenes import LAYER_LOW_COLLIDER, Library, picture, read_scene, scene_title
from .survey import EYES, FINE, Level, fill, levels, underground, slabs

log = logging.getLogger("trackov.cartography")

STYLE = 5           # raise it when the drawing changes
TILE = 512
MAIN_TEXTURES = ("_MainTex", "_BaseMap", "_BaseColorMap", "_Albedo", "_BaseAlbedoASmoothness", "_MainTex0")
HEADS = 1.95        # where the inside view is cut, above the floor: over the furniture, under the lintels
BACKDROP = ("skybox", "mountain", "horizon")


class Materials:
    """What each material looks like, read once."""

    def __init__(self, library: Library):
        self.library = library
        self.known: dict = {}
        self.shaders: dict = {}

    def shader(self, key) -> str:
        if key not in self.shaders:
            reader = self.library.open(key[0])[1].get(key[1]) if key else None
            self.shaders[key] = reader.read_typetree()["m_ParsedForm"]["m_Name"] if reader else ""
        return self.shaders[key]

    def get(self, key) -> dict | None:
        if key not in self.known:
            t = self.library.tree(key) if key else None
            if not t or "m_SavedProperties" not in t:
                self.known[key] = None
                return None
            sheet = t["m_SavedProperties"]
            art, colours, floats = dict(sheet["m_TexEnvs"]), dict(sheet["m_Colors"]), dict(sheet["m_Floats"])
            main = next((art[n] for n in MAIN_TEXTURES if n in art and art[n]["m_Texture"]["m_PathID"]), None)
            shader = self.shader(self.library.key(key[0], t["m_Shader"]))
            tint = colours.get("_Color0") or colours.get("_Color") or colours.get("_BaseColor") or {"r": 1, "g": 1, "b": 1}
            plain = 1.0 if main else 0.55  # without a picture the game shows something neither white nor flat
            see_through = any(word in shader for word in ("Cutout", "Cutoff", "SpeedTree"))
            self.known[key] = {
                "name": t["m_Name"], "shader": shader,
                "art": self.library.key(key[0], main["m_Texture"]) if main else None,
                "spread": (main["m_Scale"]["x"], main["m_Scale"]["y"], main["m_Offset"]["x"], main["m_Offset"]["y"]) if main else (1, 1, 0, 0),
                "tint": tuple(round(min(tint[c], 1.2) * plain, 3) for c in "rgb"),
                "cutoff": (floats.get("_Cutoff") or 0.5) if see_through else 0.0,
            }
        return self.known[key]


@dataclass
class Loot:
    """All that one map needs from the game files, ready to be drawn."""
    scenes: list
    shapes: dict
    materials: dict      # key -> what Materials.get returns
    soils: dict          # terrain layer -> (picture, metres per repeat, kind)
    pictures: dict


def read(game: Path, preset: str) -> Loot:
    library = Library(game)
    names = library.scene_names()
    scenes = [read_scene(library, n, scene_title(names[n])) for n in library.scenes_of(preset)]
    materials = Materials(library)
    shapes, art = {}, set()
    for scene in scenes:
        for x in scene.things:
            if x.mesh not in shapes:
                shapes[x.mesh] = library.shape(x.mesh)
            for key in () if x.solid else x.materials:
                m = materials.get(key)
                if m and m["art"] and kinds.thing(x.name, m["name"], m["shader"]) != kinds.SKIP:
                    art.add(m["art"])
    soils = {}
    for g in (g for scene in scenes for g in scene.grounds):
        for key in g.layers:
            t = library.tree(key)
            soils[key] = (library.key(key[0], t["m_DiffuseTexture"]), t["m_TileSize"]["x"], kinds.soil(t["m_Name"]))
            art.add(soils[key][0])
    return Loot(scenes, shapes, materials.known, soils, {key: picture(library, key, 128) for key in art if key})


def rows(found: Loot) -> tuple[list, list, list, list]:
    """What to draw: everything visible, the collision shapes, those same shapes as walls, and
    the streets and yards that stand in for the terrain where a map has none."""
    seen, low, walls, land = [], [], [], []
    city = not any(scene.grounds for scene in found.scenes)
    for scene in found.scenes:
        for x in scene.things:
            shape = found.shapes.get(x.mesh)
            if not shape or not np.isfinite(x.matrix).all():
                continue
            parts = [i for i, f in enumerate(shape.faces) if len(f)]
            if x.solid:
                if x.layer != LAYER_LOW_COLLIDER or city and kinds.is_land(x.path):
                    continue
                sort = kinds.thing("/".join(x.path.split("/")[-3:]), "", "")
                if sort == kinds.SKIP:
                    continue
                lo, hi = shape.points.min(0), shape.points.max(0)
                reach = np.abs(x.matrix[1, :3]) @ (hi - lo)
                size = np.abs(x.matrix[:3, :3]) @ (hi - lo)
                if min(size[0], size[2]) > 60 and size[1] < 3 and sum(len(f) for f in shape.faces) <= 12:
                    continue  # a safety floor under the whole map
                wall = sort
                if sort in (kinds.BUILDING, kinds.GLASS, kinds.ROAD):
                    wall = kinds.WALL if reach > 1.9 else kinds.PROP
                for part in parts:
                    low.append((x.mesh, part, x.matrix, Look(None, (1, 1, 1), 0, sort)))
                    walls.append((x.mesh, part, x.matrix, Look(None, (1, 1, 1), 0, wall)))
                continue
            if any(word in x.path.lower() for word in BACKDROP):
                continue
            size = np.abs(x.matrix[:3, :3]) @ np.ptp(shape.points, axis=0)
            street = city and kinds.is_land(x.path) and min(size[0], size[2]) > 6 and size[1] < 14
            for part in parts:
                m = found.materials.get(x.materials[part]) if part < len(x.materials) else None
                sort = kinds.thing(x.name, m["name"] if m else "", m["shader"] if m else "")
                if sort == kinds.SKIP or (not m and sort != kinds.WATER):
                    continue
                m = m or {"name": "", "art": None, "tint": (1, 1, 1), "cutoff": 0.0, "spread": (1, 1, 0, 0)}
                if street:
                    sort = kinds.land(m["name"])
                seen.append((x.mesh, part, x.matrix, Look(m["art"], m["tint"], m["cutoff"], sort, m["spread"])))
                if street:
                    land.append(seen[-1])
    return seen, low, walls, land


def main_floor(heights: np.ndarray) -> float:
    """The floor most of an indoor map stands on: the lowest height with plenty of known spots."""
    steps = np.arange(np.floor(heights.min()) - 1, heights.max() + 1, 0.25)
    busy = np.array([((heights >= s) & (heights < s + 1.75)).sum() for s in steps])
    low = steps[np.argmax(busy >= 0.6 * busy.max())]
    here = heights[(heights >= low) & (heights < low + 1.75)]
    return float(np.quantile(here, 0.15))


def playable(samples: np.ndarray, box: tuple, shape: tuple, reach: float) -> np.ndarray:
    """1 where raids happen, a hint of the land just past it, 0 far away."""
    step = max(1.0, reach / 10)
    small = (int(box[3] / step) + 1, int(box[2] / step) + 1)
    empty = np.ones(small, bool)
    c = ((samples[:, 0] - box[0]) / step).astype(int)
    r = ((samples[:, 1] - box[1]) / step).astype(int)
    ok = (c >= 0) & (r >= 0) & (c < small[1]) & (r < small[0])
    empty[r[ok], c[ok]] = False
    near = ndimage.distance_transform_edt(empty) * step < reach
    pad = 24
    near = np.pad(near, pad)
    away = ndimage.distance_transform_edt(~near) * step < reach * 1.6
    near = (ndimage.distance_transform_edt(away) * step > reach * 1.6)[pad:-pad, pad:-pad] | near[pad:-pad, pad:-pad]
    near = ndimage.binary_fill_holes(near)
    soft = np.clip(ndimage.gaussian_filter(near.astype(np.float32), reach / 2.7 / step) * 1.7 - 0.35, 0, 1)
    soft = np.maximum(soft, 0.2 * np.exp(-((ndimage.distance_transform_edt(~near) * step / (reach * 2.6)) ** 2)))
    return ndimage.zoom(soft, (shape[0] / small[0], shape[1] / small[1]), order=1)[: shape[0], : shape[1]].astype(np.float32)


def draw(found: Loot, place: str, rotation: float, samples: np.ndarray, target: Path, stamp: str, only: tuple | None = None, report=print) -> dict:
    """samples: known spots (x, height, z) from the game data; only: a few (sheet, column, row) blocks,
    to try things out. Returns what was drawn."""
    camera = Camera(rotation)
    try:
        return paint(camera, found, place, rotation, samples, target, stamp, only, report)
    finally:  # the next map needs the memory of the card, also if this one failed
        camera.close()


def paint(camera: Camera, found: Loot, place: str, rotation: float, samples: np.ndarray, target: Path, stamp: str, only: tuple | None, report) -> dict:
    began = time.time()
    seen, low, walls, land = rows(found)
    if not seen:
        raise LookupError("there is nothing to draw in the scenes of the game")
    grounds = [g for scene in found.scenes for g in scene.grounds]
    camera.load_art(found.pictures)
    camera.check()
    for name, group in (("seen", seen), ("low", low), ("walls", walls), ("land", land)):
        if group:
            camera.load(name, found.shapes, group)
    for g in grounds:
        camera.load_ground(g, [found.soils[key] for key in g.layers])

    plan = np.column_stack([project(samples[:, [0, 2]], rotation), samples[:, 1]])
    lo, hi = plan[:, :2].min(0), plan[:, :2].max(0)
    slab = SLABS.get(place)
    if slab:
        lo, hi = np.array(slab[0][:2], float), np.array(slab[0][2:], float)
    small_map = bool(slab or max(hi - lo) < 260)
    indoors = bool(not grounds and small_map)
    pad, scale = (12, 16) if small_map else (60, 8)
    unit = TILE / scale
    box = (*np.floor(lo - pad), *(np.ceil((hi - lo + 2 * pad) / unit) * unit))
    box = tuple(float(v) for v in box)
    span = (float(plan[:, 2].min()) - 60, float(plan[:, 2].max()) + 140)
    shape = (round(box[3] * FINE), round(box[2] * FINE))

    bare = camera.shoot(box, FINE, span, [] if grounds else ["land"])
    known = bare["shape"][:, :, 3] > 0
    soil = fill(bare["height"], known) if known.any() else np.zeros(shape, np.float32)
    if indoors:
        soil = np.full(shape, slab[1][0] if slab else main_floor(plan[:, 2]), np.float32)
    elif grounds and known.mean() < 0.98:
        # Without terrain, the lowest known spots tell where the ground is.
        cell = 2.0
        guess, _ = ground_from_points(plan[:, :2], plan[:, 2], (int(box[3] / cell) + 1, int(box[2] / cell) + 1), np.array(box[:2]), cell)
        guess = ndimage.zoom(guess, (shape[0] / guess.shape[0], shape[1] / guess.shape[1]), order=1)[: shape[0], : shape[1]]
        soil = np.where(known, soil, guess).astype(np.float32)
    # Rivers and lakes: the surface counts as the ground, not the bed.
    wet = camera.shoot(box, FINE, span, ["seen"], soil=False, only=2)
    soil = np.where((wet["shape"][:, :, 3] > 0) & ((wet["height"] > soil) & (wet["height"] < soil + 14) | (not grounds and not indoors) & ~known), wet["height"], soil)
    floors = slabs(camera, box, span, slab[1]) if slab else levels(camera, box, span, soil, plan, DECKS.get(place, ()))
    deep = None if slab else underground(camera, box, span, soil, plan)
    if deep:
        floors.append(deep)
    border = np.ones(shape, np.float32) if slab else playable(plan[:, :2], box, shape, 14 if indoors else 38)
    report(f"{place}: floors {[(f.number, round(f.area)) for f in floors]} after {time.time() - began:.0f} s")

    work = target.with_name(f".{place}.new")
    shutil.rmtree(work, ignore_errors=True)
    ink = Ink(camera)
    pens, tiles = ThreadPoolExecutor(6), []
    across, down = round(box[2] / unit), round(box[3] / unit)
    depth = max(0, int(np.ceil(np.log2(max(across, down)))))
    interval = 0.0 if indoors else 2.0 if np.ptp(np.quantile(soil[border > 0.5], (0.02, 0.98))) < 45 else 5.0
    drawn = []
    # Without a sky there is nothing to see from above but the rooms themselves.
    order = [("plan", f) for f in floors] + [("aerial", f) for f in floors if not f.number and not indoors] + [("inside", f) for f in floors]
    bases = {}
    for look, floor in order:
        name = f"{look}{floor.number}"
        fields = ink.texture(np.dstack([soil, floor.floor, ndimage.gaussian_filter(floor.rooms.astype(np.float32), 1.4), whole_buildings(border, floor.rooms)]).astype(np.float32), smooth=True)
        block = 4  # tiles per side drawn at once
        # Upper floors are drawn over the ground floor, so that they look complete from afar.
        # What a sheet does not change is left to the one below it.
        base = bases.get("aerial" if look == "inside" and not indoors else look)
        whole = base.copy() if base is not None else np.zeros((down * TILE // 2, across * TILE // 2, 3), np.uint8)
        partial = base is not None and floor.number >= 0

        def busy(x: float, y: float, side: float) -> bool:
            """Whether this floor has rooms in a square, given in metres from the corner of the map."""
            a, b, e, f = (max(0, round(v * FINE)) for v in (y, y + side, x, x + side))
            return bool(floor.rooms[a:b, e:f].any())

        def expose(z: int) -> list:
            """Draws the squares of one size, a few at once, and says which ones were worth keeping."""
            side, columns, lines = unit * 2.0 ** z, across * 2 ** -z, down * 2 ** -z
            spots, rim = [], 1  # one more tile around, so shadows and lines cross the seams
            for r in range(0, lines, block):
                for c in range(0, columns, block):
                    if only and (name, int(c * 2.0 ** z) // block, int(r * 2.0 ** z) // block) not in only:
                        continue
                    if (partial or z < 0) and not busy((c - rim) * side, (r - rim) * side, (block + 2 * rim) * side):
                        continue
                    wide, high = min(block, columns - c), min(block, lines - r)
                    part = (box[0] + (c - rim) * side, box[1] + (r - rim) * side, (wide + 2 * rim) * side, (high + 2 * rim) * side)
                    image = shoot(camera, ink, look, floor, floors[0], part, scale * 2.0 ** -z, span, box, fields, interval, indoors)
                    image = image[rim * TILE : -rim * TILE, rim * TILE : -rim * TILE]
                    if not z:
                        whole[r * TILE // 2 : (r + high) * TILE // 2, c * TILE // 2 : (c + wide) * TILE // 2] = halve(image)
                    for i in range(high):
                        for j in range(wide):
                            if (partial or z < 0) and not busy((c + j) * side - 1, (r + i) * side - 1, side + 2):
                                continue
                            spots.append(f"{c + j}_{r + i}")
                            tiles.append(pens.submit(save, image[i * TILE : (i + 1) * TILE, j * TILE : (j + 1) * TILE].copy(), work / name / str(z) / f"{c + j}_{r + i}.webp", look))
            return spots

        kept = expose(0)
        # Rooms are small and full of things, so they are also drawn twice as large.
        close = {-1: expose(-1)} if look == "inside" and scale < 16 else {}
        fields.release()
        if not floor.number:
            bases[look] = whole.copy()
        small = {0: kept}
        touched = {tuple(map(int, spot.split("_"))) for spot in kept}
        for z in range(1, depth + 1):
            small[z], touched = [], {(c // 2, r // 2) for c, r in touched}
            for r in range(-(-whole.shape[0] // TILE)):
                for c in range(-(-whole.shape[1] // TILE)):
                    piece = whole[r * TILE : (r + 1) * TILE, c * TILE : (c + 1) * TILE]
                    if not piece.any() or partial and (c, r) not in touched:
                        continue
                    sheet = np.zeros((TILE, TILE, 3), np.uint8)
                    sheet[:] = (26, 65, 60)
                    sheet[: piece.shape[0], : piece.shape[1]] = piece
                    small[z].append(f"{c}_{r}")
                    tiles.append(pens.submit(save, sheet, work / name / str(z) / f"{c}_{r}.webp", look))
            whole = halve(whole)
        drawn.append({"name": name, "look": look, "level": floor.number, "area": round(floor.area), "tiles": small if partial or floor.number else None, "close": close.get(-1)})
    pens.shutdown()
    for tile in tiles:
        tile.result()  # a full disk, for one: half a map is not a map
    camera.check("GL_OUT_OF_MEMORY", "GL_INVALID_FRAMEBUFFER_OPERATION")
    sheet = {
        "stamp": stamp, "style": STYLE, "box": box, "scale": scale, "tile": TILE, "depth": depth, "across": across, "down": down, "sheets": drawn,
        "indoors": indoors,
    }
    (work / "map.json").write_text(json.dumps(sheet), "utf-8")
    np.savez_compressed(work / "floors.npz", box=np.array(box), step=np.array(2.0), soil=soil[:: 2 * FINE, :: 2 * FINE].astype(np.float16),
                        **{f"floor{f.number}": f.floor[:: 2 * FINE, :: 2 * FINE].astype(np.float16) for f in floors},
                        **{f"rooms{f.number}": f.rooms[:: 2 * FINE, :: 2 * FINE] for f in floors})
    swap(work, target)
    report(f"{place}: done in {time.time() - began:.0f} s")
    return sheet


def shoot(camera: Camera, ink: Ink, look: str, floor: Level, ground: Level, part: tuple, scale: float, span: tuple, box: tuple, fields, interval: float, indoors: bool) -> np.ndarray:
    fine = scale * 2  # drawn at twice the size and halved, for smooth edges
    ceiling = floor.floor + (HEADS if look == "inside" else EYES)
    if floor.number > 0 and look == "plan":
        ceiling = np.where(floor.rooms, ceiling, ground.floor + EYES).astype(np.float32)
    if look != "plan":
        # Without a sky the photo is taken from just under the ceiling lights.
        cover = (floor.floor + 2.0, box) if indoors else (None, None)
        top = camera.shoot(part, fine, span, ["seen"], *cover, soil=look == "inside" or floor.number >= 0, only=3, keep=True)
        layers = {"topShape": top["shape"], "topHeight": top["height"], "topColour": top["colour"]}
        if look == "inside":
            cut = camera.shoot(part, fine, span, ["seen"], ceiling, box, soil=floor.number >= 0, only=3, keep=True)
            lines, panes = camera.cut(part, fine, ["walls"], ceiling, box), camera.cut(part, fine, ["seen"], ceiling, box)
            layers |= {"cutShape": cut["shape"], "cutHeight": cut["height"], "cutColour": cut["colour"], "strokes": ink.strokes(lines, panes, fine)}
            lines.release(); panes.release()
    else:
        top = camera.shoot(part, fine, span, ["seen"], soil=floor.number >= 0, keep=True)
        cut = camera.shoot(part, fine, span, ["seen"], ceiling, box, soil=floor.number >= 0, keep=True)
        lines, panes = camera.cut(part, fine, ["walls"], ceiling, box), camera.cut(part, fine, ["seen"], ceiling, box)
        layers = {"topShape": top["shape"], "topHeight": top["height"], "cutShape": cut["shape"], "cutHeight": cut["height"],
                  "strokes": ink.strokes(lines, panes, fine), "solid": ink.solid(top, cut, fine)}
        for sheet in (lines, panes, top["colour"], cut["colour"]):
            sheet.release()
    lot = ((part[0] - box[0]) / box[2], (part[1] - box[1]) / box[3], part[2] / box[2], part[3] / box[3])
    return ink.draw(look, layers, fields, lot, fine, interval, floor.number < 0)


def swap(work: Path, target: Path) -> None:
    """The new drawing takes the place of the old one in one step, with what was read next to it."""
    for name in ("loot.json", "scout.json"):
        if (target / name).exists():
            shutil.copy2(target / name, work / name)
    old = target.with_name(f".{target.name}.old")
    shutil.rmtree(old, ignore_errors=True)
    for left in range(20, -1, -1):
        try:
            if target.exists():
                target.rename(old)
            work.rename(target)
            break
        except PermissionError:  # the app is reading one of its pictures right now
            if not left:
                if old.exists() and not target.exists():
                    old.rename(target)
                raise
            time.sleep(0.25)
    shutil.rmtree(old, ignore_errors=True)


def whole_buildings(border: np.ndarray, rooms: np.ndarray) -> np.ndarray:
    """A building is either inside the playable area or outside, never half faded."""
    labels, count = ndimage.label(ndimage.maximum_filter(rooms, 5))
    if not count:
        return border
    inside = ndimage.mean(border, labels, np.arange(count + 1)) > 0.4
    inside[0] = False
    return np.where(labels > 0, inside[labels].astype(np.float32), border)


def halve(image: np.ndarray) -> np.ndarray:
    h, w = image.shape[0] // 2 * 2, image.shape[1] // 2 * 2
    a = image[:h, :w].astype(np.uint16)
    return ((a[::2, ::2] + a[1::2, ::2] + a[::2, 1::2] + a[1::2, 1::2] + 2) // 4).astype(np.uint8)


def save(image: np.ndarray, path: Path, look: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(image).save(path, "WEBP", quality=84 if look == "plan" else 80, method=4)
