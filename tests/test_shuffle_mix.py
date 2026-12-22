"""The order a shuffle puts songs in.

What a listener hears is a matter of odds, so most of this counts over many
seeds and compares with a plain random order. The seeds are fixed, so a run
counts the same thing every time. ``test_queue_rules.py`` covers what the queue
does with the result.
"""
from __future__ import annotations

from collections import Counter
from random import Random
from statistics import mean
from time import perf_counter

import pytest

from app.library.recording_match import recording_of
from app.queue.order import Pull, Traits, mix
from tests.speed import SLOWER_MACHINE

SEEDS = range(400)


def playlist(*sizes, albums=None):
    """Songs 0, 1, 2 … by artists 0, 1, 2 …, with as many each as *sizes* says."""
    artists = [artist for artist, size in enumerate(sizes) for _ in range(size)]
    return [Traits(song, frozenset([artist]), frozenset() if albums is None else frozenset([albums(song)]))
            for song, artist in enumerate(artists)]


def mixes(songs, before=()):
    return [list(mix(songs, Random(seed), lambda song: song, before)) for seed in SEEDS]


def plain(songs):
    """What a shuffle was before it knew who the songs are by."""
    orders = []
    for seed in SEEDS:
        order = list(songs)
        Random(seed).shuffle(order)
        orders.append(order)
    return orders


def close(orders, trait, within=1):
    """How often two songs sharing a *trait* are that close, on average."""
    return mean(sum(not getattr(a, trait).isdisjoint(getattr(b, trait))
                    for gap in range(1, within + 1) for a, b in zip(order, order[gap:]))
                for order in orders)


def longest_run(order):
    longest = run = 1
    for a, b in zip(order, order[1:]):
        run = run + 1 if a.artists & b.artists else 1
        longest = max(longest, run)
    return longest


# ------------------------------------------------------------- nothing lost


@pytest.mark.parametrize("sizes", [(), (1,), (2,), (1, 1), (9,), (1, 6), (3, 3, 3), (20, *[1] * 30)])
def test_every_song_comes_out_once(sizes):
    songs = playlist(*sizes, albums=lambda song: song % 4)

    for order in mixes(songs):
        assert Counter(order) == Counter(songs)


def test_a_song_listed_twice_comes_out_twice():
    songs = [Traits(i) for i in (1, 1, 1, 2, 2, 3)]

    for order in mixes(songs):
        assert Counter(order) == Counter(songs)


# ------------------------------------------------------------- spread out


def test_songs_by_one_artist_are_rarely_back_to_back():
    songs = playlist(*[5] * 10)

    assert close(mixes(songs), "artists") < close(plain(songs), "artists") / 2


def test_every_credited_artist_counts():
    """A guest on one song and the lead on the next is still the same voice."""
    songs = [Traits(i, frozenset([100 + i, i % 10])) for i in range(50)]

    assert close(mixes(songs), "artists") < close(plain(songs), "artists") / 2


def test_songs_from_one_album_are_spread_out_too():
    """A soundtrack in a playlist: every song by somebody else."""
    songs = playlist(*[1] * 50, albums=lambda song: song // 5)

    assert close(mixes(songs), "albums", 3) < close(plain(songs), "albums", 3) * 0.8


def test_the_order_still_surprises():
    """Two in a row by one artist is rare, not forbidden. A rule would show."""
    songs = playlist(*[5] * 10)

    assert any(longest_run(order) > 1 for order in mixes(songs))


@pytest.mark.parametrize("size, others", [(15, 45), (20, 30), (50, 50), (70, 30)])
def test_an_artist_with_much_of_the_playlist_is_not_left_to_the_end(size, others):
    """Turning songs down must not mean playing them all in a row afterwards."""
    songs = playlist(size, *[1] * others)
    orders = mixes(songs)

    fifth = len(songs) // 5
    at_the_end = mean(sum(0 in s.artists for s in order[-fifth:]) / fifth for order in orders)
    assert at_the_end < size / len(songs) + 0.12
    assert close(orders, "artists") < close(plain(songs), "artists")
    assert mean(map(longest_run, orders)) < mean(map(longest_run, plain(songs))) * 1.05


@pytest.mark.parametrize("sizes, at_most", [((20, *[1] * 30), 0.70), ((50, *[1] * 50), 0.80), ((15, 15), 0.65)],
                         ids=["40% of it", "half of it", "two artists"])
def test_an_artist_with_too_many_songs_for_two_in_between_still_gets_one(sizes, at_most):
    """Asking for more than the list can hold would only blunt the rule."""
    songs = playlist(*sizes)

    assert close(mixes(songs), "artists") < close(plain(songs), "artists") * at_most


# ------------------------------------------------------------------- fair


@pytest.mark.parametrize("songs", [
    [Traits(i) for i in range(5)],
    playlist(5),
    playlist(5, albums=lambda song: 0),
], ids=["nothing known", "one artist", "one album"])
def test_songs_with_nothing_to_tell_them_apart_get_an_even_chance(songs):
    count = Counter()
    for seed in range(4000):
        for place, song in enumerate(mix(songs, Random(seed), lambda song: song)):
            count[song.song, place] += 1

    assert len(count) == 25
    assert all(640 < times < 960 for times in count.values()), "800 is even"


def test_one_seed_always_gives_one_order():
    songs = playlist(*[5] * 10)

    assert list(mix(songs, Random(7), lambda s: s)) == list(mix(songs, Random(7), lambda s: s))


# --------------------------------------------------- what was just played


def test_the_songs_just_played_count():
    songs = playlist(10, 10, 10)
    just_played = [Traits(90, frozenset([0])), Traits(91, frozenset([5]))]
    opens_with_artist_0 = mean(0 in order[0].artists for order in mixes(songs, just_played))

    assert opens_with_artist_0 < 0.22, "0 was heard two songs ago, and a third would be chance"


def test_only_the_latest_of_them_do():
    songs = playlist(10, 10, 10)
    just_played = [Traits(90, frozenset([0])), Traits(91, frozenset([5])), Traits(92, frozenset([6]))]
    opens_with_artist_0 = mean(0 in order[0].artists for order in mixes(songs, just_played))

    assert 0.26 < opens_with_artist_0 < 0.41, "a third is chance"


# -------------------------------------------------------- the same song again


def test_a_song_just_played_waits_when_it_comes_round_again():
    songs = [Traits(i) for i in range(20)]

    for order in mixes(songs, before=songs[-5:]):
        for ago, song in enumerate(reversed(songs[-5:])):
            assert order.index(song) + ago >= 5


@pytest.mark.parametrize("count", range(2, 8))
def test_a_short_list_does_not_open_with_the_song_that_ended_it(count):
    songs = [Traits(i) for i in range(count)]

    assert all(order[0] != songs[-1] for order in mixes(songs, before=songs))


def test_a_short_list_is_still_mixed_when_it_comes_round_again():
    """Keeping every song five away from itself would leave nothing to choose."""
    songs = [Traits(i) for i in range(6)]

    assert len({tuple(order) for order in mixes(songs, before=songs)}) > 100


def test_two_releases_of_one_recording_are_kept_apart():
    """The single and the album version, which the library holds as two tracks."""
    single = Traits(1, recording=recording_of("Sorry (feat. ISÁK)", "Alan Walker, ISÁK", 201))
    on_album = Traits(2, recording=recording_of("Sorry", "Alan Walker", 200))
    songs = [single, on_album, *(Traits(i) for i in range(3, 41))]

    for order in mixes(songs):
        first, second = sorted(map(order.index, (single, on_album)))
        assert second - first > 5 or second == 39, "nothing else is left for the last place"


def test_a_remix_is_a_song_of_its_own():
    song = Traits(1, recording=recording_of("Barcelona", "Ed Sheeran", 206))
    remix = Traits(2, recording=recording_of("Barcelona (The Unborn Remix)", "Ed Sheeran", 207))
    songs = [song, remix, *(Traits(i) for i in range(3, 21))]

    assert any(abs(order.index(song) - order.index(remix)) == 1 for order in mixes(songs))


def test_a_list_that_leaves_no_choice_comes_out_all_the_same():
    songs = [Traits(1)] * 6

    assert all(order == songs for order in mixes(songs, before=songs))


def test_with_no_way_round_a_repeat_it_is_the_one_heard_longest_ago():
    songs = [Traits(1), Traits(1), Traits(2), Traits(2), Traits(1), Traits(2)]

    assert all(order[0].song == 1 for order in mixes(songs, before=[Traits(1), Traits(2)]))


# ------------------------------------------------------ leaning toward some


def leaning(songs, pull):
    """Mixes in which ``pull(number)`` says how much each song is liked."""
    return [list(mix(songs, Random(seed), lambda song: song, pull=lambda song: pull(song.song)))
            for seed in SEEDS]


def test_with_nothing_to_lean_on_every_order_is_the_one_it_was():
    """Off means off: one seed gives what it gave before there was any leaning."""
    songs = [Traits(i, frozenset([i % 4]), frozenset([i % 3])) for i in range(12)]

    assert [s.song for s in mix(songs, Random(7), lambda song: song)] == [5, 2, 6, 0, 1, 4, 10, 9, 3, 8, 7, 11]


@pytest.mark.parametrize("songs", [
    [], playlist(1), playlist(1, 6), playlist(20, *[1] * 80), [Traits(i) for i in (1, 1, 1, 2, 2, 3)],
], ids=["none", "one", "seven", "a hundred", "some twice"])
def test_leaning_leaves_no_song_out(songs):
    for order in leaning(songs, lambda i: Pull(0.05 + i % 7, i % 3 == 0)):
        assert Counter(order) == Counter(songs)


def test_a_song_comes_first_as_often_as_it_is_liked():
    songs = [Traits(i) for i in range(20)]
    first = Counter()
    for seed in range(4000):
        first[next(mix(songs, Random(seed), lambda s: s, pull=lambda s: Pull(3.0 if s.song < 10 else 1.0))).song < 10] += 1

    assert 0.72 < first[True] / 4000 < 0.78, "three to one"


def test_songs_that_are_liked_alike_get_an_even_chance():
    count = Counter()
    for seed in range(4000):
        for place, song in enumerate(mix([Traits(i) for i in range(5)], Random(seed), lambda s: s,
                                         pull=lambda s: Pull(0.35, True))):
            count[song.song, place] += 1

    assert all(640 < times < 960 for times in count.values()), "800 is even"


def test_there_is_always_something_new_among_the_first_fifty():
    """However much the rest is liked. After that, new songs come up by their weight alone."""
    songs = [Traits(i) for i in range(240)]
    orders = leaning(songs, lambda i: Pull(0.5, True) if i < 40 else Pull(5.0))

    def share(first, last):
        return mean(sum(s.song < 40 for s in order[first:last]) / (last - first) for order in orders)
    assert 0.14 < share(0, 50) < 0.20, "15% and the few that come up anyway"
    assert share(50, 100) < 0.06


def test_an_artist_who_is_liked_does_not_play_in_one_run():
    """Leaning brings songs forward, and they are spread out all the same."""
    songs = playlist(15, *[1] * 45)

    def weight(song):
        return 7.0 if song < 15 else 1.0
    leaned = leaning(songs, lambda i: Pull(weight(i)))
    only_leaned = [sorted(songs, key=lambda s, rng=Random(seed): rng.expovariate(weight(s.song))) for seed in SEEDS]

    assert mean(sum(0 in s.artists for s in order[:15]) for order in leaned) > 6, "of the 3.75 that are even"
    # They have about half of the first places, and this is what is asked for half of a list.
    assert close(leaned, "artists") < close(only_leaned, "artists") * 0.80
    assert mean(map(longest_run, leaned)) < mean(map(longest_run, only_leaned)) * 0.80


# ------------------------------------------------------------------ quick


@pytest.mark.speed
@pytest.mark.parametrize("songs", [
    playlist(*[7] * 1429, albums=lambda song: song // 12),
    playlist(5000, *[1] * 5000),
], ids=["a library", "half by one artist"])
@pytest.mark.parametrize("pull", [None, lambda song: Pull(1 + song.song % 5, song.song % 4 == 0)],
                         ids=["alike", "leaning"])
def test_ten_thousand_songs_are_mixed_while_a_finger_is_still_on_the_button(songs, pull):
    times = []
    for seed in range(3):
        start = perf_counter()
        list(mix(songs, Random(seed), lambda song: song, pull=pull))
        times.append(perf_counter() - start)

    assert min(times) < 0.1 * SLOWER_MACHINE


@pytest.mark.speed
def test_a_list_that_is_all_one_song_does_not_hang():
    start = perf_counter()
    list(mix([Traits(1)] * 10_000, Random(0), lambda song: song))

    assert perf_counter() - start < 1.0 * SLOWER_MACHINE
