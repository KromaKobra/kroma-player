"""What the listener says about songs: the favorites, and the ones to suggest less."""
import logging

from PySide6.QtCore import QObject, Property, Signal, Slot
from sqlalchemy.exc import SQLAlchemyError

from app.models.track_feedback import FAVORITE

logger = logging.getLogger(__name__)


class FeedbackViewModel(QObject):
    """The heart of the current song, and the answers for the songs of a menu.

    All opinions are held here, so that neither paints nor menus read the library.
    """
    current_changed = Signal()
    opinions_changed = Signal()
    error = Signal(str)
    _changed = Signal(object, str)

    def __init__(self, tracks, player, event_bus, parent=None):
        super().__init__(parent)
        self._tracks, self._player = tracks, player
        self._opinions, self._revision = dict(tracks.opinions()), 0
        player.current_track_changed.connect(self.current_changed)
        self._changed.connect(self._on_changed)
        event_bus.subscribe('track.opinion_changed', self._changed.emit)
        event_bus.subscribe('track.deleted', lambda identifier: self._changed.emit([identifier], ''))

    @Slot(object, str)
    def _on_changed(self, ids, opinion):
        for identifier in ids:
            self._opinions.pop(int(identifier), None)
            if opinion:
                self._opinions[int(identifier)] = opinion
        self._revision += 1
        self.opinions_changed.emit()
        self.current_changed.emit()

    @Property(bool, notify=current_changed)
    def currentFavorite(self):  # noqa: N802
        return self._opinions.get(self._player.current_track_id) == FAVORITE

    @Property(int, notify=opinions_changed)
    def revision(self):
        """Changes with every opinion. A binding that calls `opinionOf()` reads this too."""
        return self._revision

    @Slot()
    def toggleCurrentFavorite(self):  # noqa: N802
        self.setOpinion([self._player.current_track_id], '' if self.currentFavorite else FAVORITE)

    @Slot('QVariantList', result=str)
    def opinionOf(self, ids):  # noqa: N802
        """``favorite`` or ``less`` if that is so for all of these songs, and otherwise empty."""
        said = {self._opinions.get(int(i), '') for i in ids}
        return said.pop() if len(said) == 1 else ''

    @Slot('QVariantList', str)
    def setOpinion(self, ids, opinion):  # noqa: N802
        """An empty one takes back what was said."""
        try:
            self._tracks.set_opinion([int(i) for i in ids], opinion)
        except SQLAlchemyError:
            logger.exception('Could not keep an opinion')
            self.error.emit('That could not be saved. Try again in a moment.')


__all__ = ['FeedbackViewModel']
