# Shuffle and repeat

> **Status: built (2026-12-22).** Where this page says "today", it means before the work began. How it was built is in [the migration plan](SHUFFLE_AND_REPEAT_MIGRATION_PLAN.md).

Read this if you are deciding how shuffle and repeat should work in Kroma Player, or building them.

**Prerequisites:** [Play a track](../architecture/04-workflows/play-a-track.md) · [ADR 0018](../architecture/decisions/0018-shuffle-and-repeat-are-modes-the-queue-holds.md)

## The short version

**Make shuffle and repeat switches that stay on, and give the queue a memory of what it is playing from.**

Today the queue is one list, and songs leave it as they play. That works well for playing in order. It cannot support these two controls, because both need something the list throws away:

- **Turning shuffle off** needs the original order. Kroma discards it when it shuffles.
- **Repeating** needs the songs that already played. Kroma has removed them.

So this is mostly a queue change with two buttons on top. The queue should keep three things apart: the song playing now, a short *Up next* list of songs you added by hand, and the album or playlist you are playing from.

Your main queue rule survives: jumping to a song never throws away the songs you passed over. The queue also gets safer, because starting an album will no longer delete songs you queued by hand.

## How shuffle and repeat work

Three terms are used throughout. Only *Up next* appears in the app.

- **Collection:** the list you pressed play on. An album, a playlist, an artist, the Songs page or a set of search results.
- **Up next:** songs you put in the queue yourself with *Play next* or *Add to queue*. They play before the rest of the collection.
- **Pass:** one run through the collection, in which each song plays once.

### What a collection is

A collection is not a new thing in your library. You never create, name or save one. It is the queue's memory of what you are playing from.

- **It begins** when you press play on something. Kroma copies that list of songs, in order.
- **It stays whole** while songs play. The queue shows only what is left, but Kroma keeps the full list. That is what lets shuffle turn off and repeat start again.
- **It ends** when you play a different album or playlist, which takes its place. *Up next* carries over.
- **It is a copy.** Reordering the queue never changes the album or playlist. Adding a song to a playlist that is already playing takes effect the next time you play it.

There is always one collection at most, and one *Up next* list.

### Shuffle answers "in what order?"

Shuffle is a switch, not an action. It stays on until you turn it off, including for the next album you play.

| Moment | What listeners expect |
| --- | --- |
| Turn it on while a song plays | The song carries on. Everything else in the collection not yet heard is mixed, including songs before the one you started from |
| While it is on | The order is chosen once and then stays put. What the queue shows is what plays, and no song plays twice in a pass |
| Press Previous | You get the song you actually heard last, not a random one |
| Turn it off | The song carries on, and the collection continues in its own order from there |
| Songs in *Up next* | They keep their order, ahead of the collection |

### Repeat answers "what happens at the end?"

Repeat has three states. One button steps through them in this order.

| State | When a song ends | When the collection ends | Pressing Next |
| --- | --- | --- | --- |
| **Off** | Next song | Playback stops | Next song |
| **All** | Next song | A new pass begins. With shuffle on, it is mixed again | Next song, going round to the start after the last one |
| **One** | The same song again | Not reached by itself | Next song, which then repeats |

The last cell is where players often go wrong. Repeat one applies when a song *ends*. Pressing Next is a request to leave the song, so it has to work.

Songs in *Up next* play once and are never repeated. They were a one-time request.

### One example

An album of eight songs, with song X added by hand.

| You do this | Playing | Up next | Rest of the collection |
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
| Shuffle and Play both replace the whole queue | Songs you queued by hand are deleted. The song that was playing is not put in history, so Previous cannot return to it |
| *Add to queue* puts a song at the very end | During an 800-song shuffle it lands at position 801, so you will probably never hear it |
| Double-clicking a song in an album plays only that song | With an empty queue, the music stops after one song. There is no collection to shuffle or repeat |
| When the last song ends, the queue is empty | Nothing is left to repeat |
| Three QML files each contain their own shuffle: `gui/components/library/DetailHero.qml`, `gui/views/library/LibraryView.qml` and `gui/views/search/SearchView.qml` | The rules live in the interface, so the desktop's media controls cannot use them |

Much of the groundwork is already there. Queue entries record where they came from and whether they were queued by hand (`via`). History already works as the Previous stack, which is what shuffle needs. ADR 0006 left the media controls out until the queue had real modes, and this plan provides them.

## Recommended behavior

### Play next and Add to queue

Both put songs in the same *Up next* list. The difference is which end.

| | Goes to | Plays |
| --- | --- | --- |
| ***Play next*** | The top of *Up next* | Straight after the current song |
| ***Add to queue*** | The bottom of *Up next* | After the songs you already added, before the rest of the collection |

If *Up next* is empty, both do the same thing. The difference appears from the second song. With an album at song 3:

| You press | The queue after song 3 |
| --- | --- |
| *Add to queue* on A | **A**, 4, 5, 6, 7, 8 |
| *Add to queue* on B | **A, B**, 4, 5, 6, 7, 8 |
| *Play next* on C | **C, A, B**, 4, 5, 6, 7, 8 |

*Up next* is not a second collection. It has no shuffle and no repeat, and each song leaves it once played.

### What each control does

Two rules cover every control: **a button that names an order sets the switch, and everything else follows it.**

| Control | Plays | Shuffle switch |
| --- | --- | --- |
| **Play** on an album, playlist, artist, Songs or Search page | The collection from the top | Turns off |
| **Shuffle** on the same pages | The collection from a random song | Turns on |
| Double-click a song in an album, playlist or artist, or press play on a song in Songs | The collection, starting at that song | Follows |
| *Play* on an album, artist or playlist card or its menu, including Home | The collection | Follows |
| A single song from Search, Home, History or a sidebar pin | That song now, then back to where you were | Not affected |
| *Play only this song*, or *Play 3 songs* on a selection | Those songs now, then back to where you were | Not affected |

Play has to turn shuffle off because the two buttons sit side by side. If Play followed the switch, both would do the same thing whenever shuffle was on.

### When you build a queue by hand

If nothing is playing and you add songs yourself, there is no album to come before or after. Those songs are the collection, and the queue is one plain list:

- *Add to queue* puts a song at the very end, as it does today.
- *Play next* puts it after the current song.
- Shuffle and repeat work on the whole list.
- Starting an album moves the songs still waiting to *Up next*, because you asked for each of them. Songs that repeat has already played are not kept.

The same applies to a song played when nothing else is waiting: it becomes a collection of one, so repeat all loops it. Without this rule both buttons would light up and do nothing, which breaks your rule that "a control that silently does nothing is worse than no control". Spotify users have [asked for a way to shuffle their own queue](https://community.spotify.com/t5/Live-Ideas/All-Platforms-Can-we-have-a-shuffle-queue-button/idc-p/5188936), so this is a chance to do better.

### Dragging songs in the queue

You can still drag any waiting song anywhere. **The part of the queue a song sits in decides how it behaves.** Drag an album song up among the *Up next* songs and it becomes a pick of yours. Drag an *Up next* song down into the album part and it joins that run, so it is shuffled and repeated with the rest. A song dropped exactly on the line between two parts stays in the part it came from.

### The interface

**Player bar.** Shuffle, Previous, Play, Next, Repeat, in that order.

- The `shuffle` and `repeat` icons already exist. Repeat one needs a variant with a small "1".
- Show an active button with the accent color **and** a small dot. Kroma's accent comes from the cover art, so color alone will sometimes be too faint to read.
- Name the state in the tooltip and to screen readers: "Shuffle is on", "Repeating this song".
- Use `Ctrl+S` for shuffle and `Ctrl+R` for repeat. Neither is taken.

**Queue panel.** This is where people learn what the switches do.

- Two labelled dividers: *Up next*, and *Next from Discovery* using the real name of the album or playlist. A part with no songs shows no divider, and a hand-built queue shows none.
- *Up next* also holds a song you skipped away from within three seconds, which is why it is not labelled "Added by you".
- A line at the end of the list says what happens there: "Ends here", "Then starts again" or "Then reshuffles and starts again". With Autoplay on it says "Then similar songs", "Then more similar songs" once some are listed, or "No more similar songs".
- *Clear* offers *Clear Up next* and *Clear everything* when *Up next* has songs. Otherwise it works as it does now. *Clear Up next* removes what you added. A song of the album that you skipped or moved up goes back to its place in the album.

**Song lists.** On album, playlist, artist and Songs pages the right-click menu starts with *Play from here* and *Play only this song*. *Play next* and *Add to queue* keep their names. Search, Home and History keep *Play now*.

**Pages and cards.** The Play and Shuffle buttons look the same. They stop deleting songs you queued by hand.

**Settings.** *Queue saved on exit* becomes an on/off setting, because half a collection cannot be repeated properly. Shuffle and repeat get no setting. They are remembered between launches, like the volume.

### When the queue runs out

Kroma should be able to keep playing, as an option called **Autoplay** that is **off by default**. [Spotify](https://support.spotify.com/us/article/autoplay/) and [Apple Music](https://support.apple.com/guide/music-windows/queue-up-your-songs-musb1e6d1c76/windows) both have it under that name.

**Base it on what just finished, not on recent activity.** If a quiet jazz album ends, a mix built from your week might open with metal. Songs that share an artist, a genre or one of your playlists with that album will fit the moment. Recent activity still has a job: it keeps out songs you have just heard, and it settles close calls.

| Situation | What happens |
| --- | --- |
| Repeat all or one is on | Repeat wins. Autoplay waits |
| Autoplay is on | About 20 similar songs appear under *Similar to Discovery* before the last song ends, so you can see, reorder or remove them |
| The first of them plays | They become the collection. More are added as they run low, still based on the original album |
| Private session, or listening history is off | Songs are matched by tags and playlists only |
| Nothing suitable is left | Playback stops |

It is off by default because an album ending is often what you want. Plex users have started threads titled ["Can I play just one album in Plexamp?"](https://forums.plex.tv/t/can-i-play-just-one-album-in-plexamp/821995) and ["Stop PlexAmp playing anything else when the album finishes"](https://forums.plex.tv/t/stop-plexamp-playing-anything-else-when-the-album-finishes/833205). The switch belongs on the line at the end of the queue, where the question comes up, with a copy in Settings.

### A shuffle that feels random

A truly random order often puts songs by one artist together, and people hear that as broken. Spotify started with a purely random shuffle, [changed it in 2014 after complaints](https://www.popsci.com/technology/shuffle-play-history/), and now [picks the freshest of several random orders](https://engineering.atspotify.com/2025/11/shuffle-making-random-feel-more-human) by default for Premium users.

Your [personalization design](../../design/music-personalization.md) already contains the right method: draw songs at random, but make an artist or album less likely just after it has played. I recommend using that spacing for everyone from the start. It reads only the tags, never listening history. That changes one rule in the design, which currently falls back to a plain random order when personalization is off. Personalized weights can then be added later without touching the queue.

## Decisions

| Question | Answer |
| --- | --- |
| Should double-clicking a song in an album play the album from there? | **Yes.** It is also the biggest change to daily use |
| Should *Add to queue* go before the rest of the collection? | **Yes.** Otherwise a song added during an 800-song shuffle lands at position 801 |
| When shuffle is turned off, what happens to unheard songs from earlier in the collection? | **They are left out of this pass.** In the example above, turning shuffle off at song 7 leaves only song 8. Turning shuffle back on brings the others back |
| Should Kroma keep playing when the queue runs out? | **Yes, as an option that is off by default,** built last. See [When the queue runs out](#when-the-queue-runs-out) |

## Leave for later

- **Gapless playback.** Kroma loads the next song only when the current one ends, so repeat one will have a short gap. It affects every song change and deserves its own project.
- **Shuffle by album,** which plays whole albums in random order. Apple Music has it, and it would fit a local library well.

## Sources

| Source | Used for |
| --- | --- |
| [Spotify: Shuffle play](https://support.spotify.com/us/article/shuffle-play/) | Shuffle as an on/off state |
| [Spotify Community: How the play queue works](https://community.spotify.com/t5/FAQs/How-does-the-Play-Queue-work/ta-p/1308142) | Added songs play before the collection. The order of the repeat states |
| [Spotify: Autoplay](https://support.spotify.com/us/article/autoplay/) | Similar songs when an album or playlist ends |
| [Apple Music for Windows: Queue up your songs](https://support.apple.com/guide/music-windows/queue-up-your-songs-musb1e6d1c76/windows) | Autoplay switch at the top of the queue. *Play Next* and *Play Last* |
| [Apple Music for Mac: Shuffle or repeat songs](https://support.apple.com/en-gb/guide/music/mus2989/mac) | Button states, the "1" for repeat one, shuffle by album |
| [Android Media3: Playlists](https://developer.android.com/media/media3/exoplayer/playlists) | Keeping the original order beside the shuffled one. Next under repeat one |
| [MPRIS player interface](https://specifications.freedesktop.org/mpris/latest/Player_Interface.html) | Linux shuffle and loop values |
| [Windows media transport controls](https://learn.microsoft.com/en-us/windows/uwp/audio-video-camera/system-media-transport-controls) | Windows change requests |
| [Fiedler: The art of shuffling music](https://keyj.emphy.de/?p=66) | Why pure randomness suits music badly |
| [BitChord issue 1545](https://github.com/kushagrasinghx/BitChord/issues/1545) | A real bug report on what should play after shuffle is turned off |

Neither the Spotify nor the Apple pages say what happens to the order when shuffle is turned off, or whether added songs survive starting something new. For those two points I relied on smaller open-source players and on Kroma's own rules. Apple's *Play Last* puts songs at "the bottom of the queue", and its page does not say whether that is before or after the rest of an album.
