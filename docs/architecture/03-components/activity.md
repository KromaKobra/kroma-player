# Local activity history

The local listening store lives in `.data/activity.db`. Home and the history
controls reach it through `homeVM` and `activityVM`.

`app/activity/semantics.py` owns the fixed rules: count a play at the lesser of
30 seconds and half the known duration; discard instances below one second;
complete when both time heard and furthest progress reach the duration tolerance.
Only user Next below the count threshold is a skip. The queue's three-second
navigation latch is independent.

`PlayerViewModel` announces track_started and track_ending, with reasons. Natural
end uses finished/auto; Previous restarting opens a fresh restart instance.
`PlaybackTracker` observes these signals. Position ticks update a pure PlayMeter
with a monotonic clock. Pauses, seeks, zero volume and discontinuities add no
listening time. There is no disk access or queue message on a tick. Every 30
seconds it sends an absolute checkpoint, and boundaries finalize the same key.

`ActivityRecorder` gates enabled/private collection and isolates failures.
Changing either mode discards the current instance; recording resumes at the next
track start. Private state lives in memory only. ActivitySettings persists
activity_enabled (default true) and activity_retention_days (0, 90, 365, 730, 1825).

`ActivityWriter` owns one sqlite3 connection on a daemon thread. Its nonblocking
queue holds 2,048 messages and batches up to 256. Failed batches roll back and
retry individually; five consecutive failed messages disable the writer for this
run. Startup errors return NullRecorder. Playback continues without history.
Shutdown finalizes app_quit and drains for up to two seconds before settings flush.

The store uses WAL, synchronous NORMAL, versioned atomic migrations, and a
never-reused item_id. Track deletion tombstones the current mapping. Startup
reconciliation checks existence and duration against a separate read-only library
connection. Same-id, same-duration replacement without a deletion event cannot be
identified reliably; no heuristic can guarantee detecting that case.

Checkpoints and finals upsert the same play_key. Only a finalized transition
updates item_stats and daily_stats, in the same transaction. Recovery finalizes
open checkpoints as interrupted. UTC timestamps and the local day/offset frozen
at start preserve DST and travel semantics. Repeat means the immediately previous
counted play was the same item within 30 minutes.

Retention deletes detail while preserving lifetime counters and pruned first/last
play dates. Range clearing subtracts recorded contributions; ranges older than
retained detail are refused. Clear everything resets metadata and vacuums the
file. Rebuild and verify refuse to claim lifetime accuracy once detail is pruned.
ActivityViewModel connects clear-all to the Previous back-stack and recent searches.

Backups snapshot activity.db through SQLite when present and BackupOptions.history
is selected (default true). Failure is a warning. Turning the option off leaves
existing backup copies untouched; it does not delete older history from a backup.

Use `python -m app.activity.inspect verify --vault PATH` to compare aggregates
with retained plays, or tail and stats to inspect them read-only.
KROMA_ACTIVITY_DEBUG=1 logs each final play without its title.

## Phase 2: Home and controls

`homeVM` (HomeViewModel) exposes the widgets and what is in them, see
[Home](#home). Track shelves are TrackListModel instances using the
shared TrackRowCache. Continue listening uses the queue/player state in QML.
Collection cards open or play the live artist, album or playlist; collection plays
carry sourceType/sourceId and context intent. Track cards play with direct intent.

HomeBuildWorker reads through a separate in-memory SQLite connection with the
library and history attached via read-only URIs and query_only enabled. Missing,
corrupt or newer history still permits Recently added. The library currently has
no unplayable flag; an is_playable column, if introduced, is respected. The exact
library schema dependency is listed in app/activity/home.py and tested against
the real ORM schema. Started-at windows explicitly use plays_time; week queries
use plays_day so grouping cannot make SQLite scan lifetime plays.

Shelves follow the feature plan: collection contexts need three live tracks;
Recently played needs three counted tracks in sixty days; On rotation needs
three counted plays across two days in twenty-eight days and five eligible tracks.
Its score gives plays that came with a collection half weight. Repeated skips of
songs that were not picked temporarily suppress a rotation candidate until another
counted play. Track shelves do not
repeat ids shown higher. Recently added uses the existing stashedDate last 30d
search filter.

Only one read worker runs at a time. Changes debounce for two seconds, with one
pending rebuild if they arrive during work. Generation checks discard stale
snapshots. Inactive Home refreshes only metadata and search buckets; entering Home
builds shelves if stale. A calendar timer invalidates after the local day changes.
Shutdown interrupts SQLite through its progress handler before joining the worker.

`activityVM` (ActivityViewModel) exposes enabled, privateSession, retentionDays,
explainerDismissed, busy, available, trackingSince, status and error. It accepts
clearHistory with hour, today, week or everything, and dismissExplainer. Clear
requires confirmation in QML. The UI stays busy until the writer confirms a
committed transaction. Clear-all also empties Previous, in-memory recent searches,
Home snapshots and search buckets, then rebuilds from the library. Retention changes
prune detail immediately without changing lifetime totals. Failures clear busy and
report a reason. Private mode is session-only and suppresses rememberSearch.

Writer notifications are Qt-free callbacks emitted after successful commit. The
view model bounces them through a Qt signal onto the UI thread. Rolled-back batches
emit nothing; individual control failures are acknowledged so a failed clear cannot
leave the UI busy forever. Clear-all VACUUM occurs after commit on the writer.

PlayBucketWorker shares the same read setup. Lifetime counts map to 0, -1, -2, -3
for zero, one/two, three/nine, ten-plus plays. LibrarySearch receives only a dict,
bumps history_generation, and invalidates memoized relevance results. Search itself
imports no activity module and does no history I/O. Explicit sorts and filter-only
queries retain their previous order.

Writer ownership also follows the DI container's lifetime. A registry finalizer
closes its recorder as a fallback for embedded callers and tests that discard a
container without persisting it. Recorder callbacks use weak references, and a
standalone recorder finalizer stops the writer without joining its own thread.
Normal shutdown still finalizes the active play and drains explicitly. This avoids
retaining old registries and exhausting database file descriptors in long runs.

Recently added uses UTC day boundaries, matching library stashed dates and Search.
Listening statistics use local day boundaries. Calendar invalidation watches both.
Clear Today resolves midnight in the local timezone before converting to UTC,
so a DST change later that day does not shift the deletion boundary by an hour.


## Phase 3: journal and diagnostics

Schema migration 2 appends `events` and `playback_failures`; it leaves the v1
initializer unchanged. Event names, retention and payload keys are defined in
`app/activity/catalog.py`. Payloads pass the recorder's allowlist and sanitizer
before joining the writer queue. Query text, filter values, external URLs and
paths are never journal fields. Library-search and track-source errors omit the
exception message entirely, since redacting URLs alone cannot remove a plugin's
query echo. Download errors redact both the answered and current source queries.
Other job errors retain the exception type and a sanitized 300-character message.

Diagnostics has its own default-on `activity_diagnostics` setting. It continues
when listening collection is off or private; new diagnostic references contain
no titles. Jobs can serve history and diagnostics: they are collected when either
gate permits, with names only when listening history permits. An already accepted
attempt is finalized if preferences change; its final payload is redacted again.
A job begun privately never gains its private name if privacy is later disabled.

`ActivityJob` opens one row with an op_id, then replaces its payload with a final
outcome. Duplicate terminal messages do nothing. A terminal update cannot insert
a missing row, so clear operations cannot be undone by a late worker completion.
Startup marks unfinished jobs interrupted and unfinished app.run rows unclean_exit.
Clean shutdown finalizes pending jobs as interrupted and app.run as clean_close
before draining. The run id is also the prefix
of play keys. Job error types are copied from workers without changing their
existing GUI signals. Busy refusals do not start attempts; download.blocked uses
no_source/no_consent. Stale source tokens produce no row. Playlist events have
one bus subscriber each, with deletion recorded before tombstoning its identity.

Catalog retention is 90 or 365 days; user detail retention can shorten it.
The history.cleared audit is exempt from retention. Diagnostic-purpose rows (including shared job outcomes) are capped
at 5,000. Open operations are retained ahead of finalized rows within the cap.
Range history clears remove history-category events with the plays and aggregates
in one transaction. Clear-all removes listening items/aggregates and resets
tracking_since; independent diagnostic events survive with item references removed.
Clear diagnostics removes diagnostic-purpose event kinds (including shared job
outcomes) and failure markers, while retaining plays, aggregates and playlist edits.
An in-flight operation cleared in either way cannot restore its removed row.

Only active-deck errors are forwarded, once per load. playback.failed creates a
90-day failure marker keyed by live library id. Every Home shelf excludes these
tracks. Only a counted play started after the failure clears it; finalizing the
failed instance or a later partial does not. Deletion, diagnostics clearing or
expiry also clears a marker. Disabling diagnostics prevents new markers.

`activityVM` adds diagnosticsEnabled, recentProblems, refreshProblems,
copyDiagnosticReport and clearDiagnostics. System settings show up to 50 recent
problems and ask for confirmation before clearing. Reads execute on the owned
writer connection and are acknowledged only after commit. Copy queues a fresh
snapshot behind pending writes. Reports include version_report and structured
problems, never copied title/artist/name fields; private reports also omit all
freeform messages and reasons, including those in earlier public records.

Inspect the journal read-only with `python -m app.activity.inspect events --vault
PATH`. The database remains an ordinary local SQLite file and sends nothing.


## Historical Phase 3 review gate — 2026-11-18

This records the completed Phase 3 gate before Phase 4 implementation. Current versions: activity schema 2, GUI API 17 (minimum 15), plugin
API 14 (minimum 13); application release version remains 1.3.0.

The final, unchanged-tree offscreen suite completed with **2,842 passed,
7 skipped, 3 failed** in 11m42s, using only a test-process soft file limit of
4096. The failures are the previously documented album-contributor-chip,
import-menu alignment and library-layout-switch context-menu baseline cases.
The previously documented sidebar-header reversal test passed this time.
The final focused activity/Home/wiring/settings/version gate passed 121 tests.
An earlier broad changed-area run passed 923 tests and reproduced only the
baseline import-menu failure; later additions were included in the final suite.

The documentation checker still reports 159 pre-existing issues. No activity
references were reported broken. These architecture and guide documents remain
ignored by the repository and must be carried explicitly with a checkout handoff.
No release build was run; PyInstaller is unavailable in this environment.
No commit or release was made.


## Autoplay

`find_similar()` in `similar.py` chooses the songs that follow an album or playlist.
`SimilarWorker` runs it through the same read-only connection Home uses.

Songs are matched on artist, genre and playlist, which need only the library. Two smaller
things need more:

* **What was played in the last day is left out,** for however short a time. This is all
  that listening history does when *Lean toward music you like* is off.
* **The score of a song settles close calls,** see [Suggestions that learn](#suggestions-that-learn).
  It moves a match by a tenth at most. Songs to suggest less are left out.

With a private session on, or listening history off, `open_reader(history=False)` does
not open activity.db at all, and no opinion or score counts. A search that was running
when one of these or the setting changed is thrown away and done again. If the file is
missing or damaged, the match on tags still works.

The songs it adds are recorded with context intent and the source type `autoplay`.


## What a shuffle leans toward

| Part | File | Does |
| --- | --- | --- |
| How much each song pulls | `app/activity/leaning.py`, no Qt | `read_leaning()` reads both databases. The `Leaning` it returns answers from memory |
| Keeping it ready | `app/viewmodels/shuffle_leaning.py` | `ShuffleLeaning` reads it again when a play, an opinion or the library changes |
| The order | `mix()` in `app/queue/order.py` | Draws by it, and spreads artists and albums out as always |

**A song pulls by `exp(2 * score)`,** with the score from `taste.py`. Every song still plays
once per pass. What was finished in the last hour or day, or skipped early in the last six
hours, pulls less for that long. 15% of the first 50 places are drawn evenly from *new*
songs: played once at most, not scored below -0.10, and not marked *Suggest less*.

**Fewer than four songs with something to say** is too little to go by. Then only
favorites and *Suggest less* count.

**`QueueManager.leaning` is asked each time a collection is mixed.** It returns nothing in
a private session, with history off, while history is being cleared, or with *Lean toward
music you like* off (`playerVM.adaptive`). Every one of those also throws away what was
read. `mix()` then gives the same order for the same seed as it did before it could lean.
The queue on screen is never reordered by any of this.


## Phase 4: personalized Home, usage and listening history

v1.4.0 has activity schema 1. The numbers 2 and 3 in the review gates below and above
were development steps that never shipped; they were folded into version 1 before
v1.4.0, which is the first release with a history database.

Personalization lives in personalization.py. A shelf cannot repeat track ids shown
above it.
Rediscover requires 60 days of tracking, four counted plays, two completions and
45 days since the last play. It samples twelve from the top sixty by the planned
play-count/absence score, with two per credited artist. Overlooked requires 21
days of tracking and 21-day-old additions, samples twelve unplayed-on-record
tracks with two per credited artist, and weights familiar artists by recent plays.
Their reasons label the recorded history boundary rather than claim lifetime
knowledge. Artist recommendations use the top five credited artists in sixty
days (five plays minimum), candidates with at most one play, and a three-per-
credited-artist limit. Playlist candidates use current explicit membership and
no counted play in sixty days. The label uses tracking_since when tracking is
younger than that window. Recommendation track shelves need four visible picks.
Albums require four live/playable tracks and three distinct counted tracks in
sixty days; an album already in Jump back in is not repeated. Existing passive-
skip suppression and playback-failure exclusions apply to the new track pools.

Each song's place in the draw comes from a SHA-256 of the local date, caller seed,
shelf key and track id.
Sampling is weighted without replacement over an explicitly sorted pool, so it
is stable across processes and changes on the next local day. There is no
hidden model. Lifetime pools are bounded by library size;
play windows explicitly use time indexes.

Weekly recap covers the last complete Monday–Sunday week only after a full
tracked week with thirty minutes of listening. It includes time, plays, five
tracks, three primary artists, busiest day, first-heard tracks and the change
from the prior complete tracked week. Frozen local_day drives week membership,
including both DST transitions. A week whose detail has been pruned is hidden
rather than showing incomplete top lists. Its button on Home opens that week in
Statistics.

UsageMeter shares PlaybackTracker's 30-second heartbeat, using monotonic deltas.
A tick credits at most thirty seconds, drops gaps over forty-five seconds and
rejects wall-clock jumps. Focus changes settle the previous state's interval.
Intervals split at actual local midnights and at five minutes; only already-
collected intervals are batched to the writer every five minutes, at mode changes
before their gate closes, and at shutdown. Nothing is enqueued on position ticks.
Private/off intervals never count. Launches count only when collection permits
at launch. Keys are run-id/sequence, and INSERT OR IGNORE makes retries harmless.
Range clearing clips overlapping usage intervals and subtracts the same totals
transactionally; clear-all removes usage too. Pruning retains lifetime daily
usage counters; listening-stat rebuilds preserve those usage counters.

The Listening history page is reached from Statistics (view 15, under its entry in
the sidebar).
ActivityHistoryModel exposes finalized instances, including partials and skips,
with live titles/artists and last-known deleted-item names. Deleted tracks cannot
play. Page cursors are started_at/play_key pairs, avoiding duplicates at equal
timestamps. Reads use one cancellable worker with generation rejection and one
pending refresh. Clears immediately invalidate loaded pages. Workers join before
recorder shutdown. Export uses a separate cancellable reader, one SQLite read
transaction, a temporary sibling file, fsync and atomic replace. It streams
items referenced by listening history, finalized plays, history-category events,
item/daily counters and retained usage intervals, with retention metadata and
format_version=1. It neither exports diagnostic events nor touches managed data
files. A failed/cancelled export leaves an existing destination unchanged.

Queue session persistence is additive within session version 2. Rich entries
carry only id, sourceType, sourceId for collections, a known surface and via;
transient uids and
all arbitrary strings/queries/filter values are dropped. Legacy id vectors are
also saved. If an older build changes those vectors, they take precedence over
stale rich entries on the next launch. Missing library tracks are dropped in
one lookup. No plays are backfilled. Queue-row playback preserves existing
collection origin, and labels otherwise bare entries as queue-originated.

Optional history search-filter syntax remains deferred. Existing search grammar,
matching and textual ranking are unchanged; search playback now records the
search surface without storing its text.


## Which widget, whether shuffled, and what was suggested

Activity schema 2 is phase 1 of [Statistics, Home and what Kroma learns](../../plans/STATISTICS_AND_HOME_PLAN.md).
Upgrading adds to the file and changes nothing in it. v1.4.0 cannot read it
afterwards: it says so, records nothing, and leaves the file as it is.

**How a play began and ended** has one definition, as SQL conditions in
`semantics.py`. Use those and not `intent`, which says `direct` for all twenty of
twenty selected songs.

| Name | Holds when |
| --- | --- |
| `PICKED` | A direct play that was started by hand, went back to, or was started over |
| `QUEUED` | Added by hand, or a direct play that followed another one |
| `CAME_WITH` | It was part of an album, playlist or list, or Autoplay added it |
| `SKIPPED_EARLY` | Next, before it counted as a play |
| `LEFT_PARTWAY` | Next, after it counted and before it was finished |

**Listening time goes to the first credited artist,** through `first_artist()` in
`home.py`, so that shares add up. Suggestions still go by every credit.

**`plays.surface`** is the Home widget a play was started from. `HomeViewModel` puts
it on the queue entries, `saved_entry()` in `app/queue/entries.py` keeps it over a
restart if it is in `HOME_WIDGETS`, and `PlaybackTracker` copies it. Every song of an
album started from Home has it. That set has every name in `app/activity/widgets.py`,
and a test compares the two.

**`plays.shuffled`** is whether shuffle was on, for plays with context intent. It is
empty for others, where shuffle had no part in it, and both columns are empty for
plays from before schema 2.

**`suggestions`** is what the widgets that suggest have offered, once per day,
widget and song or album, in the order it was offered, with the reason that was true then.
`build_home()` puts the new ones in `HomeSnapshot.suggestions` and
`ActivityViewModel.record_suggestions()` sends them to the writer. The next build
reads that day's back and leaves them where they are, for as long as they still fit
the shelf and have not been played. Only free places are drawn for. So playing one
moves none of the others, today or after a restart. *Picks for today* and *Album for
today* are kept there too, see [Suggestions that learn](#suggestions-that-learn).

Like plays, nothing is written in a private session or with history off. Shelves
then hold still because plays are not recorded either. While history is being
cleared nothing is written, because the reasons on the way may say what was in it.
Clearing a period and pruning go by when a suggestion was made. Exports include them.

## Statistics

Phase 2 of the [plan](../../plans/STATISTICS_AND_HOME_PLAN.md). It reads what is
recorded already and writes nothing.

| Part | File | Does |
| --- | --- | --- |
| Queries | `app/activity/stats.py`, no Qt | `build_stats()` makes one `StatsSnapshot` for a period. `songs_at()` finds the songs of one hour |
| Reading off the UI thread | `app/viewmodels/reader.py` | `Reader` runs one job at a time. Asking again cancels the one running, and its answer is dropped |
| View model | `app/viewmodels/stats_view_model.py` | `statsVM`: the period, the words, the rankings, and playing them |
| Charts | `gui/components/charts/` | Rectangles, since releases leave out Qt's chart modules |
| Page | `gui/views/statistics/StatisticsView.qml` | View 21 |

**Days are the listener's own.** A play belongs to `local_day`, and to the hour on the
clock where it was, from `utc_offset_min`. Neither a clock change nor a move to another
time zone moves it later. An hour in the grid is the hour a play started in.

**Everything adds up to one total.** *How songs started* and *When you listen* are the
same listening time, split two ways. Time goes to the first credited artist, and to one
album per song.

**Periods.** A week starts on Monday. *All time* starts at the first day of detail, and
has a bar for each day under 62 days, each month under 36 months, and each year after
that. The change compares the days so far with as many days of the period before, and is
left out when history does not go back that far.

**Choosing a bar** makes everything but the timeline about it.

**What it leaves out, and why:**

* **Genres**, until songs with one make up 60% of the listening time.
* **Albums with fewer than three songs** in the library.
* **Details that were cleared or pruned.** The page says from which day. Lifetime
  totals are not mixed in, except in *Library explored*, which counts songs with a play
  at any time.

**Deleted songs** stay, under the title they had, and cannot be played.

It is read again when a play is recorded, the library changes or the day does, and only
while it is showing. A synthetic history of 300,000 plays over 60,000 songs takes 0.04 s
for a month, 0.2 s for a year and 0.6 s for all time.

What is played from here has `sourceType` `statistics`, and `surface` stays empty: that
column is for Home's widgets.

## Home

Phase 3 of the [plan](../../plans/STATISTICS_AND_HOME_PLAN.md). Home is a list of
widgets that the listener arranges.

| Part | File | Does |
| --- | --- | --- |
| The widgets | `app/activity/widgets.py`, no Qt | `WIDGETS` is all there are, `DEFAULT` the ones Home comes with. `Layout` is an arrangement |
| What is in them | `app/activity/shelves.py`, no Qt | `Shelves` has a method for each widget, named after it |
| The arrangement | `app/viewmodels/home_widgets_model.py` | `homeVM.widgets`: moving, resizing, hiding, adding and resetting |
| View model | `app/viewmodels/home_view_model.py` | `homeVM`: reads, holds still, and plays |
| Page | `gui/views/home/HomeView.qml`, `gui/components/home/` | `HomeGrid` places the widgets and drags them. The page says which component draws which `kind` |

**They are built from the top down, and only the ones on Home.** A song in one shelf is
left out of those below it, and so are the albums, artists and playlists in cards. Hiding
a shelf therefore frees its songs for the others, and moving one up gives it first choice.
*Favorites* is the exception: it always has all of them, and takes none from the others.

**The arrangement is a list of `{name, size}`** in the settings, as
`ViewPrefs.homeWidgets`. Nothing is stored until something is changed, so an untouched
Home follows the default of the version that runs. Names a version does not know are
kept and not shown, so going back a version loses nothing. A widget added in a later
version shows up in the list to add, and moves nothing.

**Nothing moves under the pointer.** While the pointer or the keyboard is on the page, an
answer that came because music played waits until they leave. Only `week`, `hours` and
`explored` go on, since they stay as large as they are. What the listener does is shown
at once: arranging, clearing history, a private session, and coming to the page.

**Suggestions need recording.** With history off or in a private session the widgets
that suggest are left out, because what they offered cannot be saved and they would
change with every play. The chart says that nothing is recorded, or a notice does if the
chart is not there.

**A new widget** needs an entry in `WIDGETS`, its name in `HOME_WIDGETS`, a method in
`Shelves`, and a component in `HomeView.contents` if its `kind` is new. Never change a
name or use it again: names are in the settings and in the history.

On a made-up library of 5,700 songs with 2,000 plays, the default takes about 45 ms to
build and all 18 widgets about 55 ms, off the UI thread. With 60,000 songs and 300,000
plays it is about 1 s and 1.4 s.


## Suggestions that learn

Phase 4 of the [plan](../../plans/STATISTICS_AND_HOME_PLAN.md), which has the rules.

| Part | File | Does |
| --- | --- | --- |
| Scores | `app/activity/taste.py`, no Qt | `read_taste()` gives every song and artist a score from -1 to 1, with the facts behind it |
| Picks and album | `app/activity/picks.py`, no Qt | Chooses both once a day, and says why |
| The four older shelves | `app/activity/personalization.py`, no Qt | `Suggestions`, and what it shares with `Picks`: the rows, the daily draw and what was offered |
| Favorites and *Suggest less* | `app/models/track_feedback.py`, `TrackService.set_opinion()` | One row for each song with an opinion, in the library |
| View model | `app/viewmodels/feedback_view_model.py` | `feedbackVM`: the heart, and the answers for a menu |

**A score is evidence for and against, divided by all of it plus a constant.** So one play
moves it a little, and a song nobody played has the score of who it is by. Plays fade by
half every 45 days and count for 180. A score goes by whole days, so it is the same all
day for the same plays. With no history everything scores 0, unless there are favorites.

**Opinions are in the library and not in the history,** because clearing history must not
erase what somebody said. They are backed up and restored with the library. `create_all` makes the
table, so the library's schema number is the same and an older version still opens it.

**The picks and the album are chosen before any other widget,** wherever they are on Home,
and only on the first build of a day. A shelf above them could take one of their songs
otherwise. Later builds read the list back. It can lose songs and never gains any.

**What was offered and what it says are separate.** The list is saved. The reasons are
worked out on every build, for all the widgets that suggest, so that they stay true while
you listen. The saved reason is a record of that morning and is only exported.

**Seen** is five seconds with the center of the card on screen, the window in focus and
Home not being edited. `HomeSeen.qml` counts them, and `homeVM.markSeen()` sends it to the
writer, which sets `seen_at` once. What was seen on three days and not played since
rests for 30, songs and albums alike. An early skip with no counted play after it rests a
song for 90.

***Suggest less*** takes a song out of the widgets that suggest, and out of *On rotation*.
It can still be found, played and queued like any other.

**The Suggestions section in Statistics** counts a play when it was started from that
widget on the day it was suggested. A suggestion that was played was seen, however briefly.
Days from before anything was marked as seen are left out.

**To change how it chooses,** change the constants at the top of `picks.py` and `taste.py`.
`tests/test_picks.py` and `tests/test_taste.py` say what has to stay true.


## Phase 4 review gate — 2026-11-18

The required Phase 4 features are implemented. Optional history search-filter
syntax remains deferred. Activity schema is 3, GUI API is 18 (minimum 15),
plugin API is unchanged at 14 (minimum 13), and release version remains 1.3.0.

The final unchanged-implementation offscreen run completed with **2,868 passed,
7 skipped, 4 failed** in 11m54s. The failures match all four recorded baseline
UI cases: album contributor chips, import-menu alignment, the outdated library
layout-switch context-menu call, and intermittent sidebar-header reversal.
The final broad focused gate passed 498 tests; final compatibility/rule checks
passed 25. These counts overlap and must not be added together.

The synthetic 300,000-play/60,000-track indexed Home budget passed. Both DST
recap cases, midnight usage splitting, private/public usage boundaries, rich and
legacy restart provenance, removed-item history, equal-timestamp cursor paging,
clear-during-read rejection, atomic/cancelled export, and real history/recap QML
rendering passed. No release packaging build was run. The documentation checker
still reports the same 159 existing issues. Architecture/API documents remain
ignored by the repository and must be carried explicitly in a checkout handoff.
The Phase 4 work is uncommitted; no release or deployment was performed.
