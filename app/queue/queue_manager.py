"""The queue: what is playing, what plays next, and what has played.

The rules the whole app hangs off, stated once:

* The queue is resilient. A track leaves it only by being played through, by
  being skipped with the Next button, or by being removed by hand. Nothing
  leaves it by being *passed over* — jumping to the bottom of the queue plays
  that track and leaves everything above it exactly where it was. What is left
  of an album goes when another list is started in its place, and what was added
  by hand stays even then.
* A track heard for less than the listen threshold never lands in history. If
  something else starts playing while it is still that young, it does not
  disappear: it drops to queue[1] and plays next.
* The one exception is the Next button (and a track reaching its end), which is
  a deliberate "done with this" and always records the play. The Previous
  button is the opposite exception: a rewind records nothing, however long the
  outgoing track played for.

Those sentences are implemented in exactly one place —
:meth:`QueueManager._displace_current` — and every navigation method routes
through it.

What everyone outside sees is one flat list, :meth:`QueueManager.queue_entries`,
with the playing track at row 0. Inside, it has three parts:

* **current**, row 0. Empty only when the whole queue is.
* **up next**, the tracks added by hand, played once, in the order given. A
  track that was interrupted before it counted as heard waits here too.
* **the rest** of the *collection*: the album, playlist or list that is being
  played from.

The collection itself is remembered whole, which is what turning shuffle off
and repeating both need: each of its songs keeps a fixed *position*, so a queue
built by hand can hold the same track twice. One run through it is a *pass*. The
part of the queue a track sits in decides how it behaves, so dragging one across
the line between two parts changes which rules it follows.

A queue built by hand, with no album behind it, is a collection as well. Then
there is only the one list, and adding to the queue adds to its end.

History doubles as the back-stack. Previous pulls history[0] back into the
queue and shifts everything else back one slot, so pressing Previous repeatedly
walks backwards through what was played while stacking the tracks it passes at
the front of the queue; pressing Next then walks straight back forward. That is
why there is no separate previous stack to keep in sync — and why Previous only
ever consumes history, never writes to it. Writing to it would put a track in
history *and* in the queue, and the next Previous would pull the same track
back out and queue it twice.
"""
from __future__ import annotations

from dataclasses import dataclass
from random import Random
from typing import Callable, Iterable, Iterator, Mapping, Optional

from app.queue import snapshot as snapshots
from app.queue.entries import saved_entry, shared_source
from app.queue.order import COPY_GAP, Traits, mix


# Default cap for history. Overridable per-instance so a setting can drive it.
DEFAULT_MAX_HISTORY = 100

REPEAT_MODES = ("off", "all", "one")

# Given track ids, what the mix goes by for each. Tracks nobody knows are left out.
ReadTraits = Callable[[Iterable[int]], Mapping[int, Traits]]


@dataclass
class QueueMutation:
    """
    Describes what changed after a playback navigation call so the ViewModel
    can emit the correct begin/end signals on BOTH models without re-reading
    the full list.

    Index fields are None when that list was not affected. A reset flag means
    the change was many-sided and is not worth describing surgically — cheap
    here, because the row cache is keyed by track id, so a reset repaints out
    of what is already loaded and costs no queries.
    """
    # Queue changes
    queue_removed_index:   Optional[int] = None
    queue_inserted_index:  Optional[int] = None
    queue_reset:           bool          = False

    # A reorder, as ``(from, to)`` steps to be applied in order — each one
    # indexed against the list the step before it left behind, and against the
    # removal above if there is one, which always goes first. Playing a row from
    # inside the queue is the only thing that sets this: rows travel to the
    # front and whatever was playing either drops in behind them or leaves. A
    # walk rather than a reset so a view can show which row went where.
    queue_moved:           Optional[list[tuple[int, int]]] = None

    # History changes. An insert is always at index 0 — history only grows at
    # the top — so it needs no index of its own.
    history_inserted:      bool          = False
    history_removed_index: Optional[int] = None
    history_reset:         bool          = False


class QueueManager:
    """
    Manages both the playback queue and play history.

    Queue:   ordered list, index 0 is now-playing.
    History: reverse-chronological stack, index 0 is most-recently played, and
             also the back-stack the Previous button pops from.

    Both store the same entry shape:
        { "id": int, "uid": int, "via"?: str, "sourceType"?: str, "sourceId"?: int }

    Where it came from and how it was asked for travel with the entry across
    both lists. A song of the collection also carries its ``position`` and the
    ``pass`` it belongs to, and ``interrupted`` while it waits in up next for
    having barely been heard. Those three are this class's own bookkeeping.

    Navigation methods return a QueueMutation and edits return the rows they
    touched, so the ViewModel layer can emit surgical Qt model signals without
    polling the lists.
    """

    def __init__(self, max_history: int = DEFAULT_MAX_HISTORY,
                 rng: Optional[Random] = None,
                 read_traits: Optional[ReadTraits] = None) -> None:
        # What is shown, in order.
        self._current: Optional[dict] = None
        self._up_next: list[dict] = []
        self._rest: list[dict] = []

        # The collection, whole. `_songs` maps a position to its entry; the two
        # orders hold positions. `_unshuffled` is where turning shuffle off goes
        # back to, and `_resume` is how far into it playback has got. Both are
        # only kept true while shuffle is on: with it off, what is shown is the
        # order, and turning shuffle on writes that down first.
        self._songs: dict[int, dict] = {}
        self._order: list[int] = []
        self._unshuffled: list[int] = []
        self._resume: int = 0
        self._heard: set[int] = set()       # positions finished in this pass
        self._pass: int = 0                 # never reused, so history can tell passes apart
        self._next_position: int = 0
        self._hand_built: bool = False
        # Where it came from. Kept, because a track dragged in from elsewhere
        # does not change which album is playing.
        self._source: tuple[str, int] = ("", -1)

        self._shuffle: bool = False
        self._repeat: str = "off"
        self._rng = rng if rng is not None else Random()
        # What the mix goes by, by track id. Read the first time a collection is
        # mixed and kept until it ends, so the button can be pressed repeatedly.
        self._read_traits: ReadTraits = read_traits or (lambda _ids: {})
        self._traits: dict[int, Traits] = {}

        # Whether row 0 is the track the player has open. Not so after a
        # restart, when the queue is back and nothing is loaded. The player says.
        self.loaded: bool = False

        self._history:  list[dict] = []
        self._max_history: int = max(1, int(max_history))
        # Selection is per-view and fully independent: the queue view and the
        # history view each keep their own set of selected row uids. A uid is
        # never shared between the two sets, so selecting/deselecting in one
        # view never affects the other.
        self._queue_selected: set[int] = set()    # uids selected in the queue view
        self._history_selected: set[int] = set()  # uids selected in the history view
        self._next_uid: int = 0                   # monotonic source of per-row instance ids

    @property
    def max_history(self) -> int:
        return self._max_history

    @max_history.setter
    def max_history(self, value: int) -> None:
        self._max_history = max(1, int(value))
        self._cap_list(self._history, self._max_history)

    @property
    def shuffle(self) -> bool:
        return self._shuffle

    @property
    def repeat(self) -> str:
        return self._repeat

    def _selection_set(self, history: bool) -> set[int]:
        """Return the selection set for the requested view."""
        return self._history_selected if history else self._queue_selected

    def _tag(self, entry: dict) -> dict:
        """
        Stamp an entry with a unique per-instance ``uid`` so that two copies of
        the same track (identical ``id``) remain distinguishable for selection.

        Unlike a positional index, a uid is stable across reordering and is
        unaffected by inserts/removals elsewhere in the list, so the selection
        set never has to be rewritten when the queue mutates. Internal moves
        reuse the existing uid; only entries entering a list from outside are
        tagged here.
        """
        entry["uid"] = self._next_uid
        self._next_uid += 1
        return entry

    def _fresh(self, entry: dict) -> dict:
        """
        Return a shallow copy of ``entry`` stamped with a brand-new uid.

        Entries move between the queue and history as shared object references.
        If the same object were placed in both lists it would carry the same uid
        into both rows, so selecting one row would select its twin. Copying on
        cross-list moves guarantees every rendered row is an independent
        instance with its own uid.
        """
        return self._tag(dict(entry))

    def _from_outside(self, entry: dict) -> dict:
        """A caller's entry as a row of its own, belonging to no collection."""
        return self._release(self._fresh(entry))

    # ------------------------------------------------------------------
    # Read access
    # ------------------------------------------------------------------

    def __len__(self) -> int:
        return (self._current is not None) + len(self._up_next) + len(self._rest)

    def current(self) -> Optional[dict]:
        return self._current

    def queue_entries(self) -> list[dict]:
        """The queue, in order. The list is the caller's; the entries are not."""
        front = [] if self._current is None else [self._current]
        return front + self._up_next + self._rest

    def history_entries(self) -> list[dict]:
        """History, newest first. Read-only view for models mirroring the list."""
        return self._history

    def has_next(self) -> bool:
        """Whether moving on leads to a track, rather than to the end."""
        return bool(self._up_next or self._rest) or self.starts_again()

    def starts_again(self) -> bool:
        """Whether the end of the queue leads back to its beginning."""
        return self._current is not None and self._repeat != "off" and bool(self._order)

    @property
    def hand_built(self) -> bool:
        """Whether this is one plain list somebody put together, not an album."""
        return self._hand_built

    @property
    def source(self) -> tuple[str, int]:
        """Where the collection came from, as ``shared_source()`` puts it."""
        return self._source

    def part_sizes(self) -> tuple[int, int]:
        """How many tracks are in up next, and how many of the collection follow."""
        return len(self._up_next), len(self._rest)

    def known_ids(self) -> set[int]:
        """Every track in here, whether or not anybody can see it."""
        return {e["id"] for part in (self.queue_entries(), self._songs.values(), self._history)
                for e in part}

    def reachable_ids(self) -> list[int]:
        """Every track that moving on can come to, starting with the current one."""
        ids = [e["id"] for e in self.queue_entries()]
        if self._repeat != "off":
            ids += [e["id"] for e in self._songs.values()]
        return ids

    # ------------------------------------------------------------------
    # The collection
    # ------------------------------------------------------------------

    def _is_ours(self, entry: dict) -> bool:
        """Whether *entry* is a song of this collection, in this pass."""
        return entry.get("pass") == self._pass and entry.get("position") in self._songs

    def _is_waiting(self, entry: dict) -> bool:
        """Whether *entry* is only in up next for having been interrupted."""
        return bool(entry.get("interrupted")) and self._is_ours(entry)

    def _was_asked_for(self, entry: dict) -> bool:
        """Whether a song of the collection is there in its own right.

        Not one that came with an album, nor one that repeat has brought round
        again: whoever asked for it has had it.
        """
        return self._hand_built and entry.get("via") != "context"

    @staticmethod
    def _release(entry: dict) -> dict:
        """Cut *entry* loose from its collection, so it plays as a one-off."""
        for key in ("position", "pass", "interrupted"):
            entry.pop(key, None)
        return entry

    def _begin(self, songs: list[dict], hand_built: bool) -> None:
        """Make *songs* the collection. Nothing is seated or queued yet."""
        self._current, self._up_next, self._rest = None, [], []
        self._pass += 1
        self._songs = dict(enumerate(songs))
        for position, entry in self._songs.items():
            self._release(entry).update({"position": position, "pass": self._pass})
        self._order = list(self._songs)
        self._unshuffled = list(self._order)
        self._resume = 0
        self._heard = set()
        self._next_position = len(songs)
        self._hand_built = hand_built
        self._source = shared_source(songs)
        self._traits = {}

    def _clear(self) -> None:
        self._begin([], hand_built=False)
        self.loaded = False

    def _adopt(self, entries: list[dict]) -> None:
        """What is here has no collection to go back to, so it becomes one."""
        self._begin(entries, hand_built=True)
        if entries:
            self._rest = list(entries)
            self._seat_next()

    def _join(self, entry: dict, at: int, unshuffled_at: int) -> dict:
        """Add a song to the collection, at the given places in its two orders."""
        if self._is_ours(entry):
            entry.pop("interrupted", None)
            return entry
        position = self._next_position
        self._next_position += 1
        self._release(entry).update({"position": position, "pass": self._pass})
        self._songs[position] = entry
        self._order.insert(at, position)
        self._unshuffled.insert(unshuffled_at, position)
        if unshuffled_at < self._resume:
            self._resume += 1
        return entry

    def _forget(self, positions: set[int]) -> None:
        """Take songs out of the collection, so repeat cannot bring them back."""
        if not positions:
            return
        self._resume -= sum(p in positions for p in self._unshuffled[:self._resume])
        self._order = [p for p in self._order if p not in positions]
        self._unshuffled = [p for p in self._unshuffled if p not in positions]
        self._heard -= positions
        for position in positions:
            del self._songs[position]

    def _seat_next(self) -> bool:
        """Bring the next waiting track to row 0. False when none is waiting."""
        if self._up_next:
            self._current = self._up_next.pop(0)
            self._current.pop("interrupted", None)
        elif self._rest:
            self._current = self._rest.pop(0)
            self._mark_taken(self._current)
        else:
            return False
        return True

    def _move_on(self) -> bool:
        """Seat what comes next, going round again if repeat says so.

        True when that took a new pass, which is a list nobody has seen yet.
        """
        if self._seat_next():
            return False
        if self._repeat != "off" and self._order:
            self._start_pass()
            return True
        self._clear()
        return False

    def _mark_taken(self, entry: dict) -> None:
        """Playback has got as far as *entry*, which came out of the rest.

        Only for those. A track from up next, or one Previous brought back, says
        nothing about how far through the collection anybody is.
        """
        self._resume = self._unshuffled.index(entry["position"]) + 1

    def _start_pass(self) -> None:
        """Go round again, from the collection's own order and not the last mix."""
        self._pass += 1
        self._heard = set()
        self._unshuffled = list(self._order)
        for position in self._order:
            entry = self._songs[position] = self._fresh(self._songs[position])
            entry["pass"] = self._pass
            entry.pop("interrupted", None)
            # Nobody picked it this time. It plays because the rest does.
            if "via" in entry:
                entry["via"] = "context"
        order = self._order
        if self._shuffle:
            order = self._mix(order)
        self._rest = [self._songs[p] for p in order]
        self._seat_next()

    def _mix(self, positions: Iterable[int], *coming: dict) -> Iterator[int]:
        """Put songs of the collection in a random order.

        *coming* is what plays before the first of them does, after everything
        in history. An order that is fine by itself can still begin with the
        artist somebody has just been listening to.
        """
        before = [*reversed(self._history[:COPY_GAP]), *coming][-COPY_GAP:]
        self._learn({e["id"] for part in (self._songs.values(), before) for e in part})
        return mix(positions, self._rng,
                   lambda position: self._traits[self._songs[position]["id"]],
                   [self._traits[e["id"]] for e in before])

    def _learn(self, track_ids: set[int]) -> None:
        """Read what the mix goes by, for the tracks it has not been read for."""
        wanted = track_ids - self._traits.keys()
        if not wanted:
            return
        found = self._read_traits(wanted)
        # What every song of the collection has in common says nothing about
        # them, and would only hurry along the odd one dragged in from outside.
        # A queue built by hand is not an album, wherever its first song is from.
        kind = "" if self._hand_built else self._source[0]
        for track_id in wanted:
            traits = found.get(track_id, Traits(track_id))
            if kind == "artist":
                traits = traits._replace(artists=frozenset())
            elif kind == "album":
                traits = traits._replace(albums=frozenset())
            self._traits[track_id] = traits

    def _prune_selection(self) -> None:
        """Drop the selection of rows a wholesale change left behind."""
        self._queue_selected &= {e["uid"] for e in self.queue_entries()}

    # ------------------------------------------------------------------
    # Queue and history editing — no playback semantics
    # ------------------------------------------------------------------

    def set_queue(self, entries: Iterable[dict]) -> None:
        """Replace the queue with one plain list, as if it had been built by hand."""
        self._clear()
        self._adopt([self._from_outside(e) for e in entries])
        self._queue_selected.clear()

    def set_history(self, entries: Iterable[dict]) -> None:
        """Replace history wholesale — session restore, or clearing it."""
        self._history = [self._from_outside(e) for e in entries]
        self._cap_list(self._history, self._max_history)
        self._history_selected.clear()

    def insert_tracks(
        self, entries: Iterable[dict], index: Optional[int] = None
    ) -> Optional[tuple[int, int]]:
        """
        Insert entries into the queue as one block, preserving their order.

        ``index`` None is "add to queue": after what was already added, and
        before the rest of the collection. ``index`` 1 is "play next". Any other
        index means the same as 1. In a queue built by hand there is no such
        line, so adding goes to the very end and everything added joins it.

        Returns the (first_row, last_row) range inserted, or None if there was
        nothing to insert, so the caller can bracket a single pair of Qt row
        signals instead of one per track.
        """
        added = [self._from_outside(e) for e in entries]
        if not added:
            return None

        if self._current is None:
            self._adopt(added)
            return 0, len(added) - 1

        if index is not None:
            first = 1
            if self._hand_built:
                at = self._slot_after_current()
                for offset, entry in enumerate(added):
                    self._join(entry, at + offset, self._resume + offset)
            # Straight after the current track, whichever part that is.
            part = self._up_next if self._up_next or not self._hand_built else self._rest
            part[0:0] = added
        elif self._hand_built:
            first = len(self)
            for entry in added:
                self._rest.append(
                    self._join(entry, len(self._order), len(self._unshuffled)))
        else:
            first = 1 + len(self._up_next)
            self._up_next.extend(added)
        return first, first + len(added) - 1

    def _slot_after_current(self) -> int:
        """Where in the collection's own order "after this one" is."""
        if self._current is not None and self._is_ours(self._current):
            return self._order.index(self._current["position"]) + 1
        if self._rest:
            return self._order.index(self._rest[0]["position"])
        return len(self._order)

    def _lift(self, rows: list[int]) -> list[dict]:
        """Take the entries at *rows* out of whichever parts hold them."""
        entries = self.queue_entries()
        lifted = [entries[row] for row in rows]
        gone = {id(entry) for entry in lifted}
        if self._current is not None and id(self._current) in gone:
            self._current = None
        self._up_next = [e for e in self._up_next if id(e) not in gone]
        self._rest = [e for e in self._rest if id(e) not in gone]
        return lifted

    def _editable(self, rows: Iterable[int]) -> list[int]:
        """The rows an edit may touch, ascending.

        Not the playing one. Taking it out from under the player leaves its
        audio running while the queue believes something else is current, and
        when it ends the track that took its place is the one thrown away.
        """
        first = 1 if self.loaded else 0
        return sorted({int(r) for r in rows if first <= int(r) < len(self)})

    def remove_rows(self, rows: Iterable[int]) -> list[int]:
        """Remove rows by hand. Returns the ones that went, ascending."""
        rows = self._editable(rows)
        self._discard(rows)
        if rows and self._current is None and not self._seat_next():
            self._clear()
        return rows

    def clear_up_next(self) -> tuple[list[int], list[tuple[int, int]]]:
        """Empty up next, so the collection goes on as if nothing had cut in.

        What was added goes. A song of the collection goes back into it, where
        its own order puts it: an album should not lose a song because somebody
        skipped it or wanted it sooner.

        Returns the rows that went, ascending, and the steps that then take the
        others back, each indexed against the list the step before it left.
        """
        gone = [row for row, e in enumerate(self._up_next, 1) if not self._is_ours(e)]
        self._discard(gone)

        place = {position: i for i, position in enumerate(self._order)}
        steps = []
        while self._up_next:
            row = len(self._up_next)
            entry = self._up_next.pop()
            entry.pop("interrupted", None)
            after = place[entry["position"]]
            slot = next((i for i, e in enumerate(self._rest)
                         if place[e["position"]] > after), len(self._rest))
            self._rest.insert(slot, entry)
            if slot:
                steps.append((row, row + slot))
        return gone, steps

    def _discard(self, rows: list[int]) -> None:
        lifted = self._lift(rows)
        self._queue_selected -= {e["uid"] for e in lifted}
        self._forget({e["position"] for e in lifted if self._is_ours(e)})

    def remove_at(self, index: int) -> Optional[dict]:
        if not 0 <= index < len(self):
            return None
        entry = self.queue_entries()[index]
        return entry if self.remove_rows([index]) else None

    def remove_tracks(self, track_ids: Iterable[int]) -> list[int]:
        """Forget tracks that have left the library, playing or not.

        Returns the rows that went, ascending. Row 0 may be among them, and then
        the track now at the front is not one the player has loaded. If nothing
        was waiting behind it and repeat is on, the queue is not empty
        afterwards: the collection has started again without them.
        """
        gone = set(track_ids)
        current = self._current
        rows = [row for row, e in enumerate(self.queue_entries()) if e["id"] in gone]
        self._discard(rows)
        # And from the parts of the collection nobody can see: what has already
        # played, and what turning shuffle off left behind.
        self._forget({p for p, e in self._songs.items() if e["id"] in gone})
        if current is not None and self._current is None:
            self.loaded = False
            self._move_on()
        return rows

    def remove_from_history(self, index: int) -> Optional[dict]:
        """Drop one history row and its selection.

        History has no user-facing removal, but a deleted track has to leave
        every list that mentions it.
        """
        if not 0 <= index < len(self._history):
            return None
        entry = self._history.pop(index)
        self._history_selected.discard(entry.get("uid"))
        return entry

    def move(self, from_index: int, to_index: int) -> None:
        self.move_rows([from_index], to_index)

    def move_rows(self, rows: Iterable[int], to: int) -> list[tuple[int, int]]:
        """Move rows so they land contiguously at *to*, in their own order.

        *to* is an index into the queue **with the moved rows already taken
        out**. That is the only phrasing that stays unambiguous when the
        selection straddles the drop point: "row 4" means something different
        before and after three rows above it have been lifted, whereas "fourth
        of what is left" does not move under you.

        Returns the walk that does it, as ``(from, to)`` steps each indexed
        against the list the step before it left behind.
        """
        rows = self._editable(rows)
        if not rows:
            return []
        first, to = self._landing(rows, to)
        steps = self._walk(rows, to)
        if not steps:
            return []

        # With nothing loaded, row 0 is a row like any other: put it back in the
        # part it heads, move, and let whichever track ends up first be current.
        if not self.loaded:
            head, self._current = self._current, None
            head.pop("interrupted", None)
            part = self._up_next if self._heads_up_next(head) else self._rest
            part.insert(0, head)
        self._drop_block([row - first for row in rows], to - first)
        if not self.loaded:
            self._seat_next()
        return steps

    def up_next_after_move(self, rows: Iterable[int], to: int) -> int:
        """How many tracks up next would hold if :meth:`move_rows` did this.

        So that a drag can show which part it would end in before it is let go.
        """
        size = len(self._up_next)
        rows = self._editable(rows)
        if not rows:
            return size
        first, to = self._landing(rows, to)
        if not self._walk(rows, to):
            return size

        if not self.loaded:
            size += self._heads_up_next(self._current)
        line = size - sum(row - first < size for row in rows)
        joins = self._joins_up_next(to - first, line, rows[0] - first < size)
        size = line + len(rows) if joins else line
        # And with nothing loaded, whatever ends up first is the current track.
        return size if self.loaded else max(0, size - 1)

    def _landing(self, rows: list[int], to: int) -> tuple[int, int]:
        """The first row a move may use, and *to* kept within reach."""
        first = 1 if self.loaded else 0
        return first, max(first, min(int(to), len(self) - len(rows)))

    def _heads_up_next(self, current: dict) -> bool:
        """Which part a current track that is not loaded is the first row of."""
        return bool(self._up_next) or not self._is_ours(current)

    @staticmethod
    def _joins_up_next(to: int, line: int, from_up_next: bool) -> bool:
        """Which part a block dropped at *to* lands in. The rest begins at *line*.

        It takes on the part around it. Exactly on the line it could be either,
        and it keeps the one its first row came from.
        """
        return to < line or (to == line and from_up_next)

    def _drop_block(self, rows: list[int], to: int) -> None:
        """Lift rows out of what is waiting and set them down at *to*.

        Row numbers here start below the current track.
        """
        from_up_next = rows[0] < len(self._up_next)
        first = 0 if self._current is None else 1
        block = self._lift([row + first for row in rows])
        for entry in block:
            entry.pop("interrupted", None)

        line = len(self._up_next)
        if self._joins_up_next(to, line, from_up_next):
            self._up_next[to:to] = block
            return

        slot = to - line
        above = self._rest[slot - 1] if slot else self._current
        at = 0
        if above is not None and self._is_ours(above):
            at = self._order.index(above["position"]) + 1
        for entry in block:
            self._join(entry, at, self._resume if self._shuffle else len(self._unshuffled))
            at = self._order.index(entry["position"]) + 1
        self._rest[slot:slot] = block

    @staticmethod
    def _walk(rows: list[int], to: int) -> list[tuple[int, int]]:
        """The single-row moves that gather *rows* and carry them to *to*.

        A non-contiguous selection cannot be one Qt move, and a reset would cost
        a view its scroll position and every delegate. So the block is walked
        into place, and every step of it is a list a view can show.

        It goes in two phases because sending each member straight to its final
        slot does not work: one that starts above the destination has to travel
        down *through* the slots its own block-mates already occupy, and shoves
        them back out on the way past. Gathering first and sliding after means
        no move ever steps over a member that is already placed.
        """
        head, size = rows[0], len(rows)
        # Behind the first member, which does not move. Always upwards, so a row
        # still to be gathered is where it started.
        steps = [(row, head + offset) for offset, row in enumerate(rows)]
        # Down has to go back to front and up front to back; either one the
        # other way round walks a member over one already in place.
        order = range(size - 1, -1, -1) if to > head else range(size)
        steps += [(head + offset, to + offset) for offset in order]
        return [(src, dst) for src, dst in steps if src != dst]

    # ------------------------------------------------------------------
    # Shuffle and repeat
    # ------------------------------------------------------------------

    def set_repeat(self, mode: str) -> None:
        if mode not in REPEAT_MODES:
            raise ValueError(f"unknown repeat mode: {mode!r}")
        self._repeat = mode

    def set_shuffle(self, on: bool) -> QueueMutation:
        """Turn shuffle on or off around whatever is playing.

        The current track and what was added by hand stay as they are. A song
        that is only in up next for having been interrupted goes back to the
        collection first, or toggling twice would leave it out of order.
        """
        on = bool(on)
        if on == self._shuffle:
            return QueueMutation()
        self._shuffle = on
        if self._current is None:
            return QueueMutation()

        waiting = [e["position"] for e in self._up_next if self._is_waiting(e)]
        self._up_next = [e for e in self._up_next if not self._is_waiting(e)]
        playing = [self._current["position"]] if self._is_ours(self._current) else []
        for position in waiting:
            self._songs[position].pop("interrupted", None)

        if on:
            # What is on screen is the order, drags and jumps included, so write
            # it down before mixing or there is nothing true to come back to.
            shown = playing + waiting + [e["position"] for e in self._rest]
            passed = set(shown)
            behind = [p for p in self._unshuffled if p not in passed]
            self._unshuffled = behind + shown
            self._resume = len(behind) + len(playing)
            order = self._order
        else:
            if playing:
                self._resume = self._unshuffled.index(playing[0]) + 1
            elif waiting:
                self._resume = self._unshuffled.index(waiting[0])
            order = self._unshuffled[self._resume:]

        taken = self._heard | {
            e["position"] for e in [self._current, *self._up_next] if self._is_ours(e)}
        left = [p for p in order if p not in taken]
        if on:
            left = self._mix(left, self._current, *self._up_next)
        self._rest = [self._songs[p] for p in left]
        self._prune_selection()
        return QueueMutation(queue_reset=True)

    # ------------------------------------------------------------------
    # The policy
    # ------------------------------------------------------------------

    def _displace_current(self, listened: bool) -> tuple[Optional[dict], bool]:
        """
        Take the current track off the front and route it per the resilience
        policy.

        Returns ``(entry, went_to_history)``. A listened track is recorded and
        gone, and ``entry`` is None; an un-listened one is handed straight back
        so the caller can re-seat it at queue[1] — it was never really heard, so
        it must not leave the queue. ``went_to_history`` can be False for a
        listened track too, when it repeats the row already at the top.

        :meth:`previous` always passes False: a rewind never records a play,
        whatever the playhead said.
        """
        current, self._current = self._current, None
        if current is None:
            return None, False

        # Leaving the front: drop its queue-view selection. It is NOT carried
        # into the history-view selection.
        self._queue_selected.discard(current["uid"])

        if not listened:
            if self._is_ours(current):
                current["interrupted"] = True
            return current, False
        if self._is_ours(current):
            self._heard.add(current["position"])
        return None, self._history_prepend(current)

    # ------------------------------------------------------------------
    # Playback navigation — all return QueueMutation
    # ------------------------------------------------------------------

    def play_collection(
        self,
        entries: Iterable[dict],
        start: Optional[int] = None,
        shuffle: Optional[bool] = None,
        listened: bool = False,
    ) -> QueueMutation:
        """
        Play an album, a playlist or any other list, in place of the last one.

        ``start`` is the row to begin at. Without one it begins at the top, or
        anywhere when shuffle is on. ``shuffle`` sets the switch, and None
        leaves it as it is.

        Up next carries over. What was left of the last collection does not,
        except for tracks that were asked for one by one and have yet to play:
        a queue built by hand moves to up next rather than being thrown away.
        """
        songs = [self._from_outside(e) for e in entries]
        if not songs:
            return QueueMutation()
        if shuffle is not None:
            self._shuffle = bool(shuffle)

        leaving, history_inserted = self._displace_current(listened)
        front = ([] if leaving is None else [leaving]) + self._up_next
        kept = [e for e in front if not self._is_waiting(e) or self._was_asked_for(e)]
        kept += [e for e in self._rest if self._was_asked_for(e)]
        for entry in kept:
            self._release(entry)

        self._begin(songs, hand_built=False)
        # History has it if it counted as heard.
        last = [] if leaving is None else [leaving]
        if start is None:
            start = next(self._mix(self._order, *last)) if self._shuffle else 0
        start = max(0, min(int(start), len(songs) - 1))
        order = self._order[start + 1:]
        if self._shuffle:
            order = self._mix((p for p in self._order if p != start),
                              *last, self._songs[start], *kept)
        self._rest = [self._songs[p] for p in [start, *order]]
        self._seat_next()
        self._up_next = kept
        self._prune_selection()
        return QueueMutation(queue_reset=True, history_inserted=history_inserted)

    def advance(self) -> QueueMutation:
        """
        Move the current track to the top of history; queue[1] becomes queue[0].

        Called when a track finishes or the user presses Next. Both are a
        deliberate "done with this one", so the play is recorded however short
        it was — this is the single exception to the listen threshold.

        With nothing left and repeat on, the collection starts again. Playing
        one track over is not this method's business: that is a track that did
        not move on.
        """
        if self._current is None:
            return QueueMutation()

        _, history_inserted = self._displace_current(listened=True)
        if self._move_on():
            return QueueMutation(queue_reset=True, history_inserted=history_inserted)
        return QueueMutation(
            queue_removed_index=0,
            # Only signal a history insert if one actually happened — a
            # duplicate of the current top is discarded, so the view must not
            # move.
            history_inserted=history_inserted,
        )

    def play_at(self, indices: Iterable[int], listened: bool) -> QueueMutation:
        """
        Play the given queue rows: they move to the front in the order given,
        and the first of them becomes queue[0].

        Everything not named stays in the queue, in order. Nothing is skipped
        into history — that is the whole point.
        """
        rows = sorted({i for i in indices if 0 <= i < len(self)})
        if not rows:
            return QueueMutation()

        if rows == [0]:
            # Already at the front. Replaying it is a playback concern, not a
            # queue one, so there is nothing to report.
            return QueueMutation()

        # Pull the targets out first so the surviving rows keep their order,
        # then decide what happens to whatever was playing.
        from_rest = rows[0] > len(self._up_next)
        first, *others = targets = self._lift(rows)
        for entry in targets:
            entry.pop("interrupted", None)

        displaced = None
        history_inserted = False
        dropped = 0
        if rows[0] != 0:
            displaced, history_inserted = self._displace_current(listened)
            dropped = 1 if displaced is None else 0

        self._current = first
        if from_rest:
            self._mark_taken(first)
        # Never really heard, so it drops in behind the new current track rather
        # than being thrown away.
        self._up_next[0:0] = others + ([] if displaced is None else [displaced])

        # Say what happened rather than that everything did. Nothing here is
        # created or destroyed except the track that was playing, and only when
        # it was listened to; the rest is the same rows in a different order, so
        # a reset would throw away the one thing a view could show — which row
        # came to the front, and from where.
        #
        # Order matters, and the removal goes first: a track that is leaving
        # should be seen leaving from where it was, not shuffled down a slot and
        # then taken out of the middle.
        #
        # Each target lands at its own position in the block. `rows` is
        # ascending, so a target is never disturbed by the ones moved before it
        # — they all started above it and end above it — and its index only has
        # to be adjusted for the removal that has already happened.
        moves = [(row - dropped, slot) for slot, row in enumerate(rows)]
        moves = [(src, dst) for src, dst in moves if src != dst]

        if not dropped and not moves:
            # The rows named were already at the front, in the order they were
            # already in. Nothing left the queue either, or `dropped` would say
            # so, and nothing reached history without something leaving.
            return QueueMutation()

        return QueueMutation(
            queue_removed_index=0 if dropped else None,
            queue_moved=moves,
            history_inserted=history_inserted,
        )

    def play_entries(self, entries: Iterable[dict], listened: bool) -> QueueMutation:
        """
        Play tracks that are not already queue rows — a library, search,
        playlist or history row. They are inserted at the front in order and
        the first one becomes queue[0].

        The source row is left alone: playing a history row is a new play, not
        a rewind, so history keeps its record of the earlier one.
        """
        tagged = [self._from_outside(e) for e in entries]
        if not tagged:
            return QueueMutation()

        was_empty = self._current is None
        displaced, history_inserted = self._displace_current(listened)

        # Nothing to go back to afterwards, so these are not an interruption of
        # anything. They are what is being played.
        if (displaced is None and not self._up_next and not self._rest
                and (self._repeat != "all" or not self._order)):
            self._adopt(tagged)
        else:
            self._current = tagged[0]
            self._up_next[0:0] = tagged[1:] + ([] if displaced is None else [displaced])

        # A single insert onto an empty-or-untouched queue is describable;
        # anything else moved two things at once.
        if was_empty and len(tagged) == 1:
            return QueueMutation(queue_inserted_index=0, history_inserted=history_inserted)
        return QueueMutation(queue_reset=True, history_inserted=history_inserted)

    def previous(self) -> QueueMutation:
        """
        Rewind one step: history[0] comes back out of history and becomes
        queue[0], and everything else shifts back one slot.

        This is the only place a history row is consumed, and it is the right
        one — Previous undoes a play, so that play stops being in the past.
        Nothing is written to history here: a rewind is not "done with this
        one", so the outgoing track is not recorded and does not leave. It
        lands at queue[1], which is what makes Next walk straight back forward
        again.

        A song of this pass is un-heard as well. One from an earlier pass, or
        another collection, comes back as a one-off.
        """
        if not self._history:
            return QueueMutation()

        # Re-entering the queue: a fresh uid so this row is a distinct instance
        # from any copy history still holds.
        popped = self._history.pop(0)
        self._history_selected.discard(popped.get("uid"))
        entry = self._fresh(popped)

        # ``listened=False`` is the statement that this is a rewind. The
        # outgoing track is not finished with — it is the very next thing
        # ahead of the listener — so it comes straight back however long it
        # played for, and its play is not recorded. Were it recorded, the next
        # Previous would pull that same track back out of history and the
        # queue would hold it twice.
        displaced, _ = self._displace_current(listened=False)
        if displaced is not None:
            self._up_next.insert(0, displaced)

        if self._is_ours(entry):
            self._heard.discard(entry["position"])
            self._songs[entry["position"]] = entry
        else:
            self._release(entry)
        self._current = entry
        if not self._order:
            self._adopt(self.queue_entries())

        # Always one row arriving at the front and nothing else moving. Either
        # nothing was playing, or the current track came straight back in
        # behind the row pulled out of history — same uid, one slot lower, so
        # as far as the queue is concerned it never left. Saying so rather than
        # resetting is what lets a view show the arrival; a reset tells it only
        # that everything is different now.
        return QueueMutation(queue_inserted_index=0, history_removed_index=0)

    # ------------------------------------------------------------------
    # Across a restart
    # ------------------------------------------------------------------

    def snapshot(self) -> dict:
        """The whole queue as plain data. ``app/queue/snapshot.py`` has the shape."""
        index = {position: i for i, position in enumerate(self._order)}

        def place(entry: dict):
            return index[entry["position"]] if self._is_ours(entry) else saved_entry(entry)

        return {
            "version": snapshots.VERSION,
            "songs": [saved_entry(self._songs[p]) for p in self._order],
            "source": list(self._source),
            "unshuffled": [index[p] for p in self._unshuffled],
            "resume": self._resume,
            "heard": sorted(index[p] for p in self._heard),
            "handBuilt": self._hand_built,
            "shuffle": self._shuffle,
            "current": None if self._current is None else place(self._current),
            "upNext": [place(e) for e in self._up_next],
            "interrupted": [place(e) for e in self._up_next if self._is_waiting(e)],
            "rest": [place(e) for e in self._rest],
            "history": [place(e) if self._is_ours(e) else None for e in self._history],
        }

    def restore(self, snapshot: dict, history: Iterable[dict]) -> None:
        """Take up where :meth:`snapshot` left off, with nothing loaded.

        ``history`` is what was in history at the time. Raises ValueError, with
        nothing changed, for a snapshot that does not add up.
        """
        saved = snapshots.checked(snapshot)

        self._clear()
        self._begin([self._tag(entry) for entry in saved["songs"]], saved["handBuilt"])
        self._source = saved["source"]
        self._shuffle = saved["shuffle"]
        self._unshuffled = saved["unshuffled"]
        self._resume = saved["resume"]
        self._heard = saved["heard"]

        def row(value) -> dict:
            return self._songs[value] if type(value) is int else self._tag(value)

        self._current = None if saved["current"] is None else row(saved["current"])
        self._up_next = [row(value) for value in saved["upNext"]]
        self._rest = [row(value) for value in saved["rest"]]
        for position in saved["interrupted"]:
            self._songs[position]["interrupted"] = True
        self._queue_selected.clear()

        # Previous takes a song of this pass back into it, so history has to
        # know which ones those are. One it cannot vouch for is a one-off.
        self.set_history(history)
        for entry, position in zip(self._history, saved["history"]):
            if position is not None and self._songs[position]["id"] == entry["id"]:
                entry.update({"position": position, "pass": self._pass})

    # ------------------------------------------------------------------
    # Helper methods
    # ------------------------------------------------------------------

    def _history_prepend(self, entry: dict) -> bool:
        """
        Prepend a fresh-uid copy of ``entry`` to history unless it duplicates
        the current top, in which case it is discarded. Returns True only if a
        row was actually inserted (False when discarded as a duplicate).

        Inserting a copy (rather than the original object) keeps every history
        row a distinct instance — see :meth:`_fresh`.
        """
        if self._history and self._history[0]["id"] == entry["id"]:
            return False
        self._history.insert(0, self._fresh(entry))
        self._cap_list(self._history, self._max_history)
        return True

    @staticmethod
    def _cap_list(lst: list[dict], max_size: int) -> None:
        """Remove items from the end of the list if it exceeds max_size."""
        while len(lst) > max_size:
            lst.pop()

    # ------------------------------------------------------------------
    # Selection
    #
    # Every method takes a ``history`` flag selecting which view's set to act
    # on, so the queue and history views are managed independently. ``history``
    # defaults to False (queue) since that is the common case.
    # ------------------------------------------------------------------

    def set_selected(self, uid: int, selected: bool, history: bool = False) -> None:
        """Toggle selection for a single row (additive to existing selection)."""
        sel = self._selection_set(history)
        if selected:
            sel.add(uid)
        else:
            sel.discard(uid)

    def set_selected_exclusive(self, uid: int, history: bool = False) -> None:
        """Set this row as the only selected row (clear all others)."""
        sel = self._selection_set(history)
        sel.clear()
        sel.add(uid)

    def set_selected_multiple(self, uids: set[int], history: bool = False) -> None:
        """Replace entire selection with the given set of row uids."""
        if history:
            self._history_selected = set(uids)
        else:
            self._queue_selected = set(uids)

    def is_selected(self, uid: int, history: bool = False) -> bool:
        return uid in self._selection_set(history)

    def clear_selection(self, history: bool = False) -> None:
        self._selection_set(history).clear()

    def selected_ids(self, history: bool = False) -> frozenset[int]:
        """Currently selected row uids (not track/content ids) for the view."""
        return frozenset(self._selection_set(history))
