"""Stable event names, retention and allowed payload keys. No arbitrary payloads."""
from dataclasses import dataclass


@dataclass(frozen=True)
class EventSpec:
    category: str
    days: int
    fields: frozenset


def spec(category, days, fields=''):
    return EventSpec(category, days, frozenset(fields.split()))


CATALOG = {
    'playlist.created': spec('history', 365),
    'playlist.deleted': spec('history', 365),
    'playlist.track_added': spec('history', 365),
    'playlist.track_removed': spec('history', 365),
    'download': spec('both', 365, 'plugin_id source surface title artist attempt duration_ms error_type message outcome'),
    'download.blocked': spec('diagnostic', 90, 'plugin_id reason'),
    'source.failed': spec('diagnostic', 90, 'plugin_id source stage error_type'),
    'search.failed': spec('diagnostic', 90, 'error_type result_kind clauses'),
    'import': spec('diagnostic', 90, 'format metadata_override duration_ms error_type message outcome'),
    'export': spec('both', 365, 'what name format requested exported skipped outcome duration_ms error_type message'),
    'backup': spec('both', 365, 'written deleted warning_count outcome duration_ms error_type message'),
    'app.run': spec('diagnostic', 90, 'version platform versions duration_ms outcome'),
    'playback.failed': spec('diagnostic', 90, 'reason error_type message'),
    'plugin.crashed': spec('diagnostic', 90, 'plugin_id reason'),
    'history.cleared': spec('history', 0, 'range'),
}
TITLE_FIELDS = frozenset(('title', 'artist', 'name'))
DIAGNOSTIC_LIMIT = 5000
