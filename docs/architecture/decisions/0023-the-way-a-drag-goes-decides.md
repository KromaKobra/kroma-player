# 0023. The way a drag goes decides what it does

**Status:** Accepted · **Date:** 2026-12
**Affects:** `gui/components/tracks/TrackGestures.qml`, `gui/components/tracks/TrackTable.qml`, `gui/components/tracks/CarriedTracks.qml`, `gui/components/tracks/TrackDrop.qml`, `gui/App/TrackDrag.qml`

---

## Context

Dragging on a track list scrolled it, which the wheel does too. Selecting several tracks
needed Ctrl or Shift, and getting them into the queue or a playlist needed a menu, which
put them at the end or next and nowhere else.

One drag should do both: select, and carry tracks to another panel. In the queue and in
playlists it already had two meanings on a row's number, to reorder and to remove.

---

## Decision

**Up or down selects, sideways picks up. It is decided once, after 10 pixels, and no key
is involved. A row's number keeps the drag it had.**

- A track that is selected is picked up whichever way it is dragged, with the others that
  are selected.
- Tracks go where a line shows, between two rows of the queue or of an open playlist, or
  to the end of a playlist's pin or card. In the list they came from they move, and
  anywhere else they are added.
- A sweep over rows is drawn by the table. The model is told once, when it is over.
- Between windows the desktop has the drag, as it has for a panel.

---

## Consequences

**There is nothing to look up.** Panels are mostly side by side, so whoever wants to take
a track to another one goes sideways without thinking about it.

**Dragging no longer scrolls with a mouse.** The wheel, the touchpad, the scroll bar and a
finger do. A list scrolls by itself while a drag is near its top or bottom.

**With the queue below the list**, a track that is not selected has to be pulled sideways
first, or clicked.

**A long sweep costs the same as a short one.** Telling the model at every step took 32 ms
at 1,000 rows and 183 ms at 5,000. The details panel follows only when the hand lets go.

**Two windows look a little different from one.** The desktop draws the covers then. They
do not fade over places that take nothing, and the wheel does not scroll meanwhile.

---

## Alternatives considered

**Ctrl to select, or Ctrl to carry.** There would be no doubt about which it is, and
nobody would find it.

**Always carry.** Simple, but selecting would stay as it was.

**A handle for carrying, as the number is one for reordering.** One more thing in every
row, in lists where the number already means something else.

**Kroma tracking the pointer through its panels itself**, as it does for a panel that is
dragged. Every page would have to report its lists and rows, in every window. Qt's
`DropArea` knows what is on top and what is cut off, and hears from the desktop too.

---

## What would reverse it

People who want to select and find themselves holding a track, or the other way round,
more than now and then.

---

## See also

- [Component guide](../../../gui/components/README.md#dragging-tracks): how to make a list or anything else take tracks
- [Drag to select tracks, and to carry them](../../plans/TRACK_DRAGGING_PLAN.md): the rules in full
