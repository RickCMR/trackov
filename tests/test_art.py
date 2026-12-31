"""Everything the app draws has its own drawing: nobody shows up with the spare one."""
import re
from pathlib import Path

from tests.test_engine import catalog, needs_data, progress  # noqa: F401  (fixtures)
from trackov.arms import Armoury
from trackov.gear import Wardrobe
from trackov.ladder import SHELVES
from trackov.market import Market

JS = Path(__file__).parent.parent / "trackov" / "ui" / "js"


def drawn(file, name):
    """The keys of an object written at the top level of a script."""
    body = re.search(rf"^const {name} = {{\n(.*?)^}};", (JS / file).read_text("utf8"), re.S | re.M)[1]
    return {a or b for a, b in re.findall(r"(?:^\s+|, )(?:'([\w-]+)'|(\w+)): ", body, re.M)}


def pictures():
    """Who has a drawing of their own, and which kinds of guard there are."""
    text = (JS / "people.js").read_text("utf8")
    keys = lambda name: set(re.findall(r"^  ([\w-]+): ", re.search(rf"^(?:export )?const {name} = {{\n(.*?)^}};", text, re.S | re.M)[1], re.M))
    return keys("OWN") | keys("people"), keys("guards"), text


@needs_data
def test_every_boss_has_a_face(progress, catalog):
    people, guards, text = pictures()
    kinds = dict(re.findall(r"(\w+): '(\w+)'", re.search(r"^const GUARD = {(.*?)^};", (JS / "faces.js").read_text("utf8"), re.S | re.M)[1]))
    armoury = Armoury(catalog, Market(catalog, progress))
    everyone = {b["id"]: b["name"] for b in armoury.bosses(armoury.ammo())}
    assert not [name for id, name in everyone.items() if id not in people and id not in kinds]
    assert set(kinds.values()) <= guards and not set(kinds) & people


def test_every_part_is_drawn():
    """The heads and weapons that the pictures ask for exist, and none is left over."""
    people, guards, text = pictures()
    drawn_parts = lambda name: set(re.findall(r"^  (\w+): ", re.search(rf"^const {name} = {{\n(.*?)^}};", text, re.S | re.M)[1], re.M))
    assert drawn_parts("HEADS") == set(re.findall(r"HEADS\.(\w+)", text))
    used = set(re.findall(r"(?:port|aim|guard)\(HEADS\.\w+, '(\w+)'", text)) | set(re.findall(r"slung\('(\w+)'\)", text))
    assert drawn_parts("GUNS") == used
    lives = text[text.index("const LIVES = {"):text.index("export const yard")]
    places = set(re.findall(r"\w+: '(\w+)'", lives)) | {"works"}
    assert drawn_parts("PLACES") == places


@needs_data
def test_maps_traders_calibers_and_shelves_have_their_mark(progress, catalog):
    shapes, market = drawn("marks.js", "SHAPES"), Market(catalog, progress)
    assert set(catalog.maps) <= shapes and {name for name, *_ in SHELVES} <= shapes
    assert {r["sort"] for r in Wardrobe(catalog, market).rows} <= shapes
    assert {catalog.traders[q["trader"]]["slug"] for q in catalog.tasks.values()} <= drawn("marks.js", "EMBLEMS")
    assert set(Armoury(catalog, market).calibers) <= drawn("cartridge.js", "SIZES")


def test_every_mark_has_its_ink_with_the_lights_on_and_off():
    text, css = (JS / "signs.js").read_text("utf8"), (JS.parent / "css" / "base.css").read_text("utf8")
    tokens = dict(re.findall(r"(\w+): '(--[\w-]+)'", re.search(r"^const TOKENS = {(.*?)};", text, re.M)[1]))
    assert {a for a in re.findall(r"(?:fill|edge|pen): '(\w+)'", text)} <= {*tokens, 'none'}
    assert {ink for ink in re.findall(r"\w+: '(\w+)'", re.search(r"^const FAMILY = {\n(.*?)^};", text, re.S | re.M)[1])} <= {*tokens, 'none'}
    for name in tokens.values():
        assert css.count(f"  {name}: ") == 2, name
