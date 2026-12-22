import ast
from pathlib import Path
import sqlite3

import pytest
from app.settings.activity import ActivitySettings
from app.settings.store import SettingsStore
from app.activity.recorder import NullRecorder, create_recorder
from test_activity_store import suggestion


def test_disabled_session_records_no_items_or_plays(tmp_path):
    settings = ActivitySettings(SettingsStore({}, {}))
    settings.enabled = False
    path = tmp_path / 'activity.db'
    recorder = create_recorder(path, settings)
    assert not recorder.start('disabled', dict(library_id=1, title='Private', duration_s=180))
    recorder.shutdown()
    with sqlite3.connect(path) as conn:
        assert conn.execute('SELECT COUNT(*) FROM items').fetchone()[0] == 0
        assert conn.execute('SELECT COUNT(*) FROM plays').fetchone()[0] == 0


@pytest.mark.parametrize('enabled,private,kept', [(True, False, 1), (False, False, 0), (True, True, 0)])
def test_suggestions_follow_the_history_switches(tmp_path, enabled, private, kept):
    settings = ActivitySettings(SettingsStore({}, {}))
    settings.enabled = enabled
    path = tmp_path / 'activity.db'
    recorder = create_recorder(path, settings)
    recorder.private = private
    assert recorder.suggest([suggestion()]) is bool(kept)
    recorder.shutdown()
    with sqlite3.connect(path) as conn:
        assert conn.execute('SELECT COUNT(*) FROM suggestions').fetchone()[0] == kept
        assert conn.execute('SELECT COUNT(*) FROM items').fetchone()[0] == kept
    assert NullRecorder().suggest([suggestion()]) is False


@pytest.mark.parametrize('enabled,private,kept', [(True, False, 1), (False, False, 0), (True, True, 0)])
def test_what_was_seen_follows_them_too(tmp_path, enabled, private, kept):
    settings, path = ActivitySettings(SettingsStore({}, {})), tmp_path / 'activity.db'
    recorder = create_recorder(path, settings)
    recorder.suggest([suggestion()])
    settings.enabled, recorder.private = enabled, private
    assert recorder.seen(20261117, 'overlooked', 'track', 1) is bool(kept)
    recorder.shutdown()
    with sqlite3.connect(path) as conn:
        assert conn.execute('SELECT COUNT(seen_at) FROM suggestions').fetchone()[0] == kept
    assert NullRecorder().seen(20261117, 'overlooked', 'track', 1) is False


def test_activity_has_no_network_imports_and_search_is_independent():
    for folder in ('activity', 'search'):
        for path in (Path(__file__).parents[1] / 'app' / folder).glob('*.py'):
            for node in ast.walk(ast.parse(path.read_text())):
                modules = ([node.module or ''] if isinstance(node, ast.ImportFrom) else
                           [n.name for n in node.names] if isinstance(node, ast.Import) else [])
                for module in modules:
                    if folder == 'activity':
                        assert module.split('.')[0] not in {'requests', 'urllib', 'http', 'socket', 'httpx', 'aiohttp'}
                    else:
                        assert not module.startswith('app.activity')
