"""What Kroma takes a play to say about a song and its artists."""
from datetime import date, timedelta

import pytest
from sqlalchemy import text

from app.activity.home import open_reader
from app.activity.taste import HALF_LIFE, Heard, read_taste, taste
from app.models.track_feedback import FAVORITE, LESS
from test_home_queries import TODAY, home_library, record  # noqa: F401

ONE, TWO, THREE = 101, 102, 103     # artists


def heard(song=1, days_ago=0, start='picked', end='finished', listened_ms=180000):
    return Heard(song, TODAY - timedelta(days=days_ago), start, end, listened_ms)


def score(*plays, credits=None, opinions=None):
    return taste(plays, credits or {1: [ONE]}, opinions or {}, TODAY)


# ------------------------------------------------------------------------ songs


def test_nothing_is_known_about_anything_at_first():
    known = score()
    assert known.song(1) == known.song(999) == 0
    assert known.artist(ONE).score == 0 and known.artist(ONE).plays == 0


def test_what_each_way_of_leaving_a_song_says():
    finished, played = score(heard()).song(1), score(heard(end='played')).song(1)
    early, late = score(heard(end='skipped', listened_ms=5000)).song(1), score(heard(end='skipped', listened_ms=12000)).song(1)
    assert finished > played > 0 > late > early
    assert abs(early) < finished, 'an early skip counts a little'
    assert score(heard(end='left', listened_ms=5000)).song(1) == 0, 'stopping is not skipping'


def test_a_song_that_was_picked_says_more_than_one_that_came_along():
    picked, queued, came = (score(heard(start=start)).song(1) for start in ('picked', 'queued', 'came_with'))
    assert picked > queued > came > 0
    # And skipping what somebody asked for themselves says less against it.
    picked, queued, came = (score(heard(start=start, end='skipped', listened_ms=5000)).song(1)
                            for start in ('picked', 'queued', 'came_with'))
    assert 0 > picked > queued > came


def test_it_fades_to_half_in_45_days_and_ends():
    assert HALF_LIFE == 45
    now, later = score(heard()).artist(ONE), score(heard(days_ago=45)).artist(ONE)
    assert later.liked == pytest.approx(now.liked/2)
    assert score(heard(days_ago=181)).artist(ONE).liked == 0
    # From a journey west there can be a play tomorrow.
    assert score(heard(days_ago=-1)).artist(ONE).liked == now.liked


def test_one_day_only_counts_for_so_much():
    many = score(*[heard() for _ in range(50)]).song(1)
    assert many == score(*[heard() for _ in range(2)]).song(1)
    assert score(*[heard(days_ago=n) for n in range(5)]).song(1) > many
    assert -1 <= score(*[heard(days_ago=n//10, end='skipped', listened_ms=2000) for n in range(500)]).song(1) < 0


# ---------------------------------------------------------------------- artists


def test_the_first_artist_gets_most_of_it():
    known = score(heard(), credits={1: [ONE, TWO, THREE]})
    first, second, third = (known.artist(a).liked for a in (ONE, TWO, THREE))
    assert first > second == third > 0
    assert first + second + third == pytest.approx(score(heard()).artist(ONE).liked)


def test_a_song_never_heard_is_liked_as_much_as_its_artist():
    known = score(*[heard(song=n, days_ago=n) for n in (1, 2, 3)], credits={1: [ONE], 2: [ONE], 3: [ONE], 4: [ONE], 5: [TWO]})
    assert known.song(1) > known.song(4) > known.song(5) == 0


def skips(*pairs):
    return [heard(song=song, days_ago=day, start='came_with', end='skipped', listened_ms=2000) for song, day in pairs]


@pytest.mark.parametrize('against, plays', [
    (False, skips((1, 0), (2, 0), (3, 0))),                             # one evening
    (False, skips(*[(1 + n % 2, n) for n in range(20)])),               # two songs
    (True, skips((1, 0), (2, 1), (3, 1)))])
def test_it_takes_three_songs_on_two_days_to_count_against_an_artist(against, plays):
    credits = {n: [ONE] for n in (1, 2, 3, 4)}
    known = score(*plays, credits=credits)
    assert (known.artist(ONE).score < 0) is against
    assert (known.song(4) < 0) is against
    assert known.song(1) < 0, 'the song itself at once'
    # Playing music by them still counts for them.
    assert score(*plays, *[heard(song=4, days_ago=n) for n in range(9)], credits=credits).artist(ONE).score > 0


def test_the_facts_behind_an_artist():
    known = score(heard(song=1), heard(song=1, days_ago=3, end='played'), heard(song=2, end='skipped', listened_ms=3000),
                  heard(song=2, end='left', listened_ms=3000), credits={1: [ONE, TWO], 2: [ONE], 3: [ONE]}, opinions={3: FAVORITE, 2: LESS})
    artist = known.artist(ONE)
    assert (artist.plays, artist.favorites) == (2, 1)
    assert (known.artist(TWO).plays, known.artist(TWO).favorites) == (2, 0)


# --------------------------------------------------------------------- opinions


def test_an_opinion_moves_a_song_and_a_favorite_its_artist_too():
    credits = {1: [ONE], 2: [ONE], 3: [TWO], 4: [TWO]}
    known = score(credits=credits, opinions={1: FAVORITE, 3: LESS})
    assert known.song(1) > known.song(2) > 0 == known.song(4) > known.song(3)
    assert known.artist(TWO).score == 0, 'one song is not everything by them'
    both = score(*[heard(days_ago=n) for n in range(30)], credits=credits, opinions={1: FAVORITE})
    assert known.song(1) < both.song(1) <= 1


# ------------------------------------------------------------- from the history


def test_it_reads_the_history_as_the_rest_of_the_app_does(home_library):
    f = home_library
    ids = f['ids']
    record(f, ids[0], days_ago=1, listened=180000)                              # finished
    record(f, ids[1], days_ago=1, listened=5000, intent='context')              # skipped
    record(f, ids[2], days_ago=1, intent='direct', start_reason='auto')         # queued
    record(f, ids[3], days_ago=200)                                             # long ago
    f['session'].execute(text("INSERT INTO track_feedback VALUES(:t,'favorite',1)"), dict(t=ids[9]))
    f['session'].commit()
    with open_reader(f['paths']) as (conn, _):
        known = read_taste(conn, TODAY)
    alone = {i: taste([p], {i: [1]}, {}, TODAY).song(i) for i, p in (
        (ids[0], Heard(ids[0], TODAY-timedelta(days=1), 'picked', 'finished', 180000)),
        (ids[1], Heard(ids[1], TODAY-timedelta(days=1), 'came_with', 'skipped', 5000)),
        (ids[2], Heard(ids[2], TODAY-timedelta(days=1), 'queued', 'played', 40000)))}
    assert alone[ids[0]] > alone[ids[2]] > 0 > alone[ids[1]]
    assert known.songs.keys() == {ids[0], ids[1], ids[2]}
    assert known.song(ids[0]) > known.song(ids[2]) > known.song(ids[8]) > known.song(ids[1])
    artist, = known.artists
    assert (known.artist(artist).plays, known.artist(artist).favorites) == (2, 1)
    assert known.opinions == {ids[9]: 'favorite'} and known.song(ids[9]) > known.song(ids[8])


def test_without_history_only_what_was_said_counts(home_library):
    f = home_library
    f['session'].execute(text("INSERT INTO track_feedback VALUES(:t,'less',1)"), dict(t=f['ids'][0]))
    f['session'].commit()
    for history in (True, False):
        with open_reader(f['paths'], history=history) as (conn, _):
            known = read_taste(conn, date.today())
        assert known.song(f['ids'][0]) < 0 == known.song(f['ids'][1])
