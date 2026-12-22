"""The queue across a restart: what is written, and which of it is believed.

Through the real settings store and real files, in the throwaway vault every test
gets, because the question is what the next launch finds — including a launch of
a version that has never heard of ``queue_state``, and the launch of this one
after that.
"""
from __future__ import annotations

import json
from random import Random

import pytest

from app.queue.queue_manager import QueueManager
from app.queue.session import STATE_KEY, restore_queue, save_queue
from app.session import session_path
from app.settings.playback import PlaybackSettings
from app.settings.store import SettingsStore

LIBRARY = range(1, 1000)


def ids(mgr):
    return [e["id"] for e in mgr.queue_entries()]


def heard(mgr):
    return [e["id"] for e in mgr.history_entries()]


def close(mgr, **chosen):
    """Quit, with the settings as given."""
    store = SettingsStore()
    settings = PlaybackSettings(store)
    settings.shuffle, settings.repeat_mode = mgr.shuffle, mgr.repeat
    for name, value in chosen.items():
        setattr(settings, name, value)
    save_queue(store, mgr, settings)
    store.flush()


def open_again(library=LIBRARY):
    store = SettingsStore()
    settings = PlaybackSettings(store)
    mgr = QueueManager(max_history=settings.max_history_size, rng=Random(5))
    restore_queue(store, mgr, settings, lambda wanted: set(wanted) & set(library))
    return mgr


def edit_session(change):
    """What another version, or a bad disk, does to the file while we are closed."""
    document = json.loads(session_path().read_text(encoding="utf-8"))
    change(document["app"])
    session_path().write_text(json.dumps(document), encoding="utf-8")


def playing(count=8, shuffle=True):
    """An album in the middle of a pass, with a song added by hand."""
    mgr = QueueManager(rng=Random(2))
    mgr.play_collection([{"id": i, "via": "context", "sourceType": "album", "sourceId": 4}
                         for i in range(1, count + 1)], shuffle=shuffle)
    mgr.set_repeat("all")
    mgr.advance()
    mgr.advance()
    mgr.insert_tracks([{"id": 50, "via": "queued"}], None)
    return mgr


def test_everything_comes_back_and_carries_on():
    mgr = playing()
    close(mgr)
    back = open_again()

    assert back.snapshot() == mgr.snapshot()
    assert (ids(back), heard(back)) == (ids(mgr), heard(mgr))
    assert (back.shuffle, back.repeat) == (True, "all")
    assert back.queue_entries()[0]["sourceId"] == 4
    back.set_shuffle(False)
    mgr.set_shuffle(False)
    assert ids(back) == ids(mgr), "the album's own order survived too"


def test_a_queue_longer_than_the_old_limit_is_kept_whole():
    mgr = playing(count=900, shuffle=False)
    close(mgr)

    assert ids(open_again()) == ids(mgr)
    saved = json.loads(session_path().read_text(encoding="utf-8"))["app"]
    assert len(saved["queue_track_ids"]) == 500, "what an older version will read"


def test_previous_takes_a_song_back_into_its_pass_after_a_restart():
    close(playing())
    back = open_again()
    rewound = heard(back)[0]
    back.previous()
    back.play_collection([{"id": 60}])

    assert rewound not in ids(back), "it belonged to the album, so it left with it"
    assert ids(back) == [60, 50]


def test_deleted_tracks_are_gone_from_the_queue_and_history():
    mgr = playing()
    close(mgr)
    gone = {mgr.current()["id"], heard(mgr)[0], ids(mgr)[-1]}
    back = open_again(set(LIBRARY) - gone)

    assert ids(back) == [i for i in ids(mgr) if i not in gone]
    assert heard(back) == [i for i in heard(mgr) if i not in gone]
    for _ in range(len(back)):
        back.advance()
    assert sorted(ids(back)) == sorted(set(range(1, 9)) - gone), "nor does repeat find them"


def test_a_library_with_none_of_it_left_opens_empty():
    close(playing())
    back = open_again(library=[])

    assert ids(back) == [] and heard(back) == []


def test_when_the_queue_is_not_remembered_the_switches_and_history_still_are():
    mgr = playing()
    close(mgr, remember_queue=False)
    back = open_again()

    assert ids(back) == []
    assert heard(back) == heard(mgr)
    assert (back.shuffle, back.repeat) == (True, "all")
    assert STATE_KEY not in json.loads(session_path().read_text(encoding="utf-8"))["app"]


def test_switches_changed_since_are_applied_to_the_queue():
    """The settings are written on their own, so a crash can leave them ahead."""
    mgr = playing()
    close(mgr, shuffle=False)
    back = open_again()
    mgr.set_shuffle(False)

    assert not back.shuffle
    assert ids(back) == ids(mgr)


# --------------------------------------------------------------- older versions


def test_a_session_from_before_collections_loses_nothing():
    store = SettingsStore()
    entries = [{"id": 1, "via": "context"}, {"id": 2, "via": "context"},
               {"id": 3, "via": "context"}, {"id": 9, "via": "queued"}]
    store.session_app_set("queue_entries", entries)
    store.session_app_set("queue_track_ids", [e["id"] for e in entries])
    store.session_app_set("history_track_ids", [7, 6])
    store.flush()
    back = open_again()

    assert ids(back) == [1, 9, 2, 3], "9 was added by hand, so it is up next"
    assert heard(back) == [7, 6]
    back.set_shuffle(True)
    assert ids(back)[:2] == [1, 9], "and it is not shuffled with the album"


def test_an_old_queue_with_no_album_in_it_stays_one_plain_list():
    store = SettingsStore()
    entries = [{"id": 1, "via": "direct"}, {"id": 2, "via": "queued"}, {"id": 3, "via": "queued"}]
    store.session_app_set("queue_entries", entries)
    store.session_app_set("queue_track_ids", [1, 2, 3])
    store.flush()
    back = open_again()
    back.insert_tracks([{"id": 4}], None)

    assert ids(back) == [1, 2, 3, 4]


def test_a_queue_changed_by_an_older_version_wins():
    """It leaves ``queue_state`` where it was, so only the lists say what it did."""
    close(playing())

    def moved_on(app):
        app["queue_entries"] = app["queue_entries"][1:]
        app["queue_track_ids"] = app["queue_track_ids"][1:]

    edit_session(moved_on)
    before = json.loads(session_path().read_text(encoding="utf-8"))["app"]["queue_track_ids"]

    assert sorted(ids(open_again())) == sorted(before)


def test_a_queue_cleared_by_an_older_version_stays_cleared():
    close(playing())
    edit_session(lambda app: app.update(queue_entries=[], queue_track_ids=[]))

    assert ids(open_again()) == []


# --------------------------------------------------------------------- damage


@pytest.mark.parametrize("damage", [
    lambda state: state.update(version=99),
    lambda state: state.pop("rest"),
    lambda state: state["songs"].pop(),
    lambda state: state["rest"].append(state["rest"][0]),
    lambda state: state.update(current="nonsense"),
])
def test_a_damaged_state_falls_back_to_the_list(damage, caplog):
    mgr = playing()
    close(mgr)
    edit_session(lambda app: damage(app[STATE_KEY]))
    back = open_again()

    assert sorted(ids(back)) == sorted(ids(mgr)), "every track of it is still there"
    assert heard(back) == heard(mgr)
    assert "damaged" in caplog.text


@pytest.mark.parametrize("app", [
    {}, {STATE_KEY: []}, {STATE_KEY: None, "queue_track_ids": "x", "queue_entries": 4},
    {"queue_track_ids": [None, -3, "x"], "history_entries": [[]]},
])
def test_nonsense_opens_an_empty_queue(app):
    store = SettingsStore({"app": app}, {})
    mgr = QueueManager()
    restore_queue(store, mgr, PlaybackSettings(store), set)

    assert ids(mgr) == [] and heard(mgr) == []


# ------------------------------------------------------------------- settings


@pytest.mark.parametrize("limit, remembered", [(0, False), (50, True), (500, True)])
def test_the_old_limit_reads_as_on_or_off(limit, remembered):
    settings = PlaybackSettings(SettingsStore({}, {"app": {"persisted_queue_limit": limit}}))

    assert settings.remember_queue is remembered


def test_turning_it_off_and_on_is_understood_by_every_version():
    settings = PlaybackSettings(SettingsStore({}, {"app": {"persisted_queue_limit": 50}}))
    settings.remember_queue = True
    assert settings.persisted_queue_limit == 50, "already on, so the old number stays"
    settings.remember_queue = False
    assert settings.persisted_queue_limit == 0
    settings.remember_queue = True
    assert settings.persisted_queue_limit == 500


def test_nonsense_switches_read_as_off():
    settings = PlaybackSettings(SettingsStore({}, {"app": {"shuffle": "yes", "repeat_mode": [1]}}))

    assert (settings.shuffle, settings.repeat_mode) == (False, "off")
    settings.repeat_mode = "sometimes"
    assert settings.repeat_mode == "off"
    assert (PlaybackSettings(None).shuffle, PlaybackSettings(None).repeat_mode) == (False, "off")


# ---------------------------------------------------------------- autoplay


def running_out(**chosen):
    """The last two songs of an album, with similar ones lined up behind them."""
    mgr = QueueManager(rng=Random(2))
    mgr.set_autoplay(True)
    mgr.play_collection([{"id": i, "via": "context", "sourceType": "album", "sourceId": 4}
                         for i in range(1, 9)], start=6)
    mgr.add_similar(mgr.similar_wanted(), [21, 22, 23, 24], more=True)
    close(mgr, **{"autoplay": True, **chosen})
    return mgr


def test_similar_songs_come_back_with_the_album_they_follow():
    mgr = running_out()
    back = open_again()

    assert back.autoplay and back.snapshot() == mgr.snapshot()
    assert ids(back) == ids(mgr) and back.part_sizes() == (0, 1, 4)


def test_similar_songs_that_were_playing_come_back_as_such():
    mgr = running_out()
    for _ in range(3):
        mgr.advance()
    close(mgr, autoplay=True)
    back = open_again()

    assert back.plays_similar and ids(back) == ids(mgr)
    assert back.similar_wanted() == mgr.similar_wanted()


@pytest.mark.parametrize("since", [{"autoplay": False}, {"repeat_mode": "all"}])
def test_similar_songs_are_left_out_if_the_switches_say_so(since):
    running_out(**since)
    assert ids(open_again()) == [7, 8]


def test_an_older_version_gets_the_album_without_the_songs_nobody_asked_for():
    """It has no Autoplay, so to it they would be part of the album."""
    running_out()
    saved = json.loads(session_path().read_text(encoding="utf-8"))["app"]
    assert saved["queue_track_ids"] == [7, 8]


def test_similar_songs_do_not_outlive_a_change_made_by_an_older_version():
    running_out()

    def played_on(app):
        app["queue_track_ids"] = [8]
        app["queue_entries"] = app["queue_entries"][1:]
    edit_session(played_on)
    assert ids(open_again()) == [8]


def test_a_similar_song_deleted_since_is_not_brought_back():
    mgr = running_out()
    back = open_again(set(LIBRARY) - {22, 8})
    assert ids(back) == [i for i in ids(mgr) if i not in (22, 8)]


@pytest.mark.parametrize("value, on", [(True, True), (False, False), ("yes", False), (None, False)])
def test_autoplay_is_off_unless_it_was_turned_on(value, on):
    store = SettingsStore()
    assert PlaybackSettings(store).autoplay is False
    store.app_set("autoplay", value)
    assert PlaybackSettings(store).autoplay is on
    assert PlaybackSettings(None).autoplay is False
