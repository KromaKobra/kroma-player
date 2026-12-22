"""The Statistics page: which days it is about, what it shows of them, and playing it."""
import calendar
from datetime import date, timedelta

from PySide6.QtCore import QLocale, QObject, Property, QTime, QTimer, Signal, Slot

from app.activity.stats import KINDS, Song, StatsSnapshot, build_stats, period, ranked, songs_at
from app.activity.widgets import BY_NAME
from app.viewmodels.days import day_span, full_day
from app.viewmodels.reader import Reader
from app.viewmodels.rows_model import RowsModel

TOP = 8     # of a ranking are on the page; the rest is one press away
RANKED = {'artists': 'Artists', 'songs': 'Songs', 'albums': 'Albums'}
START_NAMES = {
    'picked': 'You picked it', 'queued': 'You queued it', 'collection': 'Album, artist or playlist',
    'list': 'Song lists and search', 'autoplay': 'Autoplay'}
ROW = ('title', 'subtitle', 'coverHash', 'listenedMs', 'plays', 'share', 'kind', 'available')
LIBRARY_EVENTS = ('track.added', 'track.updated', 'track.deleted', 'artist.updated', 'artist.deleted',
                  'album.created', 'album.updated', 'album.deleted')


def _hour_name(hour):
    locale = QLocale()
    twelve = 'AP' in locale.timeFormat(QLocale.ShortFormat).upper()
    return locale.toString(QTime(hour, 0), 'h AP' if twelve else 'HH:mm')


def _percentages(values):
    """Whole percentages that add up to 100, the largest remainders rounded up."""
    total = sum(values)
    if not total:
        return [0]*len(values)
    exact = [100*value/total for value in values]
    whole = [int(value) for value in exact]
    for n in sorted(range(len(values)), key=lambda n: whole[n]-exact[n])[:100-sum(whole)]:
        whole[n] += 1
    return whole


class StatsViewModel(QObject):
    changed = Signal()
    list_ready = Signal()
    list_closed = Signal()
    open_requested = Signal(str, int)
    _library_changed = Signal()

    def __init__(self, paths, event_bus, activity, player, parent=None):
        super().__init__(parent)
        self.paths, self.activity, self.player = paths, activity, player
        self._bus = event_bus
        # What is asked for. A day of None is the present one, and stays that.
        self._kind, self._day, self._focus = 'month', None, None
        # What is shown, and what had been asked for when it was.
        self._page, self._shown = StatsSnapshot(), None
        self._state = 'loading'
        self._by, self._ranked_kind = 'time', 'artists'
        self._ranked = []
        self._list, self._listed, self._list_title, self._list_note = RowsModel(ROW, self), [], '', ''
        self._active, self._stale, self._closed = False, True, False
        self._today = date.today()
        self._hour_names = [_hour_name(hour) for hour in range(24)]
        self._pages, self._lists = Reader(self), Reader(self)
        self._pages.answered.connect(self._on_page)
        self._pages.failed.connect(self._on_failed)
        self._lists.answered.connect(self._on_songs)
        self._lists.failed.connect(self._on_failed)
        self._debounce = QTimer(self)
        self._debounce.setInterval(2000)
        self._debounce.setSingleShot(True)
        self._debounce.timeout.connect(self._update)
        self._calendar = QTimer(self)
        self._calendar.setInterval(60000)
        self._calendar.timeout.connect(self._check_day)
        self._calendar.start()
        activity.history_changed.connect(self.invalidate)
        activity.suggestions_seen.connect(self.invalidate)
        activity.cleared_all.connect(self._cleared)
        activity.clear_finished.connect(self.refresh)
        self._library_changed.connect(self.invalidate)
        for name in LIBRARY_EVENTS:
            event_bus.subscribe(name, lambda *args, **kwargs: self._library_changed.emit())

    # ------------------------------------------------------------- reading it

    @property
    def busy(self):
        return self._pages.busy or self._lists.busy

    @Slot(bool)
    def setActive(self, active):
        self._active = bool(active)
        self._check_day()
        self._update()

    @Slot()
    def invalidate(self):
        self._stale = True
        if self._active and not self._closed:
            self._debounce.start()

    @Slot()
    def refresh(self):
        self._stale = True
        self._update()

    @Slot()
    def _update(self):
        """Read what is asked for, if that is not what is shown already."""
        if self._closed or not self._active or not self._stale:
            return
        self._debounce.stop()
        self._stale = False
        kind, day, focus, today = self._kind, self._day, self._focus, date.today()
        self._asked = (kind, day)
        self._pages.ask(lambda cancel: build_stats(
            self.paths, kind, day=day, focus=focus, today=today, cancel=cancel))

    @Slot(object)
    def _on_page(self, page):
        self._page, self._shown = page, self._asked
        self._state = 'unavailable' if page.reason else 'ready'
        self._rank()
        self.changed.emit()

    @Slot()
    def _on_failed(self):
        self._stale = True
        self._state = 'error'
        self.changed.emit()

    @Slot()
    def _check_day(self):
        if date.today() != self._today:
            self._today = date.today()
            self.refresh()

    @Slot()
    def _cleared(self):
        self._pages.stop()
        self._lists.stop()
        self._page, self._shown, self._focus, self._day = StatsSnapshot(kind=self._kind), None, None, None
        self._rank()
        self._show([], '', '')
        self.list_closed.emit()
        self.changed.emit()

    @Property(str, notify=changed)
    def state(self):
        """``loading`` until the first answer, then ``ready``, ``unavailable`` or ``error``."""
        return self._state

    @Property(str, notify=changed)
    def message(self):
        return ('Statistics could not be read. Try refreshing.' if self._state == 'error' else self._page.reason)

    # --------------------------------------------------------------- the range

    @Property(str, notify=changed)
    def range(self):
        return self._kind

    @Property(str, notify=changed)
    def title(self):
        first, last = self._page.first, self._page.last
        if first is None:
            return ''
        return {'week': lambda: day_span(first, last), 'month': lambda: f'{first:%B} {first.year}',
                'year': lambda: str(first.year), 'all': lambda: f'Since {full_day(first)}'}[self._page.kind]()

    def _asked_period(self):
        """The first and last day of what is asked for, which may not be shown yet."""
        today = date.today()
        return (self._page.began or today, today) if self._kind == 'all' else period(self._kind, self._day or today)

    def _beside(self, by):
        """A day in the period before or after, or None if there is nothing there."""
        first, last = self._asked_period()
        if self._kind == 'all' or self._page.began is None:
            return None
        if by < 0:
            return first - timedelta(days=1) if first > self._page.began else None
        return last + timedelta(days=1) if last < date.today() else None

    @Property(bool, notify=changed)
    def canGoBack(self):
        return self._beside(-1) is not None

    @Property(bool, notify=changed)
    def canGoForward(self):
        return self._beside(1) is not None

    def _go(self, kind, day, focus=None):
        """*day* is any in the period wanted, and *focus* the first of a bar in it."""
        self._kind, self._focus = kind, focus
        current = day is None or kind == 'all' or period(kind, day)[1] >= date.today()
        self._day = None if current else day
        self.refresh()
        self.changed.emit()

    @Slot(str)
    def setRange(self, kind):
        """Another length of time, around what was being looked at."""
        if kind not in KINDS or kind == self._kind:
            return
        last = self._asked_period()[1]
        self._go(kind, self._focus or (last if last < date.today() else None))

    @Slot(int)
    def step(self, by):
        day = self._beside(by)
        if day is not None:
            self._go(self._kind, day)

    @Slot()
    def showLastWeek(self):
        today = date.today()
        self._go('week', today - timedelta(days=today.weekday()+1))

    @Slot(str)
    def showDay(self, day):
        """One day of its week, as in ``2026-12-13``."""
        try:
            day = date.fromisoformat(day)
        except ValueError:
            return
        self._go('week', day, focus=day)

    @Slot(int)
    def selectBar(self, index):
        """Make the page about one bar, or about all of them again if it was already."""
        bars = self._page.timeline
        if not 0 <= index < len(bars) or not bars[index]['ms'] or self._shown != (self._kind, self._day):
            return
        first = bars[index]['first']
        self._focus = None if self._focus == first else first
        self.refresh()

    @Slot()
    def clearFocus(self):
        if self._focus is not None:
            self._focus = None
            self.refresh()

    # ------------------------------------------------------------ what it says

    @Property(int, notify=changed)
    def focus(self):
        return self._page.focus

    @Property(str, notify=changed)
    def focusTitle(self):
        return self._bar_name(self._page.timeline[self._page.focus]) if self._page.focus >= 0 else ''

    @Property(bool, notify=changed)
    def empty(self):
        return not self._page.totals.get('listened_ms')

    @Property('QVariantMap', notify=changed)
    def totals(self):
        return self._page.totals

    @Property('QVariantMap', notify=changed)
    def change(self):
        change = self._page.change
        return dict(ms=change['ms'], range=day_span(change['first'], change['last'], change['last'].year != date.today().year)
                    ) if change else {}

    def _bar_name(self, bar):
        day, unit = bar['first'], self._page.unit
        if unit == 'day':
            return f'{day:%A}, {day:%B} {day.day}' + (f', {day.year}' if day.year != date.today().year else '')
        return f'{day:%B} {day.year}' if unit == 'month' else str(day.year)

    def _bar_label(self, bar):
        day, unit, kind = bar['first'], self._page.unit, self._page.kind
        if unit == 'day':
            return f'{day:%a}' if kind == 'week' else str(day.day) if kind == 'month' else f'{day:%b} {day.day}'
        new_year = kind == 'all' and day.month == 1
        return str(day.year) if unit == 'year' or new_year else f'{day:%b}'

    @Property('QVariantList', notify=changed)
    def timeline(self):
        return [dict(label=self._bar_label(bar), name=self._bar_name(bar), ms=bar['ms'], state=bar['state'])
                for bar in self._page.timeline]

    @Property(str, notify=changed)
    def unit(self):
        return self._page.unit

    @Property('QVariantList', notify=changed)
    def starts(self):
        shares = _percentages([start['ms'] for start in self._page.starts])
        return [dict(key=start['key'], name=START_NAMES[start['key']], ms=start['ms'], percent=share)
                for start, share in zip(self._page.starts, shares)]

    @Property('QVariantMap', notify=changed)
    def shuffle(self):
        return self._page.shuffle

    @Property('QVariantList', constant=True)
    def hourNames(self):
        return self._hour_names

    @Property('QVariantList', constant=True)
    def dayNames(self):
        return list(calendar.day_name)

    @Property('QVariantList', notify=changed)
    def hours(self):
        """Milliseconds for each hour of the week, from midnight on Monday."""
        return [ms for day in self._page.hours for ms in day]

    @Property(str, notify=changed)
    def busiest(self):
        hours = self.hours
        if not any(hours):
            return ''
        weekday, hour = divmod(hours.index(max(hours)), 24)
        return f'{calendar.day_name[weekday]}s around {self._hour_names[hour]}'

    @Property('QVariantList', notify=changed)
    def years(self):
        return [dict(name=year.name, label='≤'*year.name.endswith(' and earlier') + year.name.split()[0], ms=year.listened_ms)
                for year in self._page.years]

    @Property(float, notify=changed)
    def undatedMs(self):
        return self._page.undated_ms

    @Property('QVariantList', notify=changed)
    def genres(self):
        return self._rows(self._page.genres[:TOP], 'time')

    @Property('QVariantMap', notify=changed)
    def explored(self):
        explored = self._page.explored
        return dict(explored, since=full_day(explored['since']), unplayed=len(explored['unplayed'])) if explored else {}

    @Property('QVariantList', notify=changed)
    def suggestions(self):
        """What came of the suggestions of each widget. ``finished`` is -1 where that says nothing."""
        return [dict(title=BY_NAME[one['key']].title, seen=one['seen'], played=one['played'],
                     finished=-1 if one['finished'] is None else one['finished'], percent=round(100*one['played']/one['seen']))
                for one in self._page.suggestions if one['key'] in BY_NAME]

    @Property(str, notify=changed)
    def clearedBefore(self):
        return full_day(self._page.cleared_before) if self._page.cleared_before else ''

    # ------------------------------------------------------------- most played

    def _rank(self):
        self._ranked = ranked(getattr(self._page, self._ranked_kind), self._by)

    @staticmethod
    def _rows(entries, by, kind=None):
        """Entries as QML reads them. A share is of the first, which has the most."""
        value = (lambda e: e.plays) if by == 'plays' else (lambda e: e.listened_ms)
        most = max(map(value, entries), default=0) or 1
        return [dict(title=e.name, subtitle=e.subtitle, coverHash=e.cover, listenedMs=e.listened_ms, plays=e.plays,
                     share=value(e)/most, kind='song' if isinstance(e, Song) else kind or '', available=e.id is not None)
                for e in entries]

    @Property(str, notify=changed)
    def rankedKind(self):
        return self._ranked_kind

    @rankedKind.setter
    def rankedKind(self, kind):
        if kind in RANKED and kind != self._ranked_kind:
            self._ranked_kind = kind
            self._rank()
            self.changed.emit()

    @Property(str, notify=changed)
    def rankedBy(self):
        return self._by

    @rankedBy.setter
    def rankedBy(self, by):
        if by in ('time', 'plays') and by != self._by:
            self._by = by
            self._rank()
            self.changed.emit()

    @Property('QVariantList', notify=changed)
    def ranking(self):
        return self._rows(self._ranked[:TOP], self._by, self._ranked_kind[:-1])

    @Property(int, notify=changed)
    def rankingCount(self):
        return len(self._ranked)

    @Slot(int)
    def activateRanked(self, index):
        self._activate(self._ranked[:TOP], index, self._ranked_kind[:-1])

    # --------------------------------------------------- lists, and playing them

    def _activate(self, entries, index, kind):
        if not 0 <= index < len(entries) or entries[index].id is None:
            return
        if isinstance(entries[index], Song):
            self.player.playEntries(self._entries([entries[index].id]))
        elif kind:
            self.open_requested.emit(kind, entries[index].id)

    @staticmethod
    def _entries(ids):
        return [dict(id=identifier, sourceType='statistics') for identifier in ids]

    def _play(self, entries):
        """Every song behind these that is still here, once each."""
        songs = [song for entry in entries for song in
                 ([entry] if isinstance(entry, Song) else ranked(entry.songs, self._by))]
        ids = list(dict.fromkeys(song.id for song in songs if song.id is not None))
        if ids:
            self.player.playCollection(self._entries(ids))

    @Slot()
    def playRanking(self):
        self._play(self._ranked[:TOP])

    @Slot()
    def playUnplayed(self):
        ids = self._page.explored.get('unplayed')
        if ids:
            self.player.playCollection(self._entries(ids))

    @Property(QObject, constant=True)
    def list(self):
        return self._list

    @Property(str, notify=list_ready)
    def listTitle(self):
        return self._list_title

    @Property(str, notify=list_ready)
    def listNote(self):
        return self._list_note

    @Property(bool, notify=list_ready)
    def listPlayable(self):
        return any(song.id is not None for entry in self._listed for song in ([entry] if isinstance(entry, Song) else entry.songs))

    def _show(self, entries, title, note, by='time', kind=''):
        self._listed, self._list_title, self._list_note, self._list_kind = entries, title, note, kind
        self._list.set_rows(self._rows(entries, by, kind))

    def _open(self, *args, **kwargs):
        self._lists.stop()
        self._show(*args, **kwargs)
        self.list_ready.emit()

    @Slot()
    def showRanking(self):
        if self._ranked:
            self._open(self._ranked, RANKED[self._ranked_kind], self.focusTitle or self.title, self._by, self._ranked_kind[:-1])

    @Slot(int)
    def showYear(self, index):
        years = self._page.years
        if 0 <= index < len(years) and years[index].songs:
            self._open(years[index].songs, f'Released in {years[index].name}', self.focusTitle or self.title)

    @Slot(int)
    def showGenre(self, index):
        genres = self._page.genres[:TOP]
        if 0 <= index < len(genres):
            self._open(genres[index].songs, genres[index].name, self.focusTitle or self.title)

    @Slot(int, int)
    def showHour(self, weekday, hour):
        page = self._page
        if not (0 <= weekday < 7 and 0 <= hour < 24 and page.hours and page.hours[weekday][hour]):
            return
        bar = page.timeline[page.focus] if page.focus >= 0 else dict(first=page.first, last=page.last)
        self._hour_title = (f'{calendar.day_name[weekday]}s, {self._hour_names[hour]} to {self._hour_names[(hour+1) % 24]}',
                            self.focusTitle or self.title)
        self._lists.ask(lambda cancel: songs_at(self.paths, bar['first'], bar['last'], weekday, hour, cancel=cancel))

    @Slot(object)
    def _on_songs(self, songs):
        self._show(songs, *self._hour_title)
        self.list_ready.emit()

    @Slot(int)
    def activateRow(self, row):
        self._activate(self._listed, row, self._list_kind)

    @Slot()
    def playList(self):
        self._play(self._listed)

    def shutdown(self):
        self._closed = True
        self._debounce.stop()
        self._calendar.stop()
        self._pages.shutdown()
        self._lists.shutdown()


__all__ = ['StatsViewModel']
