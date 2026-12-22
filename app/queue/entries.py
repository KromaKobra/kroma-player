"""The persistable queue contract. No queries, labels, paths, or transient uids."""
COLLECTIONS = frozenset(('album', 'artist', 'playlist'))
AUTOPLAY = 'autoplay'  # nobody picked it: the app did, to follow a collection
SURFACES = frozenset(('search', 'library', 'queue', 'history', 'home', 'statistics', AUTOPLAY))
#: The parts of Home that can start something, as an entry's ``surface``.
HOME_WIDGETS = frozenset((
    'jump_back_in', 'recently_played', 'on_rotation', 'recently_added', 'rediscover', 'overlooked',
    'more_from_artists', 'from_playlists', 'albums_on_rotation', 'weekly_recap', 'continue_listening',
    'last_7_days', 'top_artists', 'library_explored', 'when_you_listen', 'album_today', 'picks', 'favorites'))


def saved_entry(value):
    if not isinstance(value, dict):
        value = {'id': value}
    try:
        identifier = value['id']
        if (isinstance(identifier, bool) or isinstance(identifier, float) and not identifier.is_integer()
                or not 0 <= int(identifier) <= 2**63-1):
            return None
        result = {'id': int(identifier)}
    except (KeyError, TypeError, ValueError, OverflowError):
        return None
    kind = value.get('sourceType')
    if not isinstance(kind, str):
        kind = ''
    if kind in COLLECTIONS:
        try:
            source_id = int(value.get('sourceId', -1))
            if not isinstance(value.get('sourceId'), bool) and 0 <= source_id <= 2**63-1:
                result.update(sourceType=kind, sourceId=source_id)
        except (ValueError, TypeError, OverflowError):
            pass
    elif kind in SURFACES:
        result['sourceType'] = kind
    surface = value.get('surface')
    if isinstance(surface, str) and surface in HOME_WIDGETS:
        result['surface'] = surface
    via = value.get('via', 'context')
    result['via'] = via if via in ('direct', 'queued', 'context') else 'context'
    return result


def shared_source(entries):
    """The one place *entries* all came from, as ``(type, id)``.

    The id is -1 for a place without one, such as the Songs page. The type is
    ``"mixed"`` when they came from different places, and empty when none says.
    """
    places = {(entry.get('sourceType'), entry.get('sourceId')) for entry in entries}
    if len(places) != 1:
        return ('mixed' if places else '', -1)
    entry = saved_entry(dict(zip(('sourceType', 'sourceId'), places.pop()), id=0))
    return entry.get('sourceType', ''), entry.get('sourceId', -1)


def saved_entries(values, limit):
    if not isinstance(values, list) or limit <= 0:
        return []
    result = []
    for value in values:
        entry = saved_entry(value)
        if entry is not None:
            result.append(entry)
            if len(result) == limit:
                break
    return result
