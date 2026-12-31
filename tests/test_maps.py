import json
import shutil
import struct

import numpy as np
import pytest

from trackov import DATA
from trackov.atlas import Atlas, Drawing, beside, shortest, spawns
from trackov.places import BLOCKER, CONTAINERS, LANDMARKS, SAME, floor_name

from .test_engine import catalog, needs_data, site  # noqa: F401  (fixtures)

DRAWN = sorted(p.parent for p in (DATA / "maps").glob("[!.]*/map.json"))


@pytest.fixture
def folder(tmp_path):
    """A map of 40 x 20 m with one two-storey house on its left half."""
    rooms = np.zeros((10, 20), bool)
    rooms[:, :10] = True
    np.savez(tmp_path / "floors.npz", box=np.array([-20.0, 0.0, 40.0, 20.0]), step=np.array(2.0),
             floor0=np.zeros((10, 20)), rooms0=rooms, floor1=np.full((10, 20), 3.0), rooms1=rooms)
    sheets = [{"name": f"plan{n}", "look": "plan", "level": n, "area": 800, "tiles": {"0": ["0_0"]} if n else None} for n in (0, 1)]
    (tmp_path / "map.json").write_text(json.dumps({
        "stamp": "1", "style": 1, "box": [-20, 0, 40, 20], "scale": 16, "tile": 512, "depth": 1, "across": 2, "down": 1, "indoors": False, "sheets": sheets}))
    return tmp_path


def test_things_are_on_the_floor_below_them(folder):
    house = Drawing.open(folder, 1.0)
    assert house.level([-10, 10], 0.9) == 0
    assert house.level([-10, 10], 4.0) == 1      # on a shelf upstairs
    assert house.level([15, 10], 0.5) is None    # out in the open
    assert house.level([-10, 10], 30.0) is None  # far above the roof


def test_a_broken_drawing_falls_back_to_the_relief_plan(folder):
    (folder / "map.json").write_text("{")
    assert Drawing.open(folder, 1.0) is None
    assert Drawing.open(folder / "nothing", None) is None


def test_spawns_are_sorted_by_who_uses_them():
    at = {"x": 1.0, "y": 0.0, "z": 2.0}
    def one(who, sides, x):
        return {"position": {**at, "x": x}, "categories": who, "sides": sides}
    out = spawns([one(["player"], ["pmc"], 1), one(["player"], ["pmc"], 1.2), one(["bot"], ["scav"], 5), one(["sniper"], ["scav"], 9), one(["botpmc"], ["pmc"], 20)])
    assert {kind: len(spots) for kind, spots in out.items()} == {"pmc": 1, "scav": 1, "sniper": 1}


def component(*fields):
    """The bytes of a game component: owner, switched on, script and its fields."""
    out = struct.pack("<iqiiq", 0, 7, 1, 1, 9)
    for f in fields:
        out += struct.pack("<i", f) if isinstance(f, int) else struct.pack("<i", len(f)) + f.encode().ljust((len(f) + 3) // 4 * 4, b"\0")
    return out


def test_group_limits_are_read_or_refused():
    loot = pytest.importorskip("trackov.cartography.loot", reason="needs the maps group")
    assert loot.limits(component("", "BagSport_N5_2", 0, 2)) == ("BagSport_N5_2", 0, 2)
    for broken in (component("", "bags", 3, 1), component("", "bags", 0, 2, 5), component("", "bags", 0, 2)[:40]):
        with pytest.raises((ValueError, struct.error)):
            loot.limits(broken)


@needs_data
def test_containers_come_from_the_game_when_it_was_read(catalog, tmp_path):  # noqa: F811
    toolbox, jacket = "5909d50c86f774659e6aaebe", "578f8778245977358849a9b5"
    key = next(i for i, item in catalog.items.items() if item["name"] == "Factory emergency exit key")
    folder, bolts = tmp_path / "maps" / "terminal", next(i for i, item in catalog.items.items() if item["name"] == "Bolts")
    folder.mkdir(parents=True)
    atlas = Atlas(catalog, tmp_path / "plans")
    assert atlas.page("terminal")["containers"] == []
    box = lambda ids, group, name="x": {"at": [1, 2, 3], "ids": ids, "group": group, "name": name}
    (folder / "loot.json").write_text(json.dumps({"groups": [["g", 1, 2]], "boxes": [
        box([toolbox], 0), box([toolbox], 0), box([key, jacket], None), box(["f" * 24], None, "Weapon_box_01_cap"), box(["f" * 24], None, "mystery")]}))
    (tmp_path / "maps" / "held.json").write_text(json.dumps({"raids": 2, "from": "2023-12", "to": "2024-03", "kinds": {toolbox: {"seen": 10, "items": [[bolts, 4], ["gone", 1]]}}}))
    page = atlas.page("terminal")
    assert [(page["titles"][r[4]], r[5], r[6]) for r in page["containers"]] == [
        ("Toolbox", [1, 2], None), ("Toolbox", [1, 2], None), ("Jacket", None, key), ("Weapon box", None, None)]
    held = page["held"][page["containers"][0][4]]
    assert held["seen"] == 10 and [(page["goods"][i][0], n) for i, n in held["items"]] == [(bolts, 4)]
    assert page["held"][page["containers"][3][4]] is None  # only looks like a weapon box


@needs_data
def test_doors_come_from_the_game_when_it_was_read(catalog, tmp_path):  # noqa: F811
    key = next(i for i, item in catalog.items.items() if item["name"] == "Factory emergency exit key")
    atlas = Atlas(catalog, tmp_path / "plans")
    before = atlas.page("customs")
    assert len(before["locks"]) == len(catalog.raw["maps"]["maps"][catalog.maps["customs"]["key"]]["locks"])
    folder = tmp_path / "maps" / "customs"
    folder.mkdir(parents=True)
    door = lambda kind, name, key=key: {"at": [1, 2, 3], "kind": kind, "name": name, "key": key}
    (folder / "loot.json").write_text(json.dumps({"groups": [], "boxes": [], "doors": [
        door("Door", "Inside_Door"), door("KeycardDoor", "x"), door("Trunk", "safe_01_boor"), door("Trunk", "Logan_trunk"),
        door("Switch", "Switch"), door("Switch", "Gaz_cutter"), door("Door", "x", "f" * 24)]}))
    page = atlas.page("customs")
    assert [r[4] for r in page["locks"]] == ["Locked door", "Keycard door", "Safe", "Locked vehicle", "Blocked door", "Mechanism"]
    assert page["keys"][key]["name"] == "Factory emergency exit key" and set(page["keys"]) == {key}


@needs_data
def test_objectives_without_a_place_take_it_from_the_game(catalog, tmp_path, monkeypatch):  # noqa: F811
    tasks = catalog.raw["tasks"]["tasks"].values()
    find = lambda text: next(o for t in tasks for o in t["objectives"] if catalog.raw["tasks_en"].get(o["description"], "").startswith(text))
    grotto, first, second = find("Locate and mark the Rogue stash at the grotto"), find("Plant the first Wi-Fi Camera at the smuggler"), find("Plant the second Wi-Fi Camera at the smuggler")
    for goal in (grotto, first, second):  # the data has them since the end of 2026
        for field in ("zones", "possibleLocations"):
            monkeypatch.setitem(goal, field, [])
    placed = next(o for t in tasks for o in t["objectives"] if any(catalog.place_of.get(z["map"]) == "lighthouse" for z in o.get("zones") or []))
    folder, atlas = tmp_path / "maps" / "lighthouse", Atlas(catalog, tmp_path / "plans")
    spots = lambda: {q["objective"]: q for q in atlas.page("lighthouse")["quests"]}
    before = spots()
    assert not {grotto["id"], first["id"], second["id"]} & set(before)
    folder.mkdir(parents=True)
    zone = lambda name, x: {"id": name, "at": [x, 1, -490], "zone": [[x - 1, -491], [x - 1, -489], [x + 1, -489], [x + 1, -491]]}
    (folder / "loot.json").write_text(json.dumps({"groups": [], "boxes": [], "doors": [], "zones": [
        zone("lighthouse_ms_cache_03", 183), zone("lighthouse_leaveitem_platform_02", 10), zone("lighthouse_leaveitem_platform_03", 50), zone(placed["zones"][0]["id"], 0),
        zone("something else", 5)]}))
    after = spots()
    assert set(after) - set(before) == {grotto["id"], first["id"], second["id"]}
    assert len(after[grotto["id"]]["zones"]) == 1 and len(after[grotto["id"]]["zones"][0]["zone"]) == 4
    assert after[first["id"]]["zones"] == after[second["id"]]["zones"] and len(after[first["id"]]["zones"]) == 2  # the names do not tell which is which
    assert after[placed["id"]] == before[placed["id"]]  # what the data places stays where it was


def test_the_spots_quests_watch_are_read_by_name_or_objective():
    loot = pytest.importorskip("trackov.cartography.loot", reason="needs the maps group")
    quest, goal = "69e5583240c3e6c8ba0edbd5", "69e5593e3f425636f1d762d9"
    assert loot.watched("PlaceItemTrigger", component("", "place_flyers1", 3)) == "place_flyers1"
    assert loot.watched("ExperienceTrigger", component("", "")) is None
    assert loot.watched(loot.PANEL, component("", "Repair_01", quest, goal)) == goal
    assert loot.watched(loot.PANEL, component("", "Repair_01", quest)) is None
    turned = np.array([[0, 0, 1, 10], [0, 1, 0, 5], [-1, 0, 0, 20], [0, 0, 0, 1]], float)  # a quarter turn
    v = lambda x, y, z: {"x": x, "y": y, "z": z}
    middle, corners = loot.footprint(turned, {"m_Center": v(0, 1, 0), "m_Size": v(4, 2, 2)})
    assert middle == [10, 6, 20] and sorted(corners) == [[9, 18], [9, 22], [11, 18], [11, 22]]


def test_a_door_is_kept_only_if_a_key_opens_it():
    loot = pytest.importorskip("trackov.cartography.loot", reason="needs the maps group")
    assert loot.TEMPLATE.search(component("", "5da743f586f7744014504f72", "door_1")).group(1) == b"5da743f586f7744014504f72"
    assert not loot.TEMPLATE.search(component("", "", "door_1"))


@needs_data
def test_every_container_has_a_mark(catalog):  # noqa: F811
    known = {name for _, _, names in CONTAINERS for name in names}
    data = catalog.raw["maps"]
    used = {data["lootContainers"][c["lootContainer"]]["normalizedName"] for m in data["maps"].values() for c in m["lootContainers"]}
    assert used <= known


@needs_data
@pytest.mark.parametrize("folder_", DRAWN, ids=lambda p: p.name)
def test_drawn_maps_are_complete(catalog, folder_, tmp_path):  # noqa: F811
    info, place = json.loads((folder_ / "map.json").read_text("utf-8")), folder_.name
    x, y, w, h = info["box"]
    floors = {s["level"] for s in info["sheets"]}
    for level in floors:
        assert floor_name(place, level)["name"]
    for name, left, top, *level in LANDMARKS.get(place, ()):
        assert x < left < x + w and y < top < y + h, name
        assert not level or level[0] in floors, name
    for sheet in info["sheets"]:
        root = folder_ / sheet["name"]
        full = info["across"] * info["down"] if not sheet["tiles"] else len(sheet["tiles"]["0"])
        assert len(list((root / "0").glob("*.webp"))) == full
        assert len(list((root / str(info["depth"])).glob("*.webp"))) == 1
        assert len(list((root / "-1").glob("*.webp"))) == len(sheet["close"] or ())
    # Every floor can be seen from inside; from above only where there is a sky.
    levels = {look: {s["level"] for s in info["sheets"] if s["look"] == look} for look in ("plan", "aerial", "inside")}
    assert levels == {"plan": floors, "aerial": set() if info["indoors"] else {0}, "inside": floors}
    atlas = Atlas(catalog, DATA / "plans")
    page = atlas.page(place)
    assert page["drawing"]["place"] == SAME.get(place, place)
    assert all(row[4] < len(page["titles"]) and row[3] < len(page["groups"]) for row in page["containers"])
    assert all(i < len(page["goods"]) for row in page["loose"] for i in row[3])
    assert {r[3] for r in page["locks"]} | {r[6] for r in page["containers"] if r[6]} == set(page["keys"])
    # The data may name a key for things that have none, never a key that the game does not use there.
    known = {k["key"] for k in catalog.raw["maps"]["maps"][catalog.maps[place]["key"]]["locks"]}
    assert len(known - set(page["keys"])) <= 2


def test_a_wall_next_to_what_is_drawn_takes_its_floor(folder):
    house = Drawing.open(folder, 1.0)
    assert house.level([3, 10], 4.3) is None        # past the last tile
    assert house.nearest([3, 10], 4.3) == (1, 0)
    assert house.nearest([3, 10], 1.3) == (0, 0)
    assert house.nearest([-10, 10], 10.2) == (1, 6)  # two decks nobody drew
    assert house.nearest([19, 10], 1.3) == (None, 0)


def test_rounds_of_bosses_are_read_with_their_stops():
    scout = pytest.importorskip("trackov.cartography.scout", reason="needs the maps group")
    one = lambda *stops, sort=2, tag="": struct.pack("<iqiiq", 0, 7, 1, 1, 9) + struct.pack("<iii", 0, sort, len(stops)) + b"".join(
        struct.pack("<iq", *s) for s in stops) + bytes(8) + struct.pack("<i", len(tag)) + tag.encode().ljust((len(tag) + 3) // 4 * 4, b"\0")
    assert scout.round_(one((0, 11), (0, 12), (3, 13), (0, 0), tag="snipe")) == (2, [11, 12], "snipe")
    for broken in (one((0, 1))[:44], struct.pack("<iqiiq", 0, 7, 1, 1, 9) + struct.pack("<iii", 0, 2, 9999) + bytes(40)):
        with pytest.raises((ValueError, struct.error)):
            scout.round_(broken)


def test_the_line_of_a_round_joins_neighbours():
    a, b, c, d = [0, 0, 0], [10, 0, 0], [20, 0, 0], [30, 0, 0]
    assert shortest([c, a, d, b]) in ([a, b, c, d], [d, c, b, a])
    assert shortest([a]) == [a] and shortest([]) == []


def test_a_door_belongs_to_the_room_it_is_next_to():
    room = {"at": [5, 1, 5], "zone": [[0, 0], [10, 0], [10, 10], [0, 10]]}
    assert beside([5, 1, 5], room, 3) and beside([12, 1, 5], room, 3)
    assert not beside([14, 1, 5], room, 3) and not beside([5, 9, 5], room, 3)  # too far, another floor
    assert not beside([5, 1, 5], {"at": [5, 1, 5], "zone": []}, 3)


@needs_data
@needs_data
def test_you_stand_on_the_floor_under_your_eyes(catalog, tmp_path, folder):
    atlas = Atlas(catalog, tmp_path / "plans")
    atlas.drawings = tmp_path / "maps"
    atlas.drawings.mkdir()
    shutil.copytree(folder, atlas.drawings / "customs", ignore=shutil.ignore_patterns("maps", "plans"))
    # On Customs +x is west and +z is south.
    assert atlas.stand("customs", (15, 1.6, 10), (1, 0)) == {"at": [-15, 10], "level": 0, "facing": 3.142}
    assert atlas.stand("customs", (15, 4.6, 10), None) == {"at": [-15, 10], "level": 1, "facing": None}
    assert atlas.stand("customs", (15, 3.4, 10), None)["level"] == 1  # lying down
    assert atlas.stand("customs", (-15, 1.6, 10), None)["level"] is None  # out of the house
    assert atlas.stand("customs", (900, 1.6, 10), None) is None  # another map


@needs_data
def test_what_a_scout_tells_is_on_the_map(catalog, tmp_path, monkeypatch):  # noqa: F811
    folder, atlas = tmp_path / "maps" / "customs", Atlas(catalog, tmp_path / "plans")
    before = atlas.page("customs")
    assert all(before[k] == [] for k in ("rounds", "un", "checkpoints", "pads", "clues", "codes")) and before["sees"] == {}
    folder.mkdir(parents=True)
    raw = catalog.raw["maps"]
    boss, zone = next((b, s["spawnKey"]) for b in raw["maps"][catalog.maps["customs"]["key"]]["bosses"] if str(b.get("mob") or b.get("boss")).startswith("boss") for s in b["spawnLocations"])
    room = lambda x: {"at": [x, 1, 0], "zone": [[x - 2, -2], [x - 2, 2], [x + 2, 2], [x + 2, -2]], "name": "x"}
    (folder / "loot.json").write_text(json.dumps({"groups": [], "boxes": [], "doors": [{"at": [3, 1, 0], "kind": "Door", "name": "x", "key": BLOCKER}]}))
    (folder / "scout.json").write_text(json.dumps({
        "rounds": [{"zone": zone, "name": "Way", "tag": "", "stops": [[0, 0, 0], [20, 0, 0], [10, 0, 0]]}, {"zone": zone, "name": "Snipe", "tag": "", "stops": [[0, 0, 0]]},
                   {"zone": "nobody comes here", "name": "Way", "tag": "", "stops": [[0, 0, 0]]}],
        "zones": [room(0), room(50)], "guarded": [room(50), room(90)], "checkpoints": [room(200)],
        "pads": [{"at": [0, 1, 0], "code": "a_passcode_1"}, {"at": [0.5, 1, 0], "code": "a_passcode_1"}, {"at": [9, 1, 0], "code": "a_passcode_quest"}],
        "clues": [{"at": [30, 1, 0], "code": "a_passcode_1"}]}))
    (tmp_path / "maps" / "senses.json").write_text(json.dumps({"people": {"assault": [120, 130, 1.85], "bossbully": [137, 160, 3.85]}, "sounds": {"shot": 280}}))
    page = atlas.page("customs")
    assert atlas.un is False and page["un"] == page["checkpoints"] == [] and not page["locks"]  # the UN is not in PvE yet
    raw_map = raw["maps"][catalog.maps["customs"]["key"]]
    monkeypatch.setitem(raw_map, "bosses", [*raw_map["bosses"], {"mob": "untarQRF", "spawnLocations": []}])
    monkeypatch.setitem(raw["mobs"], "untarQRF", {"name": "UN soldier"})
    atlas = Atlas(catalog, tmp_path / "plans")
    page = atlas.page("customs")
    assert atlas.un and len(page["locks"]) == 1
    assert [(r["who"], len(r["stops"])) for r in page["rounds"]] == [("boss", 3), ("snipers", 1)]
    assert [(z["shelled"], z["squad"], z["blocked"]) for z in page["un"]] == [(True, False, True), (True, True, False), (False, True, False)]
    assert len(page["checkpoints"]) == 1 and page["codes"] == ["map", "quest"]
    assert [p[3] for p in page["pads"]] == [0, 1] and [c[3] for c in page["clues"]] == [0]  # one keypad on each side of a door count as one
    assert page["sees"] == {"scav": 120}
    assert atlas.senses(["bossBully", "unheard of"]) == {"people": {"bossBully": [137, 160, 3.85]}, "scav": [120, 130, 1.85], "sounds": {"shot": 280}}


@needs_data
@pytest.mark.parametrize("folder_", DRAWN, ids=lambda p: p.name)
def test_what_was_scouted_fits_its_map(catalog, folder_):  # noqa: F811
    if not (folder_ / "scout.json").exists():
        pytest.skip("not scouted yet")
    page = Atlas(catalog, DATA / "plans").page(folder_.name)
    x, y, w, h = json.loads((folder_ / "map.json").read_text("utf-8"))["box"]
    levels = {s["level"] for s in json.loads((folder_ / "map.json").read_text("utf-8"))["sheets"]} | {None}
    spots = [s[:3] for r in page["rounds"] for s in r["stops"]] + [p[:3] for p in page["pads"] + page["clues"]] + [[*z["at"], z["level"]] for z in page["un"] + page["checkpoints"]]
    for a, b, level in spots:
        assert x < a < x + w and y < b < y + h and level in levels
    # Whoever finds a code has a keypad for it.
    assert {c[3] for c in page["clues"]} == {i for i, c in enumerate(page["codes"]) if c == "map"} <= {p[3] for p in page["pads"]}


def test_plates_are_read_from_the_side_they_face():
    rooms = pytest.importorskip("trackov.cartography.rooms")
    digit = lambda d, x, faces, holder=("Door", 1), alone=False: (d, *holder, np.array([x, 1.9, 0.0]), np.array([0.0, 0.0, faces]), alone)
    read = lambda *digits: [p["text"] for p in rooms.plates(list(digits))]
    ahead = read(digit("2", 0.0, 1), digit("1", 0.1, 1), digit("4", 0.2, 1))
    behind = read(digit("2", 0.0, -1), digit("1", 0.1, -1), digit("4", 0.2, -1))
    assert {ahead[0], behind[0]} == {"214", "412"}
    assert read(digit("7", 0, 1)) == [] and read(digit("7", 0, 1, alone=True)) == ["7"]
    assert read(digit("3", 0, 1, ("306", 5)), digit("0", 0.1, 1, ("306", 5))) == ["306"]  # one digit fell off


@needs_data
@pytest.mark.parametrize("folder_", DRAWN, ids=lambda p: p.name)
def test_room_numbers_are_on_a_floor_of_the_map(catalog, folder_):  # noqa: F811
    if not (folder_ / "rooms.json").exists():
        pytest.skip("not numbered yet")
    rows, drawing = json.loads((folder_ / "rooms.json").read_text("utf-8"))["rooms"], Drawing.open(folder_, 1.0)
    x, y, w, h = drawing.info["box"]
    for left, top, level, text, *spare in rows:
        assert text and x < left < x + w and y < top < y + h and (level is None or level in drawing.floors)
        assert len(spare) in (0, 2)
    # A key called after a room opens a door next to that number.
    page = Atlas(catalog, DATA / "plans").page(folder_.name)
    assert page["rooms"] == rows
    if folder_.name == "customs":
        assert len(rows) > 80
        for left, top, level, key, _ in page["locks"]:
            number = page["keys"][key]["name"].removeprefix("Dorm room ").split()[0]
            if number.isdigit() and "Dorm" in page["keys"][key]["name"]:
                assert any(r[3] == number and r[2] == level and np.hypot(r[0] - left, r[1] - top) < 6 for r in rows), number


def test_a_new_drawing_keeps_what_was_read_next_to_the_old_one(tmp_path):
    build = pytest.importorskip("trackov.cartography.build")
    work, target = tmp_path / ".x.new", tmp_path / "x"
    work.mkdir(); target.mkdir()
    (work / "map.json").write_text("new"); (target / "map.json").write_text("old"); (target / "loot.json").write_text("read today"); (target / "scout.json").write_text("read today")
    build.swap(work, target)
    assert (target / "map.json").read_text() == "new" and {(target / n).read_text() for n in ("loot.json", "scout.json")} == {"read today"}
    assert [p.name for p in tmp_path.iterdir()] == ["x"]
    build.swap(target, tmp_path / "y")  # the first drawing of a map has nothing to replace
    assert (tmp_path / "y" / "map.json").exists()


def test_a_drawing_that_cannot_take_its_place_leaves_the_old_one(tmp_path, monkeypatch):
    build = pytest.importorskip("trackov.cartography.build")
    work, target = tmp_path / ".x.new", tmp_path / "x"
    for folder_, text in ((work, "new"), (target, "old")):
        folder_.mkdir()
        (folder_ / "map.json").write_text(text)
    real = type(work).rename
    def rename(self, to):
        if self == work:
            raise PermissionError
        return real(self, to)
    monkeypatch.setattr(type(work), "rename", rename)
    monkeypatch.setattr(build.time, "sleep", lambda _: None)
    with pytest.raises(PermissionError):
        build.swap(work, target)
    assert (target / "map.json").read_text() == "old"


def test_a_cut_drawing_is_drawn_again(folder):
    main = pytest.importorskip("trackov.cartography.__main__")
    info = json.loads((folder / "map.json").read_text())
    (folder / "map.json").write_text(json.dumps({**info, "style": main.STYLE}))
    assert main.fresh(folder, "1") and not main.fresh(folder, "2")
    whole = (folder / "floors.npz").read_bytes()
    (folder / "floors.npz").write_bytes(whole[: len(whole) // 2])
    assert not main.fresh(folder, "1") and Drawing.open(folder, 1.0) is None


def test_scenes_that_are_gone_are_not_an_empty_map(tmp_path, monkeypatch):
    scenes = pytest.importorskip("trackov.cartography.scenes")
    class Preset:
        def __init__(self, *paths):
            self.objects, self.paths = [self], paths
            self.type = type("T", (), {"name": "MonoBehaviour"})
        def read_typetree(self):
            return {"_scenesResourceKeys": [{"path": p} for p in self.paths]}
    library = scenes.Library(tmp_path)
    library.data.mkdir()
    (library.data / "level1").write_bytes(b"")
    monkeypatch.setattr(library, "scene_names", lambda: ["menu", "yard", "roof"])
    for paths in ((), ("renamed",), ("yard", "roof")):  # none, unknown, and one without its file
        monkeypatch.setattr(scenes.UnityPy, "load", lambda _, paths=paths: Preset(*paths))
        with pytest.raises(LookupError):
            library.scenes_of("x")
    monkeypatch.setattr(scenes.UnityPy, "load", lambda _: Preset("Yard", "one more"))
    assert library.scenes_of("x") == [1]


def test_only_one_window_draws(tmp_path):
    main = pytest.importorskip("trackov.cartography.__main__")
    first = main.alone(tmp_path)
    assert first and main.alone(tmp_path) is None
    first.close()
    assert main.alone(tmp_path)


def test_maps_go_on_when_a_reader_dies(tmp_path, capsys):
    """Whether it dies while it is waited for, or before the next one is asked for."""
    main = pytest.importorskip("trackov.cartography.__main__")
    from concurrent.futures import Future
    from concurrent.futures.process import BrokenProcessPool

    class Pool:
        made, asked = [], []

        def __init__(self, size, **_):
            self.broken = False
            self.made.append(size)

        def submit(self, place):
            if self.broken:
                raise BrokenProcessPool
            self.asked.append(place)
            job = Future()
            if place == "heavy" or place == "tired" and self.asked.count(place) == 1:
                self.broken = True
                job.set_exception(BrokenProcessPool())
            else:
                job.set_result(place)
            return job

        def shutdown(self, **_):
            pass

    drawn = []
    todo = [(name, None, tmp_path / name) for name in ("a", "tired", "b", "heavy", "c", "d")]
    good = main.in_turn(todo, 3, lambda job: (job[0],), lambda job, reading: drawn.append(reading.result()), Pool)
    assert drawn == ["a", "tired", "b", "c", "d"] and not good
    assert "heavy could not be read" in capsys.readouterr().out and set(Pool.made[1:]) == {1}


@needs_data
def test_loose_loot_of_another_map_is_left_out(catalog):  # noqa: F811
    from trackov.atlas import lying

    raw = catalog.raw["maps"]["maps"][catalog.maps["customs"]["key"]]
    there = lying(raw)
    assert there
    lost = {"position": {"x": 9000, "y": 0, "z": -9000}, "items": []}
    assert lying({**raw, "lootLoose": [*there, lost]}) == there
    assert len(Atlas._samples({**raw, "lootLoose": [*there, lost]})) == len(Atlas._samples(raw))


@needs_data
def test_tiles_over_http(site, tmp_path, monkeypatch):  # noqa: F811
    real = Atlas.tile

    def own(self, *part):  # pictures of its own, never the ones of the real drawings
        monkeypatch.setattr(self, "drawings", tmp_path / "maps")
        return real(self, *part)

    monkeypatch.setattr(Atlas, "tile", own)
    for folder in ("plan0/0", "inside-1/-1"):  # -1 holds the rooms up close
        (tmp_path / "maps" / "factory" / folder).mkdir(parents=True)
        (tmp_path / "maps" / "factory" / folder / "3_4.webp").write_bytes(b"RIFF0000WEBP")
        answer = site.get(f"/map/factory/{folder}/3_4.webp")
        assert answer.status_code == 200 and answer.content == b"RIFF0000WEBP"
    (tmp_path / "secret.webp").write_bytes(b"no")
    for path in ("factory/inside-1/-2/3_4", "factory/inside-1/..%2f-1/3_4", "factory/plan0/0/9_9", "factory/..%2f..%2f/0/secret", "nowhere/plan0/0/0_0", "factory/plan0/0/..%2f..%2f..%2fsecret", "factory/other/0/0_0"):
        assert site.get(f"/map/{path}.webp").status_code == 404
