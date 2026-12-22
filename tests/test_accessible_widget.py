# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright 2026 mFat <newmfat@gmail.com> and the gtkghostty contributors
"""The widget's GtkAccessibleText: what screen readers read.

GTK has no public functions that call the interface, so this calls its
function pointers. test_accessible.c covers what is reported as changed."""

from __future__ import annotations

import ctypes
import ctypes.util
import sys

import gi
import pytest

if not sys.platform.startswith("linux"):
    pytest.skip("loads GTK by its Linux name", allow_module_level=True)

gi.require_version("Gtk", "4.0")
gi.require_version("GtkGhostty", "1")
from gi.repository import GLib, Gtk, GtkGhostty  # noqa: E402

Gtk.init()
gtk = ctypes.CDLL("libgtk-4.so.1")
gtk.gtk_accessible_text_get_type.restype = ctypes.c_size_t
gobject = ctypes.CDLL("libgobject-2.0.so.0")
gobject.g_type_interface_peek.restype = ctypes.c_void_p
gobject.g_type_interface_peek.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
glib = ctypes.CDLL("libglib-2.0.so.0")
glib.g_bytes_get_data.restype = ctypes.c_void_p
glib.g_bytes_get_data.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_size_t)]
Uint = ctypes.c_uint
Pointer = ctypes.c_void_p


class Range(ctypes.Structure):
    _fields_ = [("start", ctypes.c_size_t), ("length", ctypes.c_size_t)]


class Reader:
    def __init__(self, terminal):
        self.address = hash(terminal)
        klass = ctypes.cast(self.address, ctypes.POINTER(Pointer))[0]
        iface = gobject.g_type_interface_peek(klass, gtk.gtk_accessible_text_get_type())
        # After the two words of GTypeInterface.
        self.table = ctypes.cast(iface, ctypes.POINTER(Pointer))

    def call(self, index, result, *arguments):
        types = [Pointer] + [type(a) for a in arguments]
        return ctypes.CFUNCTYPE(result, *types)(self.table[2 + index])(self.address, *arguments)

    def text(self, start=0, end=0xFFFFFFFF):
        size = ctypes.c_size_t()
        data = glib.g_bytes_get_data(self.call(0, Pointer, Uint(start), Uint(end)), ctypes.byref(size))
        return ctypes.string_at(data, size.value).decode()

    def caret(self):
        return self.call(2, Uint)

    def selection(self):
        count, ranges = ctypes.c_size_t(), ctypes.POINTER(Range)()
        if not self.call(3, ctypes.c_int, ctypes.pointer(count), ctypes.pointer(ranges)):
            return None
        assert count.value == 1
        return ranges[0].start, ranges[0].start + ranges[0].length


@pytest.fixture
def terminal():
    term = GtkGhostty.Terminal()
    window = Gtk.Window(child=term, default_width=500, default_height=200)
    window.present()
    wait(0.3)
    yield term
    window.destroy()


def wait(seconds=0.15):
    """Long enough for the text to be brought up to date."""
    deadline = GLib.get_monotonic_time() + int(seconds * 1e6)
    while GLib.get_monotonic_time() < deadline:
        GLib.MainContext.default().iteration(False)


def test_text_and_caret_follow_the_terminal(terminal):
    reader = Reader(terminal)
    terminal.feed_data(b"hello world\r\n$ ")
    wait()
    assert reader.text() == "hello world\n$ "
    assert reader.caret() == 14
    terminal.feed_data(b"ls\x1b[D")
    wait()
    assert reader.text() == "hello world\n$ ls" and reader.caret() == 15
    terminal.clear()
    wait()
    assert reader.text() == "" and reader.caret() == 0


def test_a_line_the_terminal_wrapped_is_whole(terminal):
    long = "word " * (terminal.get_columns() // 5 + 3)
    terminal.feed_data(long.encode() + b"\r\nnext")
    wait()
    assert Reader(terminal).text() == long.rstrip() + "\nnext"


def test_the_text_is_what_is_in_view(terminal):
    rows = terminal.get_rows()
    terminal.feed_data("\r\n".join(f"line {n}" for n in range(rows * 3)).encode())
    wait()
    reader = Reader(terminal)
    assert reader.text().splitlines() == [f"line {n}" for n in range(rows * 2, rows * 3)]
    assert reader.caret() == len(reader.text())
    terminal.scroll_lines(-rows)
    wait()
    assert reader.text().splitlines() == [f"line {n}" for n in range(rows, rows * 2)]


def test_the_selection_in_view(terminal):
    reader = Reader(terminal)
    terminal.feed_data(b"one two three")
    wait()
    assert reader.selection() is None
    terminal.search_set_pattern("two", False, True)
    assert terminal.search_find(False)
    start, end = reader.selection()
    assert reader.text(start, end) == "two"
    terminal.feed_data("\r\n".join(f"line {n}" for n in range(terminal.get_rows() * 2)).encode())
    terminal.select_all()  # more than is in view
    wait()
    assert reader.selection() == (0, len(reader.text()))
