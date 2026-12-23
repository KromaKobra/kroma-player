"""Queue ViewModel — the play queue as a track list model.

The queue is one of the two lists the backend genuinely owns: it is playback
state, not a screen. So unlike a library query, which a GUI declares for
itself, this stays a named object.

What it is *not* any more is a bespoke list model. It mirrors
``QueueManager``'s ordering into an id vector and lets the shared row cache
resolve the fields — so a queue row costs the same as a search row, and a track
sitting in both is read once.
"""
from __future__ import annotations

import logging
from typing import Callable, Iterable, Mapping, Optional

from PySide6.QtCore import Property, QModelIndex, QObject, Signal, Slot

from app.events.event_bus import EventBus
from app.library.list_model import TrackListModel
from app.library.row_cache import TrackRowCache
from app.library.selection import QueueManagerSelection
from app.queue.queue_manager import QueueManager, Wanted

logger = logging.getLogger(__name__)

# What a collection is called when it is not an album, an artist or a playlist.
_PLACES = {"library": "Songs", "search": "your search", "home": "Home", "statistics": "Statistics", "mixed": "your selection"}


class QueueViewModel(TrackListModel):
    """Exposes QueueManager's queue to QML.

    Row order lives in the manager; this model mirrors it. The manager changes
    first and says which rows it touched, and the matching Qt row signals are
    replayed from that, so reordering or removing stays surgical rather than
    resetting the whole view.
    """

    # The row about to leave because playback moved on, not because anyone asked
    # for it. Carries the uid rather than the row so the GUI can still tell which
    # one it meant after the indices have shifted under it — the same reason the
    # track list keys everything else on uid.
    #
    # Emitted *before* the row goes, since `uidAt` cannot answer afterwards.
    advance_removed = Signal(int)  # uid

    # One signal for the properties below. They move together: a track that
    # changes parts changes two counts, and a new album all of them.
    parts_changed = Signal()

    def __init__(
        self,
        queue_manager: QueueManager,
        event_bus: EventBus,
        row_cache: Optional[TrackRowCache] = None,
        parent=None,
        names: Optional[Mapping[str, Callable[[int], Optional[str]]]] = None,
        existing: Optional[Callable[[Iterable[int]], set[int]]] = None,
    ) -> None:
        """``names`` finds what an album, artist or playlist is called, by its id.

        ``existing`` picks the ids that are in the library out of some.
        """
        super().__init__(row_cache, QueueManagerSelection(queue_manager, history=False), parent)
        self._mgr = queue_manager
        self._names = dict(names or {})
        self._existing = existing or set
        self._source: Optional[tuple[str, int]] = None
        self._name = ""
        self._parts = (0, 0, 0, "", "", "", [0, 0, 0])
        event_bus.subscribe("track.deleted", self._on_track_deleted)
        for kind in self._names:
            for action in ("updated", "deleted"):
                event_bus.subscribe(f"{kind}.{action}", self._on_renamed)
        self._pull()
        self.refresh_parts()
        self._current = TrackListModel(self._cache, parent=self)
        self._follow_current()
        for changed in (self.rowsInserted, self.rowsRemoved, self.rowsMoved, self.modelReset):
            changed.connect(self.refresh_parts)
            changed.connect(self._follow_current)

    @Property(QObject, constant=True)
    def current(self) -> QObject:
        """The first row by itself: the track that plays, or would.

        Known as soon as the queue is, so also after a restart, when the player
        has nothing loaded yet.
        """
        return self._current

    def _follow_current(self, *_args) -> None:
        first = self._ids[:1]
        if self._current.track_ids() != first:
            self._current.set_ids(first)

    # ------------------------------------------------------------------
    # The parts of the queue
    # ------------------------------------------------------------------

    @Property(int, notify=parts_changed)
    def upNextCount(self) -> int:  # noqa: N802
        """How many rows after the current one are up next.

        None in a queue built by hand. That is one plain list to whoever built
        it, whatever the manager keeps apart inside it.
        """
        return self._parts[0]

    @Property(int, notify=parts_changed)
    def restCount(self) -> int:  # noqa: N802
        """How many rows after those are what is left of the album or playlist."""
        return self._parts[1]

    @Property(str, notify=parts_changed)
    def collectionName(self) -> str:  # noqa: N802
        """What those rows are from. Empty when it has no name, or no longer exists."""
        return self._parts[3]

    @Property(int, notify=parts_changed)
    def similarCount(self) -> int:  # noqa: N802
        """How many rows after those Autoplay found. They are always the last."""
        return self._parts[2]

    @Property(str, notify=parts_changed)
    def similarTo(self) -> str:  # noqa: N802
        """What those are similar to. Empty when it has no name to go by."""
        return self._parts[4]

    @Property(str, notify=parts_changed)
    def ending(self) -> str:
        """What follows the last row: "stop", "repeat", "reshuffle" or "similar"."""
        return self._parts[5]

    @Property("QVariantList", notify=parts_changed)
    def partRows(self) -> list:  # noqa: N802
        """The first row of up next, of the rest and of the similar ones.

        0 for a part with nothing in it, or that is not shown as one.
        """
        return self._parts[6]

    @Slot("QVariantList", int, result="QVariantList")
    def partRowsAfterMove(self, rows: list, to: int) -> list:  # noqa: N802
        """What ``partRows`` would be after ``moveRows(rows, to)``."""
        return self._rows_of(self._mgr.parts_after_move([int(row) for row in rows], int(to)))

    @Slot(int, int, result="QVariantList")
    def partRowsAfterInsert(self, count: int, to: int) -> list:  # noqa: N802
        """What ``partRows`` would be after ``insertEntriesAt`` with *count* entries."""
        if not self._ids:
            return [0, 0, 0]        # it becomes a queue built by hand
        return self._rows_of(self._mgr.parts_after_insert(int(count), int(to)))

    @Slot(int, result=int)
    def insertRowFor(self, to: int) -> int:  # noqa: N802
        """The row ``insertEntriesAt`` puts entries at when it is given *to*."""
        return self._mgr.insert_row_for(int(to))

    def _rows_of(self, sizes: tuple[int, int, int]) -> list[int]:
        up_next, rest, similar = sizes
        first = (1, 1 + up_next, 1 + up_next + rest)
        shown = (0, 0, similar) if self._mgr.hand_built else sizes
        return [row if size else 0 for row, size in zip(first, shown)]

    def refresh_parts(self, *_args) -> None:
        """Look again at where the parts are, and say so if they have moved.

        Follows every change to the rows by itself. It has to be called after
        the changes no row shows: repeat, Autoplay, and a row that is played or
        picked from where it already was.
        """
        manager = self._mgr
        sizes = manager.part_sizes()
        up_next, rest, similar = sizes
        if self._source != manager.source:
            self._source = manager.source
            self._name = self._find_name(*manager.source)
        name = self._name
        if manager.hand_built:
            up_next, rest, name = 0, 0, ""
        if manager.starts_again():
            ending = "reshuffle" if manager.shuffle else "repeat"
        else:
            ending = "similar" if manager.goes_on else "stop"
        # Being on a page is nothing to be similar to.
        similar_to = "" if manager.source[0] in ("library", "home", "statistics") else name
        parts = (up_next, rest, similar, name, similar_to, ending, self._rows_of(sizes))
        if parts != self._parts:
            self._parts = parts
            self.parts_changed.emit()

    def _find_name(self, kind: str, content_id: int) -> str:
        find = self._names.get(kind)
        return (find(content_id) if find else _PLACES.get(kind)) or ""

    def _on_renamed(self, _what) -> None:
        self._source = None
        self.refresh_parts()

    # ------------------------------------------------------------------
    # Mirroring the manager
    # ------------------------------------------------------------------

    def _pull(self) -> None:
        """Re-read the manager's ordering into the id vector.

        Always called *inside* a begin/end pair, so Qt sees the new contents at
        the moment it expects them.
        """
        entries = self._mgr.queue_entries()
        self._set_vectors(
            [e.get("id") for e in entries],
            [e.get("uid", -1) for e in entries],
        )

    def _replay_removals(self, rows: list[int]) -> None:
        """Announce rows the manager has already taken out, ascending.

        Contiguous rows go in one signal pair, because three adjacent rows
        leaving together is one departure and not three. Last run first, so the
        numbers of the runs above it still hold.
        """
        runs: list[list[int]] = []
        for row in rows:
            if runs and row == runs[-1][1] + 1:
                runs[-1][1] = row
            else:
                runs.append([row, row])

        ids, uids = list(self._ids), list(self._uids)
        for start, end in reversed(runs):
            self.beginRemoveRows(QModelIndex(), start, end)
            del ids[start:end + 1], uids[start:end + 1]
            self._set_vectors(ids, uids)
            self.endRemoveRows()

        # The manager discarded the rows' selection on the way out. Once, not
        # per run: the GUI has no use for the intermediate states.
        self.refresh_selection()

    def _replay_moves(self, moves: list) -> None:
        """Announce a walk the manager has already taken, a step at a time.

        Each step is announced separately so a view can follow the rows rather
        than rebuild them, which is the whole reason this is not a reset.

        This cannot lean on ``_pull``: that reads the manager, which is at the
        *end* of the walk, and every step but the last needs the list as that
        step leaves it. So the rows are carried along by hand. They must land
        exactly where the manager is — ``tests/test_queue_playback.py`` and
        ``tests/test_queue_rules.py`` are what hold the walk honest.
        """
        count = len(self._ids)
        for src, dst in moves:
            src, dst = int(src), int(dst)
            if not 0 <= src < count or not 0 <= dst < count or src == dst:
                continue
            # Qt indexes the destination in the list *before* the row is lifted
            # out, so a downward move has to name the slot past its target.
            destination = dst + 1 if dst > src else dst
            self.beginMoveRows(QModelIndex(), src, src, QModelIndex(), destination)
            self._move_vectors(src, dst)
            self.endMoveRows()

    # ------------------------------------------------------------------
    # Slots called from QML
    # ------------------------------------------------------------------

    def removeAt(self, index: int) -> None:  # noqa: N802
        self.removeAtRows([index])

    @Slot("QVariantList")
    def insertNextEntries(self, entries: list) -> None:
        """Insert entries at queue position 1, so they play after the current one.

        The whole selection goes in as one ordered block: right-clicking rows 4
        and 8 and choosing Play next puts 4 in slot 1 and 8 in slot 2. Doing it
        as a block rather than a loop of single inserts is both the correct
        ordering and one pair of row signals instead of N.
        """
        self._insert(self._mgr.insert_tracks, entries, 1)

    @Slot("QVariantList")
    def appendEntries(self, entries: list) -> None:
        self._insert(self._mgr.insert_tracks, entries, None)

    @Slot("QVariantList", int, result=int)
    def insertEntriesAt(self, entries: list, to: int) -> int:  # noqa: N802
        """Insert entries as one block at row *to*. Returns how many were added.

        Below up next they join the end of it: see ``QueueManager.insert_row_for``. The
        same slot and the same name as ``PlaylistTracksViewModel``'s, because a
        drop calls it on whichever list it is over. A track that has left the
        library since it was picked up is not added.
        """
        there = self._existing([int(entry["id"]) for entry in entries])
        entries = [entry for entry in entries if int(entry["id"]) in there]
        return self._insert(self._mgr.insert_at, entries, int(to))

    def _insert(self, insert, entries, where: Optional[int]) -> int:
        """Insert a block of entries, bracketed in a single row signal pair.

        The manager reports the range it actually used. Where "add to queue"
        lands depends on what is playing, and that is not worked out here.
        """
        used = insert([dict(entry, via="queued") for entry in entries], where)
        if used is None:
            return 0
        self.beginInsertRows(QModelIndex(), *used)
        self._pull()
        self.endInsertRows()
        return used[1] - used[0] + 1

    @Slot()
    def removeSelected(self) -> None:  # noqa: N802
        """Remove every selected row."""
        self.removeAtRows(self.selectedRows())

    @Slot("QVariantList")
    def removeAtRows(self, rows: list) -> None:  # noqa: N802
        """Remove a set of rows, grouping contiguous runs into single signals.

        Takes the rows rather than reading the selection, because the gesture
        that reaches this does not always agree with it: a queue row dragged off
        by its grip carries the whole selection when it is part of one, and
        carries only itself when it is not — leaving the selection undisturbed
        either way.

        The playing row stays, whether or not it was named: the manager leaves
        it out for as long as the player has a track open.

        Named to pair with ``removeAt`` above, and to stay clear of
        ``QAbstractItemModel.removeRows(row, count, parent)``, which is a base
        virtual and means something else.
        """
        gone = self._mgr.remove_rows([int(row) for row in rows])
        if gone:
            self._replay_removals(gone)

    @Slot()
    def clearUpNext(self) -> None:  # noqa: N802
        """Empty up next and leave the album or playlist to carry on.

        Its own songs go back to their place in it rather than leaving, so this
        can be some rows going and others moving.
        """
        gone, moves = self._mgr.clear_up_next()
        self._replay_removals(gone)
        self._replay_moves(moves)
        self.refresh_parts()

    def add_similar(self, wanted: Optional[Wanted], track_ids: list[int], more: bool) -> None:
        """Hand the queue what was found for it. See ``QueueManager.add_similar``."""
        used = self._mgr.add_similar(wanted, track_ids, more)
        if used is not None:
            self.beginInsertRows(QModelIndex(), *used)
            self._pull()
            self.endInsertRows()
        # Finding nothing changes what is said at the end.
        self.refresh_parts()

    def drop_track(self, track_id: int) -> None:
        """Drop every queue row for a track that has left the library.

        Safe to call twice. The player calls it too, because it has to know the
        rows are gone before it can move on from one of them, and the event bus
        makes no promise about which of us hears first.
        """
        self._cache.invalidate(track_id)
        gone = self._mgr.remove_tracks([track_id])
        if gone:
            self._replay_removals(gone)
        if len(self._mgr) != len(self._ids):
            # It was the last one waiting and repeat is on, so what is in the
            # queue now is the collection from the start.
            self.notify_reset()

    @Slot()
    def clearAll(self) -> None:  # noqa: N802
        """Empty the queue in one go.

        A reset rather than a walk down ``removeAt``: emptying the queue is one
        act, and N row-removal signals make the GUI animate it as N departures.
        The manager's ``set_queue`` drops the selection on the way through, so
        there is nothing left over to reconcile.
        """
        if not self._ids:
            return
        self.beginResetModel()
        self._mgr.set_queue([])
        self._pull()
        self.endResetModel()
        self.refresh_selection()

    def moveTrack(self, from_index: int, to_index: int) -> None:  # noqa: N802
        """Move one row. One that is already there, or out of range, costs nothing."""
        self.moveRows([from_index], to_index)

    @Slot("QVariantList", int)
    def moveRows(self, rows: list, to: int) -> None:  # noqa: N802
        """Move a set of rows so they land contiguously at *to*, in their own order.

        *to* is an index into the queue **with the moved rows already taken
        out** — see ``QueueManager.move_rows``, which says why and works out the
        steps. A model reset would cost the view its scroll position and every
        delegate, so they are replayed here one real move at a time.
        """
        self._replay_moves(self._mgr.move_rows([int(row) for row in rows], int(to)))

    # ------------------------------------------------------------------
    # Mutation notification (called by PlayerViewModel after navigation)
    # ------------------------------------------------------------------

    def notify_removed(self, index: int) -> None:
        """A row left because playback moved past it.

        Reached from ``PlayerViewModel._apply_mutation`` on the advance path.
        Saying that out loud is what lets the GUI give a track that played
        through a different exit from one the user took out by hand.
        """
        uid = self.uidAt(index)
        if uid is not None:
            self.advance_removed.emit(int(uid))
        self.beginRemoveRows(QModelIndex(), index, index)
        self._pull()
        self.endRemoveRows()

    def notify_played(self, removed_index: Optional[int], moves: list) -> None:
        """A row was played from inside the queue: it travels to the front.

        The manager has already done all of it, and what arrives here is the
        walk it took — see ``QueueMutation.queue_moved`` and ``_replay_moves``.
        """
        # First, because a track that is leaving should be seen leaving from
        # where it was rather than from wherever the reorder pushed it. Carried
        # by hand for the same reason the steps are.
        if removed_index is not None and 0 <= removed_index < len(self._ids):
            ids, uids = list(self._ids), list(self._uids)
            self.advance_removed.emit(int(uids.pop(removed_index)))
            ids.pop(removed_index)
            self.beginRemoveRows(QModelIndex(), removed_index, removed_index)
            self._set_vectors(ids, uids)
            self.endRemoveRows()

        self._replay_moves(moves)

        # The manager dropped the departing row's selection on the way past.
        self.refresh_selection()

    def notify_dropped(self, rows: list[int]) -> None:
        """Rows went because of a switch: repeat, or Autoplay."""
        self._replay_removals(rows)
        self.refresh_parts()

    def notify_inserted(self, index: int) -> None:
        self.beginInsertRows(QModelIndex(), index, index)
        self._pull()
        self.endInsertRows()

    def notify_reset(self) -> None:
        self.beginResetModel()
        self._pull()
        self.endResetModel()

    # ------------------------------------------------------------------
    # Event bus handlers
    # ------------------------------------------------------------------

    def _on_track_deleted(self, track_id: int) -> None:
        self.drop_track(track_id)
