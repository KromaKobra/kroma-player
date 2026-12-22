"""Offscreen Home, committed controls, and navigation through the real registry."""
from datetime import date
import sqlite3
import time
import pytest
from PySide6.QtCore import QObject, QPointF, Qt
from PySide6.QtQuick import QQuickItem
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtTest import QTest
from conftest import make_track
from nocturne_shell import load_window


@pytest.fixture
def home_gui(qt_app, tmp_path):
    from app.bootstrap import create_service_registry, persist_app_state
    from app.main import CONTEXT_PROPERTIES, _register_qml_types
    from app.utils.library_paths import set_library_root
    from app.artwork.cover_provider import CoverImageProvider
    from app.artwork.local_art_provider import LocalArtImageProvider
    from app.models.track import Artist
    vault = tmp_path / 'vault'
    (vault / '.data').mkdir(parents=True, exist_ok=True)
    set_library_root(vault)
    registry = create_service_registry()
    session = registry.get_service('db_session')
    artist = Artist(name='Home artist')
    session.add(artist)
    session.flush()
    tracks = [make_track(session, title=f'Home track {n}', duration_seconds=180,
                         created_at=int(date.today().strftime('%Y%m%d')), artists=[artist]) for n in range(8)]
    session.add_all(tracks)
    session.commit()
    ids = [int(t.id) for t in tracks]
    _register_qml_types(registry)
    directory = __import__('pathlib').Path(__file__).parents[1] / 'gui'
    engine = QQmlApplicationEngine()
    engine.addImageProvider('cover', CoverImageProvider(registry.get_service('cover_store')))
    engine.addImageProvider('localart', LocalArtImageProvider())
    for name, service in CONTEXT_PROPERTIES.items():
        engine.rootContext().setContextProperty(name, registry.get_service(service))
    warnings = []
    engine.warnings.connect(lambda messages: warnings.extend(m.toString() for m in messages))
    load_window(engine, directory)
    assert engine.rootObjects(), warnings
    window = engine.rootObjects()[0]
    window.setProperty('viewIndex', 13)
    home = registry.get_service('home_view_model')
    wait_for(lambda: home.state == 'ready' and bool(home.sections))
    yield window, registry, ids, warnings
    persist_app_state(registry)
    window.close()
    del engine


def wait_for(predicate, timeout=5):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline and not predicate():
        QTest.qWait(20)
    assert predicate()


def visual(parent, name):
    if parent.objectName() == name:
        return parent
    for child in parent.childItems():
        found = visual(child, name)
        if found:
            return found
    return None


def test_home_cold_start_and_card_play(home_gui):
    window, registry, ids, warnings = home_gui
    assert visual(window.contentItem(), 'homeShelf_recently_added') is not None
    assert visual(window.contentItem(), 'homeShelf_recently_played') is None
    card = visual(window.contentItem(), 'homeTrack_recently_added_0')
    assert card is not None
    assert card.property('cardTitle')
    QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier,
                     card.mapToScene(QPointF(card.width()/2, card.height()/2)).toPoint())
    player = registry.get_service('player_view_model')
    assert player.current_track_id == ids[-1]
    assert player.currentSourceType == 'home'
    assert player.current_entry()['surface'] == 'recently_added'
    assert not warnings, warnings


def test_private_and_history_controls_are_live(home_gui):
    window, registry, ids, warnings = home_gui
    activity = registry.get_service('activity_view_model')
    toggle = window.findChild(QObject, 'historyPrivate')
    assert toggle is not None
    toggle.toggled.emit(True)
    assert activity.privateSession
    indicator = window.findChild(QQuickItem, 'privateSessionIndicator')
    assert indicator.property('visible')
    search = registry.get_service('search_view_model')
    search.query = 'Home'
    search.rememberSearch()
    assert not search.recentSearches
    toggle.toggled.emit(False)
    search.rememberSearch()
    assert search.recentSearches
    activity.dismissExplainer()
    QTest.qWait(20)
    assert not visual(window.contentItem(), 'historyExplainer').property('visible')
    registry.get_service('queue_manager').set_history([{'id': ids[0]}])
    activity.clearHistory('everything')
    assert activity.busy
    wait_for(lambda: not activity.busy)
    assert not activity.error
    assert not search.recentSearches
    assert not registry.get_service('queue_manager').history_entries()
    assert not search._library.index.play_buckets
    assert not warnings, warnings


def test_recently_added_see_all_sets_the_existing_search_filter(home_gui):
    window, registry, _, warnings = home_gui
    page = window.findChild(QQuickItem, 'homeView')
    page.recentlyAddedRequested.emit()
    QTest.qWait(30)
    assert window.property('viewIndex') == 2
    search = registry.get_service('search_view_model')
    assert search.filters[0]['field'] == 'stashedDate'
    assert search.filters[0]['op'] == 'last'
    assert search.rowCount() == 8
    assert not warnings, warnings


@pytest.mark.parametrize('kind', ['playlist', 'album', 'artist'])
def test_populated_home_cards_keep_collection_context_and_refresh_after_clear(home_gui, kind):
    from app.activity.store import ActivityStore
    from app.activity.semantics import local_day
    from app.utils.library_paths import activity_db_path
    from test_activity_store import play
    window, registry, ids, warnings = home_gui
    expected = ids[:4]
    if kind == 'playlist':
        playlists = registry.get_service('playlist_service')
        context_id = playlists.create_playlist('Jump back playlist')
        playlists.add_tracks(context_id, expected)
    elif kind == 'album':
        from app.models.track import Album
        session = registry.get_service('db_session')
        album = Album(name='Jump back album')
        session.add(album)
        session.commit()
        context_id = int(album.id)
        registry.get_service('album_service').add_tracks(context_id, expected)
    else:
        from app.models.track import Artist
        context_id = int(registry.get_service('db_session').query(Artist).filter_by(name='Home artist').one().id)
        expected = ids
    store = ActivityStore(activity_db_path())
    with store.conn:
        context = store.resolve_item(kind, context_id)
        for index, identifier in enumerate(ids[:3]):
            item = store.resolve_item('track', identifier, duration_s=180)
            start = int(time.time()*1000) - (index+1)*200000
            day, offset = local_day(start)
            p = play(store, key=str(index), item=item, start=start)
            p.update(context_kind=kind, context_id=context, local_day=day, utc_offset_min=offset)
            store.finalize_play(p)
    store.conn.close()
    home = registry.get_service('home_view_model')
    home.invalidate()
    home.refresh()
    wait_for(lambda: bool(home.cards('jump_back_in')))
    QTest.qWait(100)  # let the new shelves complete their layout before clicking
    assert visual(window.contentItem(), 'homeShelf_recently_played') is not None
    card = visual(window.contentItem(), 'homeCollection_0')
    assert card is not None
    play_button = card.findChild(QQuickItem, 'homeCardPlay')
    QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier,
                     play_button.mapToScene(QPointF(play_button.width()/2, play_button.height()/2)).toPoint())
    assert window.property('viewIndex') == 13
    player = registry.get_service('player_view_model')
    assert player.currentSourceType == kind
    assert player.currentSourceId == context_id
    assert [e['id'] for e in registry.get_service('queue_manager').queue_entries()] == expected
    activity = registry.get_service('activity_view_model')
    activity.clearHistory('everything')
    wait_for(lambda: not activity.busy and not home.cards('jump_back_in'))
    wait_for(lambda: home._thread is None)
    assert [s['key'] for s in home.sections] == ['recently_added']
    assert not warnings, warnings


def test_clear_button_requires_confirmation(home_gui):
    from PySide6.QtTest import QSignalSpy
    window, registry, _, warnings = home_gui
    activity = registry.get_service('activity_view_model')
    completed = QSignalSpy(activity.clear_finished)
    window.go(5)
    button = window.findChild(QObject, 'historyClearButton')
    dialog = window.findChild(QObject, 'clearHistoryDialog')
    button.clicked.emit()
    QTest.qWait(30)
    assert dialog.property('visible')
    assert not activity.busy
    assert completed.count() == 0
    dialog.confirmed.emit()
    assert activity.busy
    wait_for(lambda: completed.count() == 1)
    assert not warnings, warnings


def test_listening_history_page_loads_instances_and_keeps_home_navigation(home_gui, tmp_path):
    from app.activity.store import ActivityStore
    from app.utils.library_paths import activity_db_path
    from test_activity_store import play
    window, registry, ids, warnings = home_gui
    store = ActivityStore(activity_db_path())
    with store.conn:
        item = store.resolve_item('track', ids[-1], 'History song', duration_s=180)
        store.finalize_play(play(store, item=item, start=int(time.time()*1000)))
    store.conn.close()
    page = window.findChild(QQuickItem, 'homeView')
    page.historyRequested.emit()
    activity = registry.get_service('activity_view_model')
    wait_for(lambda: activity.historyModel.rowCount() == 1 and not activity.historyLoading)
    assert window.property('viewIndex') == 15
    listing = visual(window.contentItem(), 'activityHistoryList')
    assert listing.property('count') == 1
    history_page = window.findChild(QQuickItem, 'activityHistoryView')
    history_page.backRequested.emit()
    assert window.property('viewIndex') == 13
    assert not warnings, warnings


def test_weekly_recap_dialog_renders_real_snapshot(home_gui):
    from datetime import datetime, timedelta, time as day_time
    from app.activity.store import ActivityStore
    from app.activity.semantics import local_day
    from app.utils.library_paths import activity_db_path
    from test_activity_store import play
    window, registry, ids, warnings = home_gui
    today = date.today()
    start = today-timedelta(days=today.weekday()+7)
    stamp = int(datetime.combine(start, day_time(12)).astimezone().timestamp()*1000)
    store = ActivityStore(activity_db_path())
    with store.conn:
        store.conn.execute("UPDATE meta SET value=? WHERE key='tracking_since'", (str(stamp-14*86400000),))
        for n in range(10):
            item = store.resolve_item('track', ids[n % len(ids)], 'Recap song', duration_s=180)
            p = play(store, key=f'recap:{n}', item=item, listened=180000, start=stamp+n*200000)
            p.update(local_day=local_day(p['started_at'])[0])
            store.finalize_play(p)
    store.conn.close()
    home = registry.get_service('home_view_model')
    home.invalidate()
    home.refresh()
    wait_for(lambda: bool(home.recap))
    button = visual(window.contentItem(), 'weeklyRecapButton')
    assert button.property('visible')
    button.clicked.emit()
    QTest.qWait(50)
    dialog = window.findChild(QObject, 'weeklyRecapDialog')
    assert dialog.property('visible')
    assert dialog.property('recap')['listened_ms'] == 1800000
    assert not warnings, warnings
