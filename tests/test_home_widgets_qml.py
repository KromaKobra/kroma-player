"""Home on screen, over a real registry: arranging it, what stays put, and playing from it."""
from datetime import date
import json
import os
from pathlib import Path
from random import Random

import pytest
import shiboken6
from PySide6.QtCore import QObject, QPoint, QPointF, Qt, QUrl
from PySide6.QtQml import QQmlComponent, qmlEngine
from PySide6.QtQuick import QQuickItem, QQuickView
from PySide6.QtTest import QTest

from app.activity.widgets import DEFAULT, WIDGETS
from conftest import GUI, make_track
from nocturne_shell import wait
from test_home_qml import home_gui, visual  # noqa: F401
from test_stats_qml import FOLLOWED, HOME, PICKED, STATISTICS, inside, record, wait_for, written

ALL = [widget.name for widget in WIDGETS]


class Page:
    def __init__(self, window, registry, ids, warnings):
        self.window, self.registry, self.ids, self.warnings = window, registry, ids, warnings
        self.home = registry.get_service('home_view_model')
        self.widgets = self.home.widgets
        self.player = registry.get_service('player_view_model')

    def item(self, name):
        found = visual(self.window.contentItem(), name)
        assert found is not None, name
        return found

    def there(self, name):
        found = visual(self.window.contentItem(), name)
        return found is not None and found.isVisible()

    def widget(self, name):
        return self.item('homeWidget_' + name)

    def settle(self):
        wait_for(lambda: self.home.state == 'ready' and not self.home.busy)
        wait(60)

    def show(self, *names):
        """Have these on Home, from the top."""
        self.widgets.restore([dict(name=name) for name in names])
        self.settle()

    def order(self):
        return [one['name'] for one in self.widgets.arrangement]

    def drawn(self):
        """The widgets that are visible, as they are read: from the top, and from the left."""
        items = [(name, self.widget(name)) for name in self.order()]
        return [name for name, item in sorted(((n, i) for n, i in items if i.isVisible()), key=lambda one: (round(one[1].y()), one[1].x()))]

    def at(self, item, x=None, y=None):
        return item.mapToScene(QPointF(item.width()/2 if x is None else x, item.height()/2 if y is None else y)).toPoint()

    def reveal(self, item):
        flick = self.item('homeScroll')
        if not flick.isAncestorOf(item):
            return
        top = item.mapToItem(flick.property('contentItem'), QPointF()).y()
        most = max(0, flick.property('contentHeight') - flick.height())
        flick.setProperty('contentY', min(most, max(0, top - 60)))
        wait(30)

    def click(self, name):
        item = self.item(name)
        self.reveal(item)
        QTest.mouseClick(self.window, Qt.LeftButton, Qt.NoModifier, self.at(item))
        wait(60)

    def focus(self, name):
        item = self.item(name)
        item.forceActiveFocus(Qt.TabFocusReason)
        wait(30)
        return item

    def focused(self):
        item = self.window.activeFocusItem()
        while item is not None and not item.objectName():
            item = item.parentItem()
        return item.objectName() if item is not None else ''

    def key(self, *keys, modifier=Qt.NoModifier):
        for key in keys:
            QTest.keyClick(self.window, key, modifier)
            wait(20)
        wait(40)

    def edit(self):
        self.click('homeEdit')
        assert self.item('homeView').property('editing')

    def drag(self, name, *points, drop=True):
        """Pick a widget up by its title, and take it past these places: in the window, or
        ``(widget, x, y)`` where that is once the one to pick up has been scrolled to."""
        item = self.widget(name)
        self.reveal(item)
        points = [point if isinstance(point, QPoint) else self.at(self.widget(point[0]), *point[1:]) for point in points]
        start = self.at(item, 60, 24)
        QTest.mousePress(self.window, Qt.LeftButton, Qt.NoModifier, start)
        for point in (start + QPoint(12, 12), *points):
            QTest.mouseMove(self.window, point)
            wait(30)
        if drop:
            QTest.mouseRelease(self.window, Qt.LeftButton, Qt.NoModifier, points[-1])
            wait(300)

    @property
    def view(self):
        return self.window.property('viewIndex')

    def saved(self):
        """What is on disk to be, among the settings."""
        store = self.registry.get_service('settings_view_model').store
        return store.gui_get('homeWidgets')


@pytest.fixture
def page(home_gui):  # noqa: F811
    window, registry, ids, warnings = home_gui
    window.resize(1100, 800)
    QTest.mouseMove(window, QPoint(20, 300))    # over the sidebar
    wait(60)
    yield Page(window, registry, ids, warnings)
    assert not warnings, warnings


# --------------------------------------------------------------------- arranging


def test_home_to_begin_with(page):
    assert page.order() == [name for name, _ in DEFAULT]
    assert page.drawn() == ['continue_listening', 'recently_added'], 'the rest has nothing to show yet'
    assert page.saved() is None
    page.edit()
    assert page.drawn() == [name for name, _ in DEFAULT]
    assert page.saved() is None, 'looking is not arranging'
    page.click('homeEdit')
    assert page.drawn() == ['continue_listening', 'recently_added']


def test_moving_resizing_hiding_and_adding_with_the_mouse(page):
    page.show('last_7_days', 'recently_added', 'library_explored')
    page.edit()
    page.click('homeResize_last_7_days')
    assert page.saved()[0] == dict(name='last_7_days', size='full')
    page.click('homeHide_recently_added')
    assert page.order() == ['last_7_days', 'library_explored']
    page.click('homeAdd_top_artists')
    assert page.order() == ['last_7_days', 'library_explored', 'top_artists']
    page.click('homeMove_top_artists')          # opens a menu, for whoever cannot drag
    menu = page.window.findChild(QObject, 'homeMoveMenu')
    wait_for(lambda: menu.property('opened'))
    page.window.findChild(QObject, 'homeMoveFirst').triggered.emit()
    page.settle()
    assert page.order() == ['top_artists', 'last_7_days', 'library_explored']
    assert [one['name'] for one in page.saved()] == page.order()


def test_all_of_it_with_the_keyboard(page):
    page.show('continue_listening', 'recently_added', 'last_7_days', 'library_explored')
    page.focus('homeEdit')
    page.key(Qt.Key_Space)
    assert page.item('homeView').property('editing')
    page.focus('homeMove_last_7_days')
    page.key(Qt.Key_Up, modifier=Qt.AltModifier)
    assert page.order() == ['continue_listening', 'last_7_days', 'recently_added', 'library_explored']
    assert page.focused() == 'homeMove_last_7_days', 'so that it can go further'
    page.key(Qt.Key_Left, Qt.Key_Left, modifier=Qt.AltModifier)     # and no further than the top
    assert page.order()[0] == 'last_7_days' and page.view == HOME, 'rather than a page back'
    page.key(Qt.Key_Right, Qt.Key_Down, modifier=Qt.AltModifier)
    assert page.order() == ['continue_listening', 'recently_added', 'last_7_days', 'library_explored']
    page.key(Qt.Key_Tab)
    assert page.focused() == 'homeResize_last_7_days'
    page.key(Qt.Key_Space)
    assert next(one for one in page.widgets.arrangement if one['name'] == 'last_7_days')['size'] == 'full'
    page.key(Qt.Key_Tab)
    assert page.focused() == 'homeHide_last_7_days'
    page.key(Qt.Key_Space)
    assert page.order() == ['continue_listening', 'recently_added', 'library_explored']
    assert page.focused() == 'homeHide_library_explored', 'the keyboard goes to the next one'
    page.key(Qt.Key_Space)
    assert page.focused() == 'homeHide_recently_added', 'or the one before at the end'
    page.focus('homeAdd_last_7_days')
    page.key(Qt.Key_Space)
    assert page.order()[-1] == 'last_7_days' and page.focused().startswith('homeAdd_')
    page.key(Qt.Key_Escape)
    assert not page.item('homeView').property('editing')
    assert page.focused() == 'homeEdit'


def test_tab_follows_the_order_on_the_page(page):
    page.show('continue_listening', 'recently_added', 'last_7_days')
    page.edit()
    page.widgets.move('last_7_days', 0)
    page.focus('homeHide_last_7_days')
    page.key(Qt.Key_Tab)
    assert page.focused() == 'homeMove_continue_listening'


def test_hiding_the_last_one_leaves_the_keyboard_somewhere(page):
    page.show('recently_added')
    page.edit()
    page.focus('homeHide_recently_added')
    page.key(Qt.Key_Space)
    assert page.order() == [] and page.focused() == 'homeEdit'


def test_the_keys_of_the_player_still_work_in_a_shelf_and_a_chart(page):
    record((page.ids[0], 0, 12, 60, PICKED), since=30)
    page.show('last_7_days', 'recently_added')
    page.home.playShelf('recently_added')
    for name in ('homeTrack_recently_added_0', 'homeWeek'):
        before = page.player.current_track_id
        page.focus(name)
        page.key(Qt.Key_Right, modifier=Qt.ControlModifier)
        assert page.player.current_track_id != before, name
    page.focus('homeTrack_recently_added_0')
    page.key(Qt.Key_Right)
    assert page.focused() == 'homeTrack_recently_added_1'
    page.key(Qt.Key_Left, Qt.Key_Left)
    assert page.focused() == 'homeTrack_recently_added_0'


def test_the_page_follows_the_keyboard_along_a_shelf(page):
    page.show('continue_listening', 'recently_added')
    page.window.resize(1100, 520)
    wait(60)
    scroll = page.item('homeScroll')

    def in_sight(name):
        card = page.item(name)
        at = card.mapToItem(scroll, QPointF())
        assert card.property('visualFocus'), name
        return at.y() >= 0 and at.y() + card.height() <= scroll.height() + 1 and 0 <= at.x() <= scroll.width() - card.width()
    page.focus('homeTrack_recently_added_0')
    assert in_sight('homeTrack_recently_added_0')
    scroll.setProperty('contentY', 0)
    for n in range(1, 8):
        page.key(Qt.Key_Right)
        wait(300)
        assert in_sight(f'homeTrack_recently_added_{n}'), n


def test_the_move_menu_with_the_keyboard(page):
    page.show('continue_listening', 'recently_added', 'last_7_days')
    page.edit()
    page.focus('homeMove_continue_listening')
    page.key(Qt.Key_Space)
    menu = page.window.findChild(QObject, 'homeMoveMenu')
    wait_for(lambda: menu.property('opened'))
    enabled = {name: page.window.findChild(QObject, name).property('enabled')
               for name in ('homeMoveFirst', 'homeMoveUp', 'homeMoveDown', 'homeMoveLast')}
    assert enabled == dict(homeMoveFirst=False, homeMoveUp=False, homeMoveDown=True, homeMoveLast=True)
    page.window.findChild(QObject, 'homeMoveLast').triggered.emit()
    page.settle()
    assert page.order() == ['recently_added', 'last_7_days', 'continue_listening']


def test_dragging(page):
    page.show('last_7_days', 'library_explored', 'recently_added')
    page.edit()
    # The first two share a row. Into the right half of the other: past it.
    page.drag('last_7_days', ('library_explored',), ('library_explored', page.widget('library_explored').width() - 30))
    assert page.order() == ['library_explored', 'last_7_days', 'recently_added']
    # A wide one takes a row of its own, over the row it is let go in the upper half of.
    page.drag('recently_added', ('library_explored', 30, 60))
    assert page.order() == ['recently_added', 'library_explored', 'last_7_days']
    assert [one['name'] for one in page.saved()] == page.order()


def test_a_drag_shows_where_it_goes_and_can_be_called_off(page):
    page.show('last_7_days', 'library_explored', 'recently_added')
    page.edit()
    mark = page.item('homeDropMark')
    assert not mark.isVisible()
    other = page.widget('library_explored')
    past = page.at(other, other.width() - 30)
    page.drag('last_7_days', past, drop=False)
    assert mark.isVisible()
    assert abs(mark.mapToScene(QPointF()).x() - other.mapToScene(QPointF(other.width(), 0)).x()) < 20
    page.key(Qt.Key_Escape)
    assert not mark.isVisible()
    QTest.mouseRelease(page.window, Qt.LeftButton, Qt.NoModifier, past)
    wait(100)
    assert page.order() == ['last_7_days', 'library_explored', 'recently_added']
    assert page.item('homeView').property('editing'), 'Escape was for the drag'
    # Letting go where it was changes nothing either.
    page.drag('last_7_days', page.at(page.widget('last_7_days'), 80, 40))
    assert page.order() == ['last_7_days', 'library_explored', 'recently_added']


def test_a_drag_to_the_edge_scrolls_the_page(page):
    page.show('recently_added', 'last_7_days', 'when_you_listen', 'rediscover', 'overlooked', 'on_rotation', 'recently_played')
    page.window.resize(1100, 560)
    page.edit()
    scroll = page.item('homeScroll')
    bottom = scroll.mapToScene(QPointF(200, scroll.height() - 6)).toPoint()
    page.drag('recently_added', bottom, drop=False)
    wait_for(lambda: scroll.property('contentY') > 150)
    page.key(Qt.Key_Escape)
    QTest.mouseRelease(page.window, Qt.LeftButton, Qt.NoModifier, bottom)
    wait(60)
    assert page.order()[0] == 'recently_added'


def test_the_list_to_add_from_stays_under_the_pointer(page):
    page.show('continue_listening', 'last_7_days')
    record(*((track, 0, 12, 60, PICKED) for track in page.ids), since=30)
    page.window.resize(1100, 640)
    page.edit()
    button = page.item('homeAdd_recently_added')
    page.reveal(button)
    at = page.at(button)
    QTest.mouseMove(page.window, at)
    wait(60)
    before = page.item('homeGallery').mapToScene(QPointF()).y()
    QTest.mouseClick(page.window, Qt.LeftButton, Qt.NoModifier, at)
    page.settle()       # it is there at once, and has its songs a moment later
    wait(300)
    assert page.order()[-1] == 'recently_added' and page.widget('recently_added').height() > 200
    assert abs(page.item('homeGallery').mapToScene(QPointF()).y() - before) < 2


def test_what_is_in_a_widget_only_looks_on_while_it_is_arranged(page):
    record((page.ids[0], 0, 12, 60, PICKED), since=30)
    page.show('last_7_days', 'top_artists', 'recently_added')
    page.edit()
    chart = page.item('homeWeek')
    today = chart.width() / 7 * 6.5
    QTest.mouseMove(page.window, page.at(chart, today, 60))
    wait(60)
    assert chart.property('hovered') == -1
    QTest.mouseClick(page.window, Qt.LeftButton, Qt.NoModifier, page.at(chart, today, 60))
    page.click('homeArtist_0')
    page.click('homeTrack_recently_added_0')
    assert page.view == HOME and not page.player.has_current_track


def test_resetting_asks_first(page):
    page.show('library_explored')
    page.widgets.hide('library_explored')
    page.settle()
    assert page.there('homeNothing')
    page.edit()
    assert page.item('homeReset').property('enabled')
    page.click('homeReset')
    dialog = page.window.findChild(QObject, 'homeResetDialog')
    assert dialog.property('visible') and page.order() == []
    dialog.confirmed.emit()
    dialog.close()
    page.settle()
    assert page.order() == [name for name, _ in DEFAULT] and page.saved() is None
    assert not page.item('homeReset').property('enabled')


def test_an_arrangement_survives_a_restart(page):
    page.show('recently_added', 'last_7_days')
    page.edit()
    page.click('homeResize_last_7_days')
    page.click('homeAdd_top_artists')
    page.click('homeEdit')
    arranged = page.widgets.saved
    # The next start: the settings as they are on disk, and a view model that knows nothing.
    store = page.registry.get_service('settings_view_model').store
    store.flush()
    kept = type(store)().gui_get('homeWidgets')
    assert kept == arranged and [one['name'] for one in kept] == ['recently_added', 'last_7_days', 'top_artists']
    page.widgets.restore(None)
    view = QQuickView(qmlEngine(page.window), None)
    component = QQmlComponent(qmlEngine(page.window))
    component.setData(b'import QtQuick\nimport App\nQtObject { Component.onCompleted: ViewPrefs.homeWidgets = SETTINGS }'.replace(
        b'SETTINGS', json.dumps(kept).encode()), QUrl.fromLocalFile(str(GUI / 'prefs.qml')))
    assert component.create() is not None, component.errorString()
    view.setSource(QUrl.fromLocalFile(str(GUI / 'views/home/HomeView.qml')))
    try:
        assert view.rootObject() is not None, view.errors()
        assert page.widgets.saved == arranged
    finally:
        shiboken6.delete(view)


def test_the_page_ends_editing_when_it_is_left(page):
    page.edit()
    page.window.setProperty('viewIndex', STATISTICS)
    wait(60)
    page.window.setProperty('viewIndex', HOME)
    wait(60)
    assert not page.item('homeView').property('editing')


# ------------------------------------------------------------- where things are


def test_halves_share_a_row_and_a_single_one_has_it_to_itself(page):
    page.show('last_7_days', 'library_explored', 'top_artists', 'recently_added')
    record((page.ids[0], 0, 12, 60, PICKED), since=30)
    page.home.refresh()
    page.settle()
    week, explored, artists, added = (page.widget(name) for name in page.order())
    assert week.y() == explored.y() and week.height() == explored.height() and explored.x() > week.x() + week.width()
    assert artists.x() == 0 and artists.width() == added.width() == explored.x() + explored.width()
    page.edit()
    wait(400)
    assert artists.width() == week.width(), 'its own size, with a place beside it'
    assert page.there('homeGap')
    page.click('homeEdit')
    page.window.resize(700, 800)
    wait(100)
    assert [item.x() for item in (week, explored, artists, added)] == [0]*4
    assert len({item.width() for item in (week, explored, artists, added)}) == 1


def test_a_widget_with_nothing_to_show_is_only_there_to_be_arranged(page):
    page.show('rediscover', 'recently_added')
    assert page.drawn() == ['recently_added'] and page.widget('recently_added').y() == 0
    page.edit()
    assert page.drawn() == ['rediscover', 'recently_added']
    assert any('played often' in text for text in written(page.widget('rediscover')))


# ----------------------------------------------------------------- holding still


def test_playing_music_never_moves_the_page_under_the_pointer(page):
    page.show('continue_listening', 'recently_played', 'jump_back_in', 'last_7_days', 'recently_added')
    before = {name: page.widget(name).mapToScene(QPointF()).y() for name in page.drawn()}
    assert list(before) == ['continue_listening', 'recently_added']
    card = page.item('homeTrack_recently_added_0')
    QTest.mouseMove(page.window, page.at(card))
    wait(60)
    QTest.mouseClick(page.window, Qt.LeftButton, Qt.NoModifier, page.at(card))
    wait(60)
    assert page.player.has_current_track
    first = card.property('cardTitle')
    record(*((track, 0, 12, 60, PICKED) for track in page.ids[:5]))
    page.home.invalidate()
    page.home._update()
    page.settle()
    assert {name: page.widget(name).mapToScene(QPointF()).y() for name in page.drawn()} == before
    assert page.item('homeTrack_recently_added_0').property('cardTitle') == first
    # Away from the page, it can come up to date.
    QTest.mouseMove(page.window, QPoint(20, 300))
    wait(60)
    assert page.drawn() == ['continue_listening', 'recently_played', 'last_7_days', 'recently_added']


def test_nor_from_under_the_keyboard(page):
    page.show('recently_played', 'recently_added')
    page.focus('homeTrack_recently_added_0')
    record(*((track, 0, 12, 60, PICKED) for track in page.ids[:5]))
    page.home.invalidate()
    page.home._update()
    page.settle()
    assert page.drawn() == ['recently_added']
    page.item('nav_Home').forceActiveFocus(Qt.TabFocusReason)
    wait(60)
    assert page.drawn() == ['recently_played', 'recently_added']


def test_continue_listening_is_as_tall_whatever_plays(page):
    page.show('continue_listening', 'recently_added')
    item, heights = page.widget('continue_listening'), []

    def look():
        wait(60)
        heights.append(item.height())
        return ' '.join(text for text in written(item) if text)
    assert 'Nothing in the queue' in look() and '8 songs' in look()
    page.click('homeShuffleAll')
    assert page.player.shuffle and page.player.current_entry()['surface'] == 'continue_listening'
    page.player.pause()
    title = page.player.current_track_title
    said = look()
    assert title in said and '7 more from Songs' in said and page.item('homeContinue').property('text') == 'Play'
    page.player.playEntries([dict(id=page.ids[0])])
    assert page.player.current_track_title in look()
    assert len(set(heights)) == 1, heights


# ---------------------------------------------------------------- playing and going


def test_play_all_of_a_shelf(page):
    page.show('recently_added')
    page.click('homePlayAll_recently_added')
    queue = page.registry.get_service('queue_manager')
    assert [e['id'] for e in queue.queue_entries()] == page.ids[::-1]
    assert page.player.current_entry()['surface'] == 'recently_added'
    assert page.registry.get_service('queue_view_model').collectionName == 'Home'


def test_the_week_opens_statistics(page):
    record((page.ids[0], 1, 12, 300, PICKED), (page.ids[1], 0, 9, 60, PICKED), since=30)
    page.show('last_7_days', 'weekly_recap')
    chart = page.item('homeWeek')
    assert [day['ms'] for day in page.home.week['days']][-2:] == [300000, 60000]
    page.click('homeWeekStatistics')
    assert page.view == STATISTICS
    stats = page.registry.get_service('stats_view_model')
    assert stats.range == 'month'
    page.window.setProperty('viewIndex', HOME)
    wait(60)
    chart.forceActiveFocus(Qt.TabFocusReason)
    page.key(Qt.Key_Left, Qt.Key_Return)
    wait_for(lambda: not stats.busy)
    assert page.view == STATISTICS and stats.range == 'week' and stats.totals['listened_ms'] == 300000


def test_the_other_widgets_lead_somewhere(page):
    record(*((track, 0, 12, 60, PICKED) for track in page.ids[:5]))
    page.show('top_artists', 'library_explored', 'when_you_listen')
    page.click('homePlayUnplayed')
    assert page.player.current_entry()['surface'] == 'library_explored'
    assert page.player.current_track_id in page.ids[5:]
    page.click('homeArtist_0')
    assert page.view == 9


def test_history_that_is_off_is_said_and_can_be_turned_on(page):
    record((page.ids[0], 0, 12, 60, PICKED))
    page.show('last_7_days', 'recently_added')
    assert not page.there('homeHistoryOff')
    activity = page.registry.get_service('activity_view_model')
    activity.privateSession = True
    page.settle()
    assert page.there('homeHistoryOff') and not page.there('homeNotice')
    page.widgets.hide('last_7_days')
    page.settle()
    assert page.there('homeNotice'), 'somebody has to say it'
    page.click('homeNoticeSettings')
    assert page.view == 5
    activity.privateSession = False


# ---------------------------------------------------------------- how it fits


@pytest.mark.parametrize('mode', ['dark', 'light'])
@pytest.mark.parametrize('width', [320, 560, 1000])
def test_it_fits_at_every_width(page, width, mode):
    from app.models.playlist import Playlist, PlaylistTrack
    from app.models.track import Album, Artist
    session = page.registry.get_service('db_session')
    artists = [Artist(name=name) for name in (
        'Boards of Canada', 'Fred again..', 'The Presidents of the United States of America', 'Caribou', 'Sigur Rós', 'Four Tet')]
    albums = [Album(name=f'Album number {n}') for n in range(15)]
    playlist = Playlist(name='A playlist with quite a long name')
    session.add_all(artists + albums + [playlist])
    chance, songs = Random(7), []
    for n in range(150):
        song = make_track(session, title=chance.choice(['Roygbiv', 'Lump', 'A song with a rather long name, and then some', 'Odessa']) + f' {n}',
                          duration_seconds=240, created_at=20240101 if n % 3 else int(date.today().strftime('%Y%m%d')))
        session.add(song)
        song.artists, song.albums = [artists[n // 25]], [albums[n // 10]]
        songs.append(song)
    session.flush()
    session.add_all(PlaylistTrack(playlist_id=playlist.id, track_id=song.id, position=n) for n, song in enumerate(songs[100:]))
    session.commit()
    songs = [int(song.id) for song in songs]
    plays = [(songs[int(abs(chance.gauss(0, 30))) % 90 // 2 * 2], chance.randrange(30), int(chance.gauss(17, 4)) % 24,
              chance.choice([12, 90, 200, 240]), chance.choice([PICKED, FOLLOWED]))
             for _ in range(500)]
    plays += [(songs[90+7*(n % 8)], 60+n, 12, 240, PICKED) for n in range(40)]
    record(*plays, since=120)
    page.registry.get_service('track_service').set_opinion(songs[:50:7], 'favorite')
    settings = page.registry.get_service('settings_view_model')
    engine = qmlEngine(page.window)
    page.window.setProperty('viewIndex', STATISTICS)        # so that only one Home is showing
    page.widgets.restore([dict(name=name) for name in ALL])
    view, component = QQuickView(engine, None), QQmlComponent(engine)
    component.setData(b'import QtQuick\nimport App\nimport Quilt.Style as S\nQtObject {'
                      b' property color ground: S.ThemeScope.instance.palette.canvas\n'
                      b' Component.onCompleted: { Appearance.themeMode = "%s"; ViewPrefs.homeWidgets = %s } }'
                      % (mode.encode(), json.dumps(page.widgets.saved).encode()), QUrl.fromLocalFile(str(GUI / 'mode.qml')))
    chosen = component.create()
    assert chosen is not None, component.errorString()
    view.setColor(chosen.property('ground'))
    view.setResizeMode(QQuickView.SizeRootObjectToView)
    view.setInitialProperties({'active': True})
    view.resize(width, 900)
    view.setSource(QUrl.fromLocalFile(str(GUI / 'views/home/HomeView.qml')))
    root = view.rootObject()
    assert root is not None, view.errors()
    view.show()
    shots = os.environ.get('KROMA_HOME_SHOTS')
    try:
        page.home.refresh()
        page.settle()
        empty = [one['name'] for one in page.widgets.arrangement if not one['filled']]
        assert empty == [] or set(empty) <= {'jump_back_in'}, empty
        for editing in (False, True):
            root.setProperty('editing', editing)
            wait(400)
            # A shelf scrolls sideways, so its cards may stick out of the page.
            stuck = [one for one in inside(root, 0, width, []) if 'homeShelf_' not in one[0]]
            assert stuck == []
            if shots:
                height = int(visual(view.contentItem(), 'homeScroll').property('contentHeight')) + 120
                view.resize(width, height)
                wait(300)
                view.grabWindow().save(str(Path(shots) / f'home-{width}-{mode}-{"edit" if editing else "view"}.png'))
                view.resize(width, 900)
    finally:
        view.close()
        shiboken6.delete(view)
        settings.setValue('themeMode', 'system')
        page.window.setProperty('viewIndex', HOME)
