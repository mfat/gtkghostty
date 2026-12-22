# SPDX-License-Identifier: LGPL-2.1-or-later
"""An installed package works: for the package tests."""
import gi

gi.require_version("GtkGhostty", "1")
from gi.repository import GtkGhostty  # noqa: E402

terminal = GtkGhostty.Terminal()
terminal.feed_data(b"works")
assert terminal.get_text() == "works"
print(f"gtkghostty {GtkGhostty.get_major_version()}.{GtkGhostty.get_minor_version()} works from Python")
