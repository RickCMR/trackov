"""Reads the installed game's scenes: which shapes stand where. Only ever opens files for reading.

A map is a set of Unity scenes. Each scene is a tree of transforms; the leaves we care about
are meshes that get drawn, simple collision shapes and the terrain.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import UnityPy

log = logging.getLogger("trackov.cartography")

# Unity vertex formats: numpy type and scale.
FORMATS = {
    0: ("<f4", 1), 1: ("<f2", 1), 2: ("u1", 255), 3: ("i1", 127), 4: ("<u2", 65535), 5: ("<i2", 32767),
    6: ("u1", 1), 7: ("i1", 1), 8: ("<u2", 1), 9: ("<i2", 1), 10: ("<u4", 1), 11: ("<i4", 1),
}
SHADOWS_ONLY = 3
LAYER_HIGH_COLLIDER, LAYER_LOW_COLLIDER = 12, 18


@dataclass
class Shape:
    """Triangles in their own space, one material slot per submesh."""
    points: np.ndarray
    normals: np.ndarray
    uv: np.ndarray
    faces: list[np.ndarray]


@dataclass
class Thing:
    """One placed shape."""
    name: str
    path: str
    scene: str
    layer: int
    mesh: tuple
    materials: list
    matrix: np.ndarray
    solid: bool = False  # a collision shape, not something you see


@dataclass
class Ground:
    """A Unity terrain: a height grid and how much of each texture covers it."""
    origin: np.ndarray
    size: np.ndarray
    heights: np.ndarray
    holes: np.ndarray | None
    weights: np.ndarray
    layers: list
    trees: list = field(default_factory=list)


class Library:
    """Opens asset files on demand and hands out their objects."""

    def __init__(self, game: Path):
        self.data = game / "EscapeFromTarkov_Data"
        self.files: dict[str, tuple] = {}
        self.shapes: dict[tuple, Shape | None] = {}
        self.trees: dict[tuple, dict] = {}

    def scene_names(self) -> list[str]:
        for o in self.open("globalgamemanagers")[1].values():
            if o.type.name == "BuildSettings":
                return o.read_typetree()["scenes"]
        raise LookupError("the game's scene list is missing")

    def scenes_of(self, preset: str) -> list[int]:
        """Build numbers of the scenes a location loads."""
        number = {path.lower(): i for i, path in enumerate(self.scene_names())}
        found: dict[int, None] = {}
        env = UnityPy.load(str(self.data / "StreamingAssets" / "Windows" / preset))
        for o in env.objects:
            if o.type.name != "MonoBehaviour":
                continue
            for key in o.read_typetree().get("_scenesResourceKeys") or []:
                at = number.get(key["path"].lower())
                if at is not None:
                    found[at] = None
        lost = [n for n in found if not (self.data / f"level{n}").exists()]
        if lost or not found:  # an empty map would take the place of a good one
            raise LookupError(f"the game has changed and the scenes of {preset} are not where they were")
        return list(found)

    def open(self, name: str) -> tuple[list[str], dict]:
        name = name.rsplit("/", 1)[-1]
        if name not in self.files:
            path = self.data / name
            if not path.exists():
                self.files[name] = ([], {})
            else:
                file = next(iter(UnityPy.load(str(path)).files.values()))
                self.files[name] = ([e.path for e in file.externals], file.objects)
        return self.files[name]

    def key(self, home: str, pointer: dict) -> tuple | None:
        """Turns a pointer inside one file into (file, id)."""
        if not pointer or not pointer["m_PathID"]:
            return None
        if pointer["m_FileID"] == 0:
            return home, pointer["m_PathID"]
        near = self.open(home)[0]
        return near[pointer["m_FileID"] - 1].rsplit("/", 1)[-1], pointer["m_PathID"]

    def tree(self, key: tuple) -> dict | None:
        if key not in self.trees:
            reader = self.open(key[0])[1].get(key[1])
            self.trees[key] = reader.read_typetree() if reader else None
        return self.trees[key]

    def stream(self, info: dict) -> bytes:
        with open(self.data / info["path"].rsplit("/", 1)[-1], "rb") as file:
            file.seek(info["offset"])
            return file.read(info["size"])

    def shape(self, key: tuple) -> Shape | None:
        if key not in self.shapes:
            reader = self.open(key[0])[1].get(key[1])
            try:
                self.shapes[key] = self._shape(reader.read_typetree()) if reader else builtin(key[1])
            except (KeyError, ValueError, IndexError) as error:
                log.warning("mesh %s skipped: %r", key, error)
                self.shapes[key] = None
        return self.shapes[key]

    def _shape(self, t: dict) -> Shape | None:
        data = t["m_VertexData"]
        count = data["m_VertexCount"]
        raw = data["m_DataSize"]
        if not count:
            return None
        if not len(raw) and t["m_StreamData"]["size"]:
            raw = self.stream(t["m_StreamData"])
        raw = np.frombuffer(bytes(raw), np.uint8)
        channels = data["m_Channels"]
        strides, starts, at = {}, {}, 0
        for c in channels:
            if c["dimension"] & 15:
                size = np.dtype(FORMATS[c["format"]][0]).itemsize * (c["dimension"] & 15)
                strides[c["stream"]] = max(strides.get(c["stream"], 0), c["offset"] + size)
        for stream in sorted(strides):
            strides[stream] = (strides[stream] + 3) & ~3
            starts[stream] = at
            at = (at + strides[stream] * count + 15) & ~15

        def channel(n: int, width: int) -> np.ndarray | None:
            c = channels[n] if n < len(channels) else None
            dims = c["dimension"] & 15 if c else 0
            if not dims:
                return None
            kind, scale = FORMATS[c["format"]]
            stride, start = strides[c["stream"]], starts[c["stream"]] + c["offset"]
            size = np.dtype(kind).itemsize * dims
            rows = np.lib.stride_tricks.as_strided(raw[start:], (count, size), (stride, 1))
            values = np.ascontiguousarray(rows).view(kind).astype(np.float32) / scale
            return values[:, :width] if dims >= width else None

        points = channel(0, 3)
        if points is None:
            return None
        normals = channel(1, 3)
        uv = channel(4, 2)
        kind = "<u2" if t["m_IndexFormat"] == 0 else "<u4"
        width = np.dtype(kind).itemsize
        buffer = bytes(t["m_IndexBuffer"])
        faces = []
        for part in t["m_SubMeshes"]:
            if part["topology"] != 0:
                faces.append(np.zeros((0, 3), np.uint32))
                continue
            index = np.frombuffer(buffer, kind, part["indexCount"], part["firstByte"]).astype(np.uint32)
            faces.append((index[: len(index) // 3 * 3] + part.get("baseVertex", 0)).reshape(-1, 3))
        zeros = lambda n: np.zeros((count, n), np.float32)
        return Shape(points, normals if normals is not None else zeros(3), uv if uv is not None else zeros(2), faces)


def builtin(number: int) -> Shape | None:
    """Unity's own cube (10202) and quads; the rest of its primitives are never landmarks."""
    if number == 10202:
        return box((0, 0, 0), (1, 1, 1))
    return None


def box(center, size) -> Shape:
    corners = np.array([[x, y, z] for x in (-.5, .5) for y in (-.5, .5) for z in (-.5, .5)], np.float32)
    faces = np.array([[0, 1, 3], [0, 3, 2], [4, 6, 7], [4, 7, 5], [0, 4, 5], [0, 5, 1],
                      [2, 3, 7], [2, 7, 6], [0, 2, 6], [0, 6, 4], [1, 5, 7], [1, 7, 3]], np.uint32)
    a, b, c = (corners[faces[:, i]] for i in range(3))
    inward = (np.cross(b - a, c - a) * (a + b + c)).sum(axis=1) < 0
    faces[inward] = faces[inward][:, ::-1]
    points = corners * np.array(size, np.float32) + np.array(center, np.float32)
    return Shape(points, np.zeros_like(points), np.zeros((8, 2), np.float32), [faces])


def local_matrix(t: dict) -> np.ndarray:
    q, p, s = t["m_LocalRotation"], t["m_LocalPosition"], t["m_LocalScale"]
    x, y, z, w = q["x"], q["y"], q["z"], q["w"]
    turn = np.array([
        [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
        [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
        [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
    ])
    m = np.eye(4)
    m[:3, :3] = turn * (s["x"], s["y"], s["z"])
    m[:3, 3] = p["x"], p["y"], p["z"]
    return m


@dataclass
class Scene:
    name: str
    things: list[Thing]
    grounds: list[Ground]
    names: list[tuple]  # (name, path, position) of every named empty, to find landmarks


def read_scene(library: Library, number: int, title: str) -> Scene:
    home = f"level{number}"
    kinds: dict[str, list] = {}
    for o in library.open(home)[1].values():
        kinds.setdefault(o.type.name, []).append(o)
    nodes = {o.path_id: o.read_typetree() for kind in ("Transform", "RectTransform") for o in kinds.get(kind, [])}
    objects = {o.path_id: o.read_typetree() for o in kinds.get("GameObject", [])}
    world: dict[int, tuple] = {}

    def place(start: int) -> tuple:
        """World matrix, whether it is switched on, and the path of names above it."""
        chain, at = [], start
        while at and at not in world:
            chain.append(at)
            at = nodes[at]["m_Father"]["m_PathID"]
        matrix, on, path = world.get(at, (np.eye(4), True, ""))
        for at in reversed(chain):
            node = nodes[at]
            owner = objects.get(node["m_GameObject"]["m_PathID"], {"m_IsActive": True, "m_Name": ""})
            matrix, on, path = matrix @ local_matrix(node), on and bool(owner["m_IsActive"]), f"{path}/{owner['m_Name']}"
            world[at] = matrix, on, path
        return world[start]

    of_object = {node["m_GameObject"]["m_PathID"]: place(key) for key, node in nodes.items()}
    drawn = {}
    for o in kinds.get("MeshFilter", []):
        t = o.read_typetree()
        drawn[t["m_GameObject"]["m_PathID"]] = library.key(home, t["m_Mesh"])

    # Of every level-of-detail group only the finest version counts.
    coarse, fine = set(), set()
    for o in kinds.get("LODGroup", []):
        t = o.read_typetree()
        for i, lod in enumerate(t["m_LODs"]):
            (coarse if i else fine).update(r["renderer"]["m_PathID"] for r in lod["renderers"])
    coarse -= fine

    things = []
    for o in kinds.get("MeshRenderer", []):
        if o.path_id in coarse:
            continue
        t = o.read_typetree()
        owner = t["m_GameObject"]["m_PathID"]
        mesh = drawn.get(owner)
        matrix, on, path = of_object[owner]
        if not (mesh and on and t["m_Enabled"] and t["m_CastShadows"] != SHADOWS_ONLY):
            continue
        name = objects[owner]["m_Name"]
        if re.search(r"shadow", name, re.I):
            continue
        things.append(Thing(name, path, title, objects[owner]["m_Layer"], mesh,
                            [library.key(home, m) for m in t["m_Materials"]], matrix))

    for o in kinds.get("MeshCollider", []) + kinds.get("BoxCollider", []):
        t = o.read_typetree()
        owner = t["m_GameObject"]["m_PathID"]
        layer = objects[owner]["m_Layer"]
        matrix, on, path = of_object[owner]
        if not on or not t["m_Enabled"] or t.get("m_IsTrigger") or layer not in (LAYER_HIGH_COLLIDER, LAYER_LOW_COLLIDER):
            continue
        if "m_Mesh" in t:
            mesh = library.key(home, t["m_Mesh"])
        else:
            c, s = t["m_Center"], t["m_Size"]
            mesh = ("box", (c["x"], c["y"], c["z"], s["x"], s["y"], s["z"]))
            library.shapes.setdefault(mesh, box(mesh[1][:3], mesh[1][3:]))
        if mesh:
            things.append(Thing(objects[owner]["m_Name"], path, title, layer, mesh, [], matrix, solid=True))

    grounds = [g for o in kinds.get("Terrain", []) if (g := read_ground(library, home, o.read_typetree(), of_object))]
    names = [(objects[key]["m_Name"], path, m[:3, 3]) for key, (m, on, path) in of_object.items() if on and key in objects]
    library.files.pop(home, None)
    return Scene(title, things, grounds, names)


def read_ground(library: Library, home: str, t: dict, of_object: dict) -> Ground | None:
    matrix, on, _ = of_object[t["m_GameObject"]["m_PathID"]]
    key = library.key(home, t["m_TerrainData"])
    if not (on and t["m_Enabled"] and key):
        return None
    data = library.tree(key)
    h, splat = data["m_Heightmap"], data["m_SplatDatabase"]
    side = h.get("m_Resolution") or h.get("m_Width")
    scale = h["m_Scale"]
    heights = np.array(h["m_Heights"], np.float32).reshape(side, side) / 32766 * scale["y"]
    holes = np.array(h.get("m_Holes") or [], np.uint8)
    weights = []
    for pointer in splat["m_AlphaTextures"]:
        texture = library.key(key[0], pointer)
        weights.append(picture(library, texture, None))
    return Ground(
        origin=matrix[:3, 3].copy(), size=np.array([scale["x"] * (side - 1), scale["y"], scale["z"] * (side - 1)]),
        heights=heights, holes=holes.reshape(side - 1, side - 1) if holes.size == (side - 1) ** 2 else None,
        weights=np.concatenate(weights, axis=2) if weights else np.zeros((1, 1, 4), np.uint8),
        layers=[library.key(key[0], layer) for layer in splat["m_TerrainLayers"]],
    )


BLOCK = {  # Unity texture format: bytes per 4x4 block (or per pixel when negative) and decoder
    10: (8, "bc1"), 12: (16, "bc3"), 24: (16, "bc6"), 25: (16, "bc7"), 26: (8, "bc4"), 27: (16, "bc5"),
    1: (-1, "a8"), 3: (-3, "rgb"), 4: (-4, "rgba"), 5: (-4, "argb"), 14: (-4, "bgra"), 63: (-1, "a8"),
}


def picture(library: Library, key: tuple | None, wanted: int | None) -> np.ndarray | None:
    """A texture as RGBA, using the stored smaller copy closest to `wanted` pixels."""
    t = library.tree(key) if key else None
    if not t or "m_TextureFormat" not in t:
        return None
    w, h, kind = t["m_Width"], t["m_Height"], t["m_TextureFormat"]
    if kind not in BLOCK:
        return None
    unit, how = BLOCK[kind]
    size = lambda a, b: max(1, (a + 3) // 4) * max(1, (b + 3) // 4) * unit if unit > 0 else a * b * -unit
    skip = 0
    if wanted:
        for _ in range(t["m_MipCount"] - 1):
            if max(w, h) <= wanted:
                break
            skip += size(w, h)
            w, h = max(1, w // 2), max(1, h // 2)
    info = t["m_StreamData"]
    if info["size"]:
        data = library.stream({**info, "offset": info["offset"] + skip, "size": size(w, h)})
    else:
        data = bytes(t["image data"])[skip : skip + size(w, h)]
    if len(data) < size(w, h):
        return None
    if unit > 0:
        import texture2ddecoder as decoder

        decode = {"bc1": decoder.decode_bc1, "bc3": decoder.decode_bc3, "bc4": decoder.decode_bc4,
                  "bc5": decoder.decode_bc5, "bc6": decoder.decode_bc6, "bc7": decoder.decode_bc7}[how]
        return np.frombuffer(decode(data, w, h), np.uint8).reshape(h, w, 4)[:, :, [2, 1, 0, 3]]
    flat = np.frombuffer(data, np.uint8).reshape(h, w, -unit)
    if how == "a8":
        return np.repeat(flat, 4, axis=2)
    if how == "rgb":
        return np.dstack([flat, np.full((h, w), 255, np.uint8)])
    return flat[:, :, {"rgba": [0, 1, 2, 3], "argb": [1, 2, 3, 0], "bgra": [2, 1, 0, 3]}[how]]


def scene_title(path: str) -> str:
    return path.rsplit("/", 1)[-1].removesuffix(".unity")


def dump(value) -> str:
    return json.dumps(value, default=str)
