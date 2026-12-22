# 0018. Shuffle and repeat are modes the queue holds, and the desktop shows them

**Status:** Accepted · **Date:** 2026-12
**Supersedes:** [0006](0006-mpris-omits-shuffle-and-repeat.md)
**Affects:** `app/queue/queue_manager.py`, `app/viewmodels/player_view_model.py`, `app/system/mpris.py`, `app/system/smtc.py`

---

## Context

[ADR 0006](0006-mpris-omits-shuffle-and-repeat.md) kept shuffle and repeat off
the desktop's media controls because Kroma had neither. Shuffle was something a
button did once: it built a mixed list, replaced the queue with it and threw the
real order away. There was nothing to turn off again. Repeat did not exist,
because a song that had played had left the queue for good.

That record also said what would reverse it: the queue growing real modes.

---

## Decision

**Shuffle and repeat are state. `QueueManager` holds both, and everything else
shows them or asks for a change.**

- The queue remembers the *collection* it is playing from, whole and in its own
  order. That is what turning shuffle off goes back to, and what repeat goes
  round again.
- `PlayerViewModel` offers them as `shuffle` and `repeatMode`, and saves them
  with the settings.
- The player bar, MPRIS and the Windows controls all read and write those two
  properties. None of them keeps a copy.

| Kroma | MPRIS `LoopStatus` | Windows `AutoRepeatMode` |
|---|---|---|
| `"off"` | `None` | `NONE` |
| `"all"` | `Playlist` | `LIST` |
| `"one"` | `Track` | `TRACK` |

`TrackList` and `Playlists` stay out of MPRIS, for the reason in ADR 0006. The
rule it followed still holds: a control that silently does nothing is worse than
no control.

---

## Consequences

**A change made anywhere shows everywhere.** A desktop widget, a `playerctl`
command and the player bar move the same switch, and each hears about it through
the same notify signal.

**The queue costs more to keep.** It was one list. It is now the current song,
*Up next*, the rest of the collection and the collection itself, and the saved
session holds all of them.

**Windows has to be told first.** It sends no change request for a value the
application has never set, so `SmtcService` sets both when it starts.

**A value nobody knows is ignored.** A client that sets a `LoopStatus` outside
the specification changes nothing and gets no error.

---

## Alternatives considered

**Keep shuffle as an action.** Nothing to build, and no way to turn it off, to
show it as on, or to repeat a list.

**Pick a random song each time one ends.** No order to store. The queue could no
longer show what plays next, and songs would come round twice before others had
played at all.

**Let each desktop service keep its own copy.** The two would drift from the
player the first time a change went round them. `app/system/` mirrors the player
and owns nothing.

---

## See also

- [Shuffle and repeat](../../plans/SHUFFLE_AND_REPEAT_PLAN.md) — how both should
  behave, and why
- [system-integration](../03-components/system-integration.md)
- [play-a-track](../04-workflows/play-a-track.md#add-a-playback-mode-shuffle-repeat)
