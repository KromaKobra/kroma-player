"""Age gates, stable sampling, curation, diversity and full-week recap rules."""
from collections import Counter
from datetime import date, datetime, time as day_time, timedelta
import random
import time

import pytest
from sqlalchemy import text
from app.activity.home import build_home
from app.models.track import Artist, Album
from conftest import make_track
from test_home_queries import home_library, record, tracking, TODAY  # noqa: F401


@pytest.fixture
def personal(home_library):
    f = home_library
    session = f['session']
    artists = [Artist(name=f'Artist {n}') for n in range(15)]
    session.add_all(artists)
    session.flush()
    session.execute(text('DELETE FROM track_artists'))
    for n, track_id in enumerate(f['ids']):
        session.execute(text('INSERT INTO track_artists(track_id,artist_id,position) VALUES(:t,:a,0)'),
                        dict(t=track_id, a=artists[n//4].id))
    session.execute(text('UPDATE tracks SET created_at=20200101'))
    session.commit()
    f['artist_ids'] = {track_id: artists[n//4].id for n, track_id in enumerate(f['ids'])}
    return f


def test_overlooked_gate_diversity_and_daily_seed(personal):
    f = personal
    tracking(f, 20)
    assert 'overlooked' not in build_home(f['paths'], TODAY).tracks
    tracking(f, 21)
    first = build_home(f['paths'], TODAY, seed=7)
    picked = first.tracks['overlooked']
    assert len(picked) == 12
    assert max(Counter(f['artist_ids'][i] for i in picked).values()) <= 2
    assert build_home(f['paths'], TODAY, seed=7).tracks['overlooked'] == picked
    assert build_home(f['paths'], TODAY+timedelta(days=1), seed=7).tracks['overlooked'] != picked
    assert all('Not played since' in s for s in first.explanations['overlooked'].values())
    # A newly added track never enters the old-unplayed pool.
    f['session'].execute(text('UPDATE tracks SET created_at=:d WHERE id=:i'), dict(d=int(TODAY.strftime('%Y%m%d')), i=picked[0]))
    f['session'].commit()
    assert picked[0] not in build_home(f['paths'], TODAY, seed=7).tracks['overlooked']


@pytest.mark.parametrize('leaves', [0, 5, 11])
def test_a_song_leaving_a_shelf_moves_none_of_the_others(personal, leaves):
    f = personal
    tracking(f, 21)
    before = build_home(f['paths'], TODAY).tracks['overlooked']
    f['session'].execute(text('UPDATE tracks SET created_at=:d WHERE id=:i'),
                         dict(d=int(TODAY.strftime('%Y%m%d')), i=before[leaves]))
    f['session'].commit()
    after = build_home(f['paths'], TODAY).tracks['overlooked']
    others = [i for i in before if i != before[leaves]]
    assert [i for i in after if i in others] == others
    assert len(after) == 12, 'and another takes the free place'


def test_rediscover_gate_completion_rule_and_passive_skip_suppression(personal):
    f = personal
    ids = f['ids'][::4][:5]
    for identifier in ids:
        for serial in range(4):
            record(f, identifier, days_ago=61, listened=180000, serial=serial)
    tracking(f, 59)
    assert 'rediscover' not in build_home(f['paths'], TODAY).tracks
    tracking(f, 60)
    snapshot = build_home(f['paths'], TODAY)
    assert set(snapshot.tracks['rediscover']) == set(ids)
    assert all('Played 4 times' in value for value in snapshot.explanations['rediscover'].values())
    for serial, days in enumerate((2, 1)):
        record(f, ids[0], days_ago=days, listened=5000, intent='context', serial=serial)
        record(f, ids[1], days_ago=days, listened=5000, intent='direct', serial=serial)
    picked = build_home(f['paths'], TODAY).tracks['rediscover']
    assert ids[0] not in picked and ids[1] in picked
    # Four counted partial-length plays do not satisfy the completion gate.
    for serial in range(4):
        record(f, f['ids'][-1], days_ago=61, listened=40000, serial=serial)
    assert f['ids'][-1] not in build_home(f['paths'], TODAY).tracks['rediscover']


def test_more_from_artists_gate_weighting_and_per_artist_cap(personal):
    f = personal
    for identifier in (f['ids'][0], f['ids'][4]):
        for serial in range(4):
            record(f, identifier, days_ago=1, serial=serial, intent='context')
    assert 'more_from_artists' not in build_home(f['paths'], TODAY).tracks
    for identifier in (f['ids'][0], f['ids'][4]):
        record(f, identifier, days_ago=1, serial=4, intent='context')
    snapshot = build_home(f['paths'], TODAY)
    ids = snapshot.tracks['more_from_artists']
    assert len(ids) == 6
    assert max(Counter(f['artist_ids'][i] for i in ids).values()) == 3
    assert all('last 60 days' in value for value in snapshot.explanations['more_from_artists'].values())


def test_playlist_curation_needs_four_and_excludes_recently_heard(personal):
    f = personal
    snapshot = build_home(f['paths'], TODAY)
    assert set(snapshot.tracks['from_playlists']) == set(f['ids'][:4])
    record(f, f['ids'][0], days_ago=1)
    assert 'from_playlists' not in build_home(f['paths'], TODAY).tracks


def test_albums_need_four_live_tracks_and_three_recent_distinct_plays(personal):
    f = personal
    album = Album(name='Rotation album')
    f['session'].add(album)
    f['session'].flush()
    for identifier in f['ids'][:4]:
        f['session'].execute(text('INSERT INTO track_albums(track_id,album_id,position) VALUES(:t,:a,0)'), dict(t=identifier, a=album.id))
    f['session'].commit()
    for identifier in f['ids'][:2]:
        record(f, identifier, days_ago=3)
    assert 'albums_on_rotation' not in build_home(f['paths'], TODAY).cards
    record(f, f['ids'][2], days_ago=3)
    snapshot = build_home(f['paths'], TODAY)
    assert snapshot.cards['albums_on_rotation'][0]['id'] == album.id
    vectors = [i for ids in snapshot.tracks.values() for i in ids]
    assert len(vectors) == len(set(vectors))


@pytest.mark.parametrize('today', [date(2026, 3, 9), date(2026, 11, 2)])
def test_recap_uses_frozen_days_across_dst_and_requires_full_week(personal, monkeypatch, today):
    from app.activity.personalization import weekly_recap
    f = personal
    monkeypatch.setenv('TZ', 'America/New_York')
    time.tzset()
    try:
        end = today-timedelta(days=1)
        for n in range(10):
            day = end-timedelta(days=n % 2)
            record(f, f['ids'][n % 2], days_ago=(TODAY-day).days, listened=180000, serial=n)
        from app.activity.home import open_reader, _midnight
        status = dict(tracking_since=_midnight(today-timedelta(days=20)))
        with open_reader(f['paths']) as (conn, _):
            recap = weekly_recap(conn, today, status)
            direct = conn.execute('SELECT SUM(listened_ms),SUM(counted) FROM history.plays WHERE finalized=1').fetchone()
            assert (recap['listened_ms'], recap['plays']) == tuple(direct) == (1800000, 10)
            assert recap['first_heard'] == 2
            assert len(recap['tracks']) == 2
            assert sum(r['listened_ms'] for r in recap['artists']) == 1800000
            assert not weekly_recap(conn, today, dict(tracking_since=_midnight(end)))
            assert not weekly_recap(conn, today, dict(status, detail_pruned_before=_midnight(end)))
    finally:
        monkeypatch.undo()
        time.tzset()


def test_more_from_artists_includes_secondary_credits(personal):
    f = personal
    for identifier in (f['ids'][0], f['ids'][4]):
        for serial in range(5):
            record(f, identifier, days_ago=1, serial=serial)
    # Replace one artist's usual candidates with collaborations whose primary
    # artist is different. They still belong to the familiar artist's catalogue.
    for identifier in f['ids'][1:4]:
        f['session'].execute(text('UPDATE track_artists SET artist_id=:a WHERE track_id=:t'),
                             dict(a=f['artist_ids'][f['ids'][8]], t=identifier))
        f['session'].execute(text('INSERT INTO track_artists(track_id,artist_id,position) VALUES(:t,:a,1)'),
                             dict(t=identifier, a=f['artist_ids'][f['ids'][0]]))
    f['session'].commit()
    snapshot = build_home(f['paths'], TODAY)
    assert set(f['ids'][1:4]) <= set(snapshot.tracks['more_from_artists'])
    assert all('Artist 0' in snapshot.explanations['more_from_artists'][i] for i in f['ids'][1:4])


SUGGESTED = ('rediscover', 'overlooked', 'more_from_artists', 'from_playlists')


def offer(f):
    """Build Home the way the app does, which keeps what it has suggested."""
    snapshot = build_home(f['paths'], TODAY)
    with f['store'].conn:
        f['store'].add_suggestions(snapshot.suggestions, at=1)
    return snapshot


@pytest.fixture
def lived_in(personal):
    """A library that fills every shelf: 260 songs, some by two artists."""
    f = personal
    session, artists = f['session'], sorted(set(f['artist_ids'].values()))
    tracks = [make_track(session, title=f'More {n}', duration_seconds=180, created_at=20200101) for n in range(200)]
    session.add_all(tracks)
    session.flush()
    for n, track in enumerate(tracks):
        for position, artist in enumerate({artists[n % 15], artists[n % 7]}):
            session.execute(text('INSERT INTO track_artists(track_id,artist_id,position) VALUES(:t,:a,:p)'),
                            dict(t=track.id, a=artist, p=position))
        if n >= 170:
            session.execute(text('INSERT INTO playlist_tracks(track_id,playlist_id,position) VALUES(:t,:p,:n)'),
                            dict(t=track.id, p=f['playlist_id'], n=n))
    session.commit()
    ids = [int(t.id) for t in tracks]
    tracking(f, 100)
    for n, identifier in enumerate(ids[:16]):               # often, but not lately
        for serial in range(4):
            record(f, identifier, days_ago=62+n, listened=180000, serial=serial)
    for n, identifier in enumerate(ids[16:60]):             # once each, most by artists played often
        record(f, identifier, days_ago=1+n)
    return f


def test_a_day_of_playing_suggestions_moves_none_of_the_others(lived_in):
    f, rng, played = lived_in, random.Random(5), set()
    shown = offer(f).tracks
    assert all(len(shown[key]) == 12 for key in SUGGESTED)
    for serial in range(60):
        song = rng.choice([i for key in SUGGESTED for i in shown.get(key, [])])
        record(f, song, serial=serial, intent=rng.choice(['direct', 'context']))
        played.add(song)
        after = offer(f).tracks
        for key in SUGGESTED:
            others = [i for i in shown.get(key, []) if i != song]
            assert after.get(key, [])[:len(others)] == others or len(others) < 4, (serial, key)
        assert not played & {i for key in SUGGESTED for i in after.get(key, [])}, 'nor does a played one come back'
        shown = after
    assert len(shown['overlooked']) == 12, 'the free places were taken'


def test_suggestions_are_offered_once_and_only_for_that_day(lived_in):
    f = lived_in
    first = offer(f)
    assert {(s['surface'], s['item']['library_id']) for s in first.suggestions} == {
        (key, i) for key in (*SUGGESTED, 'picks') for i in first.tracks[key]}
    one = first.suggestions[0]
    assert one['local_day'] == 20261117
    assert one['reason'] == first.explanations[one['surface']][one['item']['library_id']]
    artist, = f['session'].execute(text('''SELECT group_concat(name,', ') FROM (SELECT a.name FROM track_artists ta
        JOIN artists a ON a.id=ta.artist_id WHERE ta.track_id=:t ORDER BY ta.position)'''), dict(t=one['item']['library_id'])).one()
    assert (one['item']['kind'], one['item']['subtitle'], one['item']['duration_s']) == ('track', artist, 180)
    again = offer(f)
    assert again.suggestions == [] and again.tracks == first.tracks and again.explanations == first.explanations
    tomorrow = build_home(f['paths'], TODAY+timedelta(days=1))
    assert tomorrow.tracks['overlooked'] != first.tracks['overlooked']


def test_a_credit_for_an_artist_who_is_gone_does_not_break_home(lived_in):
    f = lived_in
    f['session'].execute(text('PRAGMA foreign_keys=OFF'))
    f['session'].execute(text('DELETE FROM artists WHERE id=(SELECT MAX(artist_id) FROM track_artists)'))
    f['session'].commit()
    f['session'].execute(text('PRAGMA foreign_keys=ON'))
    assert len(offer(f).tracks['overlooked']) == 12


def test_a_suggestion_goes_when_it_no_longer_fits(lived_in):
    f = lived_in
    before = offer(f).tracks
    deleted, unlisted = before['overlooked'][3], before['from_playlists'][3]
    f['session'].execute(text('DELETE FROM track_artists WHERE track_id=:t'), dict(t=deleted))
    f['session'].execute(text('DELETE FROM tracks WHERE id=:t'), dict(t=deleted))
    f['session'].execute(text('DELETE FROM playlist_tracks WHERE track_id=:t'), dict(t=unlisted))
    f['session'].commit()
    after = offer(f).tracks
    assert after['overlooked'][:11] == [i for i in before['overlooked'] if i != deleted]
    assert after['from_playlists'][:11] == [i for i in before['from_playlists'] if i != unlisted]


@pytest.mark.parametrize('hidden', SUGGESTED)
def test_hiding_a_shelf_lets_its_songs_appear_in_others(lived_in, hidden):
    """Also on a day when that shelf has suggested them already."""
    f = lived_in
    with f['store'].conn:
        f['store'].conn.execute('DELETE FROM suggestions')
    # Every song is in the playlist, so all of them could be on more than one shelf.
    f['session'].execute(text("""INSERT OR IGNORE INTO playlist_tracks(track_id,playlist_id,position)
        SELECT id,:p,1000+id FROM tracks"""), dict(p=f['playlist_id']))
    f['session'].commit()
    before = offer(f).tracks
    others = [key for key in SUGGESTED if key != hidden]
    after = build_home(f['paths'], TODAY, widgets=others).tracks
    assert hidden not in after
    # What was suggested today stays, and the places that come free can go to them.
    assert all(after[key] == before[key] for key in others)
    for song in [i for key in others for i in after[key]]:
        record(f, song)
    freed = build_home(f['paths'], TODAY, widgets=others).tracks
    assert set(before[hidden]) & {i for ids in freed.values() for i in ids}


def test_moving_a_shelf_leaves_what_the_others_suggested(lived_in):
    f = lived_in
    before = offer(f).tracks
    for order in (SUGGESTED[::-1], SUGGESTED[1:] + SUGGESTED[:1]):
        after = build_home(f['paths'], TODAY, widgets=order).tracks
        assert list(after) == list(order) and all(after[key] == before[key] for key in SUGGESTED)


def test_the_recap_says_how_long_the_app_was_open(personal):
    f = personal
    tracking(f, 20)
    record(f, f['ids'][0], days_ago=3, listened=1900000)
    with f['store'].conn:
        f['store'].conn.execute('UPDATE daily_stats SET open_ms=7200000,foreground_ms=600000')
    recap = build_home(f['paths'], TODAY, widgets=['weekly_recap']).recap
    assert (recap['open_ms'], recap['foreground_ms']) == (7200000, 600000)
