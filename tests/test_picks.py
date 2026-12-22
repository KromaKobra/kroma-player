"""Picks for today, the album for today and favorites: what gets in, what stays, and whether it is true."""
from collections import Counter
from datetime import timedelta
import random
import re

import pytest
from sqlalchemy import text

from app.activity.home import build_home
from app.models.track import Album, Artist
from conftest import make_track
from test_home_queries import TODAY, home_library, record, tracking  # noqa: F401

FAMILIAR, NEW = 10, 20      # artists
SHELVES = ('rediscover', 'overlooked', 'more_from_artists', 'from_playlists')


def opinion(f, song, what, at=1):
    f['session'].execute(text('DELETE FROM track_feedback WHERE track_id=:t'), dict(t=song))
    if what:
        f['session'].execute(text('INSERT INTO track_feedback VALUES(:t,:o,:a)'), dict(t=song, o=what, a=at))
    f['session'].commit()


def delete(f, song):
    for table in ('track_artists', 'track_albums', 'playlist_tracks'):
        f['session'].execute(text(f'DELETE FROM {table} WHERE track_id=:t'), dict(t=song))
    f['session'].execute(text('DELETE FROM tracks WHERE id=:t'), dict(t=song))
    f['session'].commit()
    f['session'].expunge_all()


def add(f, artists, title='Song', count=1, created=20200101, duration=180):
    tracks = [make_track(f['session'], title=f'{title} {n}' if count > 1 else title, duration_seconds=duration, created_at=created)
              for n in range(count)]
    f['session'].add_all(tracks)
    f['session'].flush()
    for track in tracks:
        for position, artist in enumerate(artists):
            f['session'].execute(text('INSERT INTO track_artists(track_id,artist_id,position) VALUES(:t,:a,:p)'),
                                 dict(t=track.id, a=artist, p=position))
    f['session'].commit()
    return [int(t.id) for t in tracks]


@pytest.fixture
def library(home_library):  # noqa: F811
    """Ten artists with a song played lately, one played long ago and eight not at all,
    and twenty artists with three songs nobody has played."""
    f = home_library
    f['session'].execute(text('DELETE FROM playlist_tracks'))
    f['session'].execute(text('DELETE FROM track_artists'))
    f['session'].execute(text('DELETE FROM tracks'))
    f['session'].expunge_all()       # it still knows them, and their ids are used again
    artists = [Artist(name=f'Familiar {n}') for n in range(FAMILIAR)] + [Artist(name=f'New {n}') for n in range(NEW)]
    f['session'].add_all(artists)
    f['session'].commit()
    f['familiar'], f['new'] = [int(a.id) for a in artists[:FAMILIAR]], [int(a.id) for a in artists[FAMILIAR:]]
    f['by'], f['lately'], f['old'], f['unplayed'], f['unknown'] = {}, [], [], [], []
    for n, artist in enumerate(f['familiar']):
        for key, count in (('lately', 1), ('old', 1), ('unplayed', 8)):
            songs = add(f, [artist], f'{key} {n}', count)
            f[key] += songs
            f['by'].update(dict.fromkeys(songs, artist))
    for n, artist in enumerate(f['new']):
        songs = add(f, [artist], f'unknown {n}', 3)
        f['unknown'] += songs
        f['by'].update(dict.fromkeys(songs, artist))
    tracking(f, 100)
    for n, song in enumerate(f['lately']):
        for serial in range(4):
            record(f, song, days_ago=1+n, listened=180000, serial=serial)
    for n, song in enumerate(f['old']):
        for serial in range(4):
            record(f, song, days_ago=62+n, listened=180000, serial=serial)
    return f


def offer(f, days=0, widgets=('picks',), seen=True):
    """Build Home *days* later the way the app does, which keeps what it suggests, and
    look at all of it."""
    today = TODAY + timedelta(days=days)
    snapshot = build_home(f['paths'], today, widgets=list(widgets))
    with f['store'].conn:
        f['store'].add_suggestions(snapshot.suggestions, at=1)
        if seen:
            f['store'].conn.execute('UPDATE suggestions SET seen_at=2 WHERE local_day=?', (int(today.strftime('%Y%m%d')),))
    return snapshot


def picks(f, days=0, **kwargs):
    return offer(f, days, **kwargs).tracks.get('picks', [])


def kinds(f, songs):
    return Counter('unplayed' if s in f['unplayed'] else 'old' if s in f['old'] else 'unknown' if s in f['unknown'] else '?' for s in songs)


# --------------------------------------------------------------- what gets in


def test_five_by_artists_you_play_four_from_long_ago_and_three_by_strangers(library):
    f = library
    chosen = picks(f)
    assert kinds(f, chosen) == dict(unplayed=5, old=4, unknown=3)
    assert max(Counter(f['by'][s] for s in chosen).values()) <= 2
    # Of every kind before there is a second of any, so that all can be seen at once.
    assert len(kinds(f, chosen[:4])) == 3
    assert picks(f) == chosen
    assert set(picks(f, days=1)) != set(chosen)


def test_a_short_group_gives_its_places_to_the_next(library):
    f = library
    tracking(f, 59)
    assert kinds(f, picks(f, seen=False)) == dict(unplayed=5, unknown=7)


def test_and_the_last_one_to_the_first(library):
    f = library
    for song in f['unknown'][2:]:
        delete(f, song)
    assert kinds(f, picks(f)) == dict(unplayed=6, old=4, unknown=2)


def test_a_new_library_has_neither_picks_nor_an_album(library):
    f = library
    f['store'].clear()
    album(f, f['lately'][:4])
    snapshot = build_home(f['paths'], TODAY)
    assert not {'picks', 'album_today'} & set(snapshot.filled)
    assert snapshot.suggestions == []


def test_a_few_plays_are_enough_to_begin_with(library):
    f = library
    f['store'].clear()
    tracking(f, 0)
    for artist in range(3):
        for serial in range(3):
            record(f, f['lately'][artist], serial=serial)
    chosen = picks(f)
    assert Counter(f['by'][s] for s in chosen) == dict.fromkeys(f['familiar'][:3], 2)


def test_a_favorite_makes_its_artist_one_of_yours(library):
    f = library
    f['store'].clear()
    tracking(f, 0)
    for song in f['lately'][:2]:
        opinion(f, song, 'favorite')
    snapshot = offer(f)
    assert {f['by'][s] for s in snapshot.tracks['picks']} == set(f['familiar'][:2])
    assert all(why.startswith('You have a favorite by Familiar') for why in snapshot.explanations['picks'].values())


def test_never_two_versions_of_a_recording(library):
    f = library
    for song in f['unplayed'] + f['old']:
        delete(f, song)
    # The same song on many releases, by an artist who shares it with another.
    for n in range(20):
        add(f, [f['familiar'][n % 10], f['familiar'][(n+1) % 10]], 'Everywhere', duration=200 + n % 2)
    chosen = picks(f)
    titles = [f['session'].execute(text('SELECT title FROM tracks WHERE id=:t'), dict(t=s)).scalar() for s in chosen]
    assert titles.count('Everywhere') <= 10
    artists = [set(r[0] for r in f['session'].execute(text('SELECT artist_id FROM track_artists WHERE track_id=:t'), dict(t=s)))
               for s, title in zip(chosen, titles) if title == 'Everywhere']
    assert artists and all(not a & b for n, a in enumerate(artists) for b in artists[:n])


def test_artists_that_are_skipped_are_not_suggested(library):
    f = library
    strangers = f['new'][:18]
    for n, song in enumerate(s for s in f['unknown'] if f['by'][s] in strangers):
        record(f, song, days_ago=95 + n % 2, listened=2000, intent='context')
    for days in range(5):
        chosen = picks(f, days)
        assert not {f['by'][s] for s in chosen} & set(strangers)


def test_the_artists_you_like_come_up_more(library):
    f = library
    loved = f['familiar'][0]
    for n in range(20):
        record(f, f['lately'][0], days_ago=n % 10, listened=180000, serial=10+n)
    counts = Counter(f['by'][s] for days in range(60) for s in picks(f, days, seen=False) if s in f['unplayed'])
    assert counts.most_common(1)[0][0] == loved


# --------------------------------------------------------------- what stays


@pytest.mark.parametrize('widgets', [('picks',), ('recently_played', 'on_rotation', 'recently_added', 'picks'), ('picks', *SHELVES, 'recently_played')])
def test_the_picks_stay_the_same_all_day(library, widgets):
    f, rng, played = library, random.Random(3), []
    first = offer(f, widgets=widgets).tracks['picks']
    assert len(first) == 12
    for serial in range(40):
        song = rng.choice([*first, *rng.sample(f['unplayed'], 12), *f['lately']])
        listened = rng.choice([2000, 40000, 180000])
        record(f, song, listened=listened, serial=100+serial, intent=rng.choice(['direct', 'context']))
        played += [song]*(listened > 2000)
        if serial % 10 == 0:
            add(f, [f['familiar'][0]], f'Imported {serial}', 5, created=int(TODAY.strftime('%Y%m%d')))
        after = offer(f, widgets=widgets)
        assert after.tracks['picks'] == first
        assert set(after.played['picks']) == set(first) & set(played)
        everything = [s for name, songs in after.tracks.items() for s in songs]
        assert len(everything) == len(set(everything))


def test_deleted_songs_and_ones_to_suggest_less_drop_out_and_nothing_moves_up(library):
    f = library
    first = picks(f)
    delete(f, first[2])
    opinion(f, first[7], 'less')
    left = [s for n, s in enumerate(first) if n not in (2, 7)]
    assert picks(f) == left
    # Taking it back brings it back to where it was.
    opinion(f, first[7], '')
    assert picks(f) == [s for n, s in enumerate(first) if n != 2]
    for song in left[1:]:
        opinion(f, song, 'less')
    opinion(f, first[7], 'less')
    assert picks(f) == left[:1]
    opinion(f, left[0], 'less')
    assert picks(f) == [], 'and there are no others that day'
    assert picks(f, days=1)


@pytest.mark.parametrize('widget', SHELVES + ('picks', 'on_rotation'))
def test_what_to_suggest_less_is_in_no_shelf_that_suggests(library, widget):
    f = library
    f['session'].execute(text("INSERT INTO playlist_tracks(track_id,playlist_id,position) SELECT id,:p,id FROM tracks"), dict(p=f['playlist_id']))
    f['session'].commit()
    for days, song in enumerate(f['lately']):
        for serial in range(3):
            record(f, song, days_ago=serial, serial=50)
    shown = build_home(f['paths'], TODAY, widgets=[widget]).tracks[widget]
    for song in shown:
        opinion(f, song, 'less')
    after = build_home(f['paths'], TODAY, widgets=[widget]).tracks.get(widget, [])
    assert not set(shown) & set(after)


# ------------------------------------------------------------- what has a rest


def days_with(f, song, last, first=0, seen=True):
    return [days for days in range(first, last) if song in picks(f, days, seen=seen)]


@pytest.fixture
def small(library):
    """So few songs that each of them is suggested every day unless it is resting."""
    f = library
    for song in [s for s in f['unplayed'] if s not in f['unplayed'][::8]] + f['old'] + f['unknown']:
        delete(f, song)
    with f['store'].conn:       # so that the ones that were played are never worth going back to
        f['store'].conn.execute('UPDATE item_stats SET complete_count=0')
    return f


def test_seen_on_three_days_and_never_played_it_rests_for_thirty(small):
    f = small
    song = f['unplayed'][0]
    assert days_with(f, song, 70) == [0, 1, 2, 33, 34, 35, 66, 67, 68]


def test_not_seen_it_is_not_ignored(small):
    assert days_with(small, small['unplayed'][0], 8, seen=False) == list(range(8))


def test_playing_it_is_not_ignoring_it(small):
    f = small
    song = f['old_one'] = f['unplayed'][0]
    assert days_with(f, song, 2) == [0, 1]
    record(f, song, days_ago=-1)        # on the second of them, after which it is not unplayed any more
    assert song in picks(f, 1) and song not in picks(f, 2)


def test_skipped_early_it_rests_for_ninety(small):
    f = small
    song = f['unplayed'][0]
    record(f, song, days_ago=0, listened=3000)
    assert [days for days in (1, 30, 60, 89, 90, 91, 92) if song in picks(f, days, seen=False)] == [91, 92]


# --------------------------------------------------------------- the album


def album(f, songs, name='Album'):
    row = Album(name=name)
    f['session'].add(row)
    f['session'].flush()
    for n, song in enumerate(songs):
        f['session'].execute(text('INSERT INTO track_albums(track_id,album_id,position) VALUES(:t,:a,:n)'), dict(t=song, a=row.id, n=n))
    f['session'].commit()
    return int(row.id)


def todays_album(f, days=0, **kwargs):
    snapshot = offer(f, days, widgets=['album_today'], **kwargs)
    card, = snapshot.cards.get('album_today', [None])
    return (card['id'], snapshot.explanations['album_today'][card['id']]) if card else None


def test_the_album_is_by_somebody_you_play_and_mostly_new_to_you(library):
    f = library
    by = lambda n: [s for s in f['unplayed'] if f['by'][s] == f['familiar'][n]]
    small = album(f, by(0)[:3])
    heard = album(f, by(1)[:4])
    for song in by(1)[:4]:
        record(f, song, days_ago=30)
    strangers = album(f, [s for s in f['unknown'] if f['by'][s] in f['new'][:2]])
    new = album(f, [f['lately'][2], *by(2)[:7]])
    assert todays_album(f) == (new, 'You have played 1 of its 8 songs')
    assert todays_album(f, 1) == (strangers, 'None of its 6 songs played since Aug 09, 2026')
    assert todays_album(f, 2) == (heard, 'You have played all 4 of its songs')
    assert todays_album(f, 3) is None, 'three songs are not an album'
    card = build_home(f['paths'], TODAY, widgets=['album_today']).cards['album_today'][0]
    assert (card['kind'], card['title'], card['subtitle']) == ('album', 'Album', 'Familiar 2')
    # None of them comes back within fourteen days.
    assert [todays_album(f, days) and todays_album(f, days)[0] for days in range(13, 18)] == [None, new, strangers, heard, None]
    assert small


def test_the_album_stays_all_day_and_what_it_says_stays_true(library):
    f = library
    songs = [s for s in f['unplayed'] if f['by'][s] == f['familiar'][2]][:5]
    one = album(f, songs)
    # As good a reason to choose it, once the first one has been played.
    other = album(f, [s for s in f['unplayed'] if f['by'][s] == f['familiar'][3]][:5], 'Other')
    first, _ = todays_album(f)
    songs = songs if first == one else [s for s in f['unplayed'] if f['by'][s] == f['familiar'][3]][:5]
    for n, song in enumerate(songs):
        record(f, song, context=('album', first, 'Album'), intent='context')
        said = f'You have played {n+1} of its 5 songs' if n < 4 else 'You have played all 5 of its songs'
        snapshot = offer(f, widgets=['jump_back_in', 'album_today'])
        assert snapshot.cards['album_today'][0]['id'] == first and list(snapshot.explanations['album_today'].values()) == [said]
        assert first not in [card['id'] for card in snapshot.cards.get('jump_back_in', [])]
    for song in songs:
        delete(f, song)
    f['session'].execute(text('DELETE FROM albums WHERE id=:a'), dict(a=first))
    f['session'].commit()
    assert todays_album(f)[0] == {one: other, other: one}[first]


def test_an_album_by_several_artists_says_so(library):
    f = library
    album(f, f['unplayed'][::8][:6])
    assert build_home(f['paths'], TODAY, widgets=['album_today']).cards['album_today'][0]['subtitle'] == 'Familiar 0 and others'


# ---------------------------------------------------------------- favorites


def test_favorites_are_all_there_the_latest_first_whatever_else_shows_them(library):
    f = library
    chosen = f['lately'] + f['unplayed'][:30]
    for at, song in enumerate(chosen):
        opinion(f, song, 'favorite', at=at)
    opinion(f, f['unplayed'][40], 'less', at=99)
    snapshot = build_home(f['paths'], TODAY, widgets=['recently_played', 'favorites', 'on_rotation'])
    assert snapshot.tracks['favorites'] == chosen[::-1]
    alone = build_home(f['paths'], TODAY, widgets=['recently_played', 'on_rotation'])
    assert snapshot.tracks['recently_played'] == alone.tracks['recently_played']
    assert snapshot.tracks.get('on_rotation') == alone.tracks.get('on_rotation')
    # They are the library's, and need no history.
    f['paths'] = type(f['paths'])(f['paths'].activity.with_name('missing.db'), f['paths'].library)
    assert build_home(f['paths'], TODAY, widgets=['favorites']).tracks['favorites'] == chosen[::-1]


# ------------------------------------------------- every reason, held against the data


def facts(f, today):
    """What the reasons are about, worked out from the rows of the history alone."""
    conn, since = f['store'].conn, int((today - timedelta(days=60)).strftime('%Y%m%d'))
    names = dict(f['session'].execute(text('SELECT id,name FROM artists')).all())
    by = {}
    for song, artist in f['session'].execute(text('SELECT track_id,artist_id FROM track_artists')):
        by.setdefault(song, set()).add(names[artist])
    plays = [(r[0], r[1], r[2]) for r in conn.execute('''SELECT i.library_id,p.local_day,p.started_at FROM plays p JOIN items i USING(item_id)
        WHERE p.counted=1 AND p.finalized=1''')]
    favorites = [r[0] for r in f['session'].execute(text("SELECT track_id FROM track_feedback WHERE opinion='favorite'"))]
    return dict(
        song=Counter(s for s, _, _ in plays), last={s: max(d for t, d, _ in plays if t == s) for s, _, _ in plays},
        artist=Counter(a for s, _, _ in plays for a in by[s]), lately=Counter(a for s, d, _ in plays if d >= since for a in by[s]),
        favorites=Counter(a for s in favorites for a in by[s]), by=by)


def is_true(why, song, known, today):
    plays = known['song'][song]
    if found := re.fullmatch(r'You have played (.+) (\d+) times since Aug 09, 2026', why):
        return found[1] in known['by'][song] and int(found[2]) == known['artist'][found[1]]
    if found := re.fullmatch(r'Because you played (.+) (\d+) times in the last 60 days', why):
        return found[1] in known['by'][song] and int(found[2]) == known['lately'][found[1]]
    if found := re.fullmatch(r'You have (a|\d+) favorites? by (.+)', why):
        return found[2] in known['by'][song] and known['favorites'][found[2]] == (1 if found[1] == 'a' else int(found[1]))
    if found := re.fullmatch(r'Played (once|(\d+) times), last in (\w+)', why):
        month = {8: 'August', 9: 'September', 10: 'October', 11: 'November'}[known['last'][song]//100 % 100]
        return plays == int(found[2] or 1) and found[3] == month
    if found := re.fullmatch(r'Nothing by (.+) played since Aug 09, 2026', why):
        return found[1] in known['by'][song] and not any(known['artist'][a] for a in known['by'][song])
    return why == 'Not played since Aug 09, 2026' and not plays


def test_every_reason_is_true_of_the_history(library):
    f, rng = library, random.Random(8)
    widgets = ['picks', *(name for name in SHELVES if name != 'from_playlists')]
    opinion(f, f['unknown'][0], 'favorite')
    for song in f['lately'][:5]:        # five plays make an artist one to have more from
        record(f, song, serial=9)
    # Two artists on a song: only one of them is played.
    add(f, [f['new'][0], f['familiar'][1]], 'Together', 6)
    said = Counter()
    for serial in range(25):
        snapshot = offer(f, widgets=widgets)
        assert {'picks', 'more_from_artists'} <= set(snapshot.explanations)
        known = facts(f, TODAY)
        for name, reasons in snapshot.explanations.items():
            assert reasons.keys() == set(snapshot.tracks[name])
            for song, why in reasons.items():
                assert is_true(why, song, known, TODAY), (name, song, why)
                said[re.sub(r'\d+|Familiar|New', '', why)] += 1
        song = rng.choice([s for songs in snapshot.tracks.values() for s in songs])
        record(f, song, listened=rng.choice([2000, 40000, 180000]), serial=200+serial, intent=rng.choice(['direct', 'context']))
    assert len(said) >= 5


def test_an_artist_whose_only_played_song_was_deleted_is_not_called_unplayed(library):
    f = library
    for artist in range(NEW):
        song, = add(f, [f['new'][artist]], 'Gone')
        item = record(f, song, days_ago=80, serial=artist)      # its id is used again
        with f['store'].conn:
            f['store'].conn.execute('UPDATE items SET subtitle=? WHERE item_id=?', (f'New {artist}, Somebody else', item))
            f['store'].tombstone('track', song)
        delete(f, song)
    assert kinds(f, picks(f))['unknown'] == 0


def test_a_reason_names_the_year_if_it_was_not_this_one(library):
    f = library
    tracking(f, 400)
    for song in f['old']:
        with f['store'].conn:
            f['store'].conn.execute('UPDATE item_stats SET last_played_at=last_played_at-31536000000 WHERE item_id=(SELECT item_id FROM items WHERE library_id=?)', (song,))
    reasons = offer(f).explanations['picks']
    assert [why for song, why in reasons.items() if song in f['old']] and all(
        re.fullmatch(r'Played 4 times, last in \w+ 2025', why) for song, why in reasons.items() if song in f['old'])
