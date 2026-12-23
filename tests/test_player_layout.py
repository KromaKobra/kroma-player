"""Where everything in the player panel goes, and the line the song runs along.

PlayerLayout.js and SeekLine.js without a window, so every width can be tried.
What the panel does with them is `test_player_bar.py`'s business.
"""
import json
import math
from itertools import combinations

import pytest

import js_library

LAYOUTS = ("deck", "edge", "inline")
# Each in both sizes.
FORMS = [(layout, compact) for layout in LAYOUTS for compact in (False, True)]
HEIGHTS = {("deck", False): 104, ("deck", True): 72, ("edge", False): 84, ("edge", True): 58,
           ("inline", False): 76, ("inline", True): 54}
# With a straight line, which needs no room for bars or a wave.
SLIM = {("deck", False): 92, ("deck", True): 66, ("edge", False): 78, ("edge", True): 54,
        ("inline", False): 68, ("inline", True): 50}
ARCS = (0, 0.2, 0.6, 1)
RISES = (0, 21, 42)
WIDTHS = range(940, 3841, 10)
# A panel's own window can be this narrow, and may have a player too.
NARROW = range(320, 940, 2)
EVERYTHING = {"cover", "text", "shuffle", "previous", "play", "next", "repeat",
              "elapsed", "length", "heart", "backing", "mute", "volume"}
TRANSPORT = ("shuffle", "previous", "play", "next", "repeat")


@pytest.fixture(scope="module")
def js():
    made = js_library.load("SeekLine", "PlayerLayout", folder="components/playback")

    def run(code, *args):
        """The result of *code*, a function's source, called with *args*."""
        found = made.engine.evaluate(f"(...args) => JSON.stringify(({code})(...args))").call(
            [made.value(arg) for arg in args])
        assert not found.isError(), found.toString()
        return json.loads(found.toString())

    return run


def _places(js, widths, arc=0.6, spilled=False, slim=False):
    return {form: js("(form, widths, ...rest) => widths.map(w => PlayerLayout.place(...form, w, ...rest))",
                     list(form), list(widths), arc, spilled, slim) for form in FORMS}


@pytest.fixture(scope="module")
def places(js):
    """What place() gives for each layout and size, at every width."""
    return _places(js, WIDTHS)


@pytest.fixture(scope="module")
def narrow(js):
    return _places(js, NARROW)


def boxes(place):
    """What is shown, and where. Something there is no room for has no width."""
    return {name: box for name, box in place.items() if name not in ("height", "seek") and box[2]}


def assert_clear(place, width, layout):
    found = boxes(place)
    for name, (x, y, w, h) in found.items():
        assert 0 <= x and x + w <= width and 0 <= y and y + h <= place["height"], (width, name)
    for (one, (ax, ay, aw, ah)), (other, (bx, by, bw, bh)) in combinations(found.items(), 2):
        assert ax + aw <= bx or bx + bw <= ax or ay + ah <= by or by + bh <= ay, (width, one, other)
    seek = place["seek"]
    if layout == "edge":        # The line is over everything, and its bars hang down from it.
        assert (seek["x0"], seek["x1"]) == (0, width)
        assert all(y >= seek["y"] + seek["amp"] + 3 for _, y, _, _ in found.values()), width
    elif seek["beside"]:        # The handle is 15 px wide, and half of it is past the end.
        room = [box for name, box in found.items() if name in ("elapsed", "length") or layout == "inline"]
        assert all(x + w <= seek["x0"] - 6 or x >= seek["x1"] + 6 for x, _, w, _ in room), width


# ------------------------------------------------------------- the positions


@pytest.mark.parametrize("form", FORMS)
def test_nothing_overlaps_at_any_width(places, form):
    for width, place in zip(WIDTHS, places[form]):
        assert set(boxes(place)) == EVERYTHING, width
        assert_clear(place, width, form[0])


@pytest.mark.parametrize("form", FORMS)
def test_a_narrow_window_keeps_what_matters_most(narrow, form):
    before = set()
    for width, place in zip(NARROW, narrow[form]):
        assert_clear(place, width, form[0])
        here = set(boxes(place))
        assert before <= here, f"{before - here} fits in a narrower window than {width}"
        assert not before or ("shuffle" in here) == ("repeat" in here)
        before = here
        assert place["seek"]["x1"] - place["seek"]["x0"] >= (100 if width >= 352 or form != ("inline", False) else 68), width
        assert "text" not in here or place["text"][2] >= 88, width
    assert {"cover", "previous", "play", "next"} <= set(boxes(narrow[form][0]))
    assert before == EVERYTHING


def test_the_place_for_the_name_is_known_without_room_for_it(js):
    """In cover colours the part to click ends there."""
    for form in FORMS:
        for spilled in (False, True):
            x, _, w, _ = js("(form, spilled) => PlayerLayout.place(...form, 320, 0.6, spilled).text", list(form), spilled)
            assert w == 0 and 48 <= x <= 110


def test_the_text_makes_room_for_a_cover_that_fades_out_under_it(js, places):
    for form, found in _places(js, WIDTHS, spilled=True).items():
        for plain, spilled in zip(places[form], found):
            x, y, w, h = plain["text"]
            moved = spilled["text"][0] - x
            assert 10 <= moved <= 24 and spilled == plain | {"text": [x + moved, y, w - moved, h]}
            # It has faded to a quarter by here: see PlayerBackdrop.qml.
            assert x + moved >= plain["height"] * 1.08


def test_the_heights(places, narrow):
    """Whatever the width, so nothing above the panel moves while a window is made wider."""
    for form in FORMS:
        assert {place["height"] for place in places[form] + narrow[form]} == {HEIGHTS[form]}
    for layout in LAYOUTS:
        assert HEIGHTS[layout, True] < HEIGHTS[layout, False] <= HEIGHTS["deck", False]


@pytest.mark.parametrize("form", FORMS)
def test_a_straight_line_makes_the_panel_lower_and_nothing_else(js, places, narrow, form):
    """Everything keeps its size and stays under itself, so little moves when the seek bar is changed."""
    for widths, full in ((WIDTHS, places), (NARROW, narrow)):
        for width, was, now in zip(widths, full[form], _places(js, widths, slim=True)[form]):
            assert now["height"] == SLIM[form] < was["height"]
            assert_clear(now, width, form[0])
            assert set(boxes(now)) == set(boxes(was)), width
            for name, (x, y, w, h) in boxes(now).items():
                assert [x, w, h] == [was[name][0], *was[name][2:]], (width, name)
                assert 0 < was[name][1] - y <= was["height"] - now["height"], (width, name)
            line, before = now["seek"], was["seek"]
            assert {**line, "y": 0, "amp": 0} == {**before, "y": 0, "amp": 0}
            # The handle, a quarter larger during a drag. On the edge it may reach over the page.
            assert form[0] == "edge" or line["y"] - line["rise"] >= 7.5 * 1.25, width


def test_a_player_in_between_two_places(js):
    """What both have moves. What only one has room for stays where it is, and is gone by the middle
    or comes after it. The fifth number of a box is how much of it there is."""
    here, there, *found = js("""() => {
        const here = PlayerLayout.place("deck", false, 1280, 0.6, false, false)
        const there = Object.assign(PlayerLayout.place("inline", true, 1280, 0, false, true), { repeat: [0, 0, 0, 0] })
        return [here, there, ...[0, 0.25, 0.5, 1].map(part => PlayerLayout.between(here, there, part)),
                PlayerLayout.between(there, here, 0.75), PlayerLayout.between(there, there, 1)] }""")
    start, early, middle, end, back, still = found
    names = set(boxes(here))
    assert all(start[name] == [*here[name], 1] for name in names) and start["height"] == here["height"]
    assert all(end[name] == [*there[name], name != "repeat"] for name in names) and end == still
    assert (end["height"], end["seek"], start["seek"]) == (there["height"], there["seek"], here["seek"])
    for name in names - {"repeat"}:
        assert middle[name] == pytest.approx([(a + b) / 2 for a, b in zip(here[name], there[name])] + [1]), name
    assert middle["height"] == (here["height"] + there["height"]) / 2
    assert middle["seek"] == pytest.approx({key: (value + there["seek"][key]) / 2 for key, value in here["seek"].items()})
    assert [place["repeat"] for place in (early, middle, back)] == [[*here["repeat"], shown] for shown in (0.5, 0, 0.5)]


def test_a_change_of_mind_on_the_way_does_not_make_anything_jump(js):
    """The way back starts where things are, faded as they are."""
    for name, part in (("repeat", 0.2), ("repeat", 0.8), ("play", 0.4)):
        at, back, home = js("""(name, part) => {
            const here = PlayerLayout.place("deck", false, 1280, 0.6, false, false)
            const there = Object.assign(PlayerLayout.place("inline", true, 1280, 0, false, true), { repeat: [0, 0, 0, 0] })
            const at = PlayerLayout.between(here, there, part)
            return [at, PlayerLayout.between(at, here, 0), PlayerLayout.between(at, here, 1)].map(place => place[name]) }""",
                            name, part)
        assert at == back and home[4] == 1, name


@pytest.mark.parametrize("slim", [False, True])
@pytest.mark.parametrize("arc", ARCS)
@pytest.mark.parametrize("compact", [False, True])
def test_the_arc_clears_the_buttons(js, compact, arc, slim):
    """The line runs over them. 8 px is what the pointer may be off by below it."""
    for widths in (WIDTHS, NARROW):
        for width, place in zip(widths, _places(js, widths, arc, slim=slim)["deck", compact]):
            seek = place["seek"]
            assert_clear(place, width, "deck")
            assert (seek["rise"] > 0) == (arc > 0)
            assert 0 <= seek["y"] - seek["rise"] - seek["amp"], "a bar stays in the panel"
            points = [[x + part * w, y] for x, y, w, h in map(boxes(place).get, set(TRANSPORT) & set(boxes(place)))
                      for part in (0, 0.5, 1)]
            gaps = js("""(seek, points) => { const line = SeekLine.make(seek.x1 - seek.x0, seek.rise)
                return points.map(([x, y]) => -line.away(x - seek.x0, y - seek.y)) }""", seek, points)
            assert min(gaps) >= 8, width


def test_the_arc_is_as_high_as_it_is_set(js):
    """And nothing but the ends of the line moves with it, or the buttons would wander during a drag."""
    for compact, most in ((False, 42), (True, 25)):
        flat, *arcs = (js("(compact, arc) => PlayerLayout.place('deck', compact, 1280, arc)", compact, arc) for arc in ARCS)
        for arc, place in zip(ARCS[1:], arcs):
            assert place["seek"]["rise"] == pytest.approx(most * arc)
            assert place["seek"]["y"] - place["seek"]["rise"] == pytest.approx(flat["seek"]["y"])
            still = set(place) - {"seek", "elapsed", "length"}
            assert all(place[name] == flat[name] for name in still)


def test_only_deck_has_an_arc(js):
    for form in FORMS[2:]:
        flat, arched = (js("(form, arc) => PlayerLayout.place(...form, 1280, arc)", list(form), arc) for arc in (0, 1))
        assert flat == arched and flat["seek"]["rise"] == 0


def test_the_inline_line_is_long_enough_to_use(places):
    for compact in (False, True):
        for place in places["inline", compact]:
            assert place["seek"]["x1"] - place["seek"]["x0"] >= 200


def test_bars_stand_on_the_line_or_hang_from_it_or_have_it_through_their_middle(places, narrow):
    for form in FORMS:
        for place in places[form] + narrow[form]:
            seek = place["seek"]
            assert seek["hang"] == {"deck": 0, "edge": 1, "inline": 0.5}[form[0]]
            assert 0 <= seek["y"] - seek["rise"] - seek["amp"] * (1 - seek["hang"])
            assert seek["y"] + seek["amp"] * seek["hang"] <= place["height"]


# ------------------------------------------------------------------ the line


@pytest.mark.parametrize("rise", RISES)
def test_the_line_goes_through_its_ends_and_middle(js, rise):
    ends = js("""rise => { const line = SeekLine.make(700, rise)
        return [0, line.length / 2, line.length].map(s => line.at(s)) }""", rise)
    for found, (x, y) in zip(ends, ((0, 0), (350, -rise), (700, 0))):
        assert (found["x"], found["y"]) == pytest.approx((x, y), abs=1e-6)
        assert found["nx"] ** 2 + found["ny"] ** 2 == pytest.approx(1)
        assert found["ny"] < 0, "out of the line is up"
    assert ends[0]["nx"] <= 0 <= ends[2]["nx"], "at the ends it leans outward"


@pytest.mark.parametrize("rise", RISES)
def test_nearest_undoes_at(js, rise):
    """Also from beside the line, which is where a pointer is."""
    parts = [i / 10 for i in range(11)]
    for off in (-8, 0, 25):
        found = js("""(rise, parts, off) => { const line = SeekLine.make(700, rise)
            return parts.map(part => { const p = line.at(part * line.length)
                const x = p.x + p.nx * off, y = p.y + p.ny * off
                return [line.nearest(x, y), line.away(x, y)] }) }""", rise, parts, off)
        assert [part for part, _ in found] == pytest.approx(parts, abs=0.005)
        assert [away for _, away in found] == pytest.approx([off] * 11, abs=0.001)


@pytest.mark.parametrize("rise", RISES)
def test_a_drag_that_leaves_the_line_goes_on_by_where_it_is_across(js, rise):
    """From the circle's middle, a pointer far below 80 % is at the end of the song."""
    for part in (0.05, 0.3, 0.8, 0.95):
        found = js("""(rise, part) => { const line = SeekLine.make(700, rise), p = line.at(part * line.length), found = []
            for (let away = -400; away <= 400; ++away) found.push(line.follow(p.x, p.y + away, 25, 8))
            return found }""", rise, part)
        assert all(abs(value - part) < 0.02 for value in found), "it stays near"
        assert all(abs(a - b) < 0.001 for a, b in zip(found, found[1:])), "and nothing jumps on the way"
        assert found[400] == pytest.approx(part, abs=1e-6)


@pytest.mark.parametrize("rise", RISES)
def test_beyond_the_ends_counts_as_the_ends(js, rise):
    assert js("""rise => { const line = SeekLine.make(700, rise)
        return [[-300, 10], [1100, -40], [-5, 200]].map(([x, y]) => line.nearest(x, y)) }""", rise) == [0, 1, 0]


def test_a_line_with_no_width_yet_is_harmless(js):
    """The panel is made before it has a size."""
    for rise in RISES:
        found = js("""rise => { const line = SeekLine.make(0, rise)
            return [line.length, line.at(0).x, line.at(0).y, line.nearest(3, 3)] }""", rise)
        assert found[0] >= 0 and None not in found


@pytest.mark.parametrize("rise", RISES)
def test_what_is_drawn_follows_the_line(js, rise):
    """The drawing is made of curves, whose middles say how far from the circle they are."""
    path = js("""rise => { const line = SeekLine.make(700, rise)
        return SeekLine.path(line, 0, line.length) }""", rise)
    points = drawn(path)
    assert max(map(abs, away(js, rise, points))) < 0.02
    assert points[0] == pytest.approx([0, 0], abs=0.01) and points[-1] == pytest.approx([700, 0], abs=0.01)


def drawn(path):
    """Points on the curves of an SVG path: where each starts and ends, and its middle."""
    assert "NaN" not in path
    start, *curves = path[1:].split(" Q")
    points = [[float(n) for n in pair.split(",")] for pair in " ".join([start, *curves]).split()]
    ends, controls = points[::2], points[1::2]
    found = ends[:1]
    for a, c, b in zip(ends, controls, ends[1:]):
        found += [[(a[i] + 2 * c[i] + b[i]) / 4 for i in (0, 1)], b]
    return found


def away(js, rise, points):
    return js("(rise, points) => { const line = SeekLine.make(700, rise); return points.map(p => line.away(...p)) }",
              rise, points)


# ---------------------------------------------------------------- the wave

WAVE = """(rise, reached, slide) => SeekLine.path(SeekLine.make(700, rise), 0, reached,
          s => SeekLine.wave(s, reached, slide), 4.8)"""


@pytest.mark.parametrize("rise", RISES)
def test_the_wave_starts_and_ends_on_the_line(js, rise):
    for slide in (0, 7, 14, 21):
        found = away(js, rise, drawn(js(WAVE, rise, 420, slide)))
        assert found[0] == pytest.approx(0, abs=0.02) and found[-1] == pytest.approx(0, abs=0.02)
        assert 4.8 < max(found) <= 5.05 and -5.05 <= min(found) < -4.8


@pytest.mark.parametrize("reached", [0.01, 0.6, 5, 16, 20, 35.9])
def test_a_song_just_started(js, reached):
    """The two fades meet here. Neither may pull the wave out further than a whole one."""
    for slide in (0, 9, 18):
        points = drawn(js(WAVE, 21, reached, slide))
        assert max(map(abs, away(js, 21, points))) < 5
        assert all(-0.01 <= x <= reached + 0.5 for x, y in points)


def test_a_wave_that_slides_is_the_same_wave(js):
    """The panel draws it once and moves the drawing. A whole wave further, it is where it was."""
    ends, middle, length = js("""() => {
        const spots = [...Array(80).keys()].map(i => 20 + i * 4)
        return [[SeekLine.WAVE], spots.map(s => SeekLine.wave(s, 420, 9) - SeekLine.swell(s - 9)),
                SeekLine.swell(3) - SeekLine.swell(3 + SeekLine.WAVE)] }""")
    assert ends[0] == pytest.approx(28.9, abs=0.01)
    assert middle == pytest.approx([0] * 80, abs=1e-9) and length == pytest.approx(0, abs=1e-9)


# ---------------------------------------------------------------- the bars

BARS = """(rise, levels, amp, hang) => SeekLine.bars(SeekLine.make(700, rise), levels, 5, amp, hang)"""
WAVY = [abs(math.sin(i / 9)) for i in range(400)]


@pytest.mark.parametrize("rise", RISES)
def test_bars_follow_the_line(js, rise):
    """Each stands on it and leans with it. Their round ends add 1.5 px at both sides."""
    found = js(BARS, rise, WAVY, 21, 0)
    assert len(found) == pytest.approx(js("rise => SeekLine.make(700, rise).length", rise) / 5, abs=1)
    feet, tops = [bar[:2] for bar in found], [bar[2:] for bar in found]
    assert max(map(abs, away(js, rise, feet))) < 0.01
    assert all(0.49 <= height <= 18.01 for height in away(js, rise, tops))
    starts = [part * 700 for part in js("(rise, feet) => feet.map(p => SeekLine.make(700, rise).nearest(...p))", rise, feet)]
    assert starts[0] < 5 and starts[-1] > 695
    gaps = [b - a for a, b in zip(starts, starts[1:])]
    assert max(gaps) - min(gaps) < 0.01, "evenly apart"
    # In the panel, whose top is 4 px above a full bar at the middle of the line.
    assert min(y for x, y in tops) >= -rise - 21


def test_bars_in_one_row_have_the_line_through_their_middle(js):
    for x1, y1, x2, y2 in js(BARS, 0, WAVY, 32, 0.5):
        assert x1 == x2 and y1 == pytest.approx(-y2) and 0.5 <= y1 - y2 <= 29.01


def test_bars_on_the_edge_hang_from_the_line(js):
    """Over it is the page."""
    for x1, y1, x2, y2 in js(BARS, 0, WAVY, 12, 1):
        assert x1 == x2 and y2 == pytest.approx(0) and 0.5 <= y1 <= 9.01


@pytest.mark.parametrize("width", [200, 700, 2600])
def test_a_bar_shows_the_loudest_moment_of_its_part(js, width):
    """Narrow or wide, one loud moment is on exactly the bars that cover it."""
    levels = [0.0] * 400
    levels[200] = 1.0
    found = js("(width, levels) => SeekLine.bars(SeekLine.make(width, 0), levels, 5, 21, 0)", width, levels)
    tall = [i for i, bar in enumerate(found) if bar[1] - bar[3] > 10]
    assert tall and len(tall) <= max(1, len(found) / 400 + 1)
    assert all(abs(i / len(found) - 0.5) < 0.01 for i in tall)


def test_bars_that_are_still_growing_are_never_upside_down(js):
    for amp in (0, 1, 2.9, 3, 8):
        assert all(y1 - y2 >= 0.5 for x1, y1, x2, y2 in js(BARS, 0, WAVY, amp, 0))
