# ADR 0016: Listening history owns a separate database

Accepted for Phase 1.

History is stored in `.data/activity.db`, using sqlite3 and one dedicated writer
thread. It never uses the shared SQLAlchemy library session. This isolates history
failures and write contention from imports and playback, keeps history outside
library migration snapshots, and allows older builds to ignore the store.

History owns AUTOINCREMENT item ids because library ids may be reused. Deletions
tombstone mappings; old plays retain their original item. Checkpoints are absolute
upserts keyed by run and instance, so crash recovery and duplicate delivery cannot
increment aggregates twice. Pruning detail preserves lifetime aggregates.

The additional connection, thread and backup snapshot are the operational cost.
A corrupt or newer store disables history for the run without blocking playback.
