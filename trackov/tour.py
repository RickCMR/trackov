"""What the game opens little by little. The game data does not tell, so this is written by hand: the
errands of the story's first chapter, Tour, each of which opens a map, introduces a trader, or both.
The logs do tell which lines the traders say, and those have names like `customs_unlock_done_...`."""

from __future__ import annotations

from typing import NamedTuple


class Stop(NamedTuple):
    maps: tuple[str, ...] = ()
    traders: tuple[str, ...] = ()
    after: tuple[str, ...] = ()  # whoever is here has been there
    how: str = ""


STOPS = {
    "start": Stop(("ground-zero",), ("therapist", "ragman", "fence")),
    "streets": Stop(("streets-of-tarkov",), (), ("start",), "Pay Therapist 250,000 roubles."),
    "interchange": Stop(("interchange",), (), ("start",), "Talk to Ragman, who has an errand for you there."),
    "customs": Stop(("customs",), ("skier",), ("interchange",), "Get out of Interchange alive, or go there three times. Then go back to Ragman."),
    "factory": Stop(("factory",), ("mechanic",), ("customs",), "Get out of Customs alive, then bring Skier five building materials found in raid."),
    "woods": Stop(("woods",), ("prapor",), ("factory",), "Get out of Factory alive, then bring Mechanic two weapons found in raid."),
    "shoreline": Stop(("shoreline",), ("peacekeeper",), ("woods",), "Take down three targets in Woods and get out alive, then go back to Skier."),
    "reserve": Stop(("reserve",), (), ("shoreline",), "Get out of Shoreline alive, then bring Prapor five PMC dogtags."),
    "lighthouse": Stop(("lighthouse",), (), ("shoreline",), "Go to Shoreline first, then pay Mechanic in dollars."),
    "the-lab": Stop(("the-lab",), (), ("shoreline",), "Go in once through the transit on Streets or Factory, with a keycard, and finish the errand there."),
    # Not part of Tour: these come later, each in its own way.
    "the-labyrinth": Stop(("the-labyrinth",), (), ("shoreline",), "Look for the way in on Shoreline, later in the story."),
    "icebreaker": Stop(("icebreaker",), (), ("shoreline",), "Later in the story, by the pier on Shoreline."),
    "terminal": Stop(("terminal",), (), ("shoreline",), "At the end of the story, by night from Shoreline."),
}
STOP_OF_MAP = {m: key for key, stop in STOPS.items() for m in stop.maps}
STOP_OF_TRADER = {t: key for key, stop in STOPS.items() for t in stop.traders}
LATER = "Later in the story."
# How the game calls the talks of Tour, and which stop is open to whoever hears them: a trader who gives
# you an errand somewhere lets you go there, and one who takes what you brought opens the next stop.
TALKS = {
    "steerts_unlock_ya_rada": "streets",  # Therapist, once paid. The typo is the game's
    "customs_unlock_start": "interchange",  # Ragman
    "customs_unlock_done": "customs",
    "unlock_zavoda_taking": "customs",  # Skier
    "sdacha_gg_bul": "factory",
    "unlock_woods_and_prapor_start": "factory",  # Mechanic
    "unlock_woods_and_prapor_end": "woods",
    "vzyatie_kvesta_na_bereg": "woods",  # Skier
    "sdacha_na_unlock_berega": "shoreline",
    "rezerv_unlock_start": "shoreline",  # Prapor
    "rezerv_unlock_end": "reserve",
    "unlock_lighthouse_ostav": "lighthouse",  # Mechanic, once he has the money
}
HALFWAY = ("aha_odin_is_dvuh",)  # only one of the two weapons
STRANGERS = {"lightkeeper": "Much later, once Lighthouse is open to you.", "btr-driver": "Meet the BTR in raid, on Woods or Streets of Tarkov."}


def passed(reached: set[str]) -> set[str]:
    """Every stop that somebody at these has been to."""
    out, ahead = set(), [*reached, "start"]
    while ahead:
        stop = ahead.pop()
        if stop not in out:
            out.add(stop)
            ahead += STOPS[stop].after
    return out


def heard(line: str) -> str | None:
    """The stop that a trader's line says is open."""
    line = f"_{line.replace("'", '')}_"
    if any(f"_{half}_" in line for half in HALFWAY):
        return None
    return next((stop for talk, stop in TALKS.items() if f"_{talk}_" in line), None)


def turn_of(place: str) -> int:
    """In which order the maps open."""
    return [*STOPS].index(STOP_OF_MAP[place]) if place in STOP_OF_MAP else len(STOPS)


def way_to_map(place: str) -> str:
    return STOPS[STOP_OF_MAP[place]].how if place in STOP_OF_MAP else LATER


def way_to_trader(slug: str) -> str:
    return STOPS[STOP_OF_TRADER[slug]].how if slug in STOP_OF_TRADER else STRANGERS.get(slug, LATER)
