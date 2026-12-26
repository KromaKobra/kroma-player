"""The small window that is there while Kroma starts.

``run.py`` opens it before it imports the application, which is a good part of the
wait. It is drawn with QPainter, since loading QML is most of the rest. ``app/main.py``
says how far the launch is, and lets go of it once the interface is on the screen.

A step is drawn at once and by itself. Nothing processes events while Kroma starts, and
nothing should: the services put work off until there is an interface to hear about it.
So the bar stands still during a step, the longest of which is loading the interface.
"""
from __future__ import annotations

import logging
import time

from PySide6.QtCore import (
    QAbstractEventDispatcher,
    QCoreApplication,
    QEvent,
    QRect,
    QRectF,
    Qt,
    QTimer,
    Slot,
)
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontDatabase,
    QGuiApplication,
    QLinearGradient,
    QPainter,
    QRasterWindow,
)

from app.application import DISPLAY_NAME, create_application
from app.gui.nocturne import gui_root
from app.smoke import smoke_args

logger = logging.getLogger(__name__)

WIDTH, HEIGHT, MARGIN = 420, 132, 24
ICON_SIZE = 40

# Nocturne's own, in its dark mode and first accent. What the user chose is in the vault.
BACKGROUND, BORDER, TRACK = "#0F1118", "#1E2331", "#1E2331"
TITLE, TEXT = "#EDEFF5", "#9BA3B7"
BAR_FROM, BAR_TO = "#7C6CFF", "#22D3EE"
FONT_FILES = ("Barlow-Regular.ttf", "Barlow-Bold.ttf")

#: How long the desktop gets to put the window up, before the launch goes on without it.
SHOW_SECONDS = 0.5
#: How long the interface gets to draw. Minimised, it may not for a long time.
GIVE_UP_MS = 5000


class LoadingWindow(QRasterWindow):
    """Kroma's name, a bar and what it is doing. Hidden until the first :meth:`step`."""

    def __init__(self) -> None:
        super().__init__()
        self.progress = 0.0
        self.text = ""
        self.bar = QRectF(MARGIN, 76, WIDTH - 2 * MARGIN, 6)
        self._painted = False
        self._closed = False
        self._waiting_for = None
        self.setTitle(DISPLAY_NAME)
        self.setFlags(Qt.WindowType.SplashScreen | Qt.WindowType.FramelessWindowHint)
        self.resize(WIDTH, HEIGHT)
        self.setMinimumSize(self.size())
        self.setMaximumSize(self.size())
        # These stay registered. Taking a font away makes Qt lay out all text again, and
        # by then the interface is showing. It has the same files in its theme.
        for name in FONT_FILES:
            path = gui_root() / "Nocturne" / "fonts" / name
            if QFontDatabase.addApplicationFont(str(path)) < 0:
                logger.warning("Could not load %s; the loading window uses the system font", path)

    def step(self, progress: float, text: str) -> None:
        """Say what happens next, and that *progress* of the launch, from 0 to 1, is done."""
        self.progress = progress
        self.text = text
        if self.isVisible():
            self._draw_now()
        elif not self._closed:
            self._show_now()

    def finish(self, window) -> None:
        """Go once *window*, a ``QQuickWindow``, has drawn, so there is always one of the two."""
        if not self.isVisible():
            return
        self.progress = 1.0
        self._draw_now()
        self._waiting_for = window
        # Said on the render thread.
        window.frameSwapped.connect(self._go, Qt.ConnectionType.QueuedConnection)
        # On Windows the first frame may have come and gone while the window loaded.
        window.update()
        QTimer.singleShot(GIVE_UP_MS, self, self._go)

    @Slot()
    def _go(self) -> None:
        window, self._waiting_for = self._waiting_for, None
        if window is not None:
            window.frameSwapped.disconnect(self._go)
            # Not close(), which Qt could take for the last window closing, and quit.
            self.hide()

    def closeEvent(self, event) -> None:
        """The user closed it, and Kroma goes on starting without it."""
        self._closed = True
        super().closeEvent(event)

    def _show_now(self) -> None:
        """Show it and wait until it is drawn. The desktop has to answer first."""
        screen = self.screen().availableGeometry()
        self.setPosition(screen.center() - QRect(0, 0, WIDTH, HEIGHT).center())
        self._painted = False
        self.show()
        deadline = time.monotonic() + SHOW_SECONDS
        while not self._painted and time.monotonic() < deadline:
            QCoreApplication.processEvents()
            time.sleep(0.001)
        # Sends off what was drawn.
        QCoreApplication.processEvents()

    def _draw_now(self) -> None:
        """Draw it without processing events, which would also run what the services put off."""
        self.update()
        QCoreApplication.sendEvent(self, QEvent(QEvent.Type.UpdateRequest))
        # Wayland and X11 collect what is drawn, and send it when the event loop is about to
        # wait. It is not running yet. Without this the bar never moves on Wayland.
        QAbstractEventDispatcher.instance().aboutToBlock.emit()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        everything = QRect(0, 0, self.width(), self.height())
        painter.fillRect(everything, QColor(BORDER))
        painter.fillRect(everything.adjusted(1, 1, -1, -1), QColor(BACKGROUND))

        QGuiApplication.windowIcon().paint(painter, QRect(MARGIN, 20, ICON_SIZE, ICON_SIZE))
        font = QFont("Barlow")
        font.setPixelSize(20)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor(TITLE))
        beside = MARGIN + ICON_SIZE + 14
        painter.drawText(QRect(beside, 20, WIDTH - MARGIN - beside, ICON_SIZE),
                         Qt.AlignmentFlag.AlignVCenter, DISPLAY_NAME)

        font.setPixelSize(13)
        font.setBold(False)
        painter.setFont(font)
        painter.setPen(QColor(TEXT))
        painter.drawText(QRect(MARGIN, 90, WIDTH - 2 * MARGIN, 22), Qt.AlignmentFlag.AlignVCenter, self.text)

        painter.setPen(Qt.PenStyle.NoPen)
        radius = self.bar.height() / 2
        painter.setBrush(QColor(TRACK))
        painter.drawRoundedRect(self.bar, radius, radius)
        colors = QLinearGradient(self.bar.topLeft(), self.bar.topRight())
        colors.setColorAt(0, QColor(BAR_FROM))
        colors.setColorAt(1, QColor(BAR_TO))
        done = QRectF(self.bar)
        done.setWidth(max(self.bar.height(), self.bar.width() * self.progress))
        painter.setBrush(colors)
        painter.drawRoundedRect(done, radius, radius)
        painter.end()
        self._painted = True


def open_loading_window(argv: list[str]) -> LoadingWindow | None:
    """Make the application and show its loading window. A smoke test gets neither."""
    if smoke_args(argv) is not None:
        return None
    create_application(argv)
    window = LoadingWindow()
    window.step(0.05, "Loading Kroma Player…")
    return window
