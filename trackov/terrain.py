"""Draws a topographic plan of each map from nothing but known 3D positions.

Loot, spawns, doors and exits all sit on the ground or on a floor. Thousands of them give
enough height samples to estimate the terrain, trace its contour lines and find its edge.
"""

from __future__ import annotations

from math import cos, radians, sin

import numpy as np

GRID = 190  # cells along the longer side


def project(points: np.ndarray, rotation: float) -> np.ndarray:
    """World (x, z) to a north-up plan: x to the right, y downwards."""
    angle = radians(rotation)
    x, z = points[:, 0], points[:, 1]
    east = x * cos(angle) + z * sin(angle)
    north = z * cos(angle) - x * sin(angle)
    return np.stack([east, -north], axis=1)


def blur(field: np.ndarray, sigma: float) -> np.ndarray:
    reach = max(1, int(sigma * 3))
    kernel = np.exp(-0.5 * (np.arange(-reach, reach + 1) / sigma) ** 2)
    kernel /= kernel.sum()
    padded = np.pad(field, reach, mode="constant")
    rows = np.apply_along_axis(lambda line: np.convolve(line, kernel, "valid"), 1, padded)
    return np.apply_along_axis(lambda line: np.convolve(line, kernel, "valid"), 0, rows)


def ground(points: np.ndarray, heights: np.ndarray, shape: tuple, origin, cell: float):
    """Ground height per cell: the lowest samples win, because upper floors sit above it."""
    column = ((points[:, 0] - origin[0]) / cell).astype(int)
    row = ((points[:, 1] - origin[1]) / cell).astype(int)
    low = np.full(shape, np.inf)
    np.minimum.at(low, (row, column), heights)
    known = np.isfinite(low)
    values = np.where(known, low, 0.0)
    result, weight = np.zeros(shape), np.zeros(shape)
    # Fine detail where samples are dense, broad averages where they are sparse.
    for sigma, trust in ((3.2, 1.0), (7, 0.05), (16, 0.002), (40, 0.00005)):
        result += trust * blur(values, sigma)
        weight += trust * blur(known.astype(float), sigma)
    return result / np.maximum(weight, 1e-12), blur(known.astype(float), 5.0)


def contour(field: np.ndarray, level: float) -> list[np.ndarray]:
    """Marching squares, joined into polylines, in grid coordinates (x, y)."""
    high = field > level
    segments: dict = {}

    def cross(r0, c0, r1, c1):
        a, b = field[r0, c0], field[r1, c1]
        t = 0.5 if a == b else (level - a) / (b - a)
        return (c0 + (c1 - c0) * t, r0 + (r1 - r0) * t)

    code = high[:-1, :-1] * 8 + high[:-1, 1:] * 4 + high[1:, 1:] * 2 + high[1:, :-1] * 1
    pairs = {1: "lb", 2: "br", 3: "lr", 4: "tr", 6: "tb", 7: "lt", 8: "lt", 9: "tb", 11: "tr", 12: "lr", 13: "br", 14: "lb"}
    for r, c in zip(*np.nonzero((code > 0) & (code < 15))):
        r, c = int(r), int(c)
        edges = {"t": ("h", r, c), "b": ("h", r + 1, c), "l": ("v", r, c), "r": ("v", r, c + 1)}
        kind = int(code[r, c])
        for a, b in ([pairs[kind]] if kind in pairs else ["lt", "br"] if kind == 5 else ["tr", "lb"]):
            segments.setdefault(edges[a], []).append(edges[b])
            segments.setdefault(edges[b], []).append(edges[a])

    def place(edge):
        kind, r, c = edge
        return cross(r, c, r, c + 1) if kind == "h" else cross(r, c, r + 1, c)

    lines = []
    while segments:
        ends = next((e for e, near in segments.items() if len(near) == 1), None) if len(segments) < 4000 else None
        start = ends or next(iter(segments))
        path, here = [start], start
        while segments.get(here):
            following = segments[here].pop()
            if not segments[here]:
                del segments[here]
            back = segments.get(following, [])
            if here in back:
                back.remove(here)
                if not back:
                    del segments[following]
            path.append(following)
            here = following
        segments.pop(start, None) if not segments.get(start) else None
        lines.append(np.array([place(e) for e in path]))
    return lines


def path_data(lines: list[np.ndarray], origin, cell: float, shortest: float) -> str:
    out = []
    for line in lines:
        if len(line) < 3:
            continue
        points = line * cell + cell / 2 + origin
        if np.hypot(*np.diff(points, axis=0).T).sum() < shortest:
            continue
        closed = np.allclose(line[0], line[-1])
        keep = points[:: 2 if len(points) > 24 else 1]
        if not closed and not np.allclose(keep[-1], points[-1]):
            keep = np.vstack([keep, points[-1]])
        text = "L".join(f"{x:.1f} {y:.1f}" for x, y in keep)
        out.append(f"M{text}{'Z' if closed else ''}")
    return "".join(out)


def mainland(plan: np.ndarray) -> np.ndarray:
    """Which samples belong to the playable area. A few points sit far away from it
    (event spots, leftovers) and would only shrink the useful part of the drawing."""
    cell = float(np.max(np.quantile(plan, 0.95, axis=0) - np.quantile(plan, 0.05, axis=0))) / 22
    cells = np.floor(plan / cell).astype(int)
    waiting = {tuple(c) for c in cells}
    label, sizes = {}, []
    while waiting:
        todo = [waiting.pop()]
        members = []
        while todo:
            c, r = here = todo.pop()
            members.append(here)
            for near in [(c + i, r + j) for i in range(-2, 3) for j in range(-2, 3)]:
                if near in waiting:
                    waiting.remove(near)
                    todo.append(near)
        for member in members:
            label[member] = len(sizes)
        sizes.append(0)
    owner = np.array([label[tuple(c)] for c in cells])
    counts = np.bincount(owner)
    return counts[owner] >= max(12, len(plan) * 0.06)


def survey(samples: np.ndarray, rotation: float) -> dict:
    """samples: rows of x, y (height), z in game coordinates."""
    plan = project(samples[:, [0, 2]], rotation)
    keep = mainland(plan)
    plan, heights = plan[keep], samples[keep, 1]
    span = np.ptp(plan, axis=0)
    margin = max(span) * 0.115  # wider than the blur reaches, so the edge always closes
    origin = plan.min(axis=0) - margin
    size = span + 2 * margin
    cell = float(max(size) / GRID)
    shape = (int(size[1] / cell) + 2, int(size[0] / cell) + 2)
    field, density = ground(plan, heights, shape, origin, cell)

    edge = np.quantile(density[density > 0], 0.0) + density.max() * 0.012
    inside = density > edge
    relief = field[inside]
    low, high = np.quantile(relief, [0.01, 0.99])
    step = next((s for s in (0.5, 1, 2, 2.5, 5, 10, 20) if (high - low) / s <= 16), 25)
    levels = np.arange(np.ceil(low / step) * step, high, step)
    # Let the contours fade out just past the edge instead of wandering over empty ground.
    masked = np.where(density > edge * 0.6, field, np.nan)
    lines = []
    for level in levels:
        traced = contour(np.nan_to_num(masked, nan=-1e6), float(level))
        kept = []
        for line in traced:
            r = np.clip(line[:, 1].round().astype(int), 0, shape[0] - 1)
            c = np.clip(line[:, 0].round().astype(int), 0, shape[1] - 1)
            kept += split(line, inside[r, c])
        data = path_data(kept, origin, cell, shortest=max(size) * 0.03)
        if data:
            lines.append({"height": float(level), "major": bool(round(level / step) % 5 == 0), "d": data})
    outline = path_data(contour(density, edge), origin, cell, shortest=max(size) * 0.12)
    rows, columns = np.nonzero(inside)
    corner = origin + cell * np.array([columns.min(), rows.min()])
    used = cell * np.array([np.ptp(columns) + 1, np.ptp(rows) + 1])
    return {
        "box": [round(float(v), 1) for v in (*corner, *used)],
        "step": step, "contours": lines, "outline": outline,
    }


def split(line: np.ndarray, keep: np.ndarray) -> list[np.ndarray]:
    if keep.all():
        return [line]
    runs = np.split(np.arange(len(line)), np.nonzero(np.diff(keep.astype(int)))[0] + 1)
    return [line[run] for run in runs if keep[run[0]] and len(run) > 3]
