"""Freeze library references on the caller's thread, before queueing an event."""
import logging


def track_reference(service, track_id):
    try:
        track = service.get_track_by_id(track_id)
        if track is not None:
            return dict(kind='track', library_id=int(track_id), title=track.title or '',
                        subtitle=track.artist or '', duration_s=track.duration_seconds or 0)
    except Exception:
        logging.getLogger(__name__).warning('Activity reference unavailable', exc_info=True)
    return None
