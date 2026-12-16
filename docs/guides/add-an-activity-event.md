# Adding an activity event

1. Add a stable name to `app/activity/catalog.py`. Specify history, diagnostic or
   both, its detail retention in days (0 only for the clearing audit), and the
   exact allowed detail keys. Never add queries, filter values, paths, external
   URLs, device names, credentials or queue mutations.
2. Inject an optional `activity=` collaborator into the owning view model,
   defaulting to NullRecorder. Wire it in bootstrap. A fact gets one emitter.
3. Use `activity.event(kind, detail=..., ok=...)` for a single fact. Snapshot
   primitive item/context references on the caller's thread; the writer must
   never borrow the shared SQLAlchemy session.
4. For a worker attempt, create `activity.job(kind, ...)` immediately before
   starting it, after preflight/refusal checks. Call job.finish once for success,
   failure or cancellation. The facade uses one op_id and guards duplicate
   callbacks; the store additionally rejects terminal duplicates and updates
   whose original row was cleared. Failed jobs should pass the worker's original
   exception type. Supply `sensitive=(...)` with any known query/input echoed by
   the worker. Omit messages entirely when the full sensitive input is unknown.
5. Keep listening and diagnostic gates independent. The facade selects them by
   catalog category, strips private titles, sanitizes text and filters keys.
   Do not call `_send` directly from a collaborator.
6. Extend tests/test_activity_journal.py and tests for the owning view model.
   Cover duplicate callbacks, refused/stale attempts, query echoes, private/off
   modes, clearing while a worker is active and rollback acknowledgements.

Player transitions remain the exclusive source of play accounting. Position
signals update an in-memory meter and must never add journal events. Search's
core package stays independent of activity and performs no history I/O.

Run `.venv/bin/python -m app.activity.inspect events --vault /path/to/test/vault`
to inspect journal rows read-only, or `verify` for retained play aggregates.
Pruned history cannot be reconstructed and verification reports that limitation.
