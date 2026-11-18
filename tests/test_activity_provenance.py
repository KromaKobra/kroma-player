"""Only the stable queue contract survives a restart, with legacy-id fallback."""
from app.queue.entries import saved_entries
from test_activity_playback import rig, rows  # noqa: F401


def test_entry_contract_strips_queries_filters_and_transient_values():
    entries = saved_entries([
        dict(id=1, uid=77, sourceType='search', sourceId=123, via='direct', query='private', filters=['private']),
        dict(id=2, sourceType='playlist', sourceId=7, via='queued', title='not persisted'),
        dict(id=1, sourceType=['malformed'], sourceId='bad', via='invalid'),
        None, 'bad', -1, True, 2**64, 1.25,
    ], 20)
    assert entries == [dict(id=1, sourceType='search', via='direct'),
                       dict(id=2, sourceType='playlist', sourceId=7, via='queued'), dict(id=1, via='context')]
    assert saved_entries([1, 1, 2], 2) == [dict(id=1, via='context'), dict(id=1, via='context')]
    assert saved_entries([1], 0) == []


def test_search_play_has_context_kind_without_query_or_collection_id(rig):
    rig.player.playEntries([dict(id=1, sourceType='search')])
    rig.hear(40)
    rig.player.stop_player()
    result = rows(rig)
    assert result[0]['context_kind'] == 'search'
    assert result[0]['context_id'] is None


def test_queue_session_provenance_survives_restart(qt_app, tmp_path):
    from app.bootstrap import create_service_registry, persist_app_state
    from app.utils.library_paths import set_library_root
    from conftest import make_track
    vault = tmp_path/'vault'
    (vault/'.data').mkdir(parents=True, exist_ok=True)
    set_library_root(vault)
    reg = create_service_registry()
    session = reg.get_service('db_session')
    track = make_track(session, title='Session track', duration_seconds=180)
    session.add(track)
    session.commit()
    entries = [dict(id=int(track.id), sourceType='search', via='direct'),
               dict(id=int(track.id), sourceType='playlist', sourceId=42, via='queued')]
    queue = reg.get_service('queue_manager')
    queue.set_queue(entries)
    queue.set_history(entries[::-1])
    persist_app_state(reg)
    restored = create_service_registry()
    try:
        restored_queue = restored.get_service('queue_manager')
        assert saved_entries(restored_queue.queue_entries(), 10) == entries
        assert saved_entries(restored_queue.history_entries(), 10) == entries[::-1]
    finally:
        persist_app_state(restored)


def test_older_build_queue_change_wins_over_stale_rich_entries(qt_app, tmp_path):
    import json
    from app.bootstrap import create_service_registry, persist_app_state
    from app.utils.library_paths import set_library_root
    from conftest import make_track
    vault = tmp_path/'vault'
    (vault/'.data').mkdir(parents=True, exist_ok=True)
    set_library_root(vault)
    reg = create_service_registry()
    session = reg.get_service('db_session')
    tracks = [make_track(session, title=f'Track {n}', duration_seconds=180) for n in range(2)]
    session.add_all(tracks)
    session.commit()
    ids = [int(t.id) for t in tracks]
    reg.get_service('queue_manager').set_queue([dict(id=ids[0], sourceType='search', via='direct')])
    persist_app_state(reg)
    path = vault/'.data'/'session.json'
    document = json.loads(path.read_text())
    document['app']['queue_track_ids'] = [ids[1]]
    path.write_text(json.dumps(document))
    restored = create_service_registry()
    try:
        assert saved_entries(restored.get_service('queue_manager').queue_entries(), 10) == [dict(id=ids[1], via='context')]
    finally:
        persist_app_state(restored)
