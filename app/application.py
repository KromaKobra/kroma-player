"""The ``QGuiApplication``, and the names the desktop knows Kroma by.

Apart from ``app/main.py`` because the loading window needs it before that is
imported. Keep the imports here as few as they are: they are what a user waits
for with nothing on the screen.
"""
from __future__ import annotations

import os
import sys

from PySide6.QtGui import QGuiApplication, QIcon

from app.gui.nocturne import application_root
from app.versions import APP_VERSION

DISPLAY_NAME = "Kroma Player"

# Basename of the installed XDG desktop entry (see packaging/kroma-player.desktop).
# Also the Wayland app_id, and what MPRIS advertises as DesktopEntry, so the
# three have to agree — the shell matches them up to find the app's icon.
DESKTOP_FILE_NAME = "kroma-player"


def _announce_audio_identity() -> None:
    """Tell the audio server who we are, before we ever connect to it.

    Without this the stream is labelled from whatever the PulseAudio/PipeWire
    client library can infer, which for a Python app is the interpreter — the
    mixer, the per-app volume list and the volume OSD all show "python3" with a
    generic icon. Naming it here is the difference between an anonymous stream
    and an application the desktop recognises.

    ``PULSE_PROP_OVERRIDE`` rather than ``PULSE_PROP``, and the distinction is
    the whole point: the former wins over what the client sets, the latter only
    supplies defaults the client may replace. Qt Multimedia sets
    ``application.name`` itself, from ``QCoreApplication::applicationName()`` —
    which is ``"kord"`` here and must stay that way, because the config
    directory is derived from it. With plain ``PULSE_PROP`` the stream comes out
    labelled "kord"; with the override it comes out labelled "Kroma Player".

    Must run before the first ``QGuiApplication``: the client proplist is read
    once, when the connection is opened, and Qt Multimedia opens it lazily off
    the back of the application object. Setting it later has no effect.

    An existing value is left alone so a user or a wrapper script can override
    this, and it is skipped off Linux where the variable means nothing.
    """
    if not sys.platform.startswith("linux"):
        return
    if os.environ.get("PULSE_PROP_OVERRIDE"):
        return
    os.environ["PULSE_PROP_OVERRIDE"] = (
        f"application.name='{DISPLAY_NAME}' "
        f"application.icon_name='{DESKTOP_FILE_NAME}' "
        f"media.role='music'"
    )


def create_application(argv: list[str]) -> QGuiApplication:
    """Make the application object, with its names set before it has a window."""
    # Before the application object exists — see the docstring.
    _announce_audio_identity()

    app = QGuiApplication(argv)
    app.setOrganizationName("kroma")
    # Do not change this to the display name. kord_dir() in
    # app/config/kord_config.py derives the config directory from
    # applicationName(), so renaming it moves ~/.config/kord and orphans the
    # stored vault path — the user would be sent back through vault setup with
    # an apparently empty library. The human-readable name belongs in the
    # desktop entry and PULSE_PROP, both of which are set independently.
    app.setApplicationName("kord")
    app.setApplicationVersion(APP_VERSION)
    # Ties the window to packaging/kroma-player.desktop: sets the Wayland app_id
    # (matched by StartupWMClass) and lets Qt resolve the themed icon.
    app.setDesktopFileName(DESKTOP_FILE_NAME)
    app.setWindowIcon(QIcon(str(application_root() / "assets" / "icon.png")))
    return app
