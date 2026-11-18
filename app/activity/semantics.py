"""Playback accounting rules; seconds in the meter, milliseconds in storage."""
from dataclasses import dataclass
from datetime import datetime
import math

CHECKPOINT_SECONDS = 30
MIN_LISTEN_MS = 1000
SESSION_GAP_MS = 30 * 60 * 1000
START_REASONS = frozenset(('selected', 'next', 'auto', 'previous', 'restart', 'resume'))
END_REASONS = frozenset(('finished', 'next', 'previous', 'restart', 'replaced',
                         'queue_replaced', 'stopped', 'app_quit', 'interrupted'))
INTENTS = frozenset(('direct', 'queued', 'context'))


def local_day(timestamp_ms):
    dt = datetime.fromtimestamp(timestamp_ms / 1000).astimezone()
    return int(dt.strftime('%Y%m%d')), int(dt.utcoffset().total_seconds() / 60)


def classify(listened_ms, duration_ms, furthest_ms, end_reason):
    threshold = min(30000, duration_ms / 2) if duration_ms > 0 else 30000
    counted = listened_ms >= threshold
    target = max(1000, min(.9 * duration_ms, duration_ms - 2000))
    completed = duration_ms > 0 and listened_ms >= target and furthest_ms >= target
    return dict(counted=int(counted), completed=int(completed),
                skipped=int(end_reason == 'next' and not counted),
                outcome='completed' if completed else 'play' if counted else 'partial')


@dataclass
class PlayMeter:
    listened: float = 0.0
    furthest: float = 0.0
    position: float = 0.0
    when: float = 0.0

    def reset(self, position, now):
        self.position, self.when = position, now

    def tick(self, position, now, playing=True, volume=1.0):
        if not math.isfinite(position) or not math.isfinite(now):
            return
        delta, elapsed = position - self.position, now - self.when
        if playing and volume > 0 and elapsed >= 0 and 0 < delta <= elapsed * 1.25 + .25:
            self.listened += delta
            self.furthest = max(self.furthest, position)
        self.reset(position, now)
