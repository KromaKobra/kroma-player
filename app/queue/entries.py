"""The persistable queue contract. No queries, labels, paths, or transient uids."""
COLLECTIONS = frozenset(('album', 'artist', 'playlist'))
SURFACES = frozenset(('search', 'library', 'queue', 'history', 'home'))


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
    via = value.get('via', 'context')
    result['via'] = via if via in ('direct', 'queued', 'context') else 'context'
    return result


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
