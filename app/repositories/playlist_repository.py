"""Playlist repository - data access for playlists and their ordered tracks.

Extends BaseRepository with playlist-specific queries. Like TrackRepository, this
encapsulates the joins against the ordered join table (playlist_tracks) so callers
never have to think about positions or aggregates.

Responsibilities:
- Create / rename / delete playlists.
- Add / remove tracks to / from a playlist (at the end or at a row, de-duped).
- Rearrange one: `set_order` rewrites the whole ordering.
- Fetch a playlist's tracks in order, with artists/genres eager-loaded.
- Produce lightweight summaries (track count, total duration, cover) for the grid.

Design:
- Inherits generic CRUD from BaseRepository[Playlist].
- Track membership is stored as PlaylistTrack rows; this repo owns the position
  bookkeeping (new tracks go to max(position)+1, removals leave gaps, and
  `set_order` renumbers the block densely).
"""
from typing import List, Optional

from sqlalchemy import func, select, union_all
from sqlalchemy.orm import Session, joinedload

from app.models.track import Album, Artist, Track
from app.models.playlist import Playlist, PlaylistTrack, _now_us
from app.repositories.base_repository import BaseRepository


class PlaylistRepository(BaseRepository[Playlist]):
    """Repository for playlist-specific data access."""

    def __init__(self, session: Session):
        super().__init__(session, Playlist)

    def _next_modified_at(self) -> int:
        """Keep edits ordered even if the clock repeats or moves backwards."""
        latest = self.session.query(func.max(Playlist.updated_at)).scalar() or 0
        return max(_now_us(), latest + 1)

    def _touch(self, playlist_id: int) -> None:
        playlist = self.get_by_id(playlist_id)
        if playlist is not None:
            playlist.updated_at = self._next_modified_at()

    def touch_for_track_removal(self, track_id: int) -> None:
        """Mark playlists before a library deletion cascades their entries away.

        The caller commits this together with the track deletion.
        """
        playlists = (
            self.session.query(Playlist)
            .join(PlaylistTrack, PlaylistTrack.playlist_id == Playlist.id)
            .filter(PlaylistTrack.track_id == track_id)
            .all()
        )
        if playlists:
            modified_at = self._next_modified_at()
            for playlist in playlists:
                playlist.updated_at = modified_at

    # ------------------------------------------------------------------
    # Playlist CRUD
    # ------------------------------------------------------------------

    def create_playlist(self, name: str, description: str = "") -> Playlist:
        """Create a new (empty) playlist and return it with its generated id."""
        playlist = Playlist(name=name.strip() or "Untitled Playlist",
                            description=(description or "").strip() or None,
                            updated_at=self._next_modified_at())
        self.session.add(playlist)
        self.session.commit()
        return playlist

    def rename_playlist(self, playlist_id: int, name: str) -> Optional[Playlist]:
        """Rename a playlist (and bump updated_at). Returns None if not found."""
        playlist = self.get_by_id(playlist_id)
        if playlist is None:
            return None
        new_name = name.strip() or playlist.name
        if new_name == playlist.name:
            return playlist
        playlist.name = new_name  # type: ignore[assignment]
        self._touch(playlist_id)
        self.session.commit()
        return playlist

    def delete_playlist(self, playlist_id: int) -> bool:
        """Delete a playlist. Its PlaylistTrack rows cascade away at the DB level."""
        playlist = self.get_by_id(playlist_id)
        if playlist is None:
            return False
        self.session.delete(playlist)
        self.session.commit()
        return True

    # ------------------------------------------------------------------
    # Membership
    # ------------------------------------------------------------------

    def add_track(self, playlist_id: int, track_id: int) -> bool:
        """Append a track to the end of a playlist. False if it is in there already."""
        return bool(self.insert_tracks(playlist_id, [track_id]))

    def insert_tracks(self, playlist_id: int, track_ids: List[int],
                      at: Optional[int] = None) -> List[int]:
        """Add tracks as one block at row *at*, or at the end, in one transaction.

        One that is in the playlist already stays where it is, and one that has
        left the library is skipped. Returns the ids that were added, in order.
        """
        entries = (
            self.session.query(PlaylistTrack.track_id, PlaylistTrack.position)
            .filter_by(playlist_id=playlist_id)
            .order_by(PlaylistTrack.position)
            .all()
        )
        there = {entry.track_id for entry in entries}
        new = [i for i in dict.fromkeys(int(t) for t in track_ids) if i not in there]
        known = set()
        for start in range(0, len(new), 500):       # SQLite takes only so many at once
            known.update(self.session.scalars(
                select(Track.id).where(Track.id.in_(new[start:start + 500]))))
        new = [i for i in new if i in known]
        if not new:
            return []

        if at is None or at >= len(entries):
            position = entries[-1].position + 1 if entries else 0
        else:
            position = entries[max(0, at)].position
            self.session.query(PlaylistTrack).filter(
                PlaylistTrack.playlist_id == playlist_id, PlaylistTrack.position >= position,
            ).update({PlaylistTrack.position: PlaylistTrack.position + len(new)})
        self.session.add_all(
            PlaylistTrack(playlist_id=playlist_id, track_id=track_id, position=position + offset)
            for offset, track_id in enumerate(new)
        )
        self._touch(playlist_id)
        self.session.commit()
        return new

    def remove_track(self, playlist_id: int, track_id: int) -> bool:
        """Remove a track from a playlist. Returns False if it wasn't present."""
        entry = (
            self.session.query(PlaylistTrack)
            .filter_by(playlist_id=playlist_id, track_id=track_id)
            .first()
        )
        if entry is None:
            return False
        self.session.delete(entry)
        self._touch(playlist_id)
        self.session.commit()
        return True

    def remove_tracks(self, playlist_id: int, track_ids: List[int]) -> List[int]:
        """Remove several tracks in one transaction. Returns the ids actually removed.

        One commit rather than one per track. Removing a dozen rows through
        ``remove_track`` is a dozen transactions, and — because the service emits
        an event per removal and the open playlist answers those — a dozen model
        rebuilds on the way past.

        Survivors are left where they are. Positions are only ever read through
        ``ORDER BY``, so the gaps this leaves cost nothing; ``set_order`` closes
        them the next time the list is arranged by hand.
        """
        wanted = {int(t) for t in track_ids}
        if not wanted:
            return []
        entries = (
            self.session.query(PlaylistTrack)
            .filter(
                PlaylistTrack.playlist_id == playlist_id,
                PlaylistTrack.track_id.in_(wanted),
            )
            .all()
        )
        if not entries:
            return []
        removed = [entry.track_id for entry in entries]
        for entry in entries:
            self.session.delete(entry)
        self._touch(playlist_id)
        self.session.commit()
        return removed

    def set_order(self, playlist_id: int, track_ids: List[int]) -> bool:
        """Rewrite a playlist's ordering to the given one. Returns True if it changed.

        Renumbers to a dense ``0..N-1`` rather than patching the rows that moved.
        Positions are handed out as ``max+1`` on append and never renumbered on
        removal, so a playlist that has been edited for a while has gaps in it —
        arithmetic that assumed dense input would quietly reorder the wrong rows.
        Rewriting the block outright is also what makes this idempotent.

        Ids that are not in the playlist are ignored, and entries the caller did
        not name keep their relative order *after* the ones it did. Neither
        should happen from the GUI, which always sends the whole list; both are
        cheap insurance against a caller working from a stale copy, and the
        alternative is a playlist with two rows claiming one position.
        """
        entries = (
            self.session.query(PlaylistTrack)
            .filter(PlaylistTrack.playlist_id == playlist_id)
            .order_by(PlaylistTrack.position.asc())
            .all()
        )
        if not entries:
            return False

        by_track = {entry.track_id: entry for entry in entries}
        ordered = []
        seen = set()
        for track_id in track_ids:
            entry = by_track.get(int(track_id))
            if entry is not None and entry.track_id not in seen:
                seen.add(entry.track_id)
                ordered.append(entry)
        ordered.extend(e for e in entries if e.track_id not in seen)

        changed = False
        for position, entry in enumerate(ordered):
            if entry.position != position:
                entry.position = position
                changed = True
        if changed:
            self._touch(playlist_id)
            self.session.commit()
        return changed

    # ------------------------------------------------------------------
    # Reads
    # ------------------------------------------------------------------

    def get_tracks(self, playlist_id: int) -> List[Track]:
        """Return a playlist's tracks in order, with artists/genres eager-loaded.

        Mirrors TrackRepository.get_by_ids() eager-loading so the track-list
        ViewModel can build display entries without N+1 queries.
        """
        return (
            self.session.query(Track)
            .join(PlaylistTrack, PlaylistTrack.track_id == Track.id)
            .filter(PlaylistTrack.playlist_id == playlist_id)
            .order_by(PlaylistTrack.position.asc())
            .options(joinedload(Track.artists), joinedload(Track.genres))
            .all()
        )

    def get_track_ids(self, playlist_id: int) -> List[int]:
        """Return just the ordered track ids of a playlist (for play-all)."""
        rows = (
            self.session.query(PlaylistTrack.track_id)
            .filter(PlaylistTrack.playlist_id == playlist_id)
            .order_by(PlaylistTrack.position.asc())
            .all()
        )
        return [r[0] for r in rows]

    def get_summaries(self, playlist_ids: Optional[List[int]] = None) -> List[dict]:
        """Return one summary dict per playlist for the playlist grid.

        Aggregates and the leading four cover hashes are batched across playlists,
        so loading the grid uses three queries regardless of playlist count.
        Encoding derived artwork belongs to the service, never this repository.
        ``playlist_ids`` restricts every query to a subset (e.g. sidebar pins).

        Returns:
            List of dicts ordered newest-first:
                {id, name, description, cover_hash, track_count, total_duration,
                 created_at, updated_at}
        """
        query = self.session.query(Playlist)
        if playlist_ids is not None:
            if not playlist_ids:
                return []
            query = query.filter(Playlist.id.in_(playlist_ids))
        playlists = (
            query
            .order_by(Playlist.created_at.desc(), Playlist.id.desc())
            .all()
        )

        aggregate_query = (
            self.session.query(
                PlaylistTrack.playlist_id,
                func.count(PlaylistTrack.id),
                func.coalesce(func.sum(Track.duration_seconds), 0),
            )
            .select_from(PlaylistTrack)
            .join(Track, Track.id == PlaylistTrack.track_id)
        )
        if playlist_ids is not None:
            aggregate_query = aggregate_query.filter(PlaylistTrack.playlist_id.in_(playlist_ids))
        aggregates = {
            row[0]: (row[1], row[2])
            for row in aggregate_query.group_by(PlaylistTrack.playlist_id).all()
        }
        ranked_query = select(
            PlaylistTrack.playlist_id, Track.cover_hash,
            func.row_number().over(
                partition_by=PlaylistTrack.playlist_id,
                order_by=(PlaylistTrack.position, PlaylistTrack.id),
            ).label("rank"),
        ).join(Track, Track.id == PlaylistTrack.track_id)
        if playlist_ids is not None:
            ranked_query = ranked_query.where(PlaylistTrack.playlist_id.in_(playlist_ids))
        ranked = ranked_query.subquery()
        leading: dict[int, list] = {}
        for playlist_id, cover_hash in self.session.execute(
            select(ranked.c.playlist_id, ranked.c.cover_hash)
            .where(ranked.c.rank <= 4)
            .order_by(ranked.c.playlist_id, ranked.c.rank)
        ):
            leading.setdefault(playlist_id, []).append(cover_hash)

        summaries: List[dict] = []
        for pl in playlists:
            count, duration = aggregates.get(pl.id, (0, 0))
            sources = leading.get(pl.id, [])
            summaries.append({
                "id": pl.id,
                "name": pl.name,
                "description": pl.description or "",
                "cover_hash": pl.cover_hash or (sources[0] if sources else None),
                "custom_cover_hash": pl.cover_hash,
                "cover_sources": sources,
                "track_count": int(count or 0),
                "total_duration": int(duration or 0),
                "created_at": pl.created_at,
                "updated_at": pl.updated_at,
            })
        return summaries

    def get_cover_hash(self, playlist_id: int) -> Optional[str]:
        """Return one playlist's resolved cover hash, as its summary would.

        For the open playlist's header, which would otherwise have to build
        every playlist's summary to read one cover.
        """
        playlist = self.get_by_id(playlist_id)
        return self._resolve_cover_hash(playlist) if playlist else None

    def _resolve_cover_hash(self, playlist: Playlist) -> Optional[str]:
        """The playlist's own cover if set, otherwise its first track's artwork."""
        if playlist.cover_hash:
            return playlist.cover_hash
        sources = self.get_cover_sources(playlist.id)
        return sources[0] if sources else None

    def get_cover_sources(self, playlist_id: int) -> list[str | None]:
        """Read at most four hashes using the playlist's ordering index.

        Missing artwork is retained: the first four tracks, rather than the first
        four tracks with artwork, determine the collage and the single-cover rule.
        """
        return [row[0] for row in (
            self.session.query(Track.cover_hash)
            .join(PlaylistTrack, PlaylistTrack.track_id == Track.id)
            .filter(PlaylistTrack.playlist_id == playlist_id)
            .order_by(PlaylistTrack.position, PlaylistTrack.id)
            .limit(4)
            .all()
        )]

    def cover_is_referenced(self, cover_hash: str) -> bool:
        """Check all durable artwork owners before retiring a generated cover."""
        owners = union_all(
            select(Track.id).where(Track.cover_hash == cover_hash),
            select(Album.id).where(Album.cover_hash == cover_hash),
            select(Artist.id).where(Artist.image_hash == cover_hash),
            select(Playlist.id).where(Playlist.cover_hash == cover_hash),
        ).subquery()
        return self.session.execute(select(owners).limit(1)).first() is not None
