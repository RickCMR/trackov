"""Finds out where you can stand: the ground, the floors above it and the bunkers below."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy import ndimage

from .camera import Camera

FINE = 4            # samples per metre
NOTHING = -999.0
EYES = 1.25         # where the walls are cut, above the floor


@dataclass
class Level:
    """One floor of the whole map."""
    number: int
    floor: np.ndarray      # height you stand on
    rooms: np.ndarray      # where that floor has a building around it
    area: float            # square metres of rooms


def shut(mask_or_height: np.ndarray, metres: float) -> np.ndarray:
    size = max(1, int(metres * FINE) | 1)
    return ndimage.minimum_filter(ndimage.maximum_filter(mask_or_height, size), size)


def open_(mask_or_height: np.ndarray, metres: float) -> np.ndarray:
    size = max(1, int(metres * FINE) | 1)
    return ndimage.maximum_filter(ndimage.minimum_filter(mask_or_height, size), size)


def fill(values: np.ndarray, known: np.ndarray) -> np.ndarray:
    """Copies the nearest known value into every unknown cell."""
    if known.all() or not known.any():
        return values
    rows, columns = ndimage.distance_transform_edt(~known, return_distances=False, return_indices=True)
    return values[rows, columns]


def holes(mask: np.ndarray, most: float) -> np.ndarray:
    """Gaps inside a mask of up to that many square metres: skylights and broken roofs."""
    gaps = ndimage.binary_fill_holes(mask) & ~mask
    labels, count = ndimage.label(gaps)
    if not count:
        return gaps
    return gaps & (ndimage.sum_labels(gaps, labels, np.arange(count + 1)) / FINE ** 2 < most)[labels]


def visited(labels: np.ndarray, count: int, floor: np.ndarray, spots: np.ndarray, box: tuple) -> np.ndarray:
    """Which of the labelled areas have a known spot standing on their floor."""
    used = np.zeros(count + 1, bool)
    r, c = ((spots[:, 1] - box[1]) * FINE).astype(int), ((spots[:, 0] - box[0]) * FINE).astype(int)
    ok = (r >= 0) & (c >= 0) & (r < labels.shape[0]) & (c < labels.shape[1])
    r, c, y = r[ok], c[ok], spots[ok, 2]
    there = (y > floor[r, c] - 0.8) & (y < floor[r, c] + 2.6)
    used[labels[r[there], c[there]]] = True
    used[0] = False
    return used


def slabs(camera: Camera, box: tuple, span: tuple, heights: dict) -> list[Level]:
    """Floors at known heights: whatever you can stand on close to each of them."""
    out = []
    shape = (round(box[3] * FINE), round(box[2] * FINE))
    for number, height in heights.items():
        seen = camera.shoot(box, FINE, span, ["low"], np.full(shape, height + EYES, np.float32), box, soil=False, upward=True)
        there = (seen["shape"][:, :, 3] > 0) & (np.abs(seen["height"] - height) < 1.2)
        rooms = open_(shut(there.astype(np.uint8), 1.5), 0.8) > 0
        rooms |= holes(rooms, 40)
        floor = np.where(there, seen["height"], height).astype(np.float32)
        out.append(Level(number, np.full(shape, height, np.float32) if not number else floor, rooms, float(rooms.sum()) / FINE ** 2))
    return out


def levels(camera: Camera, box: tuple, span: tuple, soil: np.ndarray, spots: np.ndarray, decks: tuple = (), most: int = 5) -> list[Level]:
    """soil: height of the ground, sampled FINE times per metre over the box; spots: known places
    (plan x, plan y, height); decks: floor heights of the largest building, when they are known."""
    def stand(ceiling, only=0):
        seen = camera.shoot(box, FINE, span, ["low"], ceiling, box, soil=False, upward=True, only=only)
        return np.where(seen["shape"][:, :, 3] > 0, seen["height"], NOTHING).astype(np.float32)

    roof = camera.shoot(box, FINE, span, ["seen"], soil=False, only=1)
    covered = np.where(roof["shape"][:, :, 3] > 0, roof["height"], NOTHING)

    # Platforms and slabs a step above the ground belong to the ground floor.
    slab = open_(shut(np.maximum(stand(soil + 1.7), soil), 0.6), 2.2)
    floor = np.maximum(soil, slab)
    out, big = [], None
    for number in range(most):
        rooms = open_(shut((covered > floor + 2.1).astype(np.uint8), 0.7), 1.6) > 0
        rooms |= holes(rooms, 160)
        if number:
            rooms &= known
        labels, count = ndimage.label(rooms)
        if count:
            sizes = ndimage.sum_labels(rooms, labels, np.arange(count + 1)) / FINE ** 2
            keep = sizes >= (9 if number == 0 else 90)
            if number:
                keep |= (sizes >= 20) & visited(labels, count, floor, spots, box)
            elif decks:
                big = ndimage.maximum_filter(labels == 1 + np.argmax(sizes[1:]), 9)
            rooms = keep[labels] & rooms
        climb = floor
        if big is not None:
            rooms, floor = rooms & ~big, floor.copy()
            if number < len(decks):
                deck = open_(shut(stand(np.full_like(soil, decks[number] + 0.7)), 0.6), 2.2)
                inside = big & (deck > decks[number] - 1.7) & (covered > deck + 2.1)
                inside = open_(shut(inside.astype(np.uint8), 0.7), 1.6) > 0
                rooms |= inside
                floor = np.where(inside, deck, np.where(big, soil, floor)).astype(np.float32)
        area = float(rooms.sum()) / FINE ** 2
        if number and area < 150:
            break
        out.append(Level(number, floor, rooms, area))
        floor = climb
        above = stand(floor + 5.6, only=1)
        higher = stand(floor + 7.8, only=1)
        above = np.where(above > floor + 2.15, above, np.where(higher > floor + 2.15, higher, NOTHING))
        above = open_(shut(above, 0.9), 2.0)
        known = (above > NOTHING + 1) & (ndimage.maximum_filter(rooms if big is None else rooms | big, 5) > 0)
        if known.sum() / FINE ** 2 < 150 and number + 1 >= len(decks):
            break
        floor = np.where(known, above, floor)
    return out


def underground(camera: Camera, box: tuple, span: tuple, soil: np.ndarray, spots: np.ndarray) -> Level | None:
    """The deepest floor well below the ground, where at least one of the known spots
    (plan x, plan y, height) says that players get there."""
    seen = camera.shoot(box, FINE, span, ["low"], soil - 2.4, box, soil=False, upward=True, lowest=True)
    deep = np.where(seen["shape"][:, :, 3] > 0, seen["height"], NOTHING).astype(np.float32)
    known = open_(shut((deep > soil - 40).astype(np.uint8), 0.7), 1.8) > 0
    labels, count = ndimage.label(known)
    if not count:
        return None
    sizes = ndimage.sum_labels(known, labels, np.arange(count + 1)) / FINE ** 2
    known &= ((sizes >= 30) & visited(labels, count, deep, spots, box))[labels] & (labels > 0)
    area = float(known.sum()) / FINE ** 2
    if area < 200:
        return None
    floor = open_(shut(np.where(deep > soil - 40, deep, NOTHING), 0.7), 1.8)
    floor = fill(floor, known & (floor > NOTHING + 1))
    return Level(-1, floor.astype(np.float32), known, area)
