"""Bounded, non-blocking producer queue with one SQLite owner."""
import logging
import os
import queue
import sqlite3
import threading
import time
from pathlib import Path
from .semantics import local_day
from .store import ActivityStore
from .schema import ActivityStoreTooNew

log = logging.getLogger(__name__)


class ActivityWriter(threading.Thread):
    def __init__(self, path, library_path=None, retention_days=0, capacity=2048):
        super().__init__(name='activity-writer', daemon=True)
        self.path = Path(path)
        self.library_path = Path(library_path) if library_path is not None else None
        self.retention_days = retention_days
        self.queue = queue.Queue(capacity)
        self.ready = threading.Event()
        self.closing = threading.Event()
        self.error = ''
        self.dropped = 0
        self._warned = False
        self._lock = threading.Lock()
        self.on_event = None

    def submit(self, operation, *args):
        with self._lock:
            if self.error or self.closing.is_set():
                return False
            try:
                self.queue.put_nowait((operation, args))
                return True
            except queue.Full:
                self.dropped += 1
                if not self._warned:
                    log.warning('Activity queue full; dropping history updates')
                    self._warned = True
                return False

    def shutdown(self, timeout=2):
        with self._lock:
            self.closing.set()
        self.join(timeout)
        return not self.is_alive()

    def run(self):
        store = None
        try:
            store = ActivityStore(self.path)
            with store.conn:
                store.recover_open_plays()
                store.recover_open_events()
                store.prune_events()
                if self.library_path is not None:
                    store.reconcile(self.library_path)
                if self.retention_days:
                    store.prune(int((time.time() - self.retention_days * 86400) * 1000))
        except Exception as exc:
            if isinstance(exc, ActivityStoreTooNew):
                self.error = 'Listening history needs a newer version of Kroma Player.'
            elif isinstance(exc, sqlite3.DatabaseError) and getattr(exc, 'sqlite_errorcode', None) in (
                    sqlite3.SQLITE_CORRUPT, sqlite3.SQLITE_NOTADB):
                self.error = 'Listening history could not be read. The database may be damaged.'
            else:
                self.error = 'Listening history cannot be opened. Check vault permissions and available space.'
            log.warning('%s (%s)', self.error, type(exc).__name__)
            self.ready.set()
            if store:
                store.conn.close()
            return
        self.ready.set()
        identities = {}

        events = []

        def apply(message):
            op, args = message
            if op == 'start':
                key, track, context = args
                item = store.resolve_item('track', **track)
                context_id = store.resolve_item(**context) if context else None
                identities[key] = (item, context_id)
            elif op == 'play':
                p = dict(args[0])
                identity = identities.get(p['play_key'])
                if identity is None:
                    return
                p['item_id'], p['context_id'] = identity
                finalized = store.upsert_play(p)
                if finalized and os.environ.get('KROMA_ACTIVITY_DEBUG'):
                    log.info('Activity play %s: %s, %d ms', p['play_key'], p['end_reason'], p['listened_ms'])
                if finalized:
                    events.append(('changed', None))
                if p['finalized']:
                    identities.pop(p['play_key'], None)
            elif op == 'discard':
                key = args[0]
                identities.pop(key, None)
                store.conn.execute('DELETE FROM plays WHERE play_key=? AND finalized=0', (key,))
            elif op == 'tombstone':
                store.tombstone(*args)
                events.append(('changed', None))
            elif op == 'usage':
                store.record_usage(args[0])
            elif op == 'suggest':
                store.add_suggestions(*args)
            elif op == 'seen':
                if store.mark_seen(*args):
                    events.append(('seen', None))
            elif op == 'event':
                cutoff = int((time.time() - self.retention_days*86400)*1000) if self.retention_days else None
                if store.upsert_event(args[0], before=cutoff):
                    events.append(('journal', None))
                    if args[0]['kind'] == 'playback.failed':
                        events.append(('changed', None))
            elif op == 'diagnostics_read':
                events.append(('diagnostics', dict(id=args[0], rows=store.diagnostics())))
            elif op == 'diagnostics_clear':
                store.clear_diagnostics()
                events.append(('diagnostics_cleared', dict(id=args[0])))
                events.append(('changed', None))
            elif op == 'clear':
                if len(args) == 2:
                    since, request_id = args
                    period = 'everything' if since is None else 'range'
                else:
                    since, period, request_id = args
                store._clear(since)
                # Open play identities may reference items removed by clear-all.
                if since is None:
                    identities.clear()
                stamp = int(time.time()*1000)
                store.upsert_event(dict(at=stamp, local_day=local_day(stamp)[0], kind='history.cleared',
                    category='history', op_id='clear:'+request_id, ok=1, finalized=1,
                    detail={'range': period}))
                events.append(('cleared', dict(id=request_id, all=since is None)))
            elif op == 'prune':
                days, request_id = args
                if days:
                    store.prune(int((time.time() - days * 86400) * 1000))
                events.append(('pruned', dict(id=request_id, days=days)))
            else:
                raise ValueError('Unknown activity operation')

        def notify(kind, data):
            if self.on_event:
                try:
                    self.on_event(kind, data)
                except Exception:
                    log.warning('Activity notification failed', exc_info=True)

        def publish():
            if any(kind == 'cleared' and data['all'] for kind, data in events):
                try:
                    store.reclaim_space()
                except Exception:
                    log.warning('History cleared, but space could not be reclaimed')
            for kind, data in events:
                if kind == 'pruned':
                    self.retention_days = data['days']
                notify(kind, data)
            events.clear()

        failures = 0
        try:
            while not self.closing.is_set() or not self.queue.empty():
                try:
                    batch = [self.queue.get(timeout=.05)]
                except queue.Empty:
                    continue
                while len(batch) < 256:
                    try:
                        batch.append(self.queue.get_nowait())
                    except queue.Empty:
                        break
                saved = dict(identities)
                try:
                    with store.conn:
                        for message in batch:
                            apply(message)
                    failures = 0
                    publish()
                except Exception:
                    events.clear()
                    identities.clear()
                    identities.update(saved)
                    for message in batch:
                        saved = dict(identities)
                        try:
                            with store.conn:
                                apply(message)
                            failures = 0
                            publish()
                        except Exception as exc:
                            events.clear()
                            if message[0] in ("clear", "prune", "diagnostics_clear", "diagnostics_read"):
                                notify("failed", dict(id=message[1][-1], error=type(exc).__name__))
                            identities.clear()
                            identities.update(saved)
                            failures += 1
                            if failures >= 5:
                                self.error = 'Listening history paused after repeated write failures. Playback is still available.'
                                log.warning('%s (%s)', self.error, type(exc).__name__)
                                return
                finally:
                    for _ in batch:
                        self.queue.task_done()
        finally:
            store.conn.close()
