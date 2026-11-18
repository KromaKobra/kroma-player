"""Age gates, stable sampling, curation, diversity and full-week recap rules."""
from collections import Counter
from datetime import date, datetime, time as day_time, timedelta
import time

import pytest
from sqlalchemy import text
from app.activity.home import build_home
from app.models.track import Artist, Album
from test_home_queries import home_library, record, TODAY  # noqa: F401


def tracking(f, days):
    stamp = int(datetime.combine(TODAY-timedelta(days=days), day_time.min).astimezone().timestamp()*1000)
    with f['store'].conn:
        f['store'].conn.execute("UPDATE meta SET value=? WHERE key='tracking_since'", (str(stamp),))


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
