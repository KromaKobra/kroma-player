"""Background QObject worker for one query against one plugin track source.

Runs :meth:`~app.plugins.providers.TrackSourceProvider.rows` on a worker thread
— it is a round trip to a plugin process, and a plugin call refuses the main
thread — and delivers the rows back via signals. The view model does the
post-processing (uid assignment, the already-in-library check, etc.).

Every answer carries the *token* the request was made with. A request can be
overtaken — a new query submitted, the source switched, the page of results
asked for again — and an answer that arrives after that is for a question
nobody is asking any more. The token is how the view model tells: it keeps the
one it is waiting on and drops anything else.

Cancellable like every other worker that talks to a plugin: a request the user
has replaced with a newer one is told to stop, and the plugin is sent
``cancel`` for it rather than finishing work nobody will look at.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List

from PySide6.QtCore import QObject, Signal, Slot

logger = logging.getLogger(__name__)


class TrackSourceWorker(QObject):
    """Ask one track source for one page of one query, off the UI thread."""

    finished = Signal(str, int, list)   # source key, token, list[row dict]
    failed   = Signal(str, int, str)    # source key, token, message
    done     = Signal()

    def __init__(
        self, source: Any, query: str, token: int = 0,
        offset: int = 0, limit: int = 20,
    ) -> None:
        super().__init__()
        self._source = source
        self._query = query
        self._token = token
        self._offset = offset
        self._limit = limit
        self._stop = False

    def cancel(self) -> None:
        self._stop = True

    @Slot()
    def run(self) -> None:
        try:
            rows: List[Dict[str, Any]] = self._source.rows(
                self._query, offset=self._offset, limit=self._limit,
                should_stop=lambda: self._stop,
            )
            if self._stop:
                return
            self.finished.emit(self._source.key, self._token, rows)
        except Exception as exc:  # noqa: BLE001
            self.error_type = type(exc).__name__
            if not self._stop:
                logger.warning("Query on %s failed: %s", self._source.key, exc)
                self.failed.emit(self._source.key, self._token, str(exc))
        finally:
            self.done.emit()
