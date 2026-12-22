"""What a shuffle leans toward, over the real library and activity schemas.

``test_taste.py`` covers how much a song is liked, and ``test_shuffle_mix.py`` what
the order makes of it. This is what lies between: how a score becomes a pull, what was
just heard, and which songs count as new.
"""
from __future__ import annotations

import math
import sqlite3
from datetime import date, datetime, time

import pytest

from app.activity.home import ActivityPaths, open_reader
from app.activity.leaning import read_leaning
from app.activity.taste import read_taste
from app.queue.order import Pull
from tests.speed import SLOWER_MACHINE
from test_autoplay_search import HOUR, NOW, vault  # noqa: F401
from test_home_queries import TODAY, large_history  # noqa: F401

FINISHED = 200.0        # seconds, all of a song
SKIPPED = 3.0


@pytest.fixture
def played(vault):  # noqa: F811
    """Six songs by six artists. The first four were each finished three times, days ago."""
    vault.songs = [vault.add(artist=f"Artist {n}")[0] for n in range(6)]
    for n, song in enumerate(vault.songs[:4]):
        for again in range(3):
            vault.played(song, hours_ago=72 + 30 * again + n, listened=FINISHED)
    return vault


def pulls(vault, now=NOW, **options):  # noqa: F811
    return read_leaning(vault.paths, now=now, **options).at(now)


def score(vault, song):  # noqa: F811
    with open_reader(vault.paths) as (conn, _reason):
        return read_taste(conn, date.fromtimestamp(NOW)).song(song)


# ------------------------------------------------------------- how much


def test_a_song_pulls_by_its_score(played):
    pull = pulls(played)
    liked, unknown = played.songs[0], played.songs[5]

    assert score(played, liked) > 0.2
    assert pull(liked).weight == pytest.approx(math.exp(2 * score(played, liked)))
    assert pull(unknown).weight == 1.0


def test_a_song_never_heard_pulls_by_who_it_is_by(played):
    by_somebody_liked, = played.add(artist="Artist 0")

    assert 1.0 < pulls(played)(by_somebody_liked).weight < pulls(played)(played.songs[0]).weight


def test_opinions_pull_too(played):
    played.say([played.songs[4]], "favorite")
    played.say([played.songs[5]], "less")
    pull = pulls(played)

    assert pull(played.songs[4]).weight > math.exp(0.9)
    assert pull(played.songs[5]).weight == pytest.approx(math.exp(-0.9))


def test_a_song_the_library_did_not_have_yet_is_like_one_nobody_knows(played):
    assert pulls(played)(999_999) == Pull(1.0, True)


# ---------------------------------------------------- what was just heard


@pytest.mark.parametrize("hours_ago, factor", [(0.5, 0.35), (5, 0.60), (23, 0.60), (26, 1.0)])
def test_a_song_that_was_just_finished_waits(played, hours_ago, factor):
    song = played.songs[0]
    played.played(song, hours_ago=hours_ago, listened=FINISHED)

    assert pulls(played)(song).weight == pytest.approx(math.exp(2 * score(played, song)) * factor)


@pytest.mark.parametrize("hours_ago, factor", [(1, 0.35), (5, 0.35), (7, 1.0)])
def test_and_so_does_one_that_was_just_skipped(played, hours_ago, factor):
    song = played.songs[0]
    played.played(song, hours_ago=hours_ago, listened=SKIPPED)

    assert pulls(played)(song).weight == pytest.approx(math.exp(2 * score(played, song)) * factor)


def test_the_stronger_reason_to_wait_counts_and_not_both(played):
    song = played.songs[0]
    played.played(song, hours_ago=5, listened=FINISHED)
    played.played(song, hours_ago=1, listened=SKIPPED)

    assert pulls(played)(song).weight == pytest.approx(math.exp(2 * score(played, song)) * 0.35)


def test_time_goes_on_after_it_was_read(played):
    """It is read when something is played, and asked for whenever somebody shuffles."""
    song = played.songs[0]
    played.played(song, hours_ago=0.5, listened=FINISHED)
    leaning = read_leaning(played.paths, now=NOW)
    now, later, tomorrow = (leaning.at(NOW + hours * HOUR)(song).weight for hours in (0, 3, 24))

    assert now / tomorrow == pytest.approx(0.35)
    assert later / tomorrow == pytest.approx(0.60)


# -------------------------------------------------------------- what is new


def test_new_is_what_was_hardly_played(played):
    once, twice = played.songs[4:]
    played.played(once, hours_ago=50)
    played.played(twice, hours_ago=50)
    played.played(twice, hours_ago=60)
    never, = played.add(artist="Somebody")
    pull = pulls(played)

    assert pull(never).new and pull(once).new
    assert not pull(twice).new and not pull(played.songs[0]).new


def test_what_somebody_does_not_want_is_not_offered_as_new(played):
    less, skipped, just_heard = (played.add(artist=f"Somebody {n}")[0] for n in range(3))
    played.say([less], "less")
    for days in (3, 4):
        played.played(skipped, hours_ago=24 * days, listened=SKIPPED)
    played.played(just_heard, hours_ago=2, listened=FINISHED)
    pull = pulls(played)

    assert score(played, skipped) < -0.10
    assert not any(pull(song).new for song in (less, skipped, just_heard))


def test_suggest_less_is_never_new_however_much_it_was_liked(played):
    """What was said counts, and not what the score comes to."""
    song, = played.add(artist="Artist 0")
    played.played(song, hours_ago=50, listened=FINISHED)
    assert pulls(played)(song).new
    played.say([song], "less")
    assert not pulls(played)(song).new


# ------------------------------------------------------ with little to go by


def test_three_songs_are_not_enough_to_go_by(vault):  # noqa: F811
    songs = [vault.add(artist=f"Artist {n}")[0] for n in range(5)]
    for song in songs[:3]:
        vault.played(song, hours_ago=1, listened=FINISHED)
    assert {pulls(vault)(song) for song in songs} == {Pull()}, "nor to say what was just heard"

    vault.played(songs[3], hours_ago=1, listened=FINISHED)
    assert pulls(vault)(songs[3]) != Pull()


def test_until_then_only_opinions_count(vault):  # noqa: F811
    favorite, by_the_same, less, other = (vault.add(artist=a)[0] for a in ("A", "A", "B", "C"))
    vault.played(other, hours_ago=1, listened=FINISHED)
    vault.say([favorite], "favorite")
    vault.say([less], "less")
    pull = pulls(vault)

    assert pull(favorite) == Pull(pytest.approx(math.exp(0.9)))
    assert pull(less) == Pull(pytest.approx(math.exp(-0.9)))
    assert pull(by_the_same) == pull(other) == Pull()


@pytest.mark.parametrize("damage", ["missing", "damaged", "newer"])
def test_a_history_that_cannot_be_read_is_no_history(played, tmp_path, damage):
    played.say([played.songs[4]], "favorite")
    path = tmp_path / "other.db"
    if damage == "damaged":
        path.write_bytes(b"not a database" * 100)
    elif damage == "newer":
        with sqlite3.connect(path) as conn:
            conn.execute("PRAGMA user_version=99")
    played.paths = ActivityPaths(path, played.paths.library)
    pull = pulls(played)

    assert pull(played.songs[4]).weight > 2 and pull(played.songs[0]) == Pull()


def test_it_stops_when_asked_to(played):
    played.add(1000, artist="Somebody")
    with pytest.raises(sqlite3.OperationalError):
        pulls(played, cancel=lambda: True)


# ------------------------------------------------------------ at the size of it


@pytest.mark.speed
def test_asking_is_quick_with_a_large_library(played):
    """Reading takes as long as it takes. Asking is part of pressing the button."""
    from time import perf_counter
    conn = played.session.connection().connection
    conn.executemany("INSERT INTO tracks(id,title,duration_seconds) VALUES(?,?,200)",
                     ((i, f"Song {i}") for i in range(1000, 61_000)))
    conn.executemany("INSERT INTO track_artists(track_id,artist_id,position) VALUES(?,1,0)",
                     ((i,) for i in range(1000, 61_000)))
    played.session.commit()
    leaning = read_leaning(played.paths, now=NOW)
    began = perf_counter()
    pull = leaning.at(NOW)
    assert all(pull(i).weight > 1 for i in range(1000, 11_000))
    assert perf_counter() - began < 0.02 * SLOWER_MACHINE


@pytest.mark.speed
def test_a_long_history_is_read_beside_the_music(large_history):  # noqa: F811
    """After every song that ends, so it may not keep the interface from its turn for long."""
    from time import perf_counter
    now = datetime.combine(TODAY, time(20)).timestamp()
    began = perf_counter()
    leaning = read_leaning(large_history, now=now)
    took = perf_counter() - began
    assert len(leaning.pulls) == 60_000
    assert took < 0.8 * SLOWER_MACHINE
