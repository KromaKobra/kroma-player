"""Monotonic usage heartbeat. Suspends and clock jumps add no time."""
from datetime import datetime, time, timedelta
from .semantics import local_day


class UsageMeter:
    def __init__(self, run_id, monotonic, wall, enabled, foreground):
        self.run_id, self.monotonic, self.wall = run_id, monotonic, wall
        self.sequence = 0
        self.rows = []
        self.reset(enabled, foreground)
        if enabled:
            stamp = round(wall()*1000)
            self._append(stamp, stamp, foreground, launches=1)
        self.flushed_at = monotonic()

    def reset(self, enabled, foreground):
        self.last_mono, self.last_wall = self.monotonic(), self.wall()
        self.enabled, self.foreground = enabled, foreground

    def _append(self, start, end, foreground, launches=0):
        day = local_day(start)[0]
        elapsed = end-start
        if (self.rows and not launches and self.rows[-1]['local_day'] == day
                and self.rows[-1]['ended_at'] == start
                and bool(self.rows[-1]['foreground_ms']) == bool(foreground)
                and end-self.rows[-1]['started_at'] <= 300000):
            row = self.rows[-1]
            row['ended_at'] = end
            row['open_ms'] += elapsed
            row['foreground_ms'] += elapsed if foreground else 0
            return
        self.sequence += 1
        self.rows.append(dict(usage_key=f'{self.run_id}:{self.sequence}', started_at=start,
            ended_at=end, local_day=day, open_ms=elapsed,
            foreground_ms=elapsed if foreground else 0, launches=launches))

    def tick(self, enabled, foreground):
        mono, wall = self.monotonic(), self.wall()
        delta, wall_delta = mono-self.last_mono, wall-self.last_wall
        if self.enabled and enabled and 0 < delta <= 45 and abs(delta-wall_delta) <= 2:
            # At most one heartbeat's credit, even for a delayed timer.
            end = round(wall*1000)
            start = end-round(min(delta, 30)*1000)
            while start < end:
                day = datetime.fromtimestamp(start/1000).date()
                midnight = datetime.combine(day+timedelta(days=1), time.min).astimezone()
                boundary = min(end, round(midnight.timestamp()*1000))
                self._append(start, boundary, self.foreground)
                start = boundary
        self.last_mono, self.last_wall = mono, wall
        self.enabled, self.foreground = enabled, foreground

    def discard(self, enabled, foreground):
        self.rows.clear()
        self.reset(enabled, foreground)
        self.flushed_at = self.monotonic()

    def flush(self, recorder, force=False):
        if not force and self.monotonic()-self.flushed_at < 300:
            return
        if self.rows and recorder.usage([dict(r) for r in self.rows]):
            self.rows.clear()
        # Bound memory during a failed/unavailable recording session.
        if len(self.rows) > 128:
            self.rows.clear()
        self.flushed_at = self.monotonic()
