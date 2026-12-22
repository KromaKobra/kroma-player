"""What the listener has said about a song: that it is a favorite, or to suggest it less.

Said, and not observed, so it belongs to the library and not to the listening history:
clearing that must not take it along.
"""
from sqlalchemy import CheckConstraint, Column, ForeignKey, Integer, String

from app.models.track import Base

FAVORITE, LESS = "favorite", "less"
OPINIONS = (FAVORITE, LESS)


class TrackFeedback(Base):
    __tablename__ = "track_feedback"

    # A song has one opinion or none. The database takes it along with the song, however
    # that is deleted, because the next one can get the same number.
    track_id = Column(Integer, ForeignKey("tracks.id", ondelete="CASCADE"), primary_key=True)
    opinion = Column(String(16), nullable=False)
    changed_at = Column(Integer, nullable=False)    # milliseconds, UTC

    __table_args__ = (
        CheckConstraint(f"opinion IN {OPINIONS}", name="ck_track_feedback_opinion"),
    )
