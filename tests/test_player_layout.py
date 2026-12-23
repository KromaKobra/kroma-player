"""Where everything in the player panel goes, and the line the song runs along.

PlayerLayout.js and SeekLine.js without a window, so every width can be tried.
What the panel does with them is `test_player_bar.py`'s business.
"""
import json
import math
from itertools import combinations

import pytest

import js_library

LAYOUTS = ("none", "half", "full", "compact")
ARCS = {"none": 0, "half": 21, "full": 42}
WIDTHS = range(940, 3841, 10)
# A panel's own window can be this narrow, and may have a player too.
NARROW = range(320, 940, 2)
EVERYTHING = {"cover", "text", "shuffle", "previous", "play", "next", "repeat",
              "elapsed", "length", "heart", "backing", "mute", "volume"}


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


@pytest.fixture(scope="module")
def places(js):
    """What place() gives for each layout, at every width."""
    return {layout: js("(layout, widths) => widths.map(w => PlayerLayout.place(layout, w))", layout, list(WIDTHS))
            for layout in LAYOUTS}


@pytest.fixture(scope="module")
def narrow(js):
    return {layout: js("(layout, widths) => widths.map(w => PlayerLayout.place(layout, w))", layout, list(NARROW))
            for layout in LAYOUTS}


def boxes(place):
    """What is shown, and where. Something there is no room for has no width."""
    return {name: box for name, box in place.items() if name not in ("height", "seek") and box[2]}


def _in_one_row(place):
    return place["height"] < 60


def assert_clear(place, width):
    found = boxes(place)
    for name, (x, y, w, h) in found.items():
        assert 0 <= x and x + w <= width and 0 <= y and y + h <= place["height"], (width, name)
    for (one, (ax, ay, aw, ah)), (other, (bx, by, bw, bh)) in combinations(found.items(), 2):
        assert ax + aw <= bx or bx + bw <= ax or ay + ah <= by or by + bh <= ay, (width, one, other)
    seek = place["seek"]
    if seek["beside"]:      # The handle is 15 px wide, and half of it is past the end.
        room = [box for name, box in found.items() if name in ("elapsed", "length") or _in_one_row(place)]
        assert all(x + w <= seek["x0"] - 6 or x >= seek["x1"] + 6 for x, _, w, _ in room), width



# ------------------------------------------------------------- the positions


@pytest.mark.parametrize("layout", LAYOUTS)
def test_nothing_overlaps_at_any_width(places, layout):
    for width, place in zip(WIDTHS, places[layout]):
        assert set(boxes(place)) == EVERYTHING
        assert_clear(place, width)


@pytest.mark.parametrize("layout", LAYOUTS)
def test_a_narrow_window_keeps_what_matters_most(narrow, layout):
    before = set()
    for width, place in zip(NARROW, narrow[layout]):
        assert_clear(place, width)
        here = set(boxes(place))
        assert before <= here, f"{before - here} fits in a narrower window than {width}"
        assert not before or ("shuffle" in here) == ("repeat" in here)
        before = here
        assert place["seek"]["x1"] - place["seek"]["x0"] >= 100, width
        assert place["height"] == (54 if layout == "compact" else 104)
        assert "text" not in here or place["text"][2] >= 88, width
    assert {"cover", "previous", "play", "next"} <= set(boxes(narrow[layout][0]))
    assert before == EVERYTHING


def test_the_place_for_the_name_is_known_without_room_for_it(js):
    """In cover colours the part to click ends there."""
    for layout in LAYOUTS:
        for spilled in (False, True):
            x, _, w, _ = js("(...args) => PlayerLayout.place(...args).text", layout, 320, None, spilled)
            assert w == 0 and 50 <= x <= 100

def test_the_text_makes_room_for_a_cover_that_fades_out_under_it(js, places):
    for layout in LAYOUTS:
        moved = 12 if layout == "compact" else 22
        found = js("(layout, widths) => widths.map(w => PlayerLayout.place(layout, w, undefined, true))",
                   layout, list(WIDTHS))
        for plain, spilled in zip(places[layout], found):
            x, y, w, h = plain["text"]
            assert spilled == plain | {"text": [x + moved, y, w - moved, h]}


def test_the_heights(places):
    assert {layout: places[layout][0]["height"] for layout in LAYOUTS} \
        == {"none": 104, "half": 104, "full": 104, "compact": 54}


@pytest.mark.parametrize("layout", ARCS)
def test_the_line_clears_the_buttons(js, places, narrow, layout):
    """The line runs over them. 8 px is what the pointer may be off by below it."""
    for width, place in [*zip(WIDTHS, places[layout]), *zip(NARROW, narrow[layout])]:
        seek = place["seek"]
        assert seek["rise"] == ARCS[layout] if width >= 940 else 0 <= seek["rise"] <= ARCS[layout]
        buttons = [box for name, box in boxes(place).items()
                   if name in ("shuffle", "previous", "play", "next", "repeat")]
        points = [[x + part * w, y] for x, y, w, h in buttons for part in (0, 0.5, 1)]
        gaps = js("""(seek, points) => { const line = SeekLine.make(seek.x1 - seek.x0, seek.rise)
            return points.map(([x, y]) => -line.away(x - seek.x0, y - seek.y)) }""", seek, points)
        assert min(gaps) >= 8, width


def test_the_compact_line_is_long_enough_to_use(places):
    for place in places["compact"]:
        assert place["seek"]["x1"] - place["seek"]["x0"] >= 200
        assert place["seek"]["centred"] and place["seek"]["rise"] == 0


def test_a_bar_stays_in_the_panel(places, narrow):
    for layout in LAYOUTS:
        for place in places[layout] + narrow[layout]:
            seek = place["seek"]
            if seek["centred"]:
                assert 0 <= seek["y"] - seek["amp"] / 2 and seek["y"] + seek["amp"] / 2 <= place["height"]
            else:
                assert 0 <= seek["y"] - seek["rise"] - seek["amp"]


# ------------------------------------------------------------------ the line


@pytest.mark.parametrize("rise", ARCS.values())
def test_the_line_goes_through_its_ends_and_middle(js, rise):
    ends = js("""rise => { const line = SeekLine.make(700, rise)
        return [0, line.length / 2, line.length].map(s => line.at(s)) }""", rise)
    for found, (x, y) in zip(ends, ((0, 0), (350, -rise), (700, 0))):
        assert (found["x"], found["y"]) == pytest.approx((x, y), abs=1e-6)
        assert found["nx"] ** 2 + found["ny"] ** 2 == pytest.approx(1)
        assert found["ny"] < 0, "out of the line is up"
    assert ends[0]["nx"] <= 0 <= ends[2]["nx"], "at the ends it leans outward"


@pytest.mark.parametrize("rise", ARCS.values())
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


@pytest.mark.parametrize("rise", ARCS.values())
def test_a_drag_that_leaves_the_line_goes_on_by_where_it_is_across(js, rise):
    """From the circle's middle, a pointer far below 80 % is at the end of the song."""
    for part in (0.05, 0.3, 0.8, 0.95):
        found = js("""(rise, part) => { const line = SeekLine.make(700, rise), p = line.at(part * line.length), found = []
            for (let away = -400; away <= 400; ++away) found.push(line.follow(p.x, p.y + away, 25, 8))
            return found }""", rise, part)
        assert all(abs(value - part) < 0.02 for value in found), "it stays near"
        assert all(abs(a - b) < 0.001 for a, b in zip(found, found[1:])), "and nothing jumps on the way"
        assert found[400] == pytest.approx(part, abs=1e-6)


@pytest.mark.parametrize("rise", ARCS.values())
def test_beyond_the_ends_counts_as_the_ends(js, rise):
    assert js("""rise => { const line = SeekLine.make(700, rise)
        return [[-300, 10], [1100, -40], [-5, 200]].map(([x, y]) => line.nearest(x, y)) }""", rise) == [0, 1, 0]


def test_a_line_with_no_width_yet_is_harmless(js):
    """The panel is made before it has a size."""
    for rise in ARCS.values():
        found = js("""rise => { const line = SeekLine.make(0, rise)
            return [line.length, line.at(0).x, line.at(0).y, line.nearest(3, 3)] }""", rise)
        assert found[0] >= 0 and None not in found


@pytest.mark.parametrize("rise", ARCS.values())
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


@pytest.mark.parametrize("rise", ARCS.values())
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

BARS = """(rise, levels, amp, centred) => SeekLine.bars(SeekLine.make(700, rise), levels, 5, amp, centred)"""
WAVY = [abs(math.sin(i / 9)) for i in range(400)]


@pytest.mark.parametrize("rise", ARCS.values())
def test_bars_follow_the_line(js, rise):
    """Each stands on it and leans with it. Their round ends add 1.5 px at both sides."""
    found = js(BARS, rise, WAVY, 21, False)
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
    for x1, y1, x2, y2 in js(BARS, 0, WAVY, 32, True):
        assert x1 == x2 and y1 == pytest.approx(-y2) and 0.5 <= y1 - y2 <= 29.01


@pytest.mark.parametrize("width", [200, 700, 2600])
def test_a_bar_shows_the_loudest_moment_of_its_part(js, width):
    """Narrow or wide, one loud moment is on exactly the bars that cover it."""
    levels = [0.0] * 400
    levels[200] = 1.0
    found = js("(width, levels) => SeekLine.bars(SeekLine.make(width, 0), levels, 5, 21, false)", width, levels)
    tall = [i for i, bar in enumerate(found) if bar[1] - bar[3] > 10]
    assert tall and len(tall) <= max(1, len(found) / 400 + 1)
    assert all(abs(i / len(found) - 0.5) < 0.01 for i in tall)


def test_bars_that_are_still_growing_are_never_upside_down(js):
    for amp in (0, 1, 2.9, 3, 8):
        assert all(y1 - y2 >= 0.5 for x1, y1, x2, y2 in js(BARS, 0, WAVY, amp, False))
