"""How large lyrics are drawn, for every size a panel can have.

LyricsLayout.js without a window. What the panel does with it is
`test_lyrics_reader_qml.py`'s business.
"""
import pytest

import js_library


@pytest.fixture(scope="module")
def measure():
    call = js_library.load("LyricsLayout", folder="components/playback")
    return lambda width, height, synced=True: call("LyricsLayout.measure", width, height, synced)


@pytest.mark.parametrize("width, height, padding, column, size", [
    (220, 600, 6, 208, 16),
    (420, 600, 24, 372, 21),
    (620, 700, 44, 532, 30),
    (1600, 800, 390, 820, 42),
    (900, 200, 64, 772, 20),        # a short panel: a tenth of its height
])
def test_synced_lyrics(measure, width, height, padding, column, size):
    found = measure(width, height)
    assert (found["padding"], found["column"], found["size"]) == (padding, column, size)
    assert found["gap"] == pytest.approx(size * 0.62, abs=0.5)


@pytest.mark.parametrize("width, padding, column, size", [(220, 6, 208, 15), (900, 140, 620, 22)])
def test_lyrics_without_timings(measure, width, padding, column, size):
    for height in (200, 800):       # they scroll freely, so it is not about the height
        found = measure(width, height, False)
        assert (found["padding"], found["column"], found["size"]) == (padding, column, size)


@pytest.mark.parametrize("synced", [True, False])
def test_nothing_shrinks_as_the_panel_grows(measure, synced):
    before = measure(220, 900, synced)
    for width in range(221, 2001):
        found = measure(width, 900, synced)
        assert found["column"] >= before["column"] and found["size"] >= before["size"], width
        assert found["column"] + 2 * found["padding"] == pytest.approx(width)
        assert found["size"] == int(found["size"])
        before = found


def test_a_panel_with_no_size_yet(measure):
    """The first thing a panel is, for a moment."""
    found = measure(0, 0)
    assert found["column"] >= 0 and found["size"] == 16
