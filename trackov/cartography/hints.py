"""The few things about each map that the files alone do not tell."""

from ..places import SAME

__all__ = ["DECKS", "SAME", "SLABS"]

# Heights of the floors of a building so large that counting up from the terrain does not work.
DECKS = {"interchange": (21.2, 27.0, 36.6)}

# Places built deep into the rock: what the plan has to cover (left, top, right, bottom) and the
# height of each floor, by its number.
SLABS = {"end-of-the-line": ((-76, -44, 134, 230), {0: 5.3, -1: -12.3, -2: -22.0, -3: -27.3})}
