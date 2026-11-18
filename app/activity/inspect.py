"""Read-only history inspection: python -m app.activity.inspect verify --vault PATH."""
import argparse
import json
import sqlite3
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument('command', choices=('tail', 'events', 'stats', 'verify'))
    parser.add_argument('--vault', type=Path)
    args = parser.parse_args()
    from app.utils.library_paths import activity_db_path
    path = activity_db_path(args.vault)
    with sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute('PRAGMA query_only=ON')
        if args.command == 'tail':
            rows = conn.execute('SELECT * FROM plays ORDER BY started_at DESC LIMIT 20')
        elif args.command == 'events':
            rows = conn.execute('SELECT * FROM events ORDER BY at DESC,event_id DESC LIMIT 20')
        elif args.command == 'stats':
            fields = ['SUM(play_count) AS plays', 'SUM(listened_ms) AS listened_ms']
            columns = {r[1] for r in conn.execute('PRAGMA table_info(daily_stats)')}
            fields.extend(f'SUM({name}) AS {name}' for name in ('open_ms', 'foreground_ms', 'launches') if name in columns)
            rows = conn.execute('SELECT '+','.join(fields)+' FROM daily_stats')
        else:
            if conn.execute("SELECT 1 FROM meta WHERE key='detail_pruned_before'").fetchone():
                print('Cannot verify lifetime totals: detailed history has been pruned.')
                return 2
            for table, key in (('item_stats', 'item_id'), ('daily_stats', 'local_day')):
                actual = {r[0]: tuple(r[1:]) for r in conn.execute(f'SELECT {key},play_count,complete_count,skip_count,listened_ms FROM {table}') if any(r[1:])}
                expected = {r[0]: tuple(r[1:]) for r in conn.execute(f'SELECT {key},SUM(counted),SUM(completed),SUM(skipped),SUM(listened_ms) FROM plays WHERE finalized=1 GROUP BY {key}')}
                if actual != expected:
                    print(f'{table}: aggregates differ from plays')
                    return 1
            if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='usage_intervals'").fetchone():
                actual = {r[0]: tuple(r[1:]) for r in conn.execute('SELECT local_day,open_ms,foreground_ms,launches FROM daily_stats') if any(r[1:])}
                expected = {r[0]: tuple(r[1:]) for r in conn.execute('SELECT local_day,SUM(open_ms),SUM(foreground_ms),SUM(launches) FROM usage_intervals GROUP BY local_day') if any(r[1:])}
                if actual != expected:
                    print('Usage aggregates differ from retained intervals')
                    return 1
            print('History aggregates match finalized plays and retained usage.')
            return 0
        for row in rows:
            print(json.dumps(dict(row), ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
