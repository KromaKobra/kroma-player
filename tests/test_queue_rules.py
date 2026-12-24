"""The rules of the queue, once it knows what a collection is.

``test_queue_policy.py`` covers what a listener has always been promised: jumps
keep what they pass over, barely heard tracks come back. This file covers what
sits underneath — up next, the rest of the collection, passes, and the two
switches — first as one example per rule, then as random actions checked after
every step against a plain list worked out here. ``test_shuffle_mix.py`` covers
the order a shuffle comes up with.

The tests name these rules by number:

1. Next takes from Up next, then the rest, then a new pass if repeat is on,
   then similar songs. If none of those has a song, playback stops.
2. Only a song taken from the rest moves the resume point. Songs from Up next
   and songs brought back by Previous do not.
3. A new pass starts from the collection's own order, not from the last mix or
   from dragged rows. A mixed pass must not open with the song that just
   played.
4. Previous un-hears a song only if its history entry has the current pass
   number. Anything older plays as a one-off.
5. Starting a collection keeps Up next. Songs still waiting in a hand-built
   queue move there too, unless they came with an album or repeat has already
   played them. Interrupted songs from an old album or playlist are dropped.
   The song that was playing goes to history if it was listened to.
6. A hand-built queue is a collection too. It begins when songs are added to an
   empty queue, or when a song is played with nothing else waiting and repeat
   all is off. While it plays, Add to queue adds to the end of the collection,
   and Play next adds right after the current song.
7. A dragged block takes on the part of the queue it lands in. On the line
   between two parts, it keeps the part its first row came from. A song that
   joins the rest gets a new position, after the row above it.
8. Removing a song removes it from the collection, so repeat cannot bring it
   back.
9. When nothing is loaded, row 0 is an ordinary row. This happens after a
   restart. It can be moved or removed, and the next row takes its place
   without being recorded.
"""
from __future__ import annotations

import copy
import json
from collections import Counter
from random import Random

import pytest

from app.events.event_bus import EventBus
from app.queue.entries import saved_entry
from app.queue.order import Pull, Traits
from app.queue.queue_manager import QueueManager
from app.viewmodels.queue_view_model import QueueViewModel

SEEDS = range(12)


def songs(*ids):
    return [{"id": i} for i in ids]


def ids(mgr) -> list[int]:
    return [e["id"] for e in mgr.queue_entries()]


def uids(mgr) -> list[int]:
    return [e["uid"] for e in mgr.queue_entries()]


def heard(mgr) -> list[int]:
    return [e["id"] for e in mgr.history_entries()]


def album(count=8, *, start=None, shuffle=False, seed=0) -> QueueManager:
    """An album of tracks 1..count being played, with nothing added by hand."""
    mgr = QueueManager(rng=Random(seed))
    mgr.play_collection(songs(*range(1, count + 1)), start=start, shuffle=shuffle)
    return mgr


# ---------------------------------------------------------- adding by hand


def test_added_songs_play_before_the_rest_of_the_album():
    mgr = album(start=2)
    mgr.insert_tracks(songs(101), None)
    mgr.insert_tracks(songs(102), None)
    mgr.insert_tracks(songs(103), 1)

    assert ids(mgr) == [3, 103, 101, 102, 4, 5, 6, 7, 8]


def test_adding_reports_the_rows_it_used():
    mgr = album(start=2)

    assert mgr.insert_tracks(songs(101, 102), None) == (1, 2)
    assert mgr.insert_tracks(songs(103, 104), None) == (3, 4)
    assert mgr.insert_tracks(songs(105), 1) == (1, 1)
    assert mgr.insert_tracks([], None) is None


def test_a_hand_built_queue_is_one_plain_list():
    """Rule 6: with no album to come before, added songs go to the end."""
    mgr = QueueManager()
    mgr.insert_tracks(songs(1, 2), None)
    mgr.insert_tracks(songs(3), None)
    mgr.insert_tracks(songs(4), 1)

    assert ids(mgr) == [1, 4, 2, 3]


def test_a_hand_built_queue_repeats_in_the_order_it_was_built():
    mgr = QueueManager()
    mgr.insert_tracks(songs(1, 2), None)
    mgr.insert_tracks(songs(3), 1)
    mgr.insert_tracks(songs(4), None)
    mgr.set_repeat("all")
    for _ in range(4):
        mgr.advance()

    assert ids(mgr) == [1, 3, 2, 4]


def test_a_song_played_with_nothing_waiting_is_a_collection_of_one():
    mgr = QueueManager()
    mgr.play_entries(songs(1), listened=False)
    mgr.set_repeat("all")
    mgr.advance()

    assert ids(mgr) == [1]


def test_with_repeat_on_a_single_song_does_not_replace_the_album():
    mgr = album(2, start=1)
    mgr.set_repeat("all")
    mgr.play_entries(songs(9), listened=True)
    mgr.advance()

    assert ids(mgr) == [1, 2], "back to the album afterwards"


# ------------------------------------------------- what plays next, and passes


def test_next_takes_up_next_then_the_rest_then_goes_round_again():
    """Rule 1."""
    mgr = album(3, start=1)
    mgr.insert_tracks(songs(9), None)
    mgr.set_repeat("all")

    order = []
    for _ in range(6):
        order.append(mgr.current()["id"])
        mgr.advance()

    assert order == [2, 9, 3, 1, 2, 3]


def test_without_repeat_the_queue_runs_out():
    mgr = album(2)
    mgr.advance()
    mgr.advance()

    assert mgr.current() is None and len(mgr) == 0
    assert heard(mgr) == [2, 1]


def test_repeating_one_song_does_not_trap_next():
    mgr = album(3)
    mgr.set_repeat("one")
    mgr.advance()

    assert mgr.current()["id"] == 2


@pytest.mark.parametrize("seed", SEEDS)
def test_every_song_plays_once_a_pass_and_none_twice_in_a_row(seed):
    mgr = album(6, shuffle=True, seed=seed)
    mgr.set_repeat("all")

    played = []
    for _ in range(24):
        played.append(mgr.current()["id"])
        mgr.advance()

    for at in range(0, 24, 6):
        assert sorted(played[at:at + 6]) == [1, 2, 3, 4, 5, 6]
    assert all(a != b for a, b in zip(played, played[1:]))


def test_a_new_pass_ignores_how_the_last_one_was_dragged():
    """Rule 3: dragging arranges this pass, not the album."""
    mgr = album(4)
    mgr.set_repeat("all")
    mgr.move_rows([3], 1)
    assert ids(mgr) == [1, 4, 2, 3]
    for _ in range(4):
        mgr.advance()

    assert ids(mgr) == [1, 2, 3, 4]


@pytest.mark.parametrize("seed", SEEDS)
def test_a_new_shuffled_pass_goes_back_to_the_album_order_too(seed):
    mgr = album(4, seed=seed)
    mgr.set_repeat("all")
    mgr.move_rows([3], 1)
    mgr.set_shuffle(True)
    for _ in range(4):
        mgr.advance()
    here = mgr.current()["id"]
    mgr.set_shuffle(False)

    assert ids(mgr) == list(range(here, 5))


# ---------------------------------------------------------------- shuffle


@pytest.mark.parametrize("seed", SEEDS)
def test_shuffle_mixes_the_whole_album_around_the_current_song(seed):
    mgr = album(start=3, seed=seed)
    mgr.insert_tracks(songs(101, 102), None)
    mgr.set_shuffle(True)

    assert ids(mgr)[:3] == [4, 101, 102], "neither the song nor the picks moved"
    assert sorted(ids(mgr)[3:]) == [1, 2, 3, 5, 6, 7, 8], "earlier songs joined in"


def test_turning_shuffle_off_carries_on_from_the_current_song():
    mgr = album(start=0)
    mgr.set_shuffle(True)
    mgr.advance()
    here = mgr.current()["id"]
    mgr.set_shuffle(False)

    assert ids(mgr) == list(range(here, 9))


@pytest.mark.parametrize("seed", SEEDS)
def test_turning_shuffle_on_and_off_leaves_the_order_as_it_was(seed):
    """Including an order somebody dragged into place."""
    mgr = album(start=2, seed=seed)
    mgr.insert_tracks(songs(101), None)
    mgr.move_rows([4, 6], 2)
    before = ids(mgr)
    mgr.set_shuffle(True)
    mgr.set_shuffle(False)

    assert ids(mgr) == before


def test_an_interrupted_song_goes_back_to_its_album_when_shuffle_turns():
    mgr = album(start=2)
    mgr.play_entries(songs(9), listened=False)
    assert ids(mgr)[:3] == [9, 3, 4], "3 was barely heard, so it waits"
    mgr.insert_tracks(songs(101), None)
    mgr.set_shuffle(True)
    assert ids(mgr)[:2] == [9, 101]
    assert 3 in ids(mgr)[2:]
    mgr.set_shuffle(False)

    assert ids(mgr) == [9, 101, 3, 4, 5, 6, 7, 8]


def test_songs_from_up_next_do_not_move_the_place_in_the_album():
    """Rule 2, for a song of the album picked to play early."""
    mgr = album(start=2)
    mgr.loaded = True
    mgr.insert_tracks(songs(101), None)
    mgr.set_shuffle(True)
    mgr.move_rows([ids(mgr).index(8)], 1)
    assert ids(mgr)[:3] == [3, 8, 101]
    mgr.advance()
    mgr.advance()
    mgr.set_shuffle(False)

    assert ids(mgr) == [101, 4, 5, 6, 7], "carrying on after 3, not after 8"


def test_shuffle_on_an_empty_queue_is_remembered():
    mgr = QueueManager(rng=Random(1))
    assert not mgr.set_shuffle(True).queue_reset
    assert mgr.shuffle


def test_an_unknown_repeat_mode_is_refused():
    mgr = QueueManager()
    with pytest.raises(ValueError):
        mgr.set_repeat("some")
    assert mgr.repeat == "off"


# ------------------------------------------------- what the mix goes by


def library(artist=None, album=None, asked=None):
    """What the library says about tracks, noting each time it is asked."""
    def read(track_ids):
        if asked is not None:
            asked.append(set(track_ids))
        return {i: Traits(i, frozenset([artist(i)] if artist else []),
                          frozenset([album(i)] if album else [])) for i in track_ids}
    return read


def test_tags_are_read_once_for_each_collection_and_only_to_mix_it():
    asked = []
    mgr = QueueManager(rng=Random(0), read_traits=library(asked=asked))
    mgr.play_collection(songs(*range(1, 9)))
    mgr.set_repeat("all")
    assert asked == [], "nothing has been mixed"

    for on in (True, False, True):
        mgr.set_shuffle(on)
    for _ in range(20):
        mgr.advance()
    assert asked == [set(range(1, 9))]

    mgr.insert_tracks(songs(50), None)
    mgr.set_shuffle(False)
    mgr.set_shuffle(True)
    assert asked[1:] == [{50}], "only the one it had not heard of"

    mgr.play_collection(songs(1, 2, 3), shuffle=True)
    assert asked[2:] and set.union(*asked[2:]) >= {1, 2, 3}, "tags may have changed since"


@pytest.mark.parametrize("listened", [True, False])
def test_pressing_shuffle_again_starts_with_another_song(listened):
    """Not even one of five seconds, which history knows nothing about."""
    for seed in range(100):
        mgr = album(4, shuffle=True, seed=seed)
        playing = mgr.current()["id"]
        mgr.play_collection(songs(1, 2, 3, 4), shuffle=True, listened=listened)

        assert mgr.current()["id"] != playing


def test_a_shuffle_leans_toward_what_is_liked_when_it_is_told_what_that_is():
    """Asked every time, because what was just heard is part of it."""
    asked, favorite = [], {1: Pull(1e9)}

    def leaning():
        asked.append(dict(favorite))
        return lambda track_id: favorite.get(track_id, Pull())
    mgr = QueueManager(rng=Random(0))
    mgr.leaning = leaning
    mgr.play_collection(songs(*range(1, 21)), start=4, shuffle=False)
    assert asked == [], "nothing has been mixed"

    mgr.set_shuffle(True)
    assert ids(mgr)[:2] == [5, 1]
    mgr.set_shuffle(False)
    favorite.clear()
    favorite[9] = Pull(1e9)
    mgr.set_shuffle(True)
    assert ids(mgr)[:2] == [5, 9]
    assert sorted(ids(mgr)) == list(range(1, 21))

    mgr.play_collection(songs(*range(1, 21)), shuffle=True)
    assert ids(mgr)[0] == 9, "what it opens with is drawn the same way"
    mgr.set_repeat("all")
    for _ in range(20):
        mgr.advance()
    assert 9 in ids(mgr)[:2], "and so is the next pass, which does not open with what was just heard"


def test_a_shuffle_with_nothing_to_lean_on_is_the_one_it_was():
    for leaning in (None, lambda: None):
        mgr = QueueManager(rng=Random(7), read_traits=library(artist=lambda i: i % 4))
        if leaning:
            mgr.leaning = leaning
        mgr.play_collection(songs(*range(1, 13)), shuffle=True)

        assert ids(mgr) == [6, 4, 1, 2, 8, 11, 10, 7, 12, 5, 3, 9]


def test_the_mix_follows_on_from_the_last_song_added_by_hand():
    """That is what will be playing when the album's turn comes."""
    same = 0
    for seed in range(400):
        mgr = QueueManager(rng=Random(seed), read_traits=library(artist=lambda i: i % 2))
        mgr.play_collection(songs(*range(2, 22)), start=0)
        mgr.insert_tracks(songs(51, 53), None)
        mgr.set_shuffle(True)
        same += ids(mgr)[3] % 2

    assert same / 400 < 0.35, "half of them would be chance"


def test_a_new_pass_follows_on_from_the_end_of_the_last_one():
    same = 0
    for seed in range(400):
        mgr = QueueManager(rng=Random(seed), read_traits=library(artist=lambda i: i % 2))
        mgr.play_collection(songs(*range(20)), shuffle=True)
        mgr.set_repeat("all")
        for _ in range(19):
            mgr.advance()
        last = mgr.current()["id"]
        mgr.advance()
        same += mgr.current()["id"] % 2 == last % 2

    assert same / 400 < 0.4, "half of them would be chance"


@pytest.mark.parametrize("kind", ["artist", "album"])
def test_what_every_song_shares_does_not_push_the_others_forward(kind):
    """Playing an artist, all but the one song dragged in are by them."""
    places = []
    for seed in range(1500):
        read = library(**{kind: lambda i: 100 if i == 99 else 7})
        mgr = QueueManager(rng=Random(seed), read_traits=read)
        mgr.play_collection([{"id": i, "sourceType": kind, "sourceId": 7} for i in range(1, 32)], start=0)
        mgr.insert_tracks(songs(99), None)
        mgr.move_rows([1], 5)
        assert mgr.part_sizes() == (0, 31, 0), "it did not join them"
        mgr.set_shuffle(True)
        places.append(ids(mgr).index(99))

    assert 15.3 < sum(places) / len(places) < 16.7, "16 is the middle"


def test_a_queue_built_by_hand_is_spread_out_wherever_its_first_song_is_from():
    together = 0
    for seed in range(200):
        mgr = QueueManager(rng=Random(seed), read_traits=library(artist=lambda i: i // 5))
        mgr.insert_tracks([{"id": 0, "via": "queued", "sourceType": "artist", "sourceId": 0}], None)
        mgr.insert_tracks(songs(*range(1, 50)), None)
        assert mgr.source == ("artist", 0)
        mgr.set_shuffle(True)
        order = ids(mgr)
        together += sum(a // 5 == b // 5 for a, b in zip(order, order[1:]))

    assert together / 200 < 2, "4 would be chance"


# ---------------------------------------------------------------- previous


def test_previous_lets_a_song_of_this_pass_play_again():
    """Rule 4: rewound, so not heard, so shuffle must still include it."""
    mgr = album(3)
    mgr.advance()
    mgr.previous()
    mgr.play_at([1], listened=False)
    mgr.set_shuffle(True)

    assert sorted(ids(mgr)) == [1, 2, 3]


def test_previous_into_an_earlier_pass_is_a_one_off():
    mgr = album(2)
    mgr.set_repeat("all")
    mgr.advance()
    mgr.advance()
    mgr.previous()
    assert ids(mgr) == [2, 1, 2]
    mgr.advance()

    assert ids(mgr) == [1, 2], "this pass still has both of its own"


# ------------------------------------------------------ starting a collection


def test_starting_an_album_keeps_up_next_and_drops_the_old_album():
    """Rule 5."""
    mgr = album(start=2)
    mgr.insert_tracks(songs(101, 102), None)
    mgr.play_collection(songs(21, 22, 23), listened=True)

    assert ids(mgr) == [21, 101, 102, 22, 23]
    assert heard(mgr) == [3], "so Previous can return to it"


def test_a_barely_heard_song_goes_with_its_album():
    mgr = album(start=2)
    mgr.play_collection(songs(21, 22), listened=False)

    assert ids(mgr) == [21, 22]
    assert heard(mgr) == []


def test_starting_an_album_keeps_a_queue_built_by_hand():
    """Every song in one was asked for by name, so none of them is thrown away."""
    mgr = QueueManager()
    mgr.insert_tracks(songs(1, 2, 3), None)
    mgr.play_collection(songs(21, 22), listened=True)

    assert ids(mgr) == [21, 2, 3, 22]


def test_a_plain_queue_that_came_from_an_album_goes_with_it():
    mgr = QueueManager()
    mgr.set_queue([{"id": i, "via": "context"} for i in (1, 2, 3)])
    mgr.insert_tracks([{"id": 9, "via": "queued"}], None)
    mgr.play_collection(songs(21, 22), listened=True)

    assert ids(mgr) == [21, 9, 22]


def test_a_hand_built_queue_on_its_second_time_round_has_been_heard():
    mgr = QueueManager()
    mgr.insert_tracks([{"id": i, "via": "queued"} for i in (1, 2)], None)
    mgr.set_repeat("all")
    mgr.advance()
    mgr.advance()
    mgr.play_collection(songs(21, 22), listened=True)

    assert ids(mgr) == [21, 22]


@pytest.mark.parametrize("seed", SEEDS)
def test_a_shuffled_album_can_start_anywhere_and_plays_everything(seed):
    mgr = album(shuffle=True, seed=seed)
    assert sorted(ids(mgr)) == list(range(1, 9))

    chosen = album(start=4, shuffle=True, seed=seed)
    assert ids(chosen)[0] == 5
    assert sorted(ids(chosen)) == list(range(1, 9))


def test_the_second_copy_of_a_song_continues_from_the_second_copy():
    mgr = QueueManager()
    mgr.play_collection(songs(1, 2, 1, 3), start=2)
    mgr.set_shuffle(True)
    mgr.set_shuffle(False)

    assert ids(mgr) == [1, 3]


# ----------------------------------------------------- dragging and removing


def test_a_dragged_song_takes_on_the_part_it_lands_in():
    """Rule 7."""
    mgr = album(5)
    mgr.loaded = True
    mgr.insert_tracks(songs(101, 102), None)       # 1 | 101 102 | 2 3 4 5
    mgr.move_rows([1], 3)                          # 1 | 102 | 2 101 3 4 5
    assert ids(mgr) == [1, 102, 2, 101, 3, 4, 5]
    mgr.move_rows([6], 1)                          # 1 | 5 102 | 2 101 3 4
    assert ids(mgr) == [1, 5, 102, 2, 101, 3, 4]

    mgr.set_shuffle(True)
    assert ids(mgr)[:3] == [1, 5, 102], "5 is a pick now"
    assert sorted(ids(mgr)[3:]) == [2, 3, 4, 101], "and 101 is shuffled with the album"
    mgr.set_shuffle(False)
    mgr.set_repeat("all")
    for _ in range(7):
        mgr.advance()

    assert ids(mgr) == [1, 2, 101, 3, 4, 5], "101 joined the album for good, after 2"


def test_a_song_dropped_on_the_line_keeps_its_part():
    mgr = album(3)
    mgr.loaded = True
    mgr.insert_tracks(songs(101, 102), None)
    mgr.move_rows([1], 2)
    mgr.insert_tracks(songs(103), None)

    assert ids(mgr) == [1, 102, 101, 103, 2, 3], "101 is still in up next"

    mgr.move_rows([5], 4)                          # 1 | 102 101 103 | 3 2
    mgr.insert_tracks(songs(104), None)
    assert ids(mgr) == [1, 102, 101, 103, 104, 3, 2], "and 3 is still in the album"


def test_clearing_up_next_leaves_the_album_as_it_was():
    mgr = album(6)
    mgr.loaded = True
    mgr.insert_tracks(songs(101, 102), None)
    mgr.play_at([5, 6], listened=False)      # 4 and 5 now, 1 was barely heard
    assert ids(mgr) == [4, 5, 1, 101, 102, 2, 3, 6]
    mgr.set_selected_multiple(set(uids(mgr)[2:4]))
    gone, _ = mgr.clear_up_next()

    assert gone == [3, 4], "only what came from outside goes"
    assert ids(mgr) == [4, 1, 2, 3, 5, 6], "the rest goes back to its place"
    assert mgr.selected_ids() == {uids(mgr)[1]}
    assert mgr.clear_up_next() == ([], [])


# ------------------------------------------------------- what the parts are


def test_a_collection_remembers_where_it_came_from():
    mgr = QueueManager()
    assert mgr.source == ("", -1)
    mgr.play_collection([{"id": i, "sourceType": "album", "sourceId": 7} for i in (1, 2, 3)])
    assert mgr.source == ("album", 7)

    mgr.loaded = True
    mgr.insert_tracks([{"id": 9, "sourceType": "search"}], None)
    mgr.move_rows([1], 3)
    assert mgr.part_sizes() == (0, 3, 0), "9 joined the album"
    assert mgr.source == ("album", 7), "which is still the same album"
    assert reopened(mgr).source == ("album", 7)


@pytest.mark.parametrize("entries, source", [
    ([{"id": 1, "sourceType": "library"}] * 2, ("library", -1)),
    ([{"id": 1, "sourceType": "album", "sourceId": 7.0}], ("album", 7)),
    ([{"id": 1, "sourceType": "album", "sourceId": 7},
      {"id": 1, "sourceType": "album", "sourceId": 8}], ("mixed", -1)),
    ([{"id": 1, "sourceType": "nonsense", "sourceId": 7}], ("", -1)),
    ([{"id": 1, "sourceType": "album"}], ("", -1)),
    (songs(1, 2), ("", -1)),
])
def test_what_a_collection_is_said_to_come_from(entries, source):
    mgr = QueueManager()
    mgr.play_collection(entries)

    assert mgr.source == source


@pytest.mark.parametrize("kept", ["missing", None, "x", ["album"], ["album", True], [7, 7]])
def test_a_snapshot_without_a_usable_source_works_it_out(kept):
    mgr = QueueManager()
    mgr.play_collection([{"id": 1, "sourceType": "artist", "sourceId": 4}])
    saved = mgr.snapshot()
    saved["source"] = kept
    if kept == "missing":
        del saved["source"]
    back = QueueManager()
    back.restore(saved, [])

    assert back.source == ("artist", 4)


def test_a_removed_song_does_not_come_back_with_repeat():
    """Rule 8."""
    mgr = album(4)
    mgr.set_repeat("all")
    assert mgr.remove_rows([2, 1]) == [1, 2]
    mgr.advance()
    mgr.advance()

    assert ids(mgr) == [1, 4]


def test_the_playing_row_is_neither_removed_nor_moved():
    mgr = album(4)
    mgr.loaded = True

    assert mgr.remove_at(0) is None
    assert mgr.remove_rows([0, 2]) == [2]
    assert mgr.move_rows([0], 2) == []
    mgr.move_rows([2], 0)
    assert ids(mgr) == [1, 4, 2], "and nothing lands on top of it"


def test_with_nothing_loaded_the_first_row_is_like_any_other():
    """Rule 9: after a restart, or once playback has stopped."""
    mgr = album(4)
    mgr.move_rows([0], 2)
    assert ids(mgr) == [2, 3, 1, 4]
    mgr.remove_rows([0])
    assert ids(mgr) == [3, 1, 4]
    assert heard(mgr) == [], "leaving that way is not a play"


def test_a_deleted_track_leaves_every_part_of_the_queue():
    mgr = QueueManager()
    mgr.play_collection(songs(1, 2, 3, 2))
    mgr.insert_tracks(songs(2), None)
    mgr.set_repeat("all")
    mgr.loaded = True
    mgr.advance()                                  # 1 is behind us, 2 is playing

    assert mgr.remove_tracks([1]) == [], "not in sight, but in the album"
    assert mgr.remove_tracks([2]) == [0, 1, 3]
    assert not mgr.loaded, "whatever is first now is not what the player has open"
    assert ids(mgr) == [3]
    mgr.advance()
    assert ids(mgr) == [3]


def test_deleting_the_last_song_waiting_goes_round_again_if_repeat_is_on():
    mgr = album(3, start=2)
    mgr.set_repeat("all")
    mgr.loaded = True

    assert mgr.remove_tracks([3]) == [0]
    assert ids(mgr) == [1, 2]
    assert not mgr.loaded
    assert heard(mgr) == [], "deleted, which is not a play"


def test_there_is_a_next_song_until_the_end_and_always_with_repeat():
    mgr = album(2)
    assert mgr.has_next()
    mgr.advance()
    assert not mgr.has_next()
    mgr.set_repeat("one")
    assert mgr.has_next()
    assert not QueueManager().has_next()


def test_a_song_picked_by_name_is_not_picked_again_by_repeat():
    mgr = QueueManager()
    mgr.play_collection([{"id": 1, "via": "direct"}, {"id": 2, "via": "context"}])
    mgr.set_repeat("all")
    mgr.advance()
    mgr.advance()

    assert [e["via"] for e in mgr.queue_entries()] == ["context", "context"]


def test_a_heard_song_leaves_even_when_history_already_ends_with_it():
    """It used to come back at queue[1], heard, because history had no row for it."""
    mgr = QueueManager()
    mgr.set_queue(songs(7, 7, 8, 9))
    mgr.advance()
    mutation = mgr.play_at([1], listened=True)

    assert ids(mgr) == [8, 9]
    assert heard(mgr) == [7]
    assert mutation.queue_removed_index == 0 and not mutation.history_inserted


# ---------------------------------------------------------- at random, at length


def check(mgr: QueueManager) -> None:
    """What must hold whatever has just happened."""
    shown = mgr.queue_entries()
    ours = [e["position"] for e in shown if mgr._is_ours(e)]

    assert (mgr.current() is None) == (len(shown) == 0)
    assert len(set(ours)) == len(ours), "one song of the album is in the queue twice"
    assert all(mgr._is_ours(e) for e in mgr._rest)
    assert not mgr._heard & set(ours), "finished, and still to come"
    assert all(mgr._songs[e["position"]] is e for e in shown if mgr._is_ours(e))
    assert mgr.has_next() == (len(shown) > 1 or bool(shown and mgr.repeat != "off" and mgr._order))
    assert sorted(mgr._order) == sorted(mgr._unshuffled) == sorted(mgr._songs)
    assert not mgr._similar or (mgr.repeat == "off" and mgr.autoplay and not mgr.plays_similar)
    assert len(shown) - (len(shown) > 0) == sum(mgr.part_sizes())
    wanted = mgr.similar_wanted()
    assert wanted is None or len(shown) <= 3
    assert wanted is None or set(ids(mgr)) | {e["id"] for e in mgr._songs.values()} <= wanted.without
    assert 0 <= mgr._resume <= len(mgr._unshuffled)
    assert mgr._heard <= set(mgr._songs)

    everywhere = uids(mgr) + [e["uid"] for e in mgr.history_entries()]
    assert len(set(everywhere)) == len(everywhere), "two rows answer to one uid"
    assert mgr.selected_ids() <= set(uids(mgr)), "a row that is gone is still selected"


def replay(before: list[int], mgr: QueueManager, mutation) -> list[int]:
    """What a view that believes *mutation* now shows, by uid."""
    if mutation.queue_reset:
        return uids(mgr)
    mirror = list(before)
    if mutation.queue_removed_index is not None:
        mirror.pop(mutation.queue_removed_index)
    for src, dst in mutation.queue_moved or []:
        mirror.insert(dst, mirror.pop(src))
    if mutation.queue_inserted_index is not None:
        mirror.insert(mutation.queue_inserted_index, uids(mgr)[mutation.queue_inserted_index])
    return mirror


def act(mgr: QueueManager, rng: Random) -> str:
    """Do one thing at random, and compare it with a plain list doing the same."""
    was, was_ids, past = uids(mgr), ids(mgr), heard(mgr)
    listened = rng.random() < 0.6
    some = [{"id": rng.randrange(1, 15), "via": rng.choice(["direct", "queued", "context"])}
            for _ in range(rng.randrange(1, 5))]
    rows = sorted(rng.sample(range(len(was)), rng.randint(1, len(was)))) if was else []
    named = [was[r] for r in rows]
    others = [u for u in was if u not in named]
    first = 1 if mgr.loaded and was else 0
    similar = [e["uid"] for e in mgr._similar]
    choices = ["add", "next", "advance", "advance", "advance", "play", "entries",
               "previous", "remove", "drag", "drag", "shuffle", "repeat", "delete",
               "select", "load", "collection", "clear", "similar", "similar", "autoplay"]
    what = rng.choice(choices)

    if what in ("add", "next"):
        where = mgr.insert_tracks(some, 1 if what == "next" else None)
        got = uids(mgr)
        assert ids(mgr)[where[0]:where[1] + 1] == [s["id"] for s in some]
        assert got[:where[0]] + got[where[1] + 1:] == was
        if what == "next" and was:
            assert where[0] == 1

    elif what == "advance":
        order = [mgr._songs[p]["id"] for p in mgr._order]
        mutation = mgr.advance()
        assert replay(was, mgr, mutation) == uids(mgr)
        if len(was) != 1:
            assert uids(mgr) == was[1:]
            if similar and similar == was[1:]:
                assert mgr.plays_similar and mgr._hand_built is False
        elif mgr.repeat == "off" or not order:
            assert uids(mgr) == []
        elif mgr.shuffle:
            assert Counter(ids(mgr)) == Counter(order)
            assert ids(mgr)[0] != was_ids[0] or set(order) == {was_ids[0]}
        else:
            assert ids(mgr) == order
        if was:
            assert heard(mgr)[0] == was_ids[0]

    elif what == "play" and was:
        mutation = mgr.play_at(rows, listened)
        assert replay(was, mgr, mutation) == uids(mgr)
        leaves = listened and rows[0] != 0
        assert uids(mgr) == named + (others[1:] if leaves else others)

    elif what == "entries":
        assert replay(was, mgr, mgr.play_entries(some, listened)) == uids(mgr)
        assert ids(mgr)[:len(some)] == [s["id"] for s in some]
        assert uids(mgr)[len(some):] == (was[1:] if listened else was)

    elif what == "previous":
        assert replay(was, mgr, mgr.previous()) == uids(mgr)
        assert uids(mgr)[1 if past else 0:] == was
        assert ids(mgr)[:1] == (past[:1] or was_ids[:1])
        assert heard(mgr) == past[1:]

    elif what == "remove" and was:
        gone = mgr.remove_rows(rows)
        assert gone == [r for r in rows if r >= first]
        assert uids(mgr) == [u for i, u in enumerate(was) if i not in gone]
        assert heard(mgr) == past, "taken out by hand is not a play"

    elif what == "drag" and was:
        block = [r for r in rows if r >= first]
        lifted = [u for i, u in enumerate(was) if i not in block]
        to = rng.randint(first, len(lifted)) if len(lifted) >= first else first
        mirror = list(was)
        before = mgr.snapshot()
        promised = mgr.parts_after_move(rows, to)
        assert mgr.snapshot() == before, "asking is not moving"
        for src, dst in mgr.move_rows(rows, to):
            mirror.insert(dst, mirror.pop(src))
        assert uids(mgr) == lifted[:to] + [was[r] for r in block] + lifted[to:]
        assert mirror == uids(mgr)
        assert mgr.part_sizes() == promised, "it landed in another part"

    elif what == "clear":
        ours = [e["uid"] for e in mgr._up_next if mgr._is_ours(e)]
        rest = [e["uid"] for e in mgr._rest]
        album_was = list(mgr._order)
        gone, steps = mgr.clear_up_next()
        mirror = [u for i, u in enumerate(was) if i not in gone]
        for src, dst in steps:
            mirror.insert(dst, mirror.pop(src))
        got = uids(mgr)
        assert got == mirror and got[:1] == was[:1]
        assert mgr.part_sizes()[0] == 0
        assert [u for u in got[1:] if u not in ours] == rest + similar, "the album was reordered"
        assert set(ours) <= set(got) and mgr._order == album_was, "the album lost a song"

    elif what == "shuffle":
        picks = [e["uid"] for e in mgr._up_next if not mgr._is_waiting(e)]
        waiting = [e["uid"] for e in mgr._up_next if mgr._is_waiting(e)]
        rest = [e["uid"] for e in mgr._rest]
        mgr.set_shuffle(not mgr.shuffle)
        check(mgr)
        assert uids(mgr)[:1 + len(picks)] == was[:1] + picks
        if mgr.shuffle and rng.random() < 0.5:
            mgr.set_shuffle(False)
            assert uids(mgr) == was[:1] + picks + waiting + rest + similar
        assert uids(mgr)[len(mgr) - len(similar):] == similar

    elif what in ("repeat", "autoplay"):
        dragged = [e["uid"] for e in mgr._similar if e.get("sourceType") != "autoplay"]
        if what == "repeat":
            gone = mgr.set_repeat(rng.choice(["off", "off", "all", "one"]))
        else:
            gone = mgr.set_autoplay(rng.random() < 0.8)
        assert uids(mgr) == [u for i, u in enumerate(was) if i not in gone]
        assert not gone or {was[i] for i in gone} == set(similar) - set(dragged)
        assert heard(mgr) == past

    elif what == "similar":
        wanted, more = mgr.similar_wanted(), rng.random() < 0.7
        answer = [rng.randrange(1, 40) for _ in range(rng.randrange(6))]
        where = mgr.add_similar(wanted, answer, more)
        fresh = set(answer) - (wanted.without if wanted else set(answer))
        assert uids(mgr)[:len(was)] == was
        assert Counter(ids(mgr)[len(was):]) == Counter(fresh)
        assert where == ((len(was), len(mgr) - 1) if fresh else None)
        assert wanted is None or mgr.goes_on == more

    elif what == "delete" and rng.random() < 0.4:
        gone = {rng.randrange(1, 15), rng.randrange(1, 15)}
        left = [t for t in was_ids if t not in gone]
        order = [mgr._songs[p]["id"] for p in mgr._order if mgr._songs[p]["id"] not in gone]
        assert mgr.remove_tracks(gone) == [i for i, t in enumerate(was_ids) if t in gone]
        if was and not left and mgr.repeat != "off" and order:
            assert Counter(ids(mgr)) == Counter(order), "round again, without them"
        else:
            assert ids(mgr) == left
        assert not gone & {e["id"] for e in mgr._songs.values()}

    elif what == "select":
        mgr.set_selected_multiple(set(named))

    elif what == "load":
        mgr.loaded = bool(was) and rng.random() < 0.7

    elif what == "collection" and rng.random() < 0.5:
        picks = [e["uid"] for e in mgr._up_next if not mgr._is_waiting(e)]
        if mgr._hand_built:
            picks = [e["uid"] for e in mgr._up_next if not mgr._is_waiting(e) or e["via"] != "context"]
            picks += [e["uid"] for e in mgr._rest if e["via"] != "context"]
        picks += [e["uid"] for e in mgr._similar if e.get("sourceType") != "autoplay"
                  and not (mgr._is_ours(e) and (not mgr._hand_built or e["via"] == "context"))]
        start = rng.choice([None, rng.randrange(len(some))])
        shuffle = rng.choice([None, True, False])
        mgr.play_collection(some, start, shuffle, listened)
        got = uids(mgr)
        kept = [u for u in got if u in was]
        assert [u for u in kept if u in picks] == picks, "up next was lost or reordered"
        assert set(kept) <= {*picks, *was[:1]}, "a song of the old album survived"
        fresh = [t for t, u in zip(ids(mgr), got) if u not in was]
        if start is not None:
            assert fresh[0] == some[start]["id"]
        if mgr.shuffle:
            assert Counter(fresh) == Counter(s["id"] for s in some)
        else:
            assert fresh == [s["id"] for s in some][start or 0:]
        if was and listened:
            assert heard(mgr)[0] == was_ids[0]
    return what


@pytest.mark.parametrize("seed", SEEDS)
def test_random_actions_never_break_the_rules(seed):
    rng = Random(seed)
    seen = Counter()
    for _ in range(40):
        mgr = QueueManager(max_history=rng.randrange(1, 9), rng=Random(rng.random()))
        for _ in range(60):
            seen[act(mgr, rng)] += 1
            check(mgr)

    assert min(seen.values()) > 50, "an action this never tried has proved nothing"


# ------------------------------------------------------------ adding at a row


@pytest.mark.parametrize("seed", SEEDS)
def test_a_block_lands_where_it_is_put(seed):
    """At every row of every kind of queue, and in the part that was promised."""
    rng = Random(seed)
    kinds = Counter()
    for _ in range(40):
        made = QueueManager(rng=Random(rng.random()))
        for _ in range(rng.randrange(1, 25)):
            act(made, rng)
        was = uids(made)
        first = 1 if made.loaded and was else 0
        kinds[made.hand_built, made.shuffle, made.loaded, bool(was)] += 1
        for to in range(-1, len(was) + 2):
            mgr = copy.deepcopy(made)
            some = songs(*(rng.randrange(1, 15) for _ in range(rng.randrange(1, 4))))
            before = mgr.snapshot()
            promised = mgr.parts_after_insert(len(some), to)
            assert mgr.snapshot() == before, "asking is not adding"

            row = mgr.insert_row_for(to)
            lowest = len(was) if made.hand_built or not was else 1 + len(made._up_next)
            assert row == max(first, min(to, lowest))
            up_next = len(made._up_next)
            assert mgr.insert_at(some, to) == (row, row + len(some) - 1)
            if was and not made.hand_built and row > 0:
                assert len(mgr._up_next) == up_next + len(some), "they are not all up next"
            got = uids(mgr)
            assert ids(mgr)[row:row + len(some)] == [song["id"] for song in some]
            assert got[:row] + got[row + len(some):] == was
            assert mgr.part_sizes() == promised, "it landed in another part"
            check(mgr)
    assert len(kinds) > 6


def test_below_up_next_they_join_the_end_of_it():
    """On the line under it, among the songs of the album, and below the last."""
    mgr = album(4)
    mgr.loaded = True
    mgr.insert_tracks(songs(11, 12), None)
    assert mgr.part_sizes() == (2, 3, 0)
    for to in (3, 4, 6):
        made = copy.deepcopy(mgr)
        assert made.insert_at(songs(21), to) == (3, 3)
        assert ids(made) == [1, 11, 12, 21, 2, 3, 4] and made.part_sizes() == (3, 3, 0)


def test_a_dropped_song_is_kept():
    """It is a pick like any other, wherever over the album it was let go."""
    mgr = album(4)
    mgr.loaded = True
    mgr.insert_at(songs(21), 4)
    other = copy.deepcopy(mgr)
    other.play_collection(songs(5, 6, 7), start=0)
    assert ids(other) == [5, 21, 6, 7]
    mgr.set_shuffle(True)
    assert ids(mgr)[1] == 21
    mgr.clear_up_next()
    assert 21 not in ids(mgr)


def test_a_queue_built_by_hand_takes_them_anywhere():
    mgr = QueueManager()
    mgr.loaded = True
    mgr.insert_tracks(songs(1, 2, 3), None)
    assert [mgr.insert_row_for(to) for to in range(5)] == [1, 1, 2, 3, 3]
    assert mgr.insert_at(songs(21), 2) == (2, 2)
    assert ids(mgr) == [1, 2, 21, 3]


def test_never_above_the_playing_track():
    mgr = album(4)
    mgr.loaded = True
    assert mgr.insert_at(songs(21), 0) == (1, 1)
    assert ids(mgr) == [1, 21, 2, 3, 4]
    assert mgr.insert_at([], 2) is None
    assert mgr.part_sizes() == mgr.parts_after_insert(0, 2)


# ---------------------------------------------------------- across a restart


def reopened(mgr: QueueManager) -> QueueManager:
    """The queue as it comes back from a file."""
    saved = json.loads(json.dumps(mgr.snapshot()))
    history = [saved_entry(e) for e in mgr.history_entries()]
    back = QueueManager(max_history=mgr.max_history)
    back.restore(saved, history)
    back.set_autoplay(mgr.autoplay)
    back.set_repeat(mgr.repeat)
    return back


@pytest.mark.parametrize("seed", SEEDS)
def test_a_restored_queue_goes_on_exactly_like_the_original(seed):
    """Not only the rows on screen: everything that decides what comes next."""
    rng = Random(seed)
    for _ in range(25):
        mgr = QueueManager(max_history=rng.randrange(1, 9), rng=Random(rng.random()))
        for _ in range(rng.randrange(40)):
            act(mgr, rng)
        mgr.loaded = False
        back = reopened(mgr)
        check(back)
        assert back.snapshot() == mgr.snapshot()

        mix_seed, act_seed = rng.random(), rng.random()
        mgr._rng, back._rng = Random(mix_seed), Random(mix_seed)
        one, other = Random(act_seed), Random(act_seed)
        for _ in range(30):
            assert act(mgr, one) == act(back, other)
            check(back)
            assert (ids(back), heard(back)) == (ids(mgr), heard(mgr))


def test_a_queue_comes_back_in_the_middle_of_a_shuffled_pass():
    mgr = album(6, shuffle=True, seed=3)
    mgr.set_repeat("all")
    mgr.insert_tracks([{"id": 9, "via": "queued", "sourceType": "search"}], None)
    mgr.advance()
    mgr.advance()
    back = reopened(mgr)

    assert ids(back) == ids(mgr)
    assert back.shuffle and not back.loaded
    order = []
    while len(back) > 1:
        order.append(back.current()["id"])
        back.advance()
    assert len({*order, back.current()["id"], *heard(mgr)}) == 7, "all six, and the one added"
    back.advance()
    assert sorted(ids(back)) == [1, 2, 3, 4, 5, 6]


def damage(saved: dict, rng: Random) -> dict:
    """Something a bad disk, or a hand in the file, could do to it."""
    broken = copy.deepcopy(saved)
    junk = [None, -1, 99, True, 1.5, "x", [], {}, {"id": "x"}, [[]], 0, 1, {"id": 3}]
    key = rng.choice(list(broken))
    value = broken[key]
    how = rng.choice(["drop", "junk", "item", "double", "short"])
    if how == "drop":
        del broken[key]
    elif how == "junk" or not isinstance(value, list) or not value:
        broken[key] = rng.choice(junk)
    elif how == "item":
        value[rng.randrange(len(value))] = rng.choice(junk)
    elif how == "double":
        value.append(rng.choice(value))
    else:
        value.pop(rng.randrange(len(value)))
    return broken


@pytest.mark.parametrize("seed", SEEDS)
def test_a_damaged_snapshot_is_refused_or_harmless(seed):
    rng = Random(seed)
    refused = 0
    for _ in range(150):
        mgr = QueueManager(rng=Random(rng.random()))
        for _ in range(rng.randrange(5, 30)):
            act(mgr, rng)
        saved, history = mgr.snapshot(), [saved_entry(e) for e in mgr.history_entries()]
        before = mgr.snapshot()
        try:
            mgr.restore(damage(saved, rng), history)
        except ValueError:
            refused += 1
            assert mgr.snapshot() == before, "refused, but only after changing something"
            continue
        for _ in range(15):
            check(mgr)
            act(mgr, rng)

    assert refused > 30


@pytest.mark.parametrize("nonsense", [None, [], "x", 3, {}, {"version": 2}])
def test_what_is_not_a_snapshot_is_refused(nonsense):
    with pytest.raises(ValueError):
        QueueManager().restore(nonsense, [])


# ------------------------------------------------------ as the model reports it


class Follower:
    """A view, in the one way that matters: it knows only what it is told."""

    def __init__(self, model) -> None:
        self.model = model
        self.rows = [model.uidAt(r) for r in range(model.rowCount())]
        self.resets = 0
        model.rowsInserted.connect(self._inserted)
        model.rowsRemoved.connect(self._removed)
        model.rowsMoved.connect(self._moved)
        model.modelReset.connect(self._reset)

    def _inserted(self, _parent, first, last):
        self.rows[first:first] = [self.model.uidAt(r) for r in range(first, last + 1)]

    def _removed(self, _parent, first, last):
        del self.rows[first:last + 1]

    def _moved(self, _parent, start, end, _dest, row):
        block = self.rows[start:end + 1]
        del self.rows[start:end + 1]
        at = row - len(block) if row > end else row
        self.rows[at:at] = block

    def _reset(self):
        self.resets += 1
        self.rows = [self.model.uidAt(r) for r in range(self.model.rowCount())]


@pytest.mark.parametrize("seed", range(4))
def test_a_view_that_follows_the_signals_ends_up_right(qt_app, cache, library, seed):
    rng = Random(seed)
    mgr = album(12, seed=seed)
    mgr.loaded = True
    vm = QueueViewModel(mgr, EventBus(), cache)
    view = Follower(vm)

    for _ in range(300):
        rows = rng.sample(range(vm.rowCount()), rng.randint(1, min(5, vm.rowCount())))
        what = rng.choice(["add", "next", "move", "move", "remove", "delete"])
        if what == "add":
            vm.appendEntries(songs(*(rng.randrange(1, 30) for _ in range(3))))
        elif what == "next":
            vm.insertNextEntries(songs(*(rng.randrange(1, 30) for _ in range(3))))
        elif what == "move":
            vm.moveRows(rows, rng.randrange(vm.rowCount() + 2))
        elif what == "remove":
            vm.removeAtRows(rows)
        elif len(set(ids(mgr))) > 1:
            vm.drop_track(rng.choice([t for t in ids(mgr) if t != mgr.current()["id"]]))
        assert view.rows == uids(mgr) == [vm.uidAt(r) for r in range(vm.rowCount())]

    assert view.resets == 0, "every one of these can be shown as rows moving"


def test_adding_at_a_row_is_one_insert(qt_app, cache, library):
    mgr = album(6)
    mgr.loaded = True
    mgr.insert_tracks(songs(11, 12, 13), None)
    vm = QueueViewModel(mgr, EventBus(), cache)
    view, said = Follower(vm), []
    vm.rowsInserted.connect(lambda _p, first, last: said.append((first, last)))
    vm.rowsMoved.connect(lambda *_: said.append("moved"))

    assert vm.insertEntriesAt([{"id": 21, "sourceType": "search"}, {"id": 22}], 3) == 2
    assert said == [(3, 4)] and view.resets == 0
    assert view.rows == uids(mgr) and ids(mgr) == [1, 11, 12, 21, 22, 13, 2, 3, 4, 5, 6]
    assert [e["via"] for e in mgr.queue_entries()[3:5]] == ["queued", "queued"]
    assert mgr.queue_entries()[3]["sourceType"] == "search"
    assert vm.insertEntriesAt([], 2) == 0 and len(said) == 1


def test_a_track_that_has_left_the_library_is_not_added(qt_app, cache, library):
    """It can be deleted while a hand is carrying it."""
    mgr = album(6)
    mgr.loaded = True
    vm = QueueViewModel(mgr, EventBus(), cache, existing=lambda wanted: {21} & set(wanted))
    assert vm.insertEntriesAt([{"id": 21}, {"id": 22}], 2) == 1
    assert ids(mgr) == [1, 21, 2, 3, 4, 5, 6]
    assert vm.insertEntriesAt([{"id": 22}], 2) == 0
    assert vm.rowCount() == 7


def test_a_drag_does_not_add_the_playing_time_up_again(qt_app, cache, library, monkeypatch):
    """The songs are the same ones, and a long queue has thousands of them to add up."""
    vm = QueueViewModel(album(12), EventBus(), cache)
    total, asked = vm.totalDuration, []
    monkeypatch.setattr(cache, "durations", asked.append)
    vm.totalDurationChanged.connect(lambda: vm.totalDuration)

    vm.moveRows([2, 5, 6, 9], 7)
    assert vm.totalDuration == total and not asked

    monkeypatch.undo()
    vm.removeAtRows([3])
    assert vm.totalDuration < total


def test_dropping_a_track_twice_says_so_once(qt_app, cache, library):
    vm = QueueViewModel(album(4), EventBus(), cache)
    removed = []
    vm.rowsRemoved.connect(lambda _p, first, last: removed.append((first, last)))
    vm.drop_track(2)
    vm.drop_track(2)

    assert removed == [(1, 1)]


def test_a_view_sees_the_collection_start_again(qt_app, cache, library):
    mgr = album(3, start=2)
    mgr.set_repeat("all")
    vm = QueueViewModel(mgr, EventBus(), cache)
    view = Follower(vm)
    vm.drop_track(3)

    assert view.rows == uids(mgr) and ids(mgr) == [1, 2]


# ------------------------------------------------------------ the parts, named


@pytest.fixture
def named(qt_app, cache, library):
    """An album being played, and the model that says what the parts are called."""
    class Named:
        names = {("album", 7): "Discovery", ("playlist", 7): "Morning"}
        looked_up = []
        bus = EventBus()
        mgr = QueueManager()

    def find(kind):
        def name(content_id):
            Named.looked_up.append((kind, content_id))
            return Named.names.get((kind, content_id))
        return name

    Named.looked_up.clear()
    Named.mgr.play_collection(
        [{"id": i, "sourceType": "album", "sourceId": 7} for i in range(1, 6)], start=0)
    Named.mgr.loaded = True
    Named.vm = QueueViewModel(Named.mgr, Named.bus, cache, names={
        kind: find(kind) for kind in ("album", "artist", "playlist")})
    Named.told = []
    Named.vm.parts_changed.connect(lambda: Named.told.append(parts(Named.vm)))
    return Named


def parts(vm):
    return vm.upNextCount, vm.restCount, vm.collectionName, vm.ending


def test_the_parts_follow_every_change_to_the_rows(named):
    vm, mgr = named.vm, named.mgr
    assert parts(vm) == (0, 4, "Discovery", "stop")

    vm.appendEntries(songs(11, 12))
    assert parts(vm) == (2, 4, "Discovery", "stop")
    assert vm.partRows == [1, 3, 0]
    assert vm.partRowsAfterMove([1], 3) == [1, 2, 0]
    vm.moveRows([1], 3)
    assert parts(vm) == (1, 5, "Discovery", "stop"), "same rows, other part"
    vm.removeAtRows([1])
    assert parts(vm) == (0, 5, "Discovery", "stop")
    vm.insertNextEntries(songs(13))
    vm.clearUpNext()
    assert parts(vm) == (0, 5, "Discovery", "stop")
    vm.clearAll()
    assert parts(vm) == (0, 0, "", "stop")
    assert named.told[-1] == (0, 0, "", "stop")
    assert all(one != other for one, other in zip(named.told, named.told[1:]))
    assert named.looked_up == [("album", 7)], "it is only looked up when it changes"


def test_the_current_song_is_a_list_of_its_own(named):
    """For a page that shows only that, also after a restart, when nothing is loaded."""
    vm, current = named.vm, named.vm.current
    resets = []
    current.modelReset.connect(lambda: resets.append(current.track_ids()))
    assert current.track_ids() == [ids(named.mgr)[0]] == [1]
    vm.appendEntries(songs(11, 12))
    vm.removeAtRows([2])
    assert resets == [], "it is still the same song"
    vm.notify_played(None, named.mgr.play_at([3], listened=False).queue_moved)
    assert current.track_ids() == ids(named.mgr)[:1] != [1] and len(resets) == 1
    vm.clearAll()
    assert current.track_ids() == []


def test_clearing_up_next_is_shown_as_rows_leaving_and_moving(named):
    view = Follower(named.vm)
    named.vm.appendEntries(songs(11, 12))
    named.vm.notify_played(None, named.mgr.play_at([5], listened=False).queue_moved)
    assert ids(named.mgr) == [4, 1, 11, 12, 2, 3, 5]
    named.vm.clearUpNext()

    assert ids(named.mgr) == [4, 1, 2, 3, 5]
    assert view.rows == uids(named.mgr) and view.resets == 0


def test_a_change_no_row_shows_is_still_noticed(named):
    """Playing the first three rows leaves them where they are, in up next."""
    mutation = named.mgr.play_at([0, 1, 2], listened=False)
    assert mutation.queue_moved is None and not mutation.queue_reset
    named.vm.refresh_parts()
    assert parts(named.vm) == (2, 2, "Discovery", "stop")

    named.mgr.set_repeat("all")
    named.vm.refresh_parts()
    assert named.vm.ending == "repeat"
    named.mgr.set_shuffle(True)
    named.vm.notify_reset()
    assert named.vm.ending == "reshuffle"


def test_a_renamed_album_is_called_by_its_new_name(named):
    named.names = {("album", 7): "Discovery (Remastered)"}
    named.bus.emit("album.updated", object())
    assert named.vm.collectionName == "Discovery (Remastered)"

    named.names = {}
    named.bus.emit("album.deleted", 7)
    assert named.vm.collectionName == ""
    assert named.told[-1] == (0, 4, "", "stop")


@pytest.mark.parametrize("entry, name", [
    ({"sourceType": "playlist", "sourceId": 7}, "Morning"),
    ({"sourceType": "artist", "sourceId": 7}, ""),
    ({"sourceType": "library"}, "Songs"),
    ({"sourceType": "search"}, "your search"),
    ({"sourceType": "home"}, "Home"),
    ({"sourceType": "statistics"}, "Statistics"),
    ({"sourceType": "history"}, ""),
    ({}, ""),
])
def test_what_a_collection_is_called(named, entry, name):
    named.mgr.play_collection([dict(entry, id=i) for i in (1, 2)], start=0)
    named.vm.notify_reset()

    assert named.vm.collectionName == name


def test_a_mix_of_albums_is_a_selection(named):
    named.mgr.play_collection(
        [{"id": i, "sourceType": "album", "sourceId": i} for i in (1, 2)], start=0)
    named.vm.notify_reset()

    assert named.vm.collectionName == "your selection"


def test_a_hand_built_queue_has_no_parts(named):
    vm = named.vm
    vm.clearAll()
    vm.appendEntries([{"id": i, "sourceType": "album", "sourceId": 7} for i in (1, 2, 3)])
    named.mgr.play_at([2], listened=False)
    vm.notify_reset()

    assert named.mgr.part_sizes() == (1, 1, 0), "whatever is kept apart inside it"
    assert parts(vm) == (0, 0, "", "stop")
    assert vm.partRows == vm.partRowsAfterMove([1], 2) == [0, 0, 0]
    named.mgr.set_repeat("all")
    vm.refresh_parts()
    assert vm.ending == "repeat"


# ------------------------------------------------------------- similar songs


def similar_parts(vm):
    return vm.similarCount, vm.similarTo, vm.partRows, vm.ending


def test_similar_songs_are_a_part_with_a_name_and_a_place(named):
    vm, mgr = named.vm, named.mgr
    view = Follower(vm)
    mgr.set_autoplay(True)
    vm.refresh_parts()
    assert similar_parts(vm) == (0, "Discovery", [0, 1, 0], "similar")

    vm.removeAtRows([1, 2, 3])
    vm.add_similar(mgr.similar_wanted(), [11, 12, 13], True)
    assert similar_parts(vm) == (3, "Discovery", [0, 1, 2], "similar")
    assert parts(vm)[:3] == (0, 1, "Discovery")
    assert vm.partRowsAfterMove([1], 3) == [0, 0, 1], "the last of the album, among them"
    assert view.rows == uids(mgr)

    vm.notify_dropped(mgr.set_repeat("all"))
    assert similar_parts(vm) == (0, "Discovery", [0, 1, 0], "repeat")
    assert view.rows == uids(mgr)


def test_the_heading_stays_when_the_similar_songs_begin_to_play(named):
    vm, mgr = named.vm, named.mgr
    mgr.set_autoplay(True)
    mgr.play_collection(
        [{"id": i, "sourceType": "album", "sourceId": 7} for i in (1, 2)], start=1)
    vm.notify_reset()
    vm.add_similar(mgr.similar_wanted(), [11, 12, 13, 14], False)
    assert similar_parts(vm) == (4, "Discovery", [0, 0, 1], "stop")
    named.told.clear()
    mgr.advance()
    vm.notify_removed(0)

    assert similar_parts(vm) == (3, "Discovery", [0, 0, 1], "stop")
    assert parts(vm)[:2] == (0, 0), "they are not a second album"
    assert len(named.told) == 1, "seen once, and as a whole"


def test_a_new_song_shows_where_it_would_land(named):
    vm = named.vm
    assert vm.partRows == [0, 1, 0]
    assert vm.partRowsAfterInsert(1, 1) == [1, 2, 0], "it makes a heading of its own"
    assert vm.partRowsAfterInsert(2, 3) == [1, 3, 0] and vm.insertRowFor(3) == 1
    vm.appendEntries(songs(11, 12))
    assert vm.partRowsAfterInsert(3, 3) == [1, 6, 0]
    assert vm.partRowsAfterInsert(3, 4) == [1, 6, 0]
    assert [vm.insertRowFor(to) for to in range(5)] == [1, 1, 2, 3, 3]
    assert vm.partRows == [1, 3, 0], "asking is not adding"
    vm.clearAll()
    assert vm.partRowsAfterInsert(3, 0) == [0, 0, 0]
    vm.insertEntriesAt(songs(1, 2, 3), 0)
    assert vm.partRows == [0, 0, 0]


def test_a_song_put_among_them_shows_where_it_would_land(named):
    vm, mgr = named.vm, named.mgr
    mgr.set_autoplay(True)
    mgr.play_collection(songs(1, 2, 3), start=1)
    vm.notify_reset()
    vm.add_similar(mgr.similar_wanted(), [11, 12], True)
    vm.appendEntries(songs(21, 22))
    assert vm.partRows == [1, 3, 4]
    assert vm.partRowsAfterMove([1], 4) == [1, 2, 3]
    assert vm.partRowsAfterMove([4, 5], 1) == [1, 5, 0]
    assert vm.partRowsAfterMove([1, 2, 3], 3) == [0, 0, 1]


@pytest.mark.parametrize("entry, name", [
    ({"sourceType": "playlist", "sourceId": 7}, "Morning"),
    ({"sourceType": "search"}, "your search"),
    ({"sourceType": "library"}, ""),
    ({}, ""),
])
def test_what_similar_songs_are_said_to_be_like(named, entry, name):
    """Similar to Songs would be no help to anybody."""
    named.mgr.play_collection([dict(entry, id=i) for i in (1, 2)], start=0)
    named.vm.notify_reset()
    assert named.vm.similarTo == name


def test_songs_similar_to_a_hand_built_queue_have_a_heading_without_a_name(named):
    vm, mgr = named.vm, named.mgr
    vm.clearAll()
    mgr.set_autoplay(True)
    vm.appendEntries([{"id": i, "sourceType": "album", "sourceId": 7} for i in (1, 2, 3)])
    vm.add_similar(mgr.similar_wanted(), [11, 12], True)
    assert similar_parts(vm) == (2, "", [0, 0, 3], "similar")
    assert parts(vm)[:3] == (0, 0, "")
    for _ in range(3):
        mgr.advance()
    vm.notify_reset()
    assert similar_parts(vm) == (1, "", [0, 0, 1], "similar")
