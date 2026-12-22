"""The Statistics page on screen, over a real registry: reading it, moving in it, playing from it."""
from datetime import date, datetime, time as day_time, timedelta
import json
import os
import time
from pathlib import Path
from random import Random

import pytest
import shiboken6
from PySide6.QtCore import QEventLoop, QObject, QPointF, Qt, QTimer, QUrl
from PySide6.QtQml import QQmlComponent, QQmlProperty, qmlEngine
from PySide6.QtQuick import QQuickItem, QQuickView
from PySide6.QtTest import QTest

from app.activity.store import ActivityStore
from app.utils.library_paths import activity_db_path
from conftest import GUI, gui_engine, make_track
from nocturne_shell import wait
from test_activity_store import play
from test_home_qml import home_gui, visual  # noqa: F401
from test_quilt_browse_panels import js

STATISTICS, HISTORY, HOME = 21, 15, 13


def wait_for(predicate, timeout=5):
    """In an event loop, as the application runs. ``QTest.qWait`` holds the GIL while
    it waits, and a page that is read on another thread then takes seconds."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline and not predicate():
        loop = QEventLoop()
        QTimer.singleShot(20, loop.quit)
        loop.exec()
    assert predicate()


def moment(days_ago, hour, minute=0):
    return datetime.combine(date.today() - timedelta(days=days_ago), day_time(hour, minute)).astimezone()


def record(*plays, since=10):
    """Put plays into the history: ``(track id, days ago, hour, seconds, how)``."""
    store = ActivityStore(activity_db_path())
    with store.conn:
        store.conn.execute("UPDATE meta SET value=? WHERE key='tracking_since'",
                           (str(int(moment(since, 0).timestamp()*1000)),))
        for number, (track, days_ago, hour, seconds, how) in enumerate(plays):
            when = moment(days_ago, hour, number % 60)
            item = store.resolve_item('track', track, f'Track {track}', 'Home artist', duration_s=180)
            row = play(store, key=f'stats:{number}', item=item, start=int(when.timestamp()*1000), listened=seconds*1000)
            row.update(local_day=int(when.strftime('%Y%m%d')), utc_offset_min=int(when.utcoffset().total_seconds()//60), **how)
            store.finalize_play(row)
    store.conn.close()


def written(item):
    """The text drawn in an item, which is not always what its properties hold."""
    found = [item.property('text')] if item.metaObject().className().startswith('Label') else []
    return found + [text for child in item.childItems() if child.isVisible() for text in written(child)]


class Page:
    def __init__(self, window, registry, ids, warnings):
        self.window, self.registry, self.ids, self.warnings = window, registry, ids, warnings
        self.stats = registry.get_service('stats_view_model')
        self.player = registry.get_service('player_view_model')

    def item(self, name):
        found = visual(self.window.contentItem(), name)
        assert found is not None, name
        return found

    def settle(self):
        wait_for(lambda: not self.stats.busy)
        wait(40)

    def open(self, kind='all'):
        self.click('nav_Statistics')
        self.stats.setRange(kind)
        self.settle()
        return self

    def click(self, name, x=None, y=None):
        item = self.item(name)
        self.show(item)
        at = item.mapToScene(QPointF(item.width()/2 if x is None else x, item.height()/2 if y is None else y))
        QTest.mouseClick(self.window, Qt.LeftButton, Qt.NoModifier, at.toPoint())
        wait(60)

    def show(self, item):
        """Scroll to it."""
        flick = visual(self.window.contentItem(), 'statsScroll')
        if flick is None or not flick.isVisible() or not flick.isAncestorOf(item):
            return
        top = item.mapToItem(flick.property('contentItem'), QPointF()).y()
        most = max(0, flick.property('contentHeight') - flick.height())
        flick.setProperty('contentY', min(most, max(0, top - 20)))
        wait(30)

    def focus(self, name):
        item = self.item(name)
        item.forceActiveFocus(Qt.TabFocusReason)
        wait(30)
        return item

    def key(self, *keys):
        for key in keys:
            QTest.keyClick(self.window, key)
        wait(40)

    @property
    def view(self):
        return self.window.property('viewIndex')

    def palette(self, name):
        return QQmlProperty(self.item('statsHours'), f'theme.palette.{name}').read()

    def dialog(self):
        return self.window.findChild(QObject, 'statsListDialog')


@pytest.fixture
def page(home_gui):  # noqa: F811
    window, registry, ids, warnings = home_gui
    window.resize(1100, 800)
    wait(60)
    yield Page(window, registry, ids, warnings)
    assert not warnings, warnings


PICKED, FOLLOWED = {}, dict(intent='context', context_kind='library')


# ------------------------------------------------------------- getting there


def test_the_sidebar_opens_it_and_history_is_under_it(page):
    record((page.ids[0], 0, 12, 60, PICKED))
    home, entry = (page.item(name).mapToScene(QPointF()).y() for name in ('nav_Home', 'nav_Statistics'))
    assert 0 < entry - home < 2*page.item('nav_Home').height()
    page.click('nav_Statistics')
    assert page.view == STATISTICS and page.item('statisticsView').isVisible()
    assert page.item('nav_Statistics').property('selected')
    page.click('statsHistoryButton')
    assert page.view == HISTORY and page.item('nav_Statistics').property('selected')
    page.item('activityHistoryView').backRequested.emit()
    wait(60)
    assert page.view == STATISTICS


def test_the_recap_on_home_opens_last_week(page):
    today = date.today()
    monday = today.weekday() + 7
    record(*((page.ids[n % 8], monday - n % 5, 12, 180, PICKED) for n in range(12)), since=monday+14)
    home = page.registry.get_service('home_view_model')
    home.widgets.restore([dict(name='weekly_recap')])
    wait_for(lambda: bool(home.recap))
    wait(40)
    page.item('weeklyRecapButton').clicked.emit()
    page.settle()
    assert page.view == STATISTICS and page.stats.range == 'week'
    assert page.stats.totals['listened_ms'] == home.recap['ms'] == 12*180000
    assert not page.window.findChildren(QObject, 'weeklyRecapDialog')


# -------------------------------------------------------- reading and choosing


def test_a_bar_is_chosen_by_mouse_or_by_keyboard(page):
    record((page.ids[0], 3, 12, 60, PICKED), (page.ids[1], 0, 9, 90, PICKED))
    page.open()
    chart = page.item('statsTimeline')
    assert len(js(chart.property('bars'))) == 11
    step = chart.width() / 11
    page.click('statsTimeline', x=step*7.5, y=60)
    page.settle()
    assert page.stats.focus == 7 and page.stats.totals['listened_ms'] == 60000
    assert page.item('statsFocus').isVisible()
    page.click('statsClearFocus')
    page.settle()
    assert page.stats.focus == -1 and not page.item('statsFocus').isVisible()

    page.focus('statsTimeline')
    page.key(Qt.Key_End, Qt.Key_Left)
    assert chart.property('current') == 9
    assert 'nothing played' in chart.property('reading')
    page.key(Qt.Key_Return)         # there is nothing to see there
    assert page.stats.focus == -1
    page.key(Qt.Key_Right)
    assert '2 min' in chart.property('reading')
    page.key(Qt.Key_Return)
    page.settle()
    assert page.stats.focus == 10 and page.stats.totals['listened_ms'] == 90000
    # The keyboard is still where it was, though everything around it was read again.
    assert chart.hasActiveFocus() and chart.property('current') == 10
    page.key(Qt.Key_Space)
    page.settle()
    assert page.stats.focus == -1
    assert not page.player.is_playing


def test_the_songs_of_an_hour_by_keyboard(page):
    record((page.ids[0], 0, 9, 60, PICKED), (page.ids[1], 0, 21, 90, PICKED))
    page.open()
    grid = page.focus('statsHours')
    page.key(Qt.Key_Home)
    for _ in range(date.today().weekday()):
        page.key(Qt.Key_Down)
    page.key(*[Qt.Key_Right]*9)
    assert grid.property('current') == date.today().weekday()*24 + 9
    assert '1 min' in grid.property('reading')
    ring = visual(grid, 'chartMark')
    assert ring.isVisible() and page.palette('text') == QQmlProperty(ring, 'border.color').read()
    page.key(Qt.Key_Return)
    wait_for(lambda: page.dialog().property('opened'))
    assert page.stats.list.rowCount() == 1
    page.key(Qt.Key_Return)
    assert page.player.current_track_id == page.ids[0]
    assert page.player.currentSourceType == 'statistics'
    page.key(Qt.Key_Escape)
    wait_for(lambda: not page.dialog().property('visible'))
    assert grid.hasActiveFocus()


def test_the_songs_of_a_release_year_and_of_a_genre(page):
    from app.models.track import Genre, Track
    session = page.registry.get_service('db_session')
    house = Genre(name='House')
    session.add(house)
    for track, year in zip(page.ids, (2019, 2021)):
        session.get(Track, track).release_date = year*10000
        session.get(Track, track).genres = [house]
    session.commit()
    record((page.ids[0], 0, 9, 60, PICKED), (page.ids[1], 0, 21, 90, PICKED))
    page.open()
    chart = page.focus('statsYears')
    assert [bar['label'] for bar in js(chart.property('bars'))] == ['2019', '2020', '2021']
    page.key(Qt.Key_Home, Qt.Key_Return)
    wait_for(lambda: page.dialog().property('opened'))
    assert page.stats.listTitle == 'Released in 2019' and page.stats.list.rowCount() == 1
    page.key(Qt.Key_Escape)
    wait_for(lambda: not page.dialog().property('visible'))
    assert chart.hasActiveFocus()
    page.click('statsGenre_0')
    wait_for(lambda: page.dialog().property('opened'))
    assert page.stats.listTitle == 'House' and page.stats.list.rowCount() == 2


def test_the_most_played(page):
    record(*((track, 0, 12, 60+n*10, PICKED) for n, track in enumerate(page.ids)))
    page.open()
    artist = page.registry.get_service('artists_view_model')
    page.stats.rankedKind = 'songs'
    wait(40)
    page.click('statsRanked_0')
    assert page.player.current_track_id == page.ids[-1]
    page.click('statsPlayRanking')
    assert len(page.registry.get_service('queue_manager').queue_entries()) >= 8
    page.click('statsShowRanking')
    wait_for(lambda: page.dialog().property('opened'))
    listing = page.window.findChild(QQuickItem, 'statsList')
    assert listing.property('count') == 8
    assert {'Home track 7', '2 min · 1 play'} <= set(written(listing))
    page.key(Qt.Key_Escape)
    wait_for(lambda: not page.dialog().property('visible'))
    page.stats.rankedKind = 'artists'
    wait(40)
    page.click('statsRanked_0')
    assert page.view == 9 and artist is not None
    assert page.registry.get_service('artist_edit_view_model').name == 'Home artist'


def test_a_deleted_song_keeps_its_place(page):
    from app.models.track import Track
    record((page.ids[0], 0, 12, 90, PICKED), (page.ids[1], 0, 13, 60, PICKED))
    session = page.registry.get_service('db_session')
    session.delete(session.get(Track, page.ids[0]))
    session.commit()
    page.open()
    page.stats.rankedKind = 'songs'
    wait(40)
    row = page.item('statsRanked_0')
    assert not row.isEnabled()
    assert {'Track 1', 'No longer in your library'} <= set(written(row))
    page.click('statsPlayRanking')
    assert page.player.current_track_id == page.ids[1]


def test_opening_an_artist_from_the_whole_list_closes_it(page):
    record((page.ids[0], 0, 12, 60, PICKED))
    page.open()
    page.click('statsShowRanking')
    wait_for(lambda: page.dialog().property('opened'))
    page.key(Qt.Key_Return)
    wait_for(lambda: not page.dialog().property('visible'))
    assert page.view == 9


def test_tab_reaches_every_chart(page):
    record((page.ids[0], 0, 12, 60, PICKED), (page.ids[1], 0, 13, 60, FOLLOWED))
    page.open()
    page.focus('statsRange')
    seen = set()
    for _ in range(40):
        page.key(Qt.Key_Tab)
        item = page.window.activeFocusItem()
        while item is not None and not item.objectName():
            item = item.parentItem()
        if item is not None:
            seen.add(item.objectName())
    # Release years are left out: these songs have none, so there is no chart of them.
    assert {'statsTimeline', 'statsRankedKind', 'statsRanked_0', 'statsPlayRanking', 'statsShowRanking',
            'statsPlayUnplayed', 'statsHours'} <= seen
    assert 'statsYears' not in seen


def test_moving_with_the_keyboard_scrolls_the_page(page):
    record((page.ids[0], 0, 12, 60, PICKED))
    page.window.resize(1000, 520)
    page.open()
    flick = page.item('statsScroll')
    assert flick.property('contentY') == 0
    grid = page.focus('statsHours')
    wait(60)
    top = grid.mapToItem(flick, QPointF()).y()
    assert 0 <= top and top + min(grid.height(), flick.height()) <= flick.height() + 1


# ------------------------------------------------------------------ without any


def test_before_there_is_any_history(page):
    page.open('month')
    assert page.item('statsEmpty').isVisible()
    assert not page.item('statsRankingCard').isVisible() and not page.item('statsHoursCard').isVisible()
    # What has not been played is worth showing from the first day.
    assert page.item('statsPlayUnplayed').isVisible()


def test_clearing_history_while_it_is_open(page):
    record((page.ids[0], 0, 12, 60, PICKED))
    page.open()
    page.click('statsShowRanking')
    wait_for(lambda: page.dialog().property('opened'))
    activity = page.registry.get_service('activity_view_model')
    activity.clearHistory('everything')
    wait_for(lambda: not activity.busy and page.stats.empty)
    wait_for(lambda: not page.dialog().property('visible'))
    page.settle()
    assert page.item('statsEmpty').isVisible()


# ------------------------------------------------------------------- how it fits


def inside(item, left, right, found, path=''):
    """Every visible piece of text or chart that sticks out sideways."""
    for child in item.childItems():
        if not child.isVisible() or not child.width() or not child.height():
            continue
        name = f"{path}/{child.objectName() or child.metaObject().className().split('_QML')[0]}"
        x = child.mapToScene(QPointF()).x()
        if x < left - .5 or x + child.width() > right + .5:
            found.append((name, child.property('text'), round(x), round(x + child.width())))
        inside(child, left, right, found, name)
    return found


CARDS = ['statsTimelineCard', 'statsRankingCard', 'statsStartsCard', 'statsExploredCard', 'statsHoursCard',
         'statsYearsCard', 'statsGenresCard', 'statsSuggestionsCard']


@pytest.mark.parametrize('mode', ['dark', 'light'])
@pytest.mark.parametrize('width', [320, 560, 1000])
def test_it_fits_at_every_width(page, width, mode, tmp_path):
    from app.models.track import Artist, Genre
    session = page.registry.get_service('db_session')
    artists = [Artist(name=name) for name in (
        'Boards of Canada', 'Fred again..', 'The Presidents of the United States of America', 'Caribou', 'Sigur Rós',
        'Four Tet', 'Little Simz', 'Khruangbin', 'Jon Hopkins', 'Bonobo')]
    genres = [Genre(name=name) for name in ('Electronic', 'Indie Rock', 'Hip-Hop', 'Ambient')]
    session.add_all(artists + genres)
    chance = Random(7)
    songs = []
    for n in range(80):
        song = make_track(session, title=chance.choice(['Roygbiv', 'Lump', 'A song with a rather long name, and then some', 'Odessa']) + f' {n}',
                          duration_seconds=240, album=f'Album number {n // 8}',
                          release_date=(1996 + n % 27)*10000 if n % 9 else None)
        session.add(song)
        song.artists, song.genres = [artists[n // 8]], [genres[n % 4]]
        songs.append(song)
    session.commit()
    songs = [int(song.id) for song in songs]
    hows = [PICKED, FOLLOWED, dict(intent='queued'), dict(intent='context', context_kind='autoplay'),
            dict(intent='context', context_kind='album', shuffled=1), dict(intent='context', context_kind='album', shuffled=0)]
    record(*((songs[int(abs(chance.gauss(0, 22))) % 80], chance.randrange(45), int(chance.gauss(17, 4)) % 24,
              chance.choice([12, 90, 200, 240]), chance.choices(hows, [3, 2, 1, 4, 5, 2])[0]) for _ in range(700)), since=60)
    show_suggestions(songs[60:], 'more_from_artists')
    show_suggestions(songs[:40])
    settings = page.registry.get_service('settings_view_model')
    engine = qmlEngine(page.window)
    view = QQuickView(engine, None)
    component = QQmlComponent(engine)
    component.setData(b'import QtQuick\nimport App\nimport Quilt.Style as S\nQtObject {'
                      b' property color ground: S.ThemeScope.instance.palette.canvas\n'
                      b' Component.onCompleted: Appearance.themeMode = "%s" }' % mode.encode(),
                      QUrl.fromLocalFile(str(GUI / 'mode.qml')))
    chosen = component.create()
    assert chosen is not None, component.errorString()
    view.setColor(chosen.property('ground'))
    view.setResizeMode(QQuickView.SizeRootObjectToView)
    view.setInitialProperties({'active': True})
    view.resize(width, 900)
    view.setSource(QUrl.fromLocalFile(str(GUI / 'views/statistics/StatisticsView.qml')))
    assert view.rootObject() is not None, view.errors()
    view.show()
    try:
        for kind in ('month', 'week', 'all'):
            page.stats.setRange(kind)
            for ranked in ('songs', 'artists'):
                page.stats.rankedKind = ranked
                page.settle()
                assert page.stats.state == 'ready' and not page.stats.empty
                assert inside(view.rootObject(), 0, width, []) == []
                assert all(visual(view.rootObject(), name).isVisible() for name in CARDS)
            shots = os.environ.get('KROMA_STATS_SHOTS')
            if shots:
                height = int(visual(view.contentItem(), 'statsScroll').property('contentHeight')) + 160
                view.resize(width, height)
                wait(200)
                view.grabWindow().save(str(Path(shots) / f'stats-{width}-{mode}-{kind}.png'))
                view.resize(width, 900)
    finally:
        view.close()
        shiboken6.delete(view)
        settings.setValue('themeMode', 'system')


def show_suggestions(songs, surface='picks'):
    """Have them seen today as suggestions, and every play be from there."""
    store, today = ActivityStore(activity_db_path()), int(date.today().strftime('%Y%m%d'))
    with store.conn:
        store.add_suggestions([dict(local_day=today, surface=surface, reason='', item=dict(kind='track', library_id=i)) for i in songs], at=1)
        for song in songs:
            store.mark_seen(today, surface, 'track', song, 2)
        store.conn.execute('UPDATE plays SET surface=?', (surface,))
    store.conn.close()


def test_suggestions_are_there_once_any_were_seen(page):
    record((page.ids[0], 0, 12, 60, PICKED))
    page.open()
    card = page.item('statsSuggestionsCard')
    assert not card.isVisible()
    show_suggestions(page.ids[:4])
    page.stats.refresh()
    page.settle()
    assert card.isVisible()
    said = written(card)
    assert {'Suggestions', 'Picks for today', '25%', '4 seen, 1 played, 0 finished'} <= set(said), said


# ----------------------------------------------------------------- saved layouts


def layouts(window):
    dock = window.findChild(QQuickItem, 'nocturneDock')
    return dock, js(dock.snapshot())


def test_a_saved_layout_only_names_it_when_it_is_open(page):
    """An earlier version turns down a layout with a panel it does not know."""
    dock, state = layouts(page.window)
    assert 'statistics' not in json.dumps(state)
    page.open()
    dock, state = layouts(page.window)
    assert state['layout']['main']['tabs'] == ['statistics'] and state['mainView'] == 'statistics'


def test_a_layout_from_before_it_opens_as_it_was(page):
    """As v1.4.0 wrote it: every panel it knew is open or listed as closed."""
    known = ['lyrics', 'queue', 'search', 'playlists', 'songs', 'settings', 'backing', 'trackEditor', 'import', 'artist',
             'artistEditor', 'album', 'albumEditor', 'home', 'source', 'history', 'artists', 'albums', 'details', 'artwork']
    main = dict(row=[dict(tabs=['songs', 'home'], current='songs', size=.6), dict(tabs=['queue'], current='queue', size=.4)])
    dock, state = layouts(page.window)
    state.update(mainView='songs', preset='', layout=dict(version=1, main=main, windows=[], closed=[
        one for one in known if one not in ('songs', 'home', 'queue')]))
    component = QQmlComponent(qmlEngine(page.window))
    component.setData(b'import QtQuick\nimport "components/docking/Workspace.js" as W\n'
                      b'QtObject { function check(text) { return W.valid(W.migrate(JSON.parse(text), "home")) } }',
                      QUrl.fromLocalFile(str(GUI / 'check.qml')))
    checker = component.create()
    assert checker is not None, component.errorString()
    assert checker.check(json.dumps(state))
    assert dock.apply(state, False) is not False
    wait(80)
    after = layouts(page.window)[1]
    assert [group['tabs'] for group in after['layout']['main']['row']] == [['songs', 'home'], ['queue']]
    assert sorted(after['layout']['closed']) == sorted(state['layout']['closed'])


# ---------------------------------------------------------------------- the words


def test_durations_never_say_sixty_minutes(qml_settings):
    engine = gui_engine()
    component = QQmlComponent(engine)
    component.setData(b'import QtQuick\nimport App\nQtObject {\n'
                      b' function long(s) { return Fmt.longDuration(s) }\n function brief(s) { return Fmt.briefDuration(s) } }',
                      QUrl.fromLocalFile(str(GUI / 'words.qml')))
    words = component.create()
    assert words is not None, component.errorString()
    assert [words.long(s) for s in (0, 59, 60, 3569, 3570, 3600, 7170, 218220)] == [
        '0 sec', '59 sec', '1 min', '59 min', '1 hr', '1 hr', '2 hr', '60 hr 37 min']
    assert [words.brief(s) for s in (0, 30, 3600, 7170, 218220)] == ['0m', '1m', '1h', '2h', '60h 37m']
