"""Picks, the album for today, favorites and *Suggest less* on screen, over a real registry."""
import sqlite3

import pytest
from PySide6.QtCore import QObject, QPointF, Qt
from PySide6.QtQuick import QQuickItem
from PySide6.QtTest import QTest
from sqlalchemy import text

from app.models.track import Album, Artist
from app.utils.library_paths import activity_db_path
from conftest import make_track
from nocturne_shell import wait
from test_home_qml import home_gui  # noqa: F401
from test_home_widgets_qml import Page, page  # noqa: F401
from test_stats_qml import HOME, PICKED, record, wait_for, written


@pytest.fixture
def chosen(page):  # noqa: F811
    """A Home with ten picks by five artists who are played, and an album by the first."""
    session = page.registry.get_service('db_session')
    artists = [Artist(name=f'Played {n}') for n in range(5)]
    album = Album(name='An album to go back to')
    session.add_all([*artists, album])
    page.songs = []
    for n in range(25):
        song = make_track(session, title=f'Song {n}', duration_seconds=180, created_at=20240101)
        session.add(song)
        song.artists = [artists[n % 5]]
        if n and n % 5 == 0:
            song.albums = [album]
        page.songs.append(song)
    session.commit()
    page.songs, page.album = [int(song.id) for song in page.songs], int(album.id)
    record(*((song, 1, 12, 180, PICKED) for song in page.songs[:5] for _ in range(4)), since=10)
    # The fifth song makes it an album that has something to say this early.
    record_more(page, page.songs[5], days_ago=2)
    page.registry.get_service('activity_view_model').dismissExplainer()
    page.show('picks', 'album_today', 'last_7_days', 'favorites', 'recently_added')
    page.model = page.home.tracks('picks')
    assert page.drawn() == ['picks', 'album_today', 'last_7_days', 'recently_added']
    assert page.model.rowCount() == 10
    return page


def record_more(page, song, days_ago=0):  # noqa: F811
    """One more play, with a key that `record()` does not use."""
    from app.activity.store import ActivityStore
    from test_activity_store import play
    from test_stats_qml import moment
    store, when = ActivityStore(activity_db_path()), moment(days_ago, 12, 30)
    with store.conn:
        item = store.resolve_item('track', song, f'Track {song}', duration_s=180)
        row = play(store, key=f'more:{song}:{days_ago}', item=item, start=int(when.timestamp()*1000), listened=180000)
        row.update(local_day=int(when.strftime('%Y%m%d')), utc_offset_min=int(when.utcoffset().total_seconds()//60))
        store.finalize_play(row)
    store.conn.close()


def flush(page):  # noqa: F811
    page.registry.get_service('activity_recorder').writer.queue.join()


def saved_opinions(page):  # noqa: F811
    return dict(page.registry.get_service('db_session').execute(text('SELECT track_id,opinion FROM track_feedback')).all())


def seen():
    with sqlite3.connect(activity_db_path()) as conn:
        return {tuple(r) for r in conn.execute('SELECT surface,library_id FROM suggestions JOIN items USING(item_id) WHERE seen_at IS NOT NULL')}


def choose(page, name):  # noqa: F811
    item, = [one for one in page.window.findChildren(QQuickItem, name) if one.isVisible()]
    assert item.isEnabled(), name
    QTest.mouseClick(item.window(), Qt.LeftButton, Qt.NoModifier, item.mapToScene(QPointF(item.width()/2, item.height()/2)).toPoint())
    wait(200)


def open_menu(page, card):  # noqa: F811
    item = page.item(card)
    page.reveal(item)
    QTest.mouseClick(page.window, Qt.RightButton, Qt.NoModifier, page.at(item, 60, 40))
    wait(200)
    assert page.window.findChild(QObject, 'homeSongMenu').property('opened')


# ------------------------------------------------------------- what is on them


def test_every_pick_says_why_and_plays(chosen):
    page = chosen  # noqa: F811
    said = written(page.item('homeTrack_picks_0'))
    assert any('Because you played Played' in line for line in said), said
    page.click('homePlayAll_picks')
    queue = page.registry.get_service('queue_manager')
    assert [e['id'] for e in queue.queue_entries()] == page.model.track_ids()
    assert page.player.current_entry()['surface'] == 'picks'


def test_a_pick_that_was_played_today_has_a_mark(chosen):
    page = chosen  # noqa: F811
    flush(page)
    first, second = page.item('homeTrack_picks_0'), page.item('homeTrack_picks_1')
    assert not any('Played today' in line for line in written(first))
    record_more(page, page.model.trackIdAt(0))
    page.home.refresh()
    page.settle()
    assert 'Played today' in written(first) and 'Played today' not in written(second)
    assert first.property('played') and page.model.rowCount() == 10


def test_the_album_plays_and_opens(chosen):
    page = chosen  # noqa: F811
    said = written(page.widget('album_today'))
    assert {'An album to go back to', 'Played 0', 'You have played 1 of its 4 songs'} <= set(said), said
    page.click('homeAlbumPlay')
    entry = page.player.current_entry()
    assert (entry['sourceType'], entry['sourceId'], entry['surface']) == ('album', page.album, 'album_today')
    page.click('homeAlbumOpen')
    assert page.view != HOME


def test_an_empty_queue_offers_todays_picks(chosen):
    page = chosen  # noqa: F811
    page.show('continue_listening', 'recently_added')
    assert not page.there('homePlayPicks') and page.there('homeShuffleAll')
    height = page.widget('continue_listening').height()
    page.show('continue_listening', 'picks')
    assert page.there('homePlayPicks') and page.there('homeShuffleAll')
    page.click('homePlayPicks')
    assert page.player.current_entry()['surface'] == 'picks'
    assert page.widget('continue_listening').height() == height


# ------------------------------------------------------------------ correcting it


def test_the_menu_of_a_card_opens_in_three_ways(chosen):
    page = chosen  # noqa: F811
    menu = page.window.findChild(QObject, 'homeSongMenu')
    open_menu(page, 'homeTrack_picks_1')
    page.key(Qt.Key_Escape)
    wait(200)
    assert not menu.property('visible')
    page.focus('homeTrack_picks_1')
    page.key(Qt.Key_Menu)
    wait(200)
    assert menu.property('opened') and menu.property('song') == page.model.trackIdAt(1)
    page.key(Qt.Key_Escape)
    wait(200)
    assert page.focused() == 'homeTrack_picks_1'
    card = page.item('homeTrack_picks_2')
    QTest.mouseMove(page.window, page.at(card))
    wait(60)
    page.click('homeCardMore_picks_2')
    wait(200)
    assert menu.property('opened') and menu.property('song') == page.model.trackIdAt(2)
    page.key(Qt.Key_Escape)


def test_what_a_card_adds_to_the_queue_came_from_its_shelf(chosen):
    page = chosen  # noqa: F811
    song = page.model.trackIdAt(1)
    open_menu(page, 'homeTrack_picks_1')
    choose(page, 'homeSongQueue')
    entry, = page.registry.get_service('queue_manager').queue_entries()
    assert (entry['id'], entry['surface'], entry['via']) == (song, 'picks', 'queued')


def test_a_favorite_from_a_card_is_on_the_shelf(chosen):
    page = chosen  # noqa: F811
    song = page.model.trackIdAt(0)
    open_menu(page, 'homeTrack_picks_0')
    choose(page, 'homeSongFavorite')
    page.settle()
    assert saved_opinions(page) == {song: 'favorite'}
    assert page.home.tracks('favorites').track_ids() == [song] and 'favorites' in page.drawn()
    # The same row takes it back.
    open_menu(page, 'homeTrack_picks_0')
    assert page.window.findChild(QObject, 'homeSongFavorite').property('text') == 'Remove from favorites'
    choose(page, 'homeSongFavorite')
    page.settle()
    assert saved_opinions(page) == {} and 'favorites' not in page.drawn()


def test_suggest_less_takes_the_card_away_and_can_be_undone(chosen):
    page = chosen  # noqa: F811
    flush(page)
    before = page.model.track_ids()
    shelf = page.item('homeShelf_picks')
    page.reveal(shelf)
    shelf.setProperty('contentX', 160)
    wait(60)
    song = before[2]
    open_menu(page, 'homeTrack_picks_2')
    choose(page, 'homeSongLess')
    page.settle()
    assert page.model.track_ids() == before[:2] + before[3:] and saved_opinions(page) == {song: 'less'}
    assert shelf.property('contentX') == 160, 'and the others are where they were'
    choose(page, 'toastAction')
    page.settle()
    assert page.model.track_ids() == before and saved_opinions(page) == {}


def test_undo_brings_back_the_heart_as_well(chosen):
    page = chosen  # noqa: F811
    song = page.model.trackIdAt(0)
    page.registry.get_service('feedback_view_model').setOpinion([song], 'favorite')
    page.settle()
    open_menu(page, 'homeTrack_picks_0')
    choose(page, 'homeSongLess')
    assert saved_opinions(page) == {song: 'less'}
    choose(page, 'toastAction')
    assert saved_opinions(page) == {song: 'favorite'}


def test_with_the_keyboard_the_next_card_has_it_when_one_goes(chosen):
    page = chosen  # noqa: F811
    flush(page)
    following = page.model.trackIdAt(2)
    page.focus('homeTrack_picks_1')
    page.key(Qt.Key_Menu)
    wait(200)
    row = page.window.findChild(QObject, 'homeSongLess')
    menu = page.window.findChild(QObject, 'homeSongMenu')
    for _ in range(menu.property('count')):
        page.key(Qt.Key_Down)
        if row.property('highlighted'):
            break
    page.key(Qt.Key_Return)
    wait(200)
    page.settle()
    assert page.model.trackIdAt(1) == following and page.focused() == 'homeTrack_picks_1'


# -------------------------------------------------------------------- being seen


def test_a_card_was_seen_after_five_seconds_in_sight(chosen):
    page = chosen  # noqa: F811
    page.window.resize(1100, 560)
    page.window.requestActivate()
    wait_for(page.window.isActive)
    page.reveal(page.item('homeShelf_picks'))
    wait(3000)
    # Out of sight and back, it starts again.
    page.home.setActive(True)
    flush(page)
    assert seen() == set()
    wait(2600)
    flush(page)
    shelf = page.item('homeShelf_picks')
    in_sight = [n for n in range(10) if (card := page.item(f'homeTrack_picks_{n}') if visible(page, n) else None)
                and card.x() + card.width()/2 <= shelf.width()]
    assert 0 < len(in_sight) < 10
    assert seen() == {('picks', page.model.trackIdAt(n)) for n in in_sight}, 'nothing further down, nor to the side'


def visible(page, n):  # noqa: F811
    from test_home_qml import visual
    return visual(page.window.contentItem(), f'homeTrack_picks_{n}') is not None


def test_nothing_is_seen_while_home_is_arranged_or_out_of_sight(chosen):
    page = chosen  # noqa: F811
    page.window.requestActivate()
    wait_for(page.window.isActive)
    card, timer = page.item('homeTrack_picks_0'), None
    timer = card.findChild(QObject, 'homeSeen')
    assert timer is not None and timer.property('running')
    page.edit()
    assert not timer.property('running')
    page.click('homeEdit')
    page.reveal(card)
    assert timer.property('running')
    page.window.setProperty('viewIndex', 2)
    wait(60)
    assert not timer.property('running')
    page.window.setProperty('viewIndex', HOME)
    wait(60)
    assert timer.property('running')
    flick = page.item('homeScroll')
    page.window.resize(1100, 420)
    wait(60)
    flick.setProperty('contentY', flick.property('contentHeight') - flick.height())
    wait(60)
    assert not timer.property('running')
