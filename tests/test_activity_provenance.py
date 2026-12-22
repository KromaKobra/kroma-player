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


def test_only_known_home_widgets_are_kept():
    entries = saved_entries([
        dict(id=1, sourceType='home', surface='overlooked', via='direct'),
        dict(id=2, sourceType='album', sourceId=7, surface='jump_back_in'),
        dict(id=3, sourceType='home', surface='from a newer version'),
        dict(id=4, sourceType='home', surface=['malformed']),
    ], 20)
    assert [e.get('surface') for e in entries] == ['overlooked', 'jump_back_in', None, None]


def test_a_play_names_the_home_widget_it_came_from(rig):
    p = rig.player
    p.playEntries([dict(id=1, sourceType='home', surface='overlooked')])
    rig.hear(5)
    p.playCollection([dict(id=i, sourceType='album', sourceId=7, surface='jump_back_in') for i in (2, 3)], 0, False)
    rig.hear(5)
    p.next()
    rig.hear(5)
    p.playCollection([dict(id=4, sourceType='album', sourceId=7)])
    rig.hear(5)
    p.playEntries([dict(id=0, sourceType='home', surface='not a widget')])
    rig.hear(5)
    assert [r['surface'] for r in rows(rig)] == ['overlooked', 'jump_back_in', 'jump_back_in', None, None]


def test_shuffle_is_recorded_for_songs_that_came_with_a_collection(rig):
    p = rig.player
    songs = [dict(id=i, sourceType='album', sourceId=7) for i in range(5)]
    p.playCollection(songs, 0, True)        # picked by hand, whatever the switch says
    rig.hear(5)
    p.next()
    rig.hear(5)
    p.playCollection(songs, -1, False)
    rig.hear(5)
    p.playEntries([dict(id=1, sourceType='search')])
    rig.hear(5)
    assert [(r['intent'], r['shuffled']) for r in rows(rig)] == [
        ('direct', None), ('context', 1), ('context', 0), ('direct', None)]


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
    entries = [dict(id=int(track.id), sourceType='home', surface='overlooked', via='direct'),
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
        player = restored.get_service('player_view_model')
        player.play()
        assert player.current_entry()['surface'] == 'overlooked'
    finally:
        persist_app_state(restored)


def test_shuffled_repeating_passes_survive_a_restart(qt_app, tmp_path):
    """Both switches on, two full passes, quit partway through the third."""
    from app.bootstrap import create_service_registry, persist_app_state
    from app.utils.library_paths import set_library_root
    from conftest import make_track
    vault = tmp_path/'vault'
    (vault/'.data').mkdir(parents=True, exist_ok=True)
    set_library_root(vault)
    reg = create_service_registry()
    session = reg.get_service('db_session')
    tracks = [make_track(session, title=f'Track {n}', duration_seconds=180) for n in range(6)]
    session.add_all(tracks)
    session.commit()
    ids = {int(t.id) for t in tracks}
    player, manager = reg.get_service('player_view_model'), reg.get_service('queue_manager')
    player.repeatMode = 'all'
    player.playCollection([dict(id=i, sourceType='album', sourceId=1) for i in sorted(ids)], -1, True)
    played = []
    for _ in range(14):
        played.append(player.current_track_id)
        player.next()
    assert set(played[:6]) == set(played[6:12]) == ids
    order = [e['id'] for e in manager.queue_entries()]
    history = [e['id'] for e in manager.history_entries()]
    player.stop_player()
    persist_app_state(reg)

    restored = create_service_registry()
    try:
        player, manager = restored.get_service('player_view_model'), restored.get_service('queue_manager')
        queue = restored.get_service('queue_view_model')
        assert (player.shuffle, player.repeatMode) == (True, 'all')
        assert [queue.trackIdAt(row) for row in range(queue.rowCount())] == order
        assert [e['id'] for e in manager.history_entries()] == history
        assert player.can_go_next and not player.has_current_track
        player.play()
        rest = []
        for _ in range(len(order)):
            rest.append(player.current_track_id)
            player.next()
        assert rest == order
        assert {*played[12:], *rest} == ids, 'the third pass ended with every song in it once'
        assert {e['id'] for e in manager.queue_entries()} == ids, 'and a fourth began'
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
