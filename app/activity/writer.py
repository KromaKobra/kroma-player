"""Bounded, non-blocking producer queue with one SQLite owner."""
import logging
import os
import queue
import threading
import time
from .store import ActivityStore

log = logging.getLogger(__name__)


class ActivityWriter(threading.Thread):
    def __init__(self, path, library_path=None, retention_days=0, capacity=2048):
        super().__init__(name='activity-writer', daemon=True)
        self.path, self.library_path, self.retention_days = path, library_path, retention_days
        self.queue = queue.Queue(capacity)
        self.ready = threading.Event()
        self.closing = threading.Event()
        self.error = ''
        self.dropped = 0
        self._warned = False
        self._lock = threading.Lock()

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
                if self.library_path is not None:
                    store.reconcile(self.library_path)
                if self.retention_days:
                    store.prune(int((time.time() - self.retention_days * 86400) * 1000))
        except Exception as exc:
            self.error = f'History unavailable ({type(exc).__name__})'
            log.warning(self.error)
            self.ready.set()
            if store:
                store.conn.close()
            return
        self.ready.set()
        identities = {}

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
                if p['finalized']:
                    identities.pop(p['play_key'], None)
            elif op == 'discard':
                key = args[0]
                identities.pop(key, None)
                store.conn.execute('DELETE FROM plays WHERE play_key=? AND finalized=0', (key,))
            elif op == 'tombstone':
                store.tombstone(*args)
            else:
                raise ValueError('Unknown activity operation')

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
                except Exception:
                    identities.clear()
                    identities.update(saved)
                    for message in batch:
                        saved = dict(identities)
                        try:
                            with store.conn:
                                apply(message)
                            failures = 0
                        except Exception as exc:
                            identities.clear()
                            identities.update(saved)
                            failures += 1
                            if failures >= 5:
                                self.error = f'History paused after repeated write failures ({type(exc).__name__})'
                                log.warning(self.error)
                                return
                finally:
                    for _ in batch:
                        self.queue.task_done()
        finally:
            store.conn.close()
