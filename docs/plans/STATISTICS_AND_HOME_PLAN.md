# Statistics, Home and what Kroma learns

> **Status: all five phases are done (2026-12-22).**

Read this if you are deciding what Kroma records about listening, how it shows it, or how it should adapt, or if you are building any of that.

**Prerequisites:** [Activity](../architecture/03-components/activity.md) · [Music personalization](../../design/music-personalization.md)

## The short version

**Kroma already records enough to fill a Statistics page. What it lacks is a page to show it, a Home that puts the useful parts first, and a few facts it cannot recover later.**

1. **Fix and record first.** One Home bug, two counting rules, and three new facts: which suggestion led to a play, whether shuffle was on, and what Home suggested.
2. **Add Statistics.** A new page under Home in the sidebar, with charts over a week, a month, a year or all time.
3. **Rebuild Home from widgets.** Six by default, with a listening chart near the top. You can move, resize, hide and add them.
4. **Make suggestions learn.** One daily set of songs and one album, scored from your listening. Favorites and *Suggest less* let you correct it.
5. **Use the same scores in Autoplay and shuffle.**

Everything stays on this computer, as now.

## What Kroma does today

"Today" here means before the work began.

I ran the app's own code on a copy of your databases and read only totals. The history covers November 17 to December 22 and includes development use, so treat it as one example.

| Finding | Number | What it means here |
| --- | --- | --- |
| Songs never played | 4,283 of 5,708 | Finding unplayed music is the most useful thing Home can do |
| Songs with a genre | 95 of 5,708 | A genre chart would be almost empty, and genre cannot drive suggestions |
| Songs with a release date | 5,677 of 5,708 | A chart of how old your music is works now |
| Albums with four or more songs | 76 of 4,871 | Album suggestions work, from a small pool |
| Played songs with only one play | 1,113 of 1,425 | Song rankings are mostly ties, so artists have to come first |
| Plays that began by themselves | 1,483 of 2,117 | A play alone says little about taste |
| Time Kroma was in focus | 17 of 144 hours open | Home gets glances, so it has to read quickly |

Home builds eight shelves on this data and puts the week's figures last, as three lines of text.

### Four things to fix

| Problem | Evidence | Fix |
| --- | --- | --- |
| **Playing a suggestion replaces the other suggestions.** `_sample()` in `app/activity/personalization.py` draws random numbers in sequence, so when one song leaves the pool every later song gets a new number | I played 1 of 12 *Overlooked* songs. All 11 others changed | Derive each song's number from the day, the shelf and the song. Phase 4 also saves the day's picks |
| **"Direct" does not mean chosen.** Playing 20 selected songs marks all 20 as direct | 116 of 341 direct plays started by themselves | Count a song as picked only if its start reason is `selected`, `restart` or `previous`. Other direct plays count as queued. This also corrects old plays |
| **Leaving a song partway is invisible.** Only Next before 30 seconds or half the song counts as a skip | 171 plays were left after that point, at 47% on average | Show *skipped early* and *left partway* separately. No new data needed |
| **Top artist is worked out two ways.** Home credits everyone on a song, the weekly recap only the first artist | Both are in `app/activity/` | Time totals credit the first artist, so shares add up. Suggestions still use every credit |

## What research says

| Finding | What it changes here |
| --- | --- |
| In a 2026 survey of 60 listeners, total listening time rated 4.32 of 5 and comparisons about 3.8. For artists, a full ranking appealed slightly more than a top five. The authors argue for exploring over a fixed story. [Davidson, Lee and Wall](https://doi.org/10.1145/3772318.3790875) | Totals lead. Every ranking opens in full, and every chart leads to songs |
| In the same survey 45% wanted to know when they listen, and the age of music came up often. Genre was the favorite | A weekday and hour chart, and a release year chart. Genre waits for data |
| How recently and how often a song was heard predicts relistening well. The study covered 150 users. [Reiter-Haas and others](https://arxiv.org/abs/2108.02138) | Scores fade with time |
| Skips behave like negative feedback, but people also skip songs they like. [Mei, Bembom and Ehmann](https://arxiv.org/abs/2406.04488) | An early skip counts a little. It takes several songs to count against an artist |
| Studies of pages with many rows are few and disagree. Dozens of rows may overwhelm. [Loepp](https://pmc.ncbi.nlm.nih.gov/articles/PMC10450519/) | Six widgets by default. That number is my judgment |
| Many people never customize, so the default has to be good. [Nielsen Norman Group](https://www.nngroup.com/articles/customization-of-uis-and-products/) | Home has to work untouched |
| On Spotify, listening driven by recommendations was less varied. This is a correlation. [Anderson and others](https://www.cs.toronto.edu/~ashton/pubs/alg-effects-spotify-www2020.pdf) | Part of each day's picks goes to artists you have not played |
| Showing people a broken streak makes them less likely to continue. [Silverman and Barasch](https://www.insead.edu/faculty-research/publications/journal-articles/or-track-how-broken-streaks-affect-consumer) | No streaks, goals or badges |

For the last two rows I read only search summaries. The others were checked against the source itself.

## What to record

Kroma keeps for each play: the song, where it came from, start and end times, time heard, the furthest point reached, why it started and ended, and whether it finished. It also keeps time open, time in focus, playlist edits and downloads. **Keep all of that.**

### Add

| New fact | Where it goes | What uses it |
| --- | --- | --- |
| Which Home widget led to a play | A `surface` column on `plays`, from a fixed list of names | Knowing which suggestions work |
| Whether shuffle was on | A `shuffled` column on `plays`, empty for older plays | *How songs started*, and scoring |
| What Home suggested each day, why, and whether you saw it | A new `suggestions` table: day, widget, position, song or album, reason, time seen | Picks that hold still all day, and resting the ignored ones |
| Favorites and *Suggest less* | A new `track_feedback` table in the library database | Suggestions, a Favorites widget, Autoplay |

Your opinion of a song is something you said, not something Kroma observed. That is why it belongs in the library: clearing history must not erase it.

### Leave out

| Not recorded | Why |
| --- | --- |
| Search text, filters | Private, and the play that follows says more |
| Pages opened, clicks, scrolling | They mostly reflect where things sit on screen |
| Pauses, seeks, volume, output device | Nothing planned would use them |
| Plays under one second | Pressing Next quickly is looking for a song, not judging one |
| Mood, or labels such as "listening personality" | A guess presented as a fact |

The rule for additions: **a fact is recorded only when a named feature reads it.**

## Statistics

A page of its own, directly under Home in the sidebar. *Listening history* moves under it.

```text
Statistics                                        [Listening history]
( Week | Month | Year | All time )   <  December 2026  >

[ 60h 37m      ] [ 1,235        ] [ 929             ] [ 826         ]
  Listening time   Songs played     Different songs     First plays

Listening time by day      ▂▆▃▇█▇▁▃ ▆ ▁▁▁ ▆ ▅▂▅▃▁

Most played (Artists|Songs|Albums)     How songs started
Artist 1  ██████████  2h 8m            You queued it          ████ 43%
Artist 2  ████████    1h 55m           Song lists and search  ███  39%
[Play these] [Show all]                Library explored       ██░░ 25%

When you listen            weekday by hour
How old your music is      time by release year
```

| Section | Shows | Selecting it |
| --- | --- | --- |
| Totals | Time, songs played, different songs, first plays | |
| Listening time | A bar per day, or per month for a year and all time | Narrows the page to that day or month |
| Most played | Ranked by time or by plays. Opens on artists. Albums need three or more songs | Opens the item, plays the list, or shows all of it |
| How songs started | You picked it, you queued it, an album or playlist, song lists and search, Autoplay | |
| Library explored | Songs played at least once, out of all songs | Plays unplayed songs |
| When you listen | Seven days by 24 hours | Shows the songs of that hour |
| How old your music is | Time by release year | Shows those songs |
| Genres | Time by genre. Hidden until 60% of the time shown has one | Shows those songs |
| Suggestions | Seen, played and finished, per widget. From phase 4 | |

### Rules

1. **Listening time includes partial plays. Songs played counts only plays past the existing threshold.**
2. **Comparisons use equal lengths.** December 1 to 22 is compared with November 1 to 22. Without complete data for both, no comparison is shown.
3. **"First plays" names the date tracking began.** Kroma cannot know what you heard before that.
4. **Older detail that was cleared is said to be missing.** The range picker stops where detail stops.
5. **Every chart uses the accent color alone,** so it works with all six accents in light and dark.
6. **Every value can be read without hovering,** through labels, keyboard focus or *Show all*.

The weekly recap becomes this page set to last week. Its dialog goes away.

## Home

Two columns when there is room, one when there is not.

| Default widget | Size | What it offers |
| --- | --- | --- |
| Continue listening | Full | The current song and what is left. With an empty queue: play today's picks, or shuffle all songs |
| Last 7 days | Half | A bar per day with today highlighted, the total, and the change from the 7 days before. Opens Statistics |
| Album for today | Half | One album with a reason, *Play album* and *Open* |
| Picks for today | Full | 12 songs, a reason under each, and *Play all* |
| Jump back in | Full | Albums, artists and playlists played lately |
| Recently added | Full | As now |

**Available to add:** Recently played, On rotation, Albums on rotation, Rediscover, Overlooked, More from artists you play, From your playlists, Favorites, Top artists, Library explored, When you listen, Weekly recap.

*Picks for today* replaces four separate shelves by default: Rediscover, Overlooked, More from artists you play and From your playlists. All four can be added back.

### Editing

*Edit Home* shows Move, Resize and Hide on each widget, a list of widgets to add, and *Reset to default*. Drag to move, or use Alt with the arrow keys. Only widgets that work at both sizes can be resized.

I left out free placement on a grid. Kroma already has workspaces for arranging panels, and a second system for the same job would make both harder to learn.

### When there is little to show

- **New library:** Recently added, plus the existing card explaining history.
- **History off or private session:** the chart says so and offers the setting. Suggestions that need history are hidden.
- **Nothing for a widget to show:** it is hidden outside editing.

## How suggestions learn

### The score

Start from the playback values and time rules in [Music personalization](../../design/music-personalization.md). Finishing a song counts for it, skipping it early counts a little against it, and evidence halves every 45 days. Five differences, each because of the findings above:

1. **Score songs and artists only.** Genres are missing, and nearly every album holds one song. Add genre when 60% of songs have one.
2. **Use the corrected meaning of "picked".**
3. **No credit for opening pages or searching.**
4. **Favorites and *Suggest less* never expire.**
5. **No record of skips under one second.**

An artist scores negatively only after early skips of three different songs on two different days.

### Picks for today

| Slots | From |
| --- | --- |
| 5 | Unplayed songs by artists you play |
| 4 | Songs you played often and not for 45 days |
| 3 | Unplayed songs by artists you have not played |

- At most two songs per artist, and never two versions of one recording.
- Short groups give their slots to the next. The second group stays empty until January 16, because it needs 60 days of history.
- The day's list is saved, so it does not change while you listen. Played songs get a mark.
- A song seen on three days and never played rests for 30 days. One you skip early rests for 90.
- A song marked *Suggest less* never appears.

### Album for today

Albums with at least four songs, ranked by artist score and by how much is unplayed. An album does not return within 14 days. The reason is always a fact, such as "You have played 5 of its 12 songs."

### Correcting it

A heart in the player bar and the song menu marks a favorite. *Suggest less* is in the song menu and on each pick. Neither changes what you can find or play.

## Privacy

- The existing controls cover all of it: history off, private session, how long to keep detail, and clear.
- Clearing a period also clears its suggestions. Clearing everything does too.
- Favorites and *Suggest less* stay until you change them.
- Settings gets a short list of what is recorded, taken from the tables above.
- Exports include the new facts.

## The phases

| Phase | What you will notice | Depends on |
| --- | --- | --- |
| 1. Fix and record | Suggestions stop reshuffling | |
| 2. Statistics | The new page | 1 |
| 3. Home widgets | The new Home, with today's shelves | 1 |
| 4. Suggestions that learn | Picks, album for today, favorites | 1, 3 |
| 5. Autoplay and shuffle | They lean toward what you like | 4 |

**Phase 1 goes first because history cannot be filled in later.** Each phase leaves the app working and can be released by itself.

### Instructions for whoever implements this

- Do one phase at a time and finish its *Done when* list.
- Record failing tests first. `scripts/check-docs` already reports 123 problems.
- Tests run offscreen. Ask before using `KROMA_TEST_ONSCREEN=1`.
- Never test against a real vault, and never commit.
- Keep Qt out of `app/activity/` except in its worker, model and tracker files.

### 1. Fix and record

1. Replace the sequential draw in `_sample()` with one derived from the day, the seed, the shelf and the song.
2. Put "picked", "queued", "came with", "skipped early" and "left partway" in `app/activity/semantics.py`, and use them wherever plays are weighted: `build_home()` and `_liking` in `app/activity/similar.py`.
3. Append one step to `MIGRATIONS` in `app/activity/schema.py` with both columns and the `suggestions` table. Never edit the first step.
4. Carry `surface` through `saved_entry()` in `app/queue/entries.py`, accepting only names on the fixed list, so it survives a restart. `PlaybackTracker` copies it to the play, with shuffle's state for songs that came with a collection.
5. Have `HomeViewModel` name the widget in `playTrack` and `playCard`.
6. Add the new table to clear, prune and export. Clear-all deletes `items`, so `suggestions` has to be emptied before it.
7. Save what the four suggestion shelves offer, and read the day's list back when Home is built. This was not in the first version of this plan. Step 1 is not enough by itself: every play also changes how much weight an artist has.
8. Credit listening time to the first artist on Home, as the weekly recap does.

**Watch for:** `_attach_history()` requires the exact schema version, so the writer has to migrate first. An older Kroma will report that history is from a newer version and stop recording. Playback is unaffected.

**Done when**
- [x] Playing a suggested song leaves the others in place. On a copy of your library, 60 plays used to replace 604 of 2,100 other suggestions, and now replace none.
- [x] A history from v1.4.0 opens, keeps its totals, and passes `python -m app.activity.inspect verify`.
- [x] A play from Home names its widget, also after a restart.
- [x] Nothing new is written in a private session or with history off.

### 2. Statistics

1. Add a Qt-free module to `app/activity/` that builds one snapshot for a range, through `open_reader()`.
2. Add a view model, `statsVM`, with the range, the snapshot and the play actions. Follow the single worker and stale-result checks in `HomeViewModel`, and use `own_worker()`.
3. Add four small charts to `gui/components/`: bars, ranked bars, an hour grid and a meter. Build them from rectangles. Releases leave out Qt's chart modules, see [ADR 0007](../architecture/decisions/0007-pyinstaller-prunes-qt-by-module-family.md).
4. Register the page: append `statistics` to `routes`, `titles` and `icons` in `gui/components/docking/Workspace.js`, add it to `browsing`, and make it the parent of `history`. View numbers are positions in that list, so it has to go last. Then add its panel in `DockShell.qml`, its page in `PageCatalog.qml` and its entry in `NavRail.qml`.
5. In `DockShell.qml`, leave a closed `statistics` panel out of saved layouts, as is done for `start`. Otherwise an older version rejects the layout.
6. Remove the recap dialog and point its button here.

Four things turned out differently from the first version of this plan:

- **All time has a bar per day for the first two months,** then per month, and per year after three years.
- **The hour grid starts at midnight.**
- **The meter is Quilt's own progress bar,** so there are three new charts and not four.
- **Tests set `QV4_GC_TIMELIMIT=0`,** because loading many windows in one process could crash inside Qt. See [testing](../architecture/cross-cutting/testing.md).

No summary tables. With 300,000 simulated plays, about 14 years at your pace, the slowest of the six queries I tried took 278 ms. They run off the main thread.

**Done when**
- [x] The parts of *How songs started* and *When you listen* each add up to the total.
- [x] Ranges are right across midnight, a clock change and a change of time zone.
- [x] The page is correct with no history, with old detail cleared, and with deleted songs.
- [x] Every chart works by keyboard, in light and dark, at 320 pixels wide.
- [x] A saved workspace from v1.4.0 opens unchanged.

### 3. Home widgets

1. Give each widget a name, a title, its sizes and what it needs. `build_home()` takes the visible widgets in order, because a song shown in one shelf is left out of those below it.
2. Rebuild `HomeView.qml` as a two-column list of widgets, reusing the charts from phase 2 and today's shelves.
3. Save the order and sizes with Nocturne's settings. Ignore unknown names when reading but keep them when writing. New widgets in later versions appear in the list to add and never move what you arranged.
4. Add *Play all* to song shelves.
5. Until phase 4, *Picks for today* and *Album for today* are absent and today's suggestion shelves stay in the default.

Some things turned out differently from the first version of this plan:

- **The weekly recap is in the default until phase 4,** beside the chart, where *Album for today* will go. It also has the time open and in focus, so the "This week" strip is gone.
- **Recently played, On rotation and Albums on rotation are no longer in the default.** They are in the list to add, as the table above says.
- **A half with nothing beside it fills its row,** except while Home is being edited. A narrow page shows everything in one column.
- **Move is also a button with a menu,** for anyone who cannot drag. Alt works with all four arrow keys.
- **The page waits for the pointer or the keyboard to leave** before it shows what new plays have changed. The 7 days, the hours and *Library explored* go on, because they keep their place.

**Done when**
- [x] Moving, resizing, hiding, adding and resetting work by mouse and keyboard, and survive a restart.
- [x] Hiding a shelf lets its songs appear in others.
- [x] Bars for the last 7 days match Statistics.
- [x] Playing music never moves the page under the pointer.

### 4. Suggestions that learn

1. Add a Qt-free scoring module to `app/activity/`. It takes plays and feedback, and returns scores with the fact behind each.
2. Add `track_feedback` as a new model, with its reads and writes in `TrackService` and an event when it changes. `create_all` makes the table, so older versions can still open the library.
3. Build the picks and the album once a day. Save them and read them back the way phase 1 does for the four shelves.
4. Write `seen_at`, which phase 1 leaves empty. Mark a suggestion as seen when its card has been visible for five seconds in a focused window.
5. Add the heart, *Suggest less*, and the Suggestions section in Statistics.

Some things were decided while building it:

- **Today's list only gets shorter.** A song that is deleted or marked *Suggest less* leaves a gap that is not filled until tomorrow. Undoing *Suggest less* puts the song back where it was.
- **A favorite also counts for its artist.** One is enough to make somebody an artist you play. *Suggest less* is about that song alone.
- **No picks at all are shown below four songs.** Songs by artists you have not played wait for 21 days of history, like *Overlooked*.
- **Reasons are worked out each time Home is read,** in the four older shelves too, so a number in one never goes stale during the day.
- **The menu is on every song card on Home,** not only on the picks, and *Suggest less* can be undone from the message that follows it.
- **Albums get no rest for skips.** The 14 days and the rule about being seen on three days cover them.
- **The Suggestions section leaves out *finished* for the album,** and starts on the first day that anything was marked as seen.

**Done when**
- [x] The picks stay the same all day through plays, restarts and imports. Deleted songs drop out.
- [x] Every reason shown is true of the data behind it.
- [x] Favorites survive clearing all history, a backup and a restore.
- [x] With no history, scores are neutral and nothing fails.

### 5. Autoplay and shuffle

1. Replace `_liking` in `app/activity/similar.py` with the scores, keeping its small weight. Similarity still decides.
2. Give `mix()` in `app/queue/order.py` weights as described in [Music personalization](../../design/music-personalization.md). Every song still plays once per pass.
3. Add one setting to turn adapting off. Shuffle then treats every song alike.

Some things were decided while building it:

- **The setting is *Lean toward music you like*,** in Settings under Playback, and it is on. It covers shuffle and Autoplay. Home has its own controls.
- **With it off, Autoplay goes by tags alone.** Before this phase it settled close calls by who you had played most, and `_liking` is gone. It still leaves out what was played in the last day. A private session is exactly as it was.
- **Autoplay leaves out songs marked *Suggest less*.** The small weight of the scores alone would still let them through.
- **Songs you have hardly played keep some places.** 15% of the first 50 are drawn from songs with at most one play, so shuffle does not narrow to what you already know.
- **What you have just heard comes later:** songs finished in the last hour or day, and songs skipped early in the last six hours. The design ties the last one to the current session. Six hours is its limit for a session, and simpler to explain.
- **Shuffle leans only after four songs have said something.** Until then only favorites and *Suggest less* count.
- **There is no profile of the current session.** The scores of phase 4 have none either.
- **The leaning is kept ready in memory** and read again after each song, so the button never waits for a database.

| 10,000 songs | Every song alike | Leaning |
| --- | --- | --- |
| Starting them shuffled | 85 ms | 95 ms |
| Pressing shuffle again, on and off | 23 ms | 27 ms |

Reading what to lean toward takes about 11 ms beside the music with 2,000 plays, and 0.5 s with 300,000.

**Done when**
- [x] With the setting off, or in a private session, both behave as they do today. Autoplay with the setting off differs in the one way described above.
- [x] Starting shuffle on 10,000 songs is no slower to the ear.

## What I considered and left out

| Alternative | Why not |
| --- | --- |
| Record every action and decide later | The gaps are in meaning, not volume. It would also store things you might not expect |
| A new database or summary tables | The current one stays fast with 14 years of plays |
| Machine learning or song analysis | One listener with 2,117 plays is too little to train on |
| Suggestions by time of day | Too few plays per hour so far. The hour grid shows when that changes |
| A yearly review | Year view covers it. Worth revisiting next December |

## Decided

You agreed to all three on 2026-12-22.

1. **One set of picks instead of four shelves.** The four stay available.
2. **Favorites and *Suggest less*.** Most plays start by themselves, so this is the clearest signal you can give.
3. **Genres are a later project.** Listeners care about them most, and your library has almost none. Plugins can already supply genres when they identify a song, so filling them in is possible, but it is a project of its own.
