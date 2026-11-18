import ast
from pathlib import Path
import sqlite3
from app.settings.activity import ActivitySettings
from app.settings.store import SettingsStore
from app.activity.recorder import create_recorder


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
