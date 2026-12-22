"""Autoplay from end to end: the switch, the search beside the music, the songs.

The real registry over a throwaway vault, with a window's event loop and no
window. The queue's rules are ``test_autoplay_queue.py`` and what counts as
similar is ``test_autoplay_search.py``.
"""
from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from time import monotonic, sleep, time

import pytest
from PySide6.QtCore import QCoreApplication

from app.activity import similar, workers
from app.activity.similar import LIMIT
from app.models.track import Album, Artist, Genre, Track
from app.utils.library_paths import activity_db_path

HOUR_MS = 60 * 60 * 1000


def wait(seconds=0.01):
    """Let the events through, and the other threads.

    Not ``QTest.qWait``, which keeps the interpreter to itself while it waits. A
    search gives it up for every row it reads, and would take a second.
    """
    end = monotonic() + seconds
    while monotonic() < end:
        QCoreApplication.processEvents()
        sleep(0.001)


def until(predicate, seconds=3.0):
    end = monotonic() + seconds
    while not predicate() and monotonic() < end:
        wait(0.002)
    assert predicate()


class Kroma:
    """The app without its window: an album of house, 30 more house songs, and metal."""

    def __init__(self, registry):
        get = registry.get_service
        self.registry = registry
        self.player, self.queue = get("player_view_model"), get("queue_view_model")
        self.mgr, self.autoplay = get("queue_manager"), get("autoplay")
        self.activity, self.recorder = get("activity_view_model"), get("activity_recorder")
        session = get("db_session")
        house, metal = Genre(name="House"), Genre(name="Metal")
        self.album, self.odd = Album(name="Discovery"), Album(name="Reign in Blood")

        def add(count, genre, artist, album=None):
            made = [Track(title=f"{artist} {i}", duration_seconds=200, genres=[genre],
                          artists=[Artist(name=f"{artist} {i}")], albums=[album] if album else [])
                    for i in range(count)]
            session.add_all(made)
            session.commit()
            return [t.id for t in made]
        self.songs = add(5, house, "Daft Punk", self.album)
        self.house = add(30, house, "Other")
        self.metal = add(4, metal, "Slayer", self.odd)

    def play(self, songs=None, start=0, album=None):
        album = album or self.album
        self.player.playCollection(
            [{"id": i, "sourceType": "album", "sourceId": album.id} for i in songs or self.songs],
            start, None)

    def ids(self):
        return [e["id"] for e in self.mgr.queue_entries()]

    def finish(self):
        """The song that is playing comes to its end."""
        self.player._on_track_finished()

    def settle(self):
        """Wait until a search that ought to begin has, and has ended."""
        wait()
        until(lambda: not self.autoplay.busy)


@pytest.fixture
def kroma(qt_app, isolated_library_root):
    from app.bootstrap import create_service_registry, persist_app_state

    registry = create_service_registry()
    yield Kroma(registry)
    persist_app_state(registry)


@pytest.fixture
def searches(monkeypatch):
    """Every search that is made, by what it was asked, and a way to hold one up."""
    class Searches(list):
        hold = None

    made, original = Searches(), workers.find_similar

    def find(paths, like, without, **options):
        made.append((set(like), options))
        if made.hold:
            hold, made.hold = made.hold, None
            hold.began.set()
            assert hold.go_on.wait(3)
        return original(paths, like, without, **options)
    monkeypatch.setattr(workers, "find_similar", find)
    return made


class Hold:
    def __init__(self):
        self.began, self.go_on = threading.Event(), threading.Event()


@contextmanager
def held_up(searches):
    """The next search does not end before this does."""
    searches.hold = hold = Hold()
    try:
        yield hold
    finally:
        hold.go_on.set()


# ------------------------------------------------------------- the switch


def test_with_autoplay_off_playback_stops_as_it_always_has(kroma, searches):
    assert kroma.player.autoplay is False
    kroma.play(start=3)
    kroma.settle()
    assert kroma.ids() == kroma.songs[3:] and kroma.queue.ending == "stop"
    kroma.finish()
    assert not kroma.player.can_go_next
    kroma.finish()

    assert not kroma.player.has_current_track and kroma.ids() == []
    assert not searches, "and nothing was looked for"


def test_the_switch_is_kept_and_announced(kroma):
    said = []
    kroma.player.autoplay_changed.connect(lambda: said.append(kroma.player.autoplay))
    kroma.player.autoplay = True
    kroma.player.autoplay = True
    settings = kroma.registry.get_service("playback_settings")
    assert said == [True] and settings.autoplay and kroma.mgr.autoplay
    kroma.player.autoplay = False
    assert said == [True, False] and not settings.autoplay


def test_similar_songs_follow_the_album(kroma, searches):
    kroma.player.autoplay = True
    kroma.play(start=1)
    kroma.settle()
    assert kroma.queue.ending == "similar" and not searches, "three are left"
    kroma.finish()
    assert kroma.player.can_go_next
    kroma.settle()

    added = kroma.ids()[3:]
    assert kroma.ids()[:3] == kroma.songs[2:]
    assert len(added) == LIMIT and set(added) <= set(kroma.house)
    assert kroma.queue.similarTo == "Discovery"
    assert kroma.queue.partRows == [0, 1, 3]
    assert len(searches) == 1

    for _ in range(3):
        kroma.finish()
    assert kroma.player.current_track_id == added[0]
    assert kroma.player.currentSourceType == "autoplay", "no album is lit up as playing"
    assert kroma.queue.partRows == [0, 0, 1]


def test_more_are_found_as_they_run_low_until_there_are_none(kroma, searches):
    kroma.player.autoplay = True
    kroma.play(start=4)
    heard = []
    for _ in range(60):
        kroma.settle()
        if not kroma.player.has_current_track:
            break
        heard.append(kroma.player.current_track_id)
        kroma.finish()

    assert sorted(heard) == sorted([kroma.songs[4], *kroma.house]), "each of them once"
    assert all(like == set(kroma.songs) for like, _ in searches), "or the music would drift"
    assert kroma.ids() == []


def test_with_nothing_similar_playback_stops_without_an_error(kroma, searches):
    kroma.player.autoplay = True
    kroma.play(kroma.metal, start=2, album=kroma.odd)
    kroma.settle()
    assert kroma.queue.ending == "stop", "it says so before the end comes"
    assert len(searches) == 1, "and does not go on looking"
    kroma.finish()
    kroma.finish()
    assert not kroma.player.has_current_track


def test_songs_imported_since_are_found_when_the_next_song_plays(kroma):
    kroma.player.autoplay = True
    kroma.play(kroma.metal, start=2, album=kroma.odd)
    kroma.settle()
    session = kroma.registry.get_service("db_session")
    metal = session.query(Genre).filter(Genre.name == "Metal").one()
    new = Track(title="New", duration_seconds=200, genres=[metal])
    session.add(new)
    session.commit()
    kroma.finish()
    kroma.settle()

    assert kroma.ids() == [kroma.metal[3], new.id]


def test_turning_it_on_at_the_last_song_is_soon_enough(kroma):
    kroma.play(start=4)
    assert not kroma.player.can_go_next
    said = []
    kroma.player.can_go_next_changed.connect(lambda: said.append(kroma.player.can_go_next))
    kroma.player.autoplay = True
    kroma.settle()
    assert len(kroma.ids()) == 1 + LIMIT and said == [True]

    kroma.player.autoplay = False
    assert kroma.ids() == kroma.songs[4:] and said == [True, False]
    assert kroma.queue.ending == "stop"


def test_repeat_wins_and_autoplay_waits(kroma, searches):
    kroma.player.autoplay = True
    kroma.play(start=3)
    kroma.settle()
    kroma.player.repeatMode = "all"
    kroma.settle()
    assert kroma.ids() == kroma.songs[3:] and kroma.queue.ending == "repeat"
    kroma.finish(), kroma.finish()
    kroma.settle()
    assert kroma.ids() == kroma.songs and len(searches) == 1

    kroma.player.next(), kroma.player.next(), kroma.player.next()
    kroma.player.repeatMode = "off"
    kroma.settle()
    assert len(kroma.ids()) == 2 + LIMIT


def test_a_single_song_goes_on_to_others_like_it(kroma):
    kroma.player.autoplay = True
    kroma.player.playEntries([{"id": kroma.house[0], "sourceType": "search"}])
    kroma.settle()
    assert len(kroma.ids()) == 1 + LIMIT
    assert set(kroma.ids()) <= {*kroma.house, *kroma.songs}


def test_nothing_begins_by_itself(kroma):
    """Lining songs up is not playing them."""
    kroma.player.autoplay = True
    kroma.play(start=4)
    kroma.settle()
    assert kroma.player.current_track_id == kroma.songs[4]
    kroma.queue.clearAll()
    kroma.settle()
    assert kroma.ids() == []


# ------------------------------------------------------- while it is looking


def test_what_is_found_for_an_album_nobody_plays_any_more_is_dropped(kroma, searches):
    kroma.player.autoplay = True
    with held_up(searches) as search:
        kroma.play(start=4)
        until(search.began.is_set)
        kroma.play(kroma.metal, start=3, album=kroma.odd)
    kroma.settle()
    assert kroma.ids() == [kroma.metal[3]]
    assert [like for like, _ in searches] == [set(kroma.songs), set(kroma.metal)]


def test_a_song_added_while_it_looks_is_not_there_twice(kroma, searches):
    kroma.player.autoplay = True
    with held_up(searches) as search:
        kroma.play(start=4)
        until(search.began.is_set)
        kroma.queue.appendEntries([{"id": kroma.house[0]}])
    kroma.settle()
    assert kroma.ids().count(kroma.house[0]) == 1 and len(kroma.ids()) > LIMIT


def test_one_search_at_a_time_however_fast_the_songs_go_by(kroma, searches):
    kroma.player.autoplay = True
    with held_up(searches) as search:
        kroma.play(start=2)
        until(search.began.is_set)
        kroma.player.next()
        kroma.player.next()
        wait(0.03)
        assert len(searches) == 1
    kroma.settle()
    assert kroma.ids()[0] == kroma.songs[4] and len(kroma.ids()) == 1 + LIMIT


def test_a_search_that_fails_ends_like_one_that_found_nothing(kroma, monkeypatch, caplog):
    asked = []

    def broken(*args, **options):
        asked.append(args)
        raise OSError("/home/somebody/secret.db")
    monkeypatch.setattr(workers, "find_similar", broken)
    kroma.player.autoplay = True
    kroma.play(start=4)
    kroma.settle()

    assert kroma.ids() == kroma.songs[4:] and kroma.queue.ending == "stop"
    assert len(asked) == 1, "it does not try for ever"
    assert "OSError" in caplog.text and "secret" not in caplog.text


def test_closing_during_a_search_cuts_it_short_and_adds_nothing_more(kroma, searches):
    kroma.player.autoplay = True
    with held_up(searches) as search:
        kroma.play(start=4)
        until(search.began.is_set)
        threading.Timer(0.05, search.go_on.set).start()
        kroma.autoplay.shutdown()
    assert not kroma.autoplay.busy
    _, options = searches[0]
    assert options["cancel"]()
    wait(0.03)
    assert kroma.ids() == kroma.songs[4:] and len(searches) == 1


# ------------------------------------------------------------------ privacy


@pytest.fixture
def opened(monkeypatch):
    """For each search, whether the listening history was open during it."""
    seen, original = [], similar.open_reader

    @contextmanager
    def watched(*args, **options):
        with original(*args, **options) as (conn, reason):
            seen.append("history" in {row[1] for row in conn.execute("PRAGMA database_list")})
            yield conn, reason
    monkeypatch.setattr(similar, "open_reader", watched)
    return seen


@pytest.mark.parametrize("private", ["session", "off", ""])
def test_a_private_session_reads_nothing_from_listening_history(kroma, opened, private):
    if private == "session":
        kroma.activity.privateSession = True
    elif private == "off":
        kroma.activity.enabled = False
    kroma.player.autoplay = True
    kroma.play(start=4)
    kroma.settle()

    assert opened == [not private]
    assert len(kroma.ids()) == 1 + LIMIT


def test_an_answer_that_used_the_history_is_dropped_if_it_has_become_private(
        kroma, searches, opened):
    kroma.player.autoplay = True
    with held_up(searches) as search:
        kroma.play(start=4)
        until(search.began.is_set)
        kroma.activity.privateSession = True
    kroma.settle()
    assert [options["use_history"] for _, options in searches] == [True, False]
    assert len(kroma.ids()) == 1 + LIMIT


def test_what_was_heard_today_is_not_lined_up_again(kroma):
    recorder = kroma.recorder
    now = int(time() * 1000)
    for n, track in enumerate(kroma.house[:25]):
        play = dict(play_key=f"earlier:{n}", context_kind=None, started_at=now - 5 * HOUR_MS,
                    ended_at=now - 5 * HOUR_MS + 60_000, local_day=20270101, utc_offset_min=0,
                    listened_ms=60_000, duration_ms=200_000, furthest_ms=60_000,
                    start_reason="selected", end_reason="next", intent="direct", finalized=1)
        recorder.start(play["play_key"], dict(library_id=track, title="", subtitle="",
                                              duration_s=200))
        recorder.write(play)
    with sqlite3.connect(activity_db_path()) as conn:
        until(lambda: conn.execute("SELECT COUNT(*) FROM plays").fetchone()[0] == 25)
    kroma.player.autoplay = True
    kroma.play(start=4)
    until(lambda: len(kroma.ids()) > 1)
    assert sorted(kroma.ids()[1:]) == kroma.house[25:]


# ----------------------------------------------------- instrumentals only


@pytest.fixture
def instrumentals(kroma):
    """Six of the house songs have one, and songs without are to be skipped."""
    backing = kroma.registry.get_service("backing_track_service")
    settings = kroma.registry.get_service("backing_track_settings")
    settings.missing_behavior = "skip"
    some = [*kroma.songs, *kroma.house[:6]]
    for track in some:
        backing.mark_available(track)
    return set(kroma.house[:6])


def test_songs_that_would_be_skipped_are_not_lined_up(kroma, instrumentals):
    kroma.player.autoplay = True
    kroma.player.backingTrackEnabled = True
    kroma.play(start=4)
    kroma.settle()
    assert set(kroma.ids()[1:]) == instrumentals


def test_others_are_found_when_songs_begin_to_be_skipped(kroma, instrumentals):
    kroma.player.autoplay = True
    kroma.play(start=4)
    kroma.settle()
    assert not set(kroma.ids()[1:]) <= instrumentals
    kroma.player.backingTrackEnabled = True
    heard = set()
    while kroma.player.has_current_track:
        heard.add(kroma.player.current_track_id)
        kroma.settle()
        kroma.finish()
    assert heard == {kroma.songs[4], *instrumentals}
