"""Shuffle and Autoplay leaning toward what is liked, through the real services.

``test_leaning.py`` has what a shuffle leans toward and ``test_shuffle_mix.py`` what
comes of it. This covers when it does: with the switch on, a history being kept and no
private session, and from memory, so that the button never waits for a database.
"""
from __future__ import annotations

from collections import Counter
from random import Random
from time import time

import pytest

from app.activity.semantics import local_day
from app.queue.order import Pull
from app.settings.playback import PlaybackSettings
from app.viewmodels import shuffle_leaning
from test_autoplay import Hold, Kroma, held_up, kroma, searches, until, wait  # noqa: F401

DAY_MS = 24 * 60 * 60 * 1000


@pytest.fixture(autouse=True)
def at_once(monkeypatch):
    monkeypatch.setattr(shuffle_leaning, "SOON_MS", 1)


@pytest.fixture
def reads(monkeypatch):
    """Every time the leaning is read, and a way to hold one up."""
    class Reads(list):
        hold = None

    made, original = Reads(), shuffle_leaning.read_leaning

    def read(paths, **options):
        made.append(options)
        if made.hold:
            hold, made.hold = made.hold, None
            hold.began.set()
            assert hold.go_on.wait(3)
        return original(paths, **options)
    monkeypatch.setattr(shuffle_leaning, "read_leaning", read)
    return made


@pytest.fixture
def app(kroma):  # noqa: F811
    kroma.leaning = kroma.registry.get_service("shuffle_leaning")
    settle(kroma)
    return kroma


@pytest.fixture
def liked(app):
    """The first five of thirty house songs were finished several times, days ago."""
    app.liked = app.house[:5]
    record(app, app.liked)
    settle(app)
    return app


def record(app, ids, times=6):
    now = int(time() * 1000)
    for song in ids:
        for again in range(times):
            key, start = f"{song}:{again}", now - (2 + again) * DAY_MS - song * 1000
            app.recorder.start(key, dict(library_id=song, title="", subtitle="", duration_s=200))
            app.recorder.write(dict(
                play_key=key, context_kind=None, started_at=start, ended_at=start + 200_000,
                local_day=local_day(start)[0], utc_offset_min=0, listened_ms=200_000, duration_ms=200_000,
                furthest_ms=200_000, start_reason="selected", end_reason="finished", intent="direct",
                finalized=1))


def settle(app):
    """Wait until what was recorded is written, and read again."""
    app.recorder.writer.queue.join()
    wait(0.03)
    until(lambda: not app.leaning.busy)


def order(app, seed):
    app.mgr.play_collection([{"id": i} for i in app.house], start=None, shuffle=False)
    app.mgr.set_history([])
    app.mgr._rng = Random(seed)
    app.mgr.play_collection([{"id": i} for i in app.house], start=None, shuffle=True)
    return app.ids()


def early(app, songs, shuffles=100):
    """How many of the first ten places *songs* get, on average. Five of thirty get 1.7 by chance."""
    return sum(len(set(order(app, seed)[:10]) & set(songs)) for seed in range(shuffles)) / shuffles


def alike(app):
    """Whether shuffle treats every song alike, exactly as it did before it could lean."""
    if app.mgr.leaning() is not None:
        return False
    now, app.mgr.leaning = app.mgr.leaning, lambda: None
    try:
        plain = [order(app, seed) for seed in range(5)]
    finally:
        app.mgr.leaning = now
    return [order(app, seed) for seed in range(5)] == plain


# ------------------------------------------------------------ the setting


def test_it_adapts_until_it_is_told_not_to(kroma):  # noqa: F811
    from app.settings.store import SettingsStore
    store = SettingsStore({}, {})
    assert PlaybackSettings(store).adaptive and PlaybackSettings(None).adaptive
    changes = []
    kroma.player.adaptive_changed.connect(lambda: changes.append(kroma.player.adaptive))
    assert kroma.player.adaptive is True
    kroma.player.adaptive = False
    kroma.player.adaptive = False
    assert changes == [False]
    PlaybackSettings(store).adaptive = False
    assert PlaybackSettings(store).adaptive is False


# ----------------------------------------------------------- when it leans


def test_a_shuffle_leans_toward_what_was_listened_to(liked):
    assert early(liked, liked.liked) > 2.5
    assert sorted(order(liked, 0)) == sorted(liked.house), "and leaves nothing out"


def test_with_nothing_heard_every_song_is_alike(app):
    assert 1.4 < early(app, app.house[:5]) < 2.0


def test_shuffling_never_waits_for_the_database(liked, reads):
    for seed in range(5):
        order(liked, seed)
        liked.player.toggleShuffle()
    wait(0.03)
    assert reads == []


def test_until_it_has_been_read_every_song_is_alike(liked, reads):
    fresh = shuffle_leaning.ShuffleLeaning(liked.leaning._paths, liked.registry.get_service("event_bus"),
                                           liked.activity, liked.player)
    reads.hold = hold = Hold()
    try:
        until(hold.began.is_set)
        assert fresh.current() is None
        hold.go_on.set()
        until(lambda: not fresh.busy)
        assert fresh.current()(liked.liked[0]).weight > 1
    finally:
        hold.go_on.set()
        fresh.shutdown()


@pytest.mark.parametrize("change", ["heard", "said", "took back"])
def test_it_learns_as_it_goes(liked, change):
    song = liked.house[9]
    feedback = liked.registry.get_service("feedback_view_model")
    before = liked.mgr.leaning()(song)
    if change == "heard":
        record(liked, [song])
    else:
        feedback.setOpinion([song], "favorite")
        settle(liked)
        if change == "took back":
            feedback.setOpinion([song], "")
    settle(liked)

    assert before == Pull(1.0, True)
    assert (liked.mgr.leaning()(song).weight > 1.2) is (change != "took back")


def test_a_burst_of_changes_is_read_once(liked, reads, monkeypatch):
    liked.leaning._soon.setInterval(30)
    for song in liked.house[10:20]:
        liked.registry.get_service("feedback_view_model").setOpinion([song], "favorite")
        wait(0.002)
    until(lambda: reads)
    settle(liked)
    assert len(reads) == 1


# ------------------------------------------------------ and when it does not


def turn_off(app, how):
    if how == "switch":
        app.player.adaptive = False
    elif how == "private":
        app.activity.privateSession = True
    else:
        app.activity.enabled = False


def turn_on(app, how):
    if how == "switch":
        app.player.adaptive = True
    elif how == "private":
        app.activity.privateSession = False
    else:
        app.activity.enabled = True


@pytest.mark.parametrize("how", ["switch", "private", "history off"])
def test_off_is_exactly_what_a_shuffle_was_before(liked, reads, how):
    liked.registry.get_service("feedback_view_model").setOpinion([liked.house[7]], "favorite")
    settle(liked)
    reads.clear()
    turn_off(liked, how)

    assert alike(liked), "at once"
    record(liked, [liked.house[8]])
    liked.registry.get_service("feedback_view_model").setOpinion([liked.house[9]], "favorite")
    settle(liked)
    assert alike(liked) and reads == [], "and nothing is read meanwhile"

    turn_on(liked, how)
    settle(liked)
    assert liked.mgr.leaning()(liked.liked[0]).weight > 1.2


@pytest.mark.parametrize("how", ["switch", "private", "history off"])
def test_what_was_being_read_when_it_is_turned_off_is_thrown_away(liked, reads, how):
    reads.hold = hold = Hold()
    try:
        liked.registry.get_service("feedback_view_model").setOpinion([liked.house[7]], "favorite")
        until(hold.began.is_set)
        turn_off(liked, how)
        assert reads[0]["cancel"]()
    finally:
        hold.go_on.set()
    settle(liked)
    assert alike(liked) and len(reads) == 1


def test_clearing_history_ends_it_before_the_history_is_gone(liked):
    liked.activity.clearHistory("everything")
    assert liked.activity.busy and alike(liked)

    until(lambda: not liked.activity.busy)
    settle(liked)
    assert liked.mgr.leaning()(liked.liked[0]) == Pull()


def test_a_reading_that_fails_leaves_what_there_was(liked, monkeypatch):
    def broken(*args, **options):
        raise OSError("/home/somebody/secret.db")
    monkeypatch.setattr(shuffle_leaning, "read_leaning", broken)
    liked.registry.get_service("feedback_view_model").setOpinion([liked.house[7]], "favorite")
    settle(liked)

    assert liked.mgr.leaning()(liked.liked[0]).weight > 1.2


def test_closing_while_it_reads_cuts_it_short(liked, reads):
    reads.hold = hold = Hold()
    liked.registry.get_service("feedback_view_model").setOpinion([liked.house[7]], "favorite")
    until(hold.began.is_set)
    hold.go_on.set()
    liked.leaning.shutdown()

    assert not liked.leaning.busy and reads[0]["cancel"]()
    liked.registry.get_service("feedback_view_model").setOpinion([liked.house[8]], "favorite")
    wait(0.03)
    assert len(reads) == 1


def test_closing_twice_is_fine(liked):
    """The second time is when the interpreter exits, and Qt has deleted the timer by then."""
    from shiboken6 import delete

    liked.leaning.shutdown()
    delete(liked.leaning._soon)
    liked.leaning.shutdown()


# ------------------------------------------------------------------ Autoplay


def test_autoplay_goes_by_the_switch(app, searches):  # noqa: F811
    app.player.autoplay = True
    app.play(start=4)
    app.settle()
    assert searches[-1][1]["adapt"] is True

    app.player.adaptive = False
    app.play(start=3, songs=app.metal, album=app.odd)
    app.settle()
    assert searches[-1][1]["adapt"] is False


def test_a_search_begun_before_the_switch_was_turned_is_made_again(app, searches):  # noqa: F811
    app.player.autoplay = True
    with held_up(searches) as search:
        app.play(start=4)
        until(search.began.is_set)
        app.player.adaptive = False
    app.settle()

    assert [options["adapt"] for _, options in searches] == [True, False]
    assert len(app.ids()) > 1
