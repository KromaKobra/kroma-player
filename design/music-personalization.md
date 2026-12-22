# Music personalization for Kroma Player

Read this if you are implementing adaptive shuffle, personalized search, or listening recommendations in Kroma Player.

Start with a local model that learns preferences for tracks, artists, albums, and genres at different time scales. Use that model to bias the order of a shuffle, resolve close search ties, and improve Home recommendations. Keep candidate selection and ordering separate so each surface can honor its own rules. A playlist shuffle stays inside that playlist. A search still answers what the user typed. Home can actively look for unfamiliar tracks that fit established tastes.

## Why this design fits Kroma

| Approach | Fit for the app |
| --- | --- |
| One score per track | Recognizes favorites and repeatedly skipped songs. It has little to say about a newly imported track by a familiar artist. |
| Scores per track and metadata feature, combined at request time | Learns from a single vault. It can rank an unheard track using its artist, album, and genres, and can explain the evidence behind a recommendation. This is the starting model. |
| Collaborative filtering or a deep sequential model | Gains from large catalogs, repeated exposures, or many listeners with overlapping histories. Kroma can adopt the candidate and ranking architecture now, with learned components added only when the available data supports them. |

YouTube's published architecture separates candidate generation from ranking. Spotify's published work separates fast and slow interests and shows that track sequencing affects completions and skips. Those results motivate the architecture and how to evaluate it. The weights in this design are starting values for Kroma. [YouTube recommendation architecture](https://research.google.com/pubs/archive/45530.pdf) · [Spotify on slow and fast interests](https://research.atspotify.com/2022/02/modeling-users-according-to-their-slow-and-fast-moving-interests) · [Spotify on music sequencing](https://research.atspotify.com/2023/10/exploiting-sequential-music-preferences-via-optimisation-based-sequencing)

## What the app already does

| Area | Current behavior and integration point |
| --- | --- |
| Listening | `PlaybackTracker` measures audible time and submits checkpoints and final records through `ActivityRecorder` and `ActivityWriter`. Plays contain listened time, duration, end reason, and direct, queued, or context intent. The store drops plays below one second. Next before the count threshold is a history skip. That threshold is the lesser of 30 seconds and half the known duration, with 30 seconds used for unknown duration. See `app/activity/playback_tracker.py`, `app/activity/semantics.py`, and `app/activity/store.py`. |
| Shuffle | A switch the backend holds. Every page hands its whole list to `playCollection()` in its own order, and `QueueManager` puts what is left of it in order with `mix()` when shuffle turns on, when a list starts, and at each new pass. Songs the listener likes come up sooner, and songs that share an artist, an album or a recording are spread out. The original order is kept for turning shuffle off. See `app/queue/order.py`, `app/activity/leaning.py`, `app/queue/queue_manager.py`, and `app/viewmodels/player_view_model.py`. |
| Search | The index partitions matches by textual relevance. The track sort key already has a lifetime play-count tie-breaker below textual match quality and album ordering. Recent queries live in memory. Search reads no activity database. See `app/search/ranking.py`, `app/search/library_search.py`, and `app/viewmodels/search_view_model.py`. |
| Home | Existing shelves use rules for rotation, rediscovery, familiar artists, and playlists. Home already uses a background reader with read-only views of the library and activity databases. See `app/activity/home.py`, `app/activity/personalization.py`, and `app/viewmodels/home_view_model.py`. |

## Which interactions teach the model

Start with one signed value per finished listening instance. Apply the first matching row in the table. Positive numbers mean interest and negative numbers mean avoidance.

| Playback outcome | Starting value |
| --- | ---: |
| Decoder or playback error for this instance | 0 |
| Completion under the existing audible time and furthest-progress rule | +1.00 |
| Manual Next after audible playback of at least 350 ms and before both 8 seconds and the play count threshold | −0.85 |
| Manual Next from 8 seconds up to the play count threshold | −0.35 |
| Counted play | +0.35 |
| Previous, stop, replace, restart, quit, or a recovered interruption before the count threshold | 0 |
| Unheard or muted playback, seek-only progress, or an automatic advance past a missing instrumental | 0 |

An appreciable partial listen still qualifies as a counted play if it crosses the existing threshold. Multiply positives by intent, using 1.0 for direct, 0.85 for queued, and 0.55 for context playback. Multiply negatives by 0.65, 0.85, and 1.0 respectively. For a recovered interrupted play, halve any eligible positive value. A repeat gains evidence through a second audible outcome under the daily cap. Next, Previous, and seek behavior keep their existing transport rules.

Correlate backend errors with the active playback instance and persist a nullable error marker and a playback-mode enum (original, backing, or unknown) on `plays` for new rows. Keep this data independent of diagnostic settings. Record the 350–999 ms case as a deduplicated, history-only quick-skip event tied to the same play key. That preserves the one-second floor in listening history and counters. Emit the final outcome at the playback boundary and accept it once. A later successful play of the same track is separate evidence. Read existing finalized plays on upgrade, using their available intent, timing, and outcome. Give legacy negatives 75% of their normal weight because their instance-level failure status is unknown. Use a retained failure as a neutralizing signal only when its track and timestamp overlap that play.

| Other interaction | Starting value and attribution |
| --- | --- |
| Intentional track, artist, album, or playlist detail view | +0.10 to the opened entity after 2 seconds in a visible, focused detail route. Count each entity once per local day. A track editor's open action qualifies when treated as an intentional detail visit. Route restore, Back/Forward, editor preloads, and virtualized row rendering supply zero evidence. |
| Submitted library search with one unambiguous exact target | +0.18 to the target. Resolve an exact title, artist plus title, or entity name using unpersonalized match keys and current filters. Accept only a single target across the active result kinds. |
| Track or entity explicitly chosen from a search | +0.25 to the chosen local entity. Capture the actual target ID, including result-strip opens, with a search-interaction token generated in memory. |
| Search with ambiguous terms, no match, typed prefixes, filter changes, or an unanswered result | 0 durable evidence. A committed query remains useful as immediate context for its own search and shuffle. |
| Track explicitly queued by hand | +0.30 each time an independent action adds it. Automatic queue population supplies zero. |
| Song added to a user-curated playlist | +0.45 for a single add. For a user-initiated multi-add send one action with per-track weight `min(0.45, 1.5 / batch_size)`. Imported or restored membership supplies zero. |
| Song removed from a playlist | 0. A removal can simply mean that the track belongs in another list. |
| Explicit More often or Less often | A reversible track preference. The latest retained action supplies +0.45 or −0.45 directly to the recommendation score. Clear preference supplies zero. |

Add an explicit submission hook in Nocturne's `SearchView` and pass IDs on explicit result actions. `rememberSearch()` also runs for actions like Shuffle and opening a provider, so it stays responsible for recents. If one search token yields both a resolved submission and a later selection, give credit only to the selection for that token. Combine a search open and its follow-on detail dwell into one action. Searches for the same entity count at most once per local day, taking the strongest eligible action. A meaningful playback outcome remains independent of the search or browse action that led to it. Clicks and views reflect where an interface put the result as well as what the user wanted, which is why these signals stay small. [Joachims, Swaminathan, and Schnabel on position bias](https://ijcai.org/proceedings/2018/738)

Persist local item references, action type, time, and an opaque operation ID for deduplication. Keep text, filter values, raw result lists, and query hashes in app memory only for the interaction. For a non-playback action from an ambiguous source, use zero evidence until the backend can identify a deliberate user gesture. The current playlist service emits per-track events even for multi-add, so add action-level provenance at the call site before learning from those events. Upgrade uses old plays for its seed and starts collecting the richer gestures going forward.

## How the preference model computes a score

### Features and attribution

Build a versioned feature snapshot from live library rows. Use track ID, ordered artist credits, album membership, and conservatively normalized genre keys. Normalize exact genre aliases through a small explicit mapping. Unknown metadata contributes zero. Each feature family divides one unit of its share across the values it knows. Use 0.7 for the primary artist and split 0.3 across remaining credited artists, or use 1.0 for the sole artist. Split album and genre shares equally. Keep the same shares when learning and scoring. A track with three genres therefore contributes the same total genre evidence as a track with one.

For playback and manual queue or playlist-add signals, attribute signed evidence to the track at full strength and propagate it using family multipliers:

| Evidence | Track | Artist | Album | Genre |
| --- | ---: | ---: | ---: | ---: |
| Positive playback | 1.0 | 0.70 | 0.50 | 0.45 |
| Negative playback | 1.0 | 0.25 | 0.25 | 0.15 |
| Manual queue or curated add | 1.0 | 0.25 | 0.15 | 0.15 |

Keep direct search and view evidence on the addressed entity. Keep playback context separately from feature attribution. For playlist affinity, credit positive listening in that playlist at 0.35 strength and direct playlist interactions at their face value. Artist and album playback already supplies feature evidence through the track, so the context ID does not add a second contribution. Use playlist-entity affinity for Home cards and playlist search ties. A playlist view supplies zero per-track credit. BPM, musical key, and release date exist in Kroma's metadata, but their coverage and incremental value should be measured before assigning them score weight. [Library track model](../app/models/track.py)

### Time, confidence, and noise

Use UTC milliseconds for event ordering and decay, and the recorded local day for daily caps. Process finalized evidence chronologically, breaking ties by stable event ID or play key. Cap each track at 2.0 positive and 1.5 negative playback units per local day, before distributing them to feature families. Cap weak non-play evidence per entity per day at 0.75. For the same non-track feature, cap evidence at four positive and three negative units per day after distribution. Preserve the timestamp of each surviving contribution. Admit broad negative evidence per horizon only after at least three distinct skipped tracks spanning two local days in that horizon. Apply the rule independently per artist, album, and genre. Track-level negatives take effect immediately.

Build a long-term profile from up to 180 days of retained events with a 45-day half-life. Build a recent profile from the current listening session with a 30-minute half-life. Use at most six hours of that session, with a 30-minute gap between eligible interactions ending it. Recent broad negatives stay neutral unless they independently meet the same quorum, such as a session across midnight. Exclude passive views and exact submissions from session boundaries so incidental browsing cannot prolong a listening session. Search uses the long-term profile. Shuffle and Home may also use recent context, with Home pinning the profile to its shelf build.

For each feature, sum positive and negative evidence separately. Multiply each contribution by `2 ** (-age / half_life)`. The signed feature affinity is bounded and shrinks toward zero with little evidence:

```text
affinity(feature) = (positive - negative) / (positive + negative + prior)
prior = 2 for track and album, 3 for artist and playlist, 5 for genre
```

At scoring time, use the per-family weighted averages and fixed coefficients. A missing family adds zero and leaves the other coefficients at their normal scale.

```text
profile(track) = 0.42 * track + 0.28 * artist + 0.18 * album + 0.12 * genre
taste(track)   = clamp((1 - s) * long_term(track) + s * recent(track) + explicit, -1, 1)
s              = 0.25 * min(1, effective_recent_positive_mass / 3)
```

Compute recent mass on deduplicated playback outcomes after track-level daily caps and time decay, before propagation. Use `s = 0` when positive recent mass is zero. For collection shuffle, build the recent profile from matching context plays only, so an unrelated party playlist cannot steer an artist or album shuffle. For search, set `s = 0` and omit the explicit modifier. Explicit Less often changes how often a song is recommended while keeping it easy to find.

For example, a track with 3 positive and 0.5 negative decayed units has affinity `2.5 / 5.5 ≈ 0.45`. If its artist is at +0.40, its album at +0.20, and its genre at −0.25, its long-term track score is roughly +0.31. An unheard track with the same artist and genre and an unknown album scores roughly +0.08. One early skip on another track can adjust that track's affinity while leaving its artist and genre alone.

## How each surface uses the score

### Shuffle

Put the weighted order in `mix()` in `app/queue/order.py`, which everything that shuffles already goes through. It applies step 2 below to the whole list, and leans as steps 1 and 3 say. What was built differently is in [the plan](../docs/plans/STATISTICS_AND_HOME_PLAN.md#5-autoplay-and-shuffle). The input is the songs left to play in the collection, plus its source type and collection ID. The output is a permutation of them. The queue decides what is mixed and keeps the original order, so nothing else about playback changes. A search is a collection of the current matching track IDs, including the filters the user applied. A queue built by hand can hold a song twice, so keep entries distinct by their position. `app/queue/` has no Qt and reads no database, so work out the weights elsewhere and pass them in.

Weight every song equally when personalization is disabled or unavailable. The spacing in step 2 stays on, because it reads tags and never listening history. In a cold vault, use equal weights until retained history contains nonzero playback or manual curation evidence for at least four distinct tracks. If the candidate set already contains an explicit opinion, allow weighted shuffle with only the explicit modifier until the minimum is reached. For quality and diversity, sequence the first 50 slots of a personalized shuffle as follows:

1. Compute `quality = exp(2.0 * taste)` for each candidate. Multiply by 0.35 if the track completed in the last hour, 0.60 if it completed earlier in the last day, and 0.35 if the user skipped it early in the current session. If both fatigue rules apply, take the lower multiplier. Use the latest committed session outcomes at request time so a fresh shuffle can respond to recent skips.
2. For each pick, multiply by 0.35 when a credited artist was picked in the last two slots and by 0.60 when an album was picked in the last three slots. Use the two factors together when both apply. Disable the artist factor in artist shuffle and the album factor in album shuffle. Include the just-playing track as preceding context when known. Set the weight to zero for the next five slots following a verified same-recording match when alternatives exist. Reuse Kroma's recording matcher for this suppression and keep each entry available afterward. [Recording identity rules](../app/library/recording_match.py) A song these factors turn down comes up again within the next eighth of what is left. Do not draw again from everything that is left: with half of a 100-song playlist by one artist, that left about 12 of their songs in a row at the end. An artist or album with too much of the list for the full gap gets the gap that fits, and so do repeats in a short list.
3. Draw from remaining entries by weight. Sample from a discovery pool 15% of the time, then apply the same diversity rules. The discovery pool contains tracks with at most one counted play in retained history, taste of at least −0.10, and no active Less often preference or early skip in the current session. Use a uniform draw within that pool after applying fatigue and diversity. Fall back to the full remaining pool when discovery has no usable entries. If same-recording suppression empties the full pool, remove that suppression for the slot. The first two steps then retain positive weight for every remaining entry.
4. Remove each selected ordinal. Order the remaining tail with weighted sampling without replacement, using `-log(U) / weight` as the sort key and the static quality and fatigue terms as `weight`. Draw `U` independently in `(0, 1]` per entry. Use a fresh seed per action and stable ordinal tie-breaks. Keep the seed injectable for tests.

At equal fatigue, scores of +0.31 and −0.30 have about a 3.4× weight ratio in a regular draw before diversity and discovery. The main effect is exposure within the part of the queue a listener reaches. A full shuffle still plays every eligible entry once if exhausted. If the product later offers an open-ended personalized mix, use the same ranker with bounded replenishable batches and a recent exposure window. That mode can reduce total exposure to disliked songs across a long session. Shuffle order stays fixed once shown so Next, Previous, manual insertion, and reordering remain predictable.

### Search

For track relevance, replace the lifetime play-count bucket with a bounded bucket derived from the long-term score. Start with `round(10 * long_term)` clamped to `[-3, 3]` and negate it for ascending sort. Use the existing position after all textual keys and album order and before date, title, and ID. Disable personalization entirely for explicit sorts and filter-only requests. Keep approximate results after literal results. Use the same search score and profile generation for the life of an active view of a query. A new query, explicit refresh, or privacy transition can switch generations.

For local artist, album, and playlist results, use only matching entity affinity as a secondary key within the existing name band and keep exact-name ordering and the exact-match strip intact in the first release. Apply this at the library Search surface so editor pickers continue using their shared lexical sort. Provider results continue to use the provider's own rank. Owned local tracks brought to search or shuffle by provider recognition can use their local identity through the usual library path. [Track and entity ordering](../app/search/ranking.py)

### Home

Keep the existing shelf purposes and pool eligibility. Use taste as a multiplier when sampling within Rediscover, Overlooked, and More from artists, subject to existing shelf deduplication and artist limits. Start with `exp(taste)`. Sample with the existing daily seed and freeze the output until the next scheduled rebuild. Reserve Overlooked for unfamiliar tracks that fit the user's profile. Keep the existing passively skipped and failed-track eligibility guards. Hide explicit Less often entries from taste-driven shelves while the preference is active. Produce explanations from the strongest factual contributor, such as “You've finished five tracks by this artist recently.” A snapshot should carry the evidence count or event facts used for the explanation, so an inferred preference cannot appear as a measured fact. Keep listening history, recap, and Recently added available under their existing activity rules.

## Persistence, privacy, and implementation

Use one profile per vault. Extend the existing activity schema with an additive migration for play provenance and a `taste_since` reset boundary in metadata. Use allowlisted history-category journal events for views, search targets, additions, quick skips, and explicit preferences. Give them a 180-day ceiling for implicit gestures and a 365-day ceiling for explicit preferences, shortened by the selected history retention period. Explicit preferences expire visibly when their retained event expires. Read the latest explicit opinion within retention. Rebuild from surviving source events after a range clear, which can restore an earlier opinion if its replacement fell inside the deleted range. Avoid a second durable copy of the learned profile. Activity backups include the input evidence under the existing activity option, and the history export includes new history event types. [Activity persistence](../app/activity/store.py) · [Activity controls](../app/viewmodels/activity_view_model.py)

Apply the same privacy gates when reading scores and collecting gestures.

- Personalization is opt-in during rollout. Turning it off stops collection of new personalization gestures, weights every song equally in a shuffle and uses text-only search. Ordinary listening history follows its own setting. Existing historical Home views can still display descriptive counts. Taste-driven recommendations switch off with the feature.
- A private session or disabled listening history bypasses learned ranking and blocks new preference events and temporary profile state. Clear transient action tokens, pending dwell timers, and cached ranking maps when entering either state. Drop delayed results from that state on return. Existing queue order remains the user's visible queue.
- A range clear fences off published scores immediately. Rebuild only after the writer acknowledges the transaction. Clear all also removes activity-backed preference events and resets the snapshot. Offer a separate Reset personalization action that deletes personalization-only events and advances `taste_since` so older ordinary plays stay in History and cease contributing. If a clear or reset fails, surface the existing control error and rebuild from the committed state. Retention pruning must invalidate the same caches. Historical aggregate counts stay available for descriptive history, and the model rebuild uses retained detail.
- Resolve evidence through activity `item_id` joined to live library identity and current metadata. Keep existing tombstones and reconciliation. Invalidate feature snapshots on track edits, identity merges, deletions, and relevant collection mutations. Artist and album history must follow an explicit, tested merge mapping if a future migration preserves such evidence. Initially, skip orphaned entity events and reattribute retained live-track plays using current credits. Add tests around delete and immediate ID reuse. The current activity reconciliation cannot reliably detect a same-ID, same-duration replacement without a deletion event, so a stable library identity field is a prerequisite for trusting imported or externally replaced vault data beyond current reconciliation guarantees.

### Implementation order

| Stage | Code and acceptance criteria |
| --- | --- |
| 1. Evidence and scoring | Append the migration in `app/activity/schema.py`. Extend the tracker, recorder, catalog, writer, and store. Add pure scoring and batch feature loading under `app/activity/`. Wire through `app/bootstrap.py`. Connect `ActivityViewModel` to reset and status. Verify the model rebuilds from pre-upgrade plays, admits each finalized play once, and produces neutral output for a fresh vault. |
| 2. Backend shuffle | Give `mix()` the scores. [Phase 7 of the shuffle plan](../docs/plans/SHUFFLE_AND_REPEAT_MIGRATION_PLAN.md#7-better-shuffle) added the spacing, with every song weighted equally. `TrackService.song_traits()` already reads the artist and album IDs in bulk when a collection is first mixed, so read the scores beside it. The existing ORM resolver eager-loads artists and genres, which makes it a poor choice for a large collection. Verify that every song still plays once per pass, and that the switch can be pressed repeatedly with 10,000 songs. |
| 3. Search and navigation gestures | Instrument committed submissions and selections in `SearchView` and successful transitions in the window's `navigate()`. Add affinity maps to `LibrarySearch` and the library search index. Retire Home's lifetime popularity map from the ranking path. Document the new members in `docs/VIEWMODELS.md`. |
| 4. Home and explicit feedback | Use the shared snapshot when building Home shelves, add reversible track actions, and surface the governing settings in Nocturne. Keep weights, gates, and reason selection in the backend so every page behaves the same. |
| 5. Evaluate and extend | Tune the baseline together with a uniform shuffle comparison. Evaluate optional local audio features or a learned next-track ranker only when the retained history shows a measurable gain over the current model at comparable coverage and diversity. |

Run one coalescing profile worker with read-only SQLite connections owned by that thread. A shuffle request can bypass the debounce when a committed evidence generation is newer than its snapshot. Refresh from that committed generation before sequencing and fall back to the most recent privacy-valid snapshot if the read times out. Reuse the Home reader pattern and Qt worker ownership rules. Read indexed time ranges and batch feature joins. Publish immutable maps after roughly a one-second debounce on committed evidence. Rebuild at the next scheduled expiry boundary and refresh the clock-dependent score at least once per minute during active use. Search memoization includes the installed score generation and changes when the ranked buckets change. Search and playback positions perform no history reads.

Capture the vault, privacy generation, library generation, and shuffle request ID when enqueuing a worker job. Discard a result from an older vault, privacy state, or shuffle request. If the library changes, restart validation against the original scope. A manual queue replacement, seek to another queue row, or user edit of pending queue order cancels the pending shuffle request. If personalization becomes unavailable while a valid request is pending, offer the baseline permutation through the same action pipeline. Shutdown cancels workers and closes their connections before tearing down the registry. Start with `O(50 × N + N log N)` shuffle work off the GUI thread and measure it on a representative vault before optimizing. [Worker ownership](../app/viewmodels/worker_threads.py) · [Versioning](../app/versions.py)

## Verification and rollout

- **Evidence and privacy.** Test idempotent finalization, sub-second Next, a manual skip after a playback failure, muted and seek-only progress, restored routes, search deduplication, playlist batch limits, and quiet pause or stop. Verify private and disabled collection with diagnostics on and off. Test clear, prune, reset, tombstone, and mode changes with an active play, a busy writer, and in-flight readers. Verify that query text and filter values are absent from SQLite, logs, backups, and exports.
- **Ranking and queue behavior.** Use a fixed seed and synthetic histories for preference generalization, decay, broad negative quorum, cold start, missing metadata, and explicit overrides. Compare early-slot frequencies across many seeds. Check Artist, Album, Playlist, Library, and Search through their normal UI actions, including duplicate identities, near-identical recordings, and library edits during a pending shuffle. Assert that exact search, filters, explicit sorts, album sequence, approximate boundaries, and editor pickers retain their guarantees.
- **Playback quality.** Replay timestamped history using only evidence available before each decision. Compare uniform shuffle, a lifetime play-count baseline, and the proposed model. Measure track starts followed by an early manual skip, completions per start, distinct artists and tracks in the first 20 slots, and unfamiliar tracks that earn a counted play. Segment by scope and amount of history. Historical replay can validate direction and invariants, but observed results came from the previous policy. Measure causality with an opt-in session-level comparison of uniform and personalized shuffle using locally recorded assignment and actual starts. If evaluating individual randomized picks off-policy, store their actual conditional proposal probabilities in an opt-in local evaluation log with the same clear and privacy controls.
- **Release gates.** Require zero regressions on exact and filter-constrained search fixtures. Compare ambiguous-query selection time and rank against the text baseline in a scripted task set. Target first playback within 250 ms at p95 for a warm 50,000-track shuffle and less than 5 ms of added p95 search latency, measured on a recorded reference machine. For an initial quality target, seek a 10% relative reduction in early skips with no decrease in completions per start and no more than 10% relative loss in distinct artists in the first 20 starts of Library shuffle. Report denominators and uncertainty before promoting the feature. Use ablations on recent context, negative propagation, and exploration to see which changes earn their complexity.

The first release should cover local Library, Artist, Album, Playlist, and Search shuffle, with conservative personalization for library search. Add Home scoring once the same preference snapshot has passed the queue and search gates. A continuous mix can reuse the same ranking interface. Autoplay already is one, matched on tags alone, and `_scores()` in `app/activity/similar.py` is where the scores would go. For discovery beyond tagged artists and genres, evaluate offline audio embeddings as a second source of neighbors. Compute vectors from local files on import or idle, index them by recording identity and model version, and retrieve neighbors of tracks with strong positive evidence. Keep the metadata path available while embeddings are missing or rebuilding. Measure whether those candidates earn more counted plays than metadata-only picks before adding an audio weight. As the vault accrues enough repeated sequences, compare a regularized next-track model against the same score and eligibility constraints.
