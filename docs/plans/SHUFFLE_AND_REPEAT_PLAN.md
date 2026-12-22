# Shuffle and repeat

> **Status: proposed (2026-12-21).** Nothing here is built yet. Three choices need your decision first. They are listed under [Decisions for you](#decisions-for-you).

Read this if you are deciding how shuffle and repeat should work in Kroma Player, or building them.

**Prerequisites:** [Play a track](../architecture/04-workflows/play-a-track.md) · [ADR 0006](../architecture/decisions/0006-mpris-omits-shuffle-and-repeat.md)

## The short version

**Make shuffle and repeat switches that stay on, and give the queue a memory of what it is playing from.**

Today the queue is one list, and songs leave it as they play. That works well for playing in order. It cannot support these two controls, because both need something the list throws away:

- **Turning shuffle off** needs the original order. Kroma discards it when it shuffles.
- **Repeating** needs the songs that already played. Kroma has removed them.

So this is mostly a queue change with two buttons on top. The queue should keep three things apart: the song playing now, the songs you added by hand, and the album or playlist you are playing from.

Your main queue rule survives: jumping to a song never throws away the songs you passed over. The queue also gets safer, because starting an album will no longer delete songs you queued by hand.

## How shuffle and repeat work

Three terms are used throughout:

- **Collection:** what you pressed play on. An album, a playlist, an artist, the Songs page or a set of search results.
- **Added songs:** songs you put in the queue yourself with *Play next* or *Add to queue*.
- **Pass:** one run through the collection, in which each song plays once.

### Shuffle answers "in what order?"

Shuffle is a switch, not an action. It stays on until you turn it off, including for the next album you play.

| Moment | What listeners expect |
| --- | --- |
| Turn it on while a song plays | The song carries on. Everything else in the collection not yet heard is mixed, including songs before the one you started from |
| While it is on | The order is chosen once and then stays put. What the queue shows is what plays, and no song plays twice in a pass |
| Press Previous | You get the song you actually heard last, not a random one |
| Turn it off | The song carries on, and the collection continues in its own order from there |
| Added songs | They stay in the order you added them, ahead of the collection |

### Repeat answers "what happens at the end?"

Repeat has three states. One button steps through them in this order.

| State | When a song ends | When the collection ends | Pressing Next |
| --- | --- | --- | --- |
| **Off** | Next song | Playback stops | Next song |
| **All** | Next song | A new pass begins. With shuffle on, it is mixed again | Next song, going round to the start after the last one |
| **One** | The same song again | Not reached by itself | Next song, which then repeats |

The last cell is where players often go wrong. Repeat one applies when a song *ends*. Pressing Next is a request to leave the song, so it has to work.

Added songs play once and are never repeated. They were a one-time request.

### One example

An album of eight songs, with song X added by hand.

| You do this | Playing | Added | Rest of the collection |
| --- | --- | --- | --- |
| Double-click song 3 | 3 | | 4 5 6 7 8 |
| Add X to the queue | 3 | X | 4 5 6 7 8 |
| Turn shuffle on | 3 | X | 7 1 5 8 2 6 4 |
| Press Next twice | 7 | | 1 5 8 2 6 4 |
| Turn shuffle off | 7 | | 8 |
| Turn repeat all on | 7 | | 8, then 1 to 8 again |

## What Kroma does today

I ran the current `QueueManager` to confirm the first four.

| Today | Why it matters |
| --- | --- |
| Shuffle and Play both call `replaceQueueAndPlayEntries()`, which replaces the whole queue | Songs you queued by hand are deleted. The song that was playing is not put in history, so Previous cannot return to it |
| *Add to queue* puts a song at the very end | During an 800-song shuffle it lands at position 801, so you will probably never hear it |
| Double-clicking a song in an album plays only that song | With an empty queue, the music stops after one song. There is no collection to shuffle or repeat |
| When the last song ends, the queue is empty | Nothing is left to repeat |
| Three QML files each contain their own shuffle: `gui/components/library/DetailHero.qml`, `gui/views/library/LibraryView.qml` and `gui/views/search/SearchView.qml` | The rules live in the interface, so the desktop's media controls cannot use them |

Much of the groundwork is already there. Queue entries record where they came from and whether they were queued by hand (`via`). History already works as the Previous stack, which is what shuffle needs. ADR 0006 left the media controls out until the queue had real modes, and this plan provides them.

## Recommended behavior

### What each control does

Two rules cover every control: **a button that names an order sets the switch, and everything else follows it.**

| Control | Plays | Shuffle switch |
| --- | --- | --- |
| **Play** on an album, playlist, artist, Songs or Search page | The collection from the top | Turns off |
| **Shuffle** on the same pages | The collection from a random song | Turns on |
| Double-click a song in an album, playlist or artist, or press play on a song in Songs | The collection, starting at that song | Follows |
| The play button on an album, artist or playlist card, including Home | The collection | Follows |
| A single song from Search, Home or History | That song now, then back to where you were | Not affected |
| *Play next* | Straight after the current song | Not affected |
| *Add to queue* | After the other songs you added, before the rest of the collection | Not affected |

Play has to turn shuffle off because the two buttons sit side by side. If Play followed the switch, both would do the same thing whenever shuffle was on.

The right-click menu keeps today's behavior as *Play only this song*.

### When you build a queue by hand

If nothing is playing and you add songs yourself, those songs become the collection when you press play. Shuffle and repeat then work on them. Without this, both buttons would light up and do nothing, which breaks your rule that "a control that silently does nothing is worse than no control". Spotify users have [asked for a way to shuffle their own queue](https://community.spotify.com/t5/Live-Ideas/All-Platforms-Can-we-have-a-shuffle-queue-button/idc-p/5188936), so this is a chance to do better.

The same applies to one song played with nothing else queued: it becomes a collection of one, so repeat all loops it.

### The interface

**Player bar.** Shuffle, Previous, Play, Next, Repeat, in that order.

- The `shuffle` and `repeat` icons already exist. Repeat one needs a variant with a small "1".
- Show an active button with the accent color **and** a small dot. Kroma's accent comes from the cover art, so color alone will sometimes be too faint to read.
- Name the state in the tooltip and to screen readers: "Shuffle is on", "Repeating this song".
- Use `Ctrl+S` for shuffle and `Ctrl+R` for repeat. Neither is taken.

**Queue panel.** This is where people learn what the switches do.

- Mark where added songs end and the collection begins, with labels such as *Added by you* and *Next from Discovery*.
- Say what happens at the end when repeat all is on: "Then starts again" or "Then reshuffles and starts again".
- Offer *Clear* for added songs alone. The existing *Clear* keeps emptying everything.

**Settings.** Add none. Both switches are remembered between launches, like the volume.

### A shuffle that feels random

A truly random order often puts songs by one artist together, and people hear that as broken. Spotify started with a purely random shuffle, [changed it in 2014 after complaints](https://www.popsci.com/technology/shuffle-play-history/), and now [picks the freshest of several random orders](https://engineering.atspotify.com/2025/11/shuffle-making-random-feel-more-human) by default for Premium users.

Your [personalization design](../../design/music-personalization.md) already contains the right method: draw songs at random, but make an artist or album less likely just after it has played. I recommend using that spacing for everyone from the start. It reads only the tags, never listening history. That changes one rule in the design, which currently falls back to a plain random order when personalization is off. Personalized weights can then be added later without touching the queue.

## Decisions for you

I recommend the first option in each case, and the rest of the plan assumes it.

1. **Should double-clicking a song in an album play the album from there?**
   - *Yes (recommended).* It is what other players do, and it gives shuffle and repeat something to work on. It is also the biggest change to daily use.
   - *No.* Then the two switches only matter after using a Play or Shuffle button.
2. **Should *Add to queue* go before the rest of the collection?**
   - *Yes (recommended).* Your picks get heard.
   - *No, keep it last.* It is simpler, but the songs get lost behind a long shuffle.
3. **When shuffle is turned off, what happens to unheard songs from earlier in the collection?**
   - *Leave them out of this pass (recommended).* "In order from here" is easy to predict, and it is the usual convention. In the example above, turning shuffle off at song 7 leaves only song 8. Turning shuffle back on brings the others back.
   - *Play them after the last song.* Nothing visible leaves the queue, which is closer to your existing rule. The cost is that an album no longer ends at its last song.

## How to build it

### The queue

Keep the class `QueueManager` in `app/queue/queue_manager.py` and keep it free of Qt. Change what it stores:

| State | Holds |
| --- | --- |
| Current | The entry playing now |
| Front | What plays before the collection: added songs, and barely heard songs that were interrupted |
| Collection | Its source and its songs in their own order. Each has a fixed position, so the same song can appear twice |
| Plain order and cursor | The order used with shuffle off, including your jumps and drags, and how far playback has got |
| Mixed order | The songs still to come with shuffle on. Absent when it is off |
| Heard | The positions finished in this pass |
| Shuffle and repeat | The two switches |

**`queue_entries()` should still return one flat list:** current, then front, then the rest of the collection. Row 0 stays the playing song. The queue model, Home, MPRIS and the Windows controls all rely on that, so they keep working. Next still removes the first row and Previous still inserts one, so the queue's animations survive. Toggles, new passes and new collections reset the list instead.

These rules are easy to get wrong:

1. **Before mixing, write what is on screen into the plain order.** Then turning shuffle on and off again restores the collection's order exactly. An interrupted song waiting at the front rejoins the collection, so it moves behind any added songs.
2. **Only songs taken from the collection move the cursor.** Added songs and songs replayed through Previous do not.
3. **Turning shuffle off puts the cursor after the current song.** If a one-off song is playing, use the collection song it interrupted.
4. **A drag or jump while shuffled changes the mixed order only.** Removing a song removes it from the collection too.
5. **A new pass starts from the collection's own order.** A mixed pass must not open with the song that just played.
6. **History entries remember their collection, pass and position.** Previous can then un-hear a song from this pass. Anything older plays as a one-off.

I tested these rules with a throwaway model and random sequences of actions. With both switches off, it matched the current `QueueManager` row for row, history included, over about 289,000 steps. With them on, a double toggle always restored the collection's order, and added songs always kept theirs. The model did not cover dragging, playing several selected rows at once, or queues built by hand, so those need their own tests.

### Problems to handle

| Problem | What to do |
| --- | --- |
| `_skip_tracks_without_backing()` stops searching after the rows left in the queue. With repeat all it could stop too early, then play a song it should skip | Search one full pass. If no song has an instrumental, stop playback |
| A deleted track leaves only the visible rows, so repeat all would bring it back | Remove it from the collection as well |
| `can_go_next` is false on the last song and updates only when the track changes | Make it true when repeat is all or one, and signal it when the queue or a switch changes |
| *Queue saved on exit* stops at 500 songs, so a restored 3,000-song collection would repeat only 500 | Save the whole collection, which is only a list of ids. Replace the number with an on/off setting |
| Repeat one must count as separate plays | Load the song again through `load_track()`. Listening history then logs a new play and already flags it as a repeat. Check that the artwork and lyrics do not flicker |
| The queue's drag code multiplies the row number by the row height, so headings with their own height would break it | Draw the section labels on the line between rows, taking no extra space |

### Phases

Phases 1 to 4 belong in one release. Phase 5 can follow.

**1. Queue core.** Rebuild `QueueManager` as above, with no visible change.
- Most of `tests/test_queue_policy.py` should pass untouched. Expect changes to the tests for *Add to queue* and for moving the playing row, which should no longer be movable.
- Add a randomized test for the six rules.

**2. Player and saved state.**
- Give `PlayerViewModel` a writable `shuffle` and `repeatMode`, and one `playCollection` call taking the songs, a starting song, and whether to turn shuffle on, off or leave it.
- Move every caller of `replaceQueueAndPlayEntries()` to it, including `app/viewmodels/home_view_model.py`. Then delete the three QML shuffles.
- Store the switches in `app/settings/playback.py` and the collection in the session. Read the old `queue_entries` once: entries marked `queued` become added songs, and the rest become the collection.

**3. Interface.** Add the two buttons, the shortcuts, the queue labels and the menu item. The files are `gui/components/playback/PlayerBar.qml`, `gui/components/shell/RouteScope.qml`, `gui/views/playback/QueueView.qml` and `gui/components/tracks/TrackTable.qml`. The settings pages have uncommitted work, so commit that before changing *Queue saved on exit*.

**4. Desktop controls and documentation.**
- **Linux:** add `Shuffle` and `LoopStatus` in `app/system/mpris.py`. Off, one and all map to `None`, `Track` and `Playlist`.
- **Windows:** add the matching properties and change requests in `app/system/smtc.py`. Set initial values at startup, because Windows sends no change requests until a value has been set.
- **Documentation:** write a new ADR that replaces 0006. Update [context](../architecture/01-context.md), [play a track](../architecture/04-workflows/play-a-track.md), [system integration](../architecture/03-components/system-integration.md), [the view model reference](../VIEWMODELS.md) and [the interface README](../../gui/README.md).

**5. Better shuffle.** Put the order in one function with a replaceable random seed. Start with a plain random order in phase 1, then add artist and album spacing here. Skip artist spacing within an artist and album spacing within an album.

### Done when

- [ ] Turning shuffle on or off never interrupts the song playing.
- [ ] Turning it on and straight off again leaves the collection in the same order.
- [ ] Each song plays once per pass, and no song plays twice in a row between passes.
- [ ] Added songs keep their order through every toggle and survive starting another collection.
- [ ] Previous returns to the song heard last, shuffled or not, even across collections.
- [ ] With repeat one, a song that ends plays again and Next moves on.
- [ ] After a restart, the switches, the order and the collection are as they were left.
- [ ] The player bar, media keys and desktop widget always show the same state.

## Leave for later

- **Gapless playback.** Kroma loads the next song only when the current one ends, so repeat one will have a short gap. It affects every song change and deserves its own project.
- **Shuffle by album,** which plays whole albums in random order. Apple Music has it, and it would fit a local library well.
- **Endless play** that adds similar songs at the end. The personalization design already covers it.

## Sources

| Source | Used for |
| --- | --- |
| [Spotify: Shuffle play](https://support.spotify.com/us/article/shuffle-play/) | Shuffle as an on/off state |
| [Spotify Community: How the play queue works](https://community.spotify.com/t5/FAQs/How-does-the-Play-Queue-work/ta-p/1308142) | Added songs play before the collection. The order of the repeat states |
| [Apple Music for Mac: Shuffle or repeat songs](https://support.apple.com/en-gb/guide/music/mus2989/mac) | Button states, the "1" for repeat one, shuffle by album |
| [Android Media3: Playlists](https://developer.android.com/media/media3/exoplayer/playlists) | Keeping the original order beside the shuffled one. Next under repeat one |
| [MPRIS player interface](https://specifications.freedesktop.org/mpris/latest/Player_Interface.html) | Linux shuffle and loop values |
| [Windows media transport controls](https://learn.microsoft.com/en-us/windows/uwp/audio-video-camera/system-media-transport-controls) | Windows change requests |
| [Fiedler: The art of shuffling music](https://keyj.emphy.de/?p=66) | Why pure randomness suits music badly |
| [BitChord issue 1545](https://github.com/kushagrasinghx/BitChord/issues/1545) | A real bug report on what should play after shuffle is turned off |

Neither the Spotify nor the Apple pages say what happens to the order when shuffle is turned off, or whether added songs survive starting something new. For those two points I relied on smaller open-source players and on Kroma's own rules.
