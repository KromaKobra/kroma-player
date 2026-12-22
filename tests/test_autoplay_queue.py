"""The queue's side of Autoplay: when it wants songs, and what becomes of them.

Which songs are similar is ``test_autoplay_search.py``'s business, and looking
for them in time is ``test_autoplay.py``'s. Here they are simply handed over.
Random actions with Autoplay on are in ``test_queue_rules.py``.
"""
from __future__ import annotations

import json
from random import Random

import pytest

from app.queue.order import Traits
from app.queue.queue_manager import QueueManager

SIMILAR = (21, 22, 23, 24)


def songs(*ids, **more):
    return [{"id": i, **more} for i in ids]


def ids(mgr) -> list[int]:
    return [e["id"] for e in mgr.queue_entries()]


def album(count=4, *, start=2, shuffle=False, loaded=True, **manager) -> QueueManager:
    """An album near its end, with Autoplay on and nothing found yet."""
    mgr = QueueManager(rng=Random(0), **manager)
    mgr.set_autoplay(True)
    mgr.play_collection(
        songs(*range(1, count + 1), sourceType="album", sourceId=7), start=start, shuffle=shuffle)
    mgr.loaded = loaded
    return mgr


def found(mgr, *track_ids, more=True):
    """Answer the queue's question with *track_ids*, and return where they went."""
    return mgr.add_similar(mgr.similar_wanted(), track_ids, more)


def ending_album(*similar, **options) -> QueueManager:
    """Songs 3 and 4 of an album, and then the similar ones in the order given."""
    mgr = album(**options)
    # In the order the mix came up with, so put them the way the test wants them.
    found(mgr, *(similar or SIMILAR))
    first = len(mgr) - mgr.part_sizes()[2]
    for slot, track_id in enumerate(similar or SIMILAR, first):
        mgr.move(ids(mgr).index(track_id), slot)
    return mgr


# ------------------------------------------------------- when it wants songs


def test_songs_are_wanted_when_two_or_fewer_are_left():
    mgr = album(8, start=0)
    left = {}
    while mgr.current():
        left[len(mgr) - 1] = mgr.similar_wanted() is not None
        mgr.advance()

    assert left == {7: False, 6: False, 5: False, 4: False, 3: False, 2: True, 1: True, 0: True}


def test_songs_added_by_hand_count_as_left():
    mgr = album()
    mgr.insert_tracks(songs(11, 12), None)
    assert mgr.similar_wanted() is None


@pytest.mark.parametrize("switch", ["autoplay off", "all", "one"])
def test_nothing_is_wanted_with_autoplay_off_or_repeat_on(switch):
    mgr = album()
    if switch == "autoplay off":
        mgr.set_autoplay(False)
    else:
        mgr.set_repeat(switch)

    assert mgr.similar_wanted() is None
    assert not mgr.goes_on


def test_an_empty_queue_wants_nothing():
    mgr = QueueManager()
    mgr.set_autoplay(True)
    assert mgr.similar_wanted() is None and not mgr.goes_on


def test_it_asks_for_songs_like_the_whole_album_and_not_the_one_played_in_between():
    mgr = album()
    mgr.play_entries(songs(30), listened=True)
    wanted = mgr.similar_wanted()

    assert wanted.like == {1, 2, 3, 4}
    assert wanted.without == {1, 2, 3, 4, 30}


def test_a_song_taken_out_by_hand_is_not_offered_again():
    mgr = ending_album()
    mgr.remove_rows([1, 3])

    assert ids(mgr) == [3, 21, 23, 24]
    mgr.remove_rows([2])
    assert {4, 22, 23} <= mgr.similar_wanted().without
    mgr.play_collection(songs(31, 32), start=0)
    assert mgr.similar_wanted().without == {31, 32}, "that was another album's business"


# --------------------------------------------------------- where they are put


def test_similar_songs_come_after_the_album():
    mgr = album()
    assert found(mgr, *SIMILAR) == (2, 5)

    assert ids(mgr)[:2] == [3, 4] and sorted(ids(mgr)[2:]) == list(SIMILAR)
    assert mgr.part_sizes() == (0, 1, 4)
    assert mgr.has_next()


def test_songs_added_by_hand_go_ahead_of_them():
    mgr = ending_album()
    assert mgr.insert_tracks(songs(11), None) == (1, 1)
    assert mgr.insert_tracks(songs(12), 1) == (1, 1)
    assert ids(mgr) == [3, 12, 11, 4, *SIMILAR]


def test_a_queue_built_by_hand_still_grows_at_its_own_end():
    mgr = QueueManager()
    mgr.set_autoplay(True)
    mgr.insert_tracks(songs(1, 2), None)
    found(mgr, 21)

    assert mgr.insert_tracks(songs(3), None) == (2, 2)
    assert ids(mgr) == [1, 2, 3, 21]
    assert mgr.similar_wanted() is None
    mgr.advance()
    assert mgr.similar_wanted().like == {1, 2, 3}


def test_a_song_already_in_the_queue_is_not_added_twice():
    mgr = album()
    wanted = mgr.similar_wanted()
    mgr.insert_tracks(songs(22), None)
    mgr.add_similar(wanted, [21, 22, 4], True)

    assert ids(mgr) == [3, 22, 4, 21]


def test_an_answer_about_another_album_is_dropped():
    mgr = album()
    wanted = mgr.similar_wanted()
    mgr.play_collection(songs(31, 32), start=0)

    assert mgr.add_similar(wanted, SIMILAR, False) is None
    assert ids(mgr) == [31, 32] and mgr.goes_on


@pytest.mark.parametrize("change", [
    lambda mgr: mgr.set_autoplay(False), lambda mgr: mgr.set_repeat("all"),
    lambda mgr: mgr.set_queue([])])
def test_an_answer_that_comes_too_late_is_dropped(change):
    mgr = album()
    wanted = mgr.similar_wanted()
    change(mgr)
    before = ids(mgr)

    assert mgr.add_similar(wanted, SIMILAR, True) is None
    assert ids(mgr) == before


def test_they_are_mixed_and_follow_on_from_the_end_of_the_album():
    """The album is all by artist 1, so another song of theirs should not come next."""
    def by_artist(track_ids):
        return {i: Traits(i, frozenset({1 if i < 26 else i})) for i in track_ids}

    first, orders = [], set()
    for seed in range(300):
        mgr = QueueManager(rng=Random(seed), read_traits=by_artist)
        mgr.set_autoplay(True)
        mgr.play_collection(songs(1, 2, 3, sourceType="artist", sourceId=1), start=0)
        found(mgr, *range(21, 31))
        first.append(ids(mgr)[3])
        orders.add(tuple(ids(mgr)))

    assert sum(i < 26 for i in first) < 300 * 0.4, "half of the songs are theirs"
    assert len(orders) > 290


# -------------------------------------------------- when they begin to play


def test_the_first_similar_song_to_play_makes_them_the_collection():
    mgr = ending_album()
    mgr.advance()
    before = [e["uid"] for e in mgr.queue_entries()]
    mutation = mgr.advance()

    assert ids(mgr) == list(SIMILAR)
    assert mutation.queue_removed_index == 0 and not mutation.queue_reset
    assert [e["uid"] for e in mgr.queue_entries()] == before[1:], "the rows are the same ones"
    assert mgr.plays_similar and mgr.part_sizes() == (0, 0, 3)
    assert mgr.source == ("album", 7), "it is still that album they are like"
    assert not mgr.hand_built


def test_repeat_then_goes_round_in_the_similar_songs():
    mgr = ending_album()
    mgr.advance(), mgr.advance()
    assert mgr.set_repeat("all") == []
    for _ in SIMILAR:
        mgr.advance()

    assert ids(mgr) == list(SIMILAR)


def test_shuffle_mixes_what_is_left_of_them():
    mgr = ending_album(21, 22, 23, 24, 25, 26, 27)
    mgr.advance(), mgr.advance()
    before = ids(mgr)
    mgr.set_shuffle(True)
    assert sorted(ids(mgr)) == sorted(before) and ids(mgr) != before
    mgr.set_shuffle(False)
    assert ids(mgr) == before


def test_more_of_them_go_on_the_end_and_are_still_like_the_album():
    mgr = ending_album()
    for _ in range(3):
        mgr.advance()
    assert ids(mgr) == [22, 23, 24]

    wanted = mgr.similar_wanted()
    assert wanted.like == {1, 2, 3, 4}, "or the music would drift"
    assert wanted.without == {1, 2, 3, 4, *SIMILAR}, "including the one that has played"
    assert found(mgr, 41, 42) == (3, 4)
    assert mgr.part_sizes() == (0, 0, 4), "one list, not two"
    mgr.set_repeat("all")
    assert len(mgr) == 5, "they are part of what is playing"


def test_jumping_to_one_keeps_what_was_passed_over():
    mgr = ending_album()
    mgr.play_at([4], listened=True)
    assert ids(mgr) == [23, 4, 21, 22, 24]
    assert not mgr.plays_similar, "the album is not over"
    mgr.advance(), mgr.advance()
    assert ids(mgr) == [21, 22, 24] and mgr.plays_similar


def test_jumping_to_one_from_the_last_song_makes_them_the_collection():
    mgr = ending_album()
    mgr.advance()
    mutation = mgr.play_at([3], listened=True)

    assert ids(mgr) == [23, 21, 22, 24]
    assert mgr.plays_similar and not mutation.queue_reset
    mgr.set_repeat("all")
    assert ids(mgr) == [23, 21, 22, 24]


def test_jumping_away_from_a_song_barely_heard_brings_it_back_first():
    mgr = ending_album()
    mgr.advance()
    mgr.play_at([1], listened=False)
    assert ids(mgr) == [21, 4, 22, 23, 24] and not mgr.plays_similar


def test_a_song_played_by_itself_goes_back_to_them():
    mgr = ending_album()
    mgr.advance()
    mgr.play_entries(songs(30), listened=True)
    assert ids(mgr) == [30, *SIMILAR]
    mgr.advance()
    assert mgr.plays_similar and mgr.similar_wanted() is None
    mgr.advance()
    assert mgr.similar_wanted().like == {1, 2, 3, 4}


def test_previous_goes_back_into_the_album():
    mgr = ending_album()
    mgr.advance(), mgr.advance()
    mgr.previous()
    assert ids(mgr) == [4, *SIMILAR]
    mgr.advance()
    assert ids(mgr) == list(SIMILAR)


def test_starting_another_album_leaves_them_behind():
    mgr = ending_album()
    mgr.insert_tracks(songs(11), None)
    mgr.play_collection(songs(31, 32), start=0)
    assert ids(mgr) == [31, 11, 32]


# ---------------------------------------------------------- the switches


def test_turning_repeat_on_removes_them():
    mgr = ending_album()
    assert mgr.set_repeat("one") == [2, 3, 4, 5]
    assert ids(mgr) == [3, 4] and mgr.starts_again()


def test_turning_autoplay_off_removes_them_and_the_album_ends_as_before():
    mgr = ending_album()
    assert mgr.set_autoplay(False) == [2, 3, 4, 5]
    mgr.advance()
    assert not mgr.has_next()
    mgr.advance()
    assert mgr.current() is None


def test_turning_autoplay_off_does_not_cut_off_what_is_playing():
    mgr = ending_album()
    mgr.advance(), mgr.advance()
    assert mgr.set_autoplay(False) == []
    assert ids(mgr) == list(SIMILAR) and not mgr.goes_on


def test_a_removed_similar_song_is_no_longer_selected():
    mgr = ending_album()
    mgr.set_selected_multiple({e["uid"] for e in mgr.queue_entries()})
    mgr.set_repeat("all")
    assert mgr.selected_ids() == {e["uid"] for e in mgr.queue_entries()}


def test_it_says_when_there_is_nothing_more_to_come():
    mgr = album()
    assert mgr.goes_on, "it has not looked yet"
    found(mgr, 21, more=False)
    assert not mgr.goes_on
    mgr.advance(), mgr.advance()
    assert ids(mgr) == [21] and not mgr.goes_on
    mgr.play_collection(songs(31), start=0)
    assert mgr.goes_on, "that was about another album"


def test_removing_every_similar_song_is_no_reason_to_stop():
    mgr = ending_album()
    mgr.advance(), mgr.advance()
    mgr.play_entries(songs(30), listened=False)
    mgr.remove_rows(range(1, len(mgr)))

    assert ids(mgr) == [30]
    assert mgr.similar_wanted().like == {1, 2, 3, 4} and mgr.goes_on


def test_finding_nothing_is_not_an_error():
    mgr = album()
    assert found(mgr, more=False) is None
    assert ids(mgr) == [3, 4] and not mgr.goes_on
    mgr.advance(), mgr.advance()
    assert mgr.current() is None


def test_a_song_added_to_a_hand_built_queue_is_a_reason_to_look_again():
    mgr = QueueManager()
    mgr.set_autoplay(True)
    mgr.insert_tracks(songs(1), None)
    found(mgr, more=False)
    mgr.insert_tracks(songs(2), None)
    assert mgr.goes_on


# ----------------------------------------------------- moved about by hand


def test_a_similar_song_moved_up_is_kept_when_the_others_go():
    mgr = ending_album()
    mgr.insert_tracks(songs(11), None)
    mgr.move(3, 1)      # above 11, which was added by hand
    mgr.move(5, 3)      # above 4, the last of the album
    assert ids(mgr) == [3, 21, 11, 23, 4, 22, 24]
    assert mgr.part_sizes() == (2, 2, 2)

    assert mgr.set_repeat("all") == [5, 6]
    assert ids(mgr) == [3, 21, 11, 23, 4]


@pytest.mark.parametrize("turn", [
    lambda mgr: mgr.set_repeat("all"), lambda mgr: mgr.set_autoplay(False)])
def test_a_song_moved_down_among_them_does_not_go_with_them(turn):
    mgr = ending_album()
    mgr.insert_tracks(songs(11, via="queued"), None)
    mgr.move_rows([1, 2], 3)
    assert ids(mgr) == [3, 21, 22, 11, 4, 23, 24]
    assert mgr.part_sizes() == (0, 0, 6)

    assert turn(mgr) == [1, 2, 5, 6]
    assert ids(mgr) == [3, 11, 4] and mgr.part_sizes() == (0, 2, 0)


def test_a_similar_song_that_was_in_the_album_for_a_while_goes_as_well():
    mgr = ending_album()
    mgr.move(3, 1)
    assert mgr.part_sizes() == (0, 2, 3)
    mgr.move(1, 4)
    assert mgr.part_sizes() == (0, 1, 4)
    mgr.set_repeat("all")
    played = [mgr.advance() and mgr.current()["id"] for _ in range(6)]
    assert played == [4, 1, 2, 3, 4, 1], "or repeat would bring it round"


def test_a_song_added_by_hand_and_moved_among_them_outlives_the_album():
    mgr = ending_album()
    mgr.insert_tracks(songs(11, via="queued"), None)
    mgr.move(1, 4)
    assert mgr.part_sizes() == (0, 1, 5)
    mgr.play_collection(songs(31, 32), start=0)
    assert ids(mgr) == [31, 11, 32]


@pytest.mark.parametrize("row, to, sizes", [
    (1, 2, (2, 2, 4)),   # onto the line below the added ones: it stays added
    (1, 3, (1, 3, 4)),   # past one song of the album
    (4, 4, (2, 2, 4)),   # nowhere
    (3, 4, (2, 2, 4)),   # onto the line below the album: it stays in the album
    (3, 5, (2, 1, 5)),   # past one similar song
    (5, 5, (2, 2, 4)),   # nowhere
    (5, 4, (2, 3, 3)),   # above one song of the album
    (5, 3, (2, 3, 3)),   # onto the line above the album: the nearer part of the two
    (5, 1, (3, 2, 3)),   # to the top
    (1, 8, (1, 2, 5)),   # to the very end
])
def test_a_song_takes_on_the_part_it_lands_in(row, to, sizes):
    """Rows 1 and 2 were added by hand, 3 and 4 are the album's, and 5 to 8 similar."""
    mgr = album(5)
    found(mgr, *SIMILAR)
    mgr.insert_tracks(songs(11, 12), None)
    assert mgr.part_sizes() == (2, 2, 4)
    promised = mgr.parts_after_move([row], to)
    mgr.move(row, to)

    assert promised == mgr.part_sizes() == sizes


def test_the_only_similar_song_put_back_where_it_was_is_still_one():
    mgr = ending_album(21)
    mgr.move_rows([2], 2)
    assert mgr.part_sizes() == (0, 1, 1)


def test_with_nothing_loaded_the_similar_songs_can_become_the_first():
    mgr = ending_album(loaded=False)
    mgr.remove_rows([0, 1])
    assert ids(mgr) == list(SIMILAR) and mgr.plays_similar
    assert mgr.similar_wanted() is None


def test_deleted_from_the_library_they_are_gone():
    mgr = ending_album()
    assert mgr.remove_tracks([22, 4]) == [1, 3]
    mgr.loaded = True
    assert mgr.remove_tracks([3]) == [0]
    assert ids(mgr) == [21, 23, 24] and mgr.plays_similar


# ------------------------------------------------------- across a restart


def reopened(mgr) -> QueueManager:
    back = QueueManager()
    back.restore(json.loads(json.dumps(mgr.snapshot())), mgr.history_entries())
    back.set_autoplay(mgr.autoplay)
    back.set_repeat(mgr.repeat)
    return back


@pytest.mark.parametrize("played", range(5))
def test_they_are_still_there_after_a_restart(played):
    mgr = ending_album()
    for _ in range(played):
        mgr.advance()
    back = reopened(mgr)

    assert ids(back) == ids(mgr)
    assert back.part_sizes() == mgr.part_sizes()
    assert back.plays_similar == mgr.plays_similar
    assert back.source == mgr.source
    assert back.similar_wanted() == mgr.similar_wanted()


def test_a_snapshot_from_before_autoplay_still_opens():
    mgr = album()
    saved = mgr.snapshot()
    del saved["similar"], saved["like"], saved["refused"]
    back = QueueManager()
    back.restore(saved, [])
    assert ids(back) == [3, 4] and back.part_sizes() == (0, 1, 0)


def test_they_do_not_come_back_if_autoplay_was_turned_off_since():
    mgr = ending_album()
    back = QueueManager()
    back.restore(mgr.snapshot(), [])
    back.set_autoplay(False)
    assert ids(back) == [3, 4]
