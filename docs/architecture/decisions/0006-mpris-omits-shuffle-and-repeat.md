# 0006. MPRIS deliberately does not advertise shuffle or repeat

**Status:** Superseded by [0018](0018-shuffle-and-repeat-are-modes-the-queue-holds.md) · **Date:** 2025-08
**Affects:** `app/system/mpris.py`, `app/queue/queue_manager.py`

> **Superseded (2026-12).** The queue has both modes now, so the desktop shows
> them ([ADR 0018](0018-shuffle-and-repeat-are-modes-the-queue-holds.md)). What
> this record says about `TrackList` and `Playlists` still stands. The method it
> names below no longer exists and is left as plain text.

---

## Context

The MPRIS2 `Player` interface defines `LoopStatus` and `Shuffle` as **optional**
properties. Media widgets, lock screens and `playerctl` all show a shuffle button
and a repeat button when a player advertises them.

Kroma has neither mode. **Shuffle here is an action, not a state**: the header
button builds a shuffled list and calls replaceQueueAndPlayEntries(). There is
nothing to toggle, and nothing that stays on. Repeat does not exist at all.

Implementing the properties anyway would mean either lying about state Kroma does
not keep, or accepting a `Set` and doing nothing with it.

---

## Decision

**`LoopStatus` and `Shuffle` are absent from `_PlayerAdaptor`.**
`TrackList` and `Playlists` are not implemented either, and `HasTrackList` is
false accordingly.

The rule this follows is stated in `gui/README.md`:

> **A control that silently does nothing is worse than no control.**

Both properties being optional, clients grey the buttons out when they are
missing — which is the honest outcome.

---

## Consequences

**The desktop shows two greyed-out buttons.** That reads correctly: this player
does not have those modes.

**MPRIS stays a mirror.** The design contract for `app/system/` is that state
flows out of `PlayerViewModel` and commands flow back into its existing slots,
and that **nothing there owns playback state or reimplements queue policy.**
Accepting a `Shuffle` set with nowhere to put it would be the first exception,
and the first place two sources of truth could disagree.

**The path forward is written down.** `_PlayerAdaptor` carries a note describing
what to change when the queue grows the modes. In order:

1. state on `QueueManager`, honoured in `advance()` and `previous()`;
2. a key in `PlaybackSettings`;
3. properties on `PlayerViewModel`, so QML and D-Bus see the same thing;
4. `LoopStatus` and `Shuffle` on `_PlayerAdaptor`, reading and writing those,
   added to the dirty set so `PropertiesChanged` fires.

**Nothing is blocked by this.** The decision is about not advertising a
capability, not about not having one — it can be reversed the day the queue
actually has modes, in one direction, without a compatibility problem.

---

## Alternatives considered

**Advertise them and accept `Set` as a no-op.** The button lights up and nothing
happens. This is exactly the failure the Nocturne rule names.

**Advertise `Shuffle` and map `Set(true)` onto "shuffle the queue now".** Closer
to honest, and still wrong: the property would report `false` immediately
afterwards, because there is no state, so a client's toggle would spring back.
And a client that reads it as a *mode* would be wrong about what happens at the
end of the queue.

**Implement the modes first, then advertise them.** The right order — and a
feature decision about the queue, not about D-Bus. This ADR is about what to do
in the meantime.

**Implement `TrackList` too.** A larger surface with its own object-path
lifecycle, for a payoff the media widget does not display. Not ruled out, just
not done.

---

## See also

- [system-integration](../03-components/system-integration.md#deliberate-omissions)
- [play-a-track](../04-workflows/play-a-track.md#add-a-playback-mode-shuffle-repeat)
- `gui/README.md` — where the rule is stated
