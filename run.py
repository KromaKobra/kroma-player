#!/usr/bin/env python3
"""Run the Kroma Player application."""

import sys

from app.gui.loading_window import open_loading_window

if __name__ == "__main__":
    loading = open_loading_window(sys.argv)
    # Only now: importing the application is a good part of what the window is there for.
    from app.main import main

    sys.exit(main(loading))
