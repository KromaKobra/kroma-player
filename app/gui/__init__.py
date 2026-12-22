"""What Python does for the interface, which is itself QML under ``gui/``.

:mod:`~app.gui.nocturne` says where those files are and :mod:`~app.gui.quilt`
where the native Quilt modules are. The others reach what QML can't: the window's
native handle, the pointer, trackpad gestures and the wheel. ``app/main.py`` loads
the window.
"""
