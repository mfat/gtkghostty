# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright 2026 mFat <newmfat@gmail.com> and the gtkghostty contributors
"""What programs get for real keys, clicks and wheels (xdotool on an X server).

The cases follow Ghostty's own tests of its encoders (key_encode.zig,
mouse_encode.zig, SelectionGesture.zig). The encoders are libghostty-vt's and
tested there; these check that the widget tells them the right key, modifiers
and place. Skipped without an X display, xdotool or setxkbmap.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import time

import gi
import pytest

gi.require_version("Gtk", "4.0")
gi.require_version("GtkGhostty", "1")
from gi.repository import GLib, Gtk, GtkGhostty  # noqa: E402

pytestmark = pytest.mark.skipif(
    not os.environ.get("DISPLAY") or shutil.which("xdotool") is None or shutil.which("setxkbmap") is None
    or os.environ.get("GDK_BACKEND") != "x11",
    reason="needs X11, xdotool and setxkbmap",
)

TITLE = "gtkghostty-input-test"
# F4, by its keycode: the last key of every case, so nothing late is missed.
END_KEY, END = "70", rb"(\x1bOS|\x1b\[(1;\d+(:1)?)?S)(\x1b\[1;\d+:3S)?$"


def wait_for(done, seconds=10.0):
    """Runs the main loop until done() is true; whether it got there."""
    context = GLib.MainContext.default()
    deadline = time.monotonic() + seconds
    while not done():
        if time.monotonic() > deadline:
            return False
        if not context.iteration(False):
            time.sleep(0.002)
    return True


def xdo(*arguments):
    """xdotool, with the main loop running meanwhile; what it printed."""
    process = subprocess.Popen(["xdotool", *map(str, arguments)], stdout=subprocess.PIPE, text=True)
    assert wait_for(lambda: process.poll() is not None), f"xdotool {arguments} did not end"
    assert process.returncode == 0, f"xdotool {arguments}"
    return process.stdout.read()


class Screen:
    """A focused terminal of 40x10 cells and what it sent."""

    def __init__(self):
        self.term = GtkGhostty.Terminal()
        self.term.set_grid_size(40, 10)
        self.term.set_padding(7, 5)   # so that a forgotten padding shows
        self.window = Gtk.Window(title=TITLE, decorated=False, child=self.term)
        self.window.present()
        self.sent = bytearray()
        self.term.connect("input", lambda _t, data: self.sent.extend(data.get_data()))
        self.id = xdo("search", "--sync", "--onlyvisible", "--name", TITLE).split()[0]
        xdo("windowfocus", "--sync", self.id)
        self.term.grab_focus()
        assert wait_for(lambda: self.window.is_active() and self.term.has_focus())
        assert wait_for(lambda: self.term.get_width() > 0)
        self.cell_width, self.cell_height = self.term.get_cell_size()

    def start(self, setup=b""):
        self.term.reset()
        self.term.feed_data(b"\x1b[H\x1b[2J\x1b[3J" + setup)
        self.sent.clear()

    def until_end(self):
        """Everything sent before the key that ends the case."""
        xdo("key", END_KEY)
        assert wait_for(lambda: re.search(END, self.sent)), bytes(self.sent)
        return re.sub(END, b"", bytes(self.sent))

    def keys(self, *names):
        for name in names:
            xdo("key", name)
        return self.until_end()

    def frames(self, count):
        """Waits until so many frames were drawn."""
        clock = self.term.get_frame_clock()
        last = clock.get_frame_counter() + count

        def drawn():
            self.term.queue_draw()
            return clock.get_frame_counter() >= last
        assert wait_for(drawn), "no frames"

    def at(self, column, row, dx=0.5, dy=0.5):
        """The middle of a cell (or another part of it), for xdotool."""
        return ["mousemove", "--window", self.id,
                round(7 + (column + dx) * self.cell_width), round(5 + (row + dy) * self.cell_height)]


@pytest.fixture(scope="module")
def shared():
    subprocess.run(["setxkbmap", "us"], check=True)
    screen = Screen()
    yield screen
    screen.window.destroy()


@pytest.fixture()
def screen(shared):
    shared.start()
    yield shared
    subprocess.run(["xdotool", "keyup", "shift", "keyup", "ctrl", "keyup", "alt", "mouseup", "1"], check=False)


KITTY = b"\x1b[>%du"
MODIFY_OTHER = b"\x1b[>4;2m"

KEYS = [
    # name, what the program set, keys, what it gets
    ("ctrl+c", b"", ["ctrl+c"], b"\x03"),
    ("ctrl+alt+c", b"", ["ctrl+alt+c"], b"\x1b\x03"),
    ("alt+c", b"", ["alt+c"], b"\x1bc"),
    ("alt+shift+c", b"", ["alt+shift+c"], b"\x1bC"),
    ("ctrl+shift+minus", b"", ["ctrl+shift+minus"], b"\x1f"),
    ("ctrl+shift+c", b"", ["ctrl+shift+c"], b"\x1b[99;6u"),
    ("fixterm's awkward letters", b"", ["ctrl+i", "ctrl+m", "ctrl+bracketleft"],
     b"\x1b[105;5u\x1b[109;5u\x1b[91;5u"),
    ("ctrl+digits", b"", ["ctrl+2", "ctrl+3", "ctrl+8"], b"\x00\x1b\x7f"),
    ("backspace", b"", ["BackSpace", "ctrl+BackSpace", "alt+BackSpace"], b"\x7f\x08\x1b\x7f"),
    ("backspace, DECBKM", b"\x1b[?67h", ["BackSpace", "ctrl+BackSpace"], b"\x08\x7f"),
    ("tab", b"", ["Tab", "shift+Tab"], b"\t\x1b[Z"),
    ("escape", b"", ["Escape", "alt+Escape"], b"\x1b\x1b\x1b"),
    ("arrows", b"", ["Up", "ctrl+Left", "shift+alt+Right"], b"\x1b[A\x1b[1;5D\x1b[1;4C"),
    ("arrows, application", b"\x1b[?1h", ["Up", "ctrl+Left"], b"\x1bOA\x1b[1;5D"),
    ("editing keys", b"", ["Home", "End", "Prior", "Next", "Insert", "Delete"],
     b"\x1b[H\x1b[F\x1b[5~\x1b[6~\x1b[2~\x1b[3~"),
    ("function keys", b"", ["67", "71", "96", "shift+67", "ctrl+71"],
     b"\x1bOP\x1b[15~\x1b[24~\x1b[1;2P\x1b[15;5~"),
    ("modifyOtherKeys 2", MODIFY_OTHER, ["ctrl+h", "ctrl+shift+h", "a"], b"\x1b[27;5;104~\x1b[27;6;72~a"),
    ("kitty 1", KITTY % 1, ["a", "shift+a", "ctrl+c", "Escape", "Return", "BackSpace", "Tab"],
     b"aA\x1b[99;5u\x1b[27u\r\x7f\t"),
    ("kitty 1, modified", KITTY % 1, ["shift+Return", "shift+BackSpace", "shift+Tab", "alt+a"],
     b"\x1b[13;2u\x1b[127;2u\x1b[9;2u\x1b[97;3u"),
    ("kitty 1, Delete", KITTY % 1, ["Delete", "ctrl+Delete"], b"\x1b[3~\x1b[3;5~"),
    ("kitty 9, all keys", KITTY % 9, ["a", "Return"], b"\x1b[97u\x1b[13u"),
    ("kitty 9, a modifier alone", KITTY % 9, ["Shift_L", "105"], b"\x1b[57441;2u\x1b[57448;5u"),
    ("kitty 1, a modifier alone", KITTY % 1, ["Shift_L", "105"], b""),
    ("kitty 11, a modifier alone", KITTY % 11, ["Shift_L"], b"\x1b[57441;2u\x1b[57441;1:3u"),
    ("kitty 5, alternates", KITTY % 5, ["ctrl+shift+semicolon"], b"\x1b[59:58;6u"),
    ("kitty 25, text", KITTY % 25, ["shift+a"], b"\x1b[57441;2u\x1b[97;2;65u"),
    ("the keypad", b"", ["KP_Enter"], b"\r"),
]


@pytest.mark.parametrize("setup, keys, expected", [case[1:] for case in KEYS], ids=[case[0] for case in KEYS])
def test_keys(screen, setup, keys, expected):
    screen.start(setup)
    assert screen.keys(*keys) == expected


# Keycodes, as the letters on them change with the layout: C, X, A.
C, X, A = "54", "53", "38"
LAYOUTS = [
    ("ru", "ctrl+c", b"", ["ctrl+" + C], b"\x03"),
    ("ru", "ctrl+alt+c", b"", ["ctrl+alt+" + C], b"\x1b\x03"),
    ("ru", "typing", b"", [C, "shift+" + C], "сС".encode()),
    ("ru", "alt", b"", ["alt+" + A], b"\x1b" + "ф".encode()),
    ("ru", "kitty 1", KITTY % 1, ["ctrl+" + C], b"\x1b[1089;5u"),
    ("ru", "kitty 5", KITTY % 5, ["ctrl+" + C], b"\x1b[1089::99;5u"),
    ("ir", "ctrl+c", b"", ["ctrl+" + C, "ctrl+" + X], b"\x03\x18"),
    ("gr", "ctrl+c", b"", ["ctrl+" + C, "ctrl+" + X], b"\x03\x18"),
    # Latin layouts: the letter on the key counts, not its place.
    ("fr", "ctrl+a", b"", ["ctrl+24"], b"\x01"),
    ("de", "ctrl+z", b"", ["ctrl+29"], b"\x1a"),
    ("us(dvorak)", "ctrl+c", b"", ["ctrl+31"], b"\x03"),
    # AltGr is text, not Alt.
    ("de", "altgr", b"", ["ISO_Level3_Shift+24"], b"@"),
]


@pytest.mark.parametrize("layout, setup, keys, expected", [(c[0], *c[2:]) for c in LAYOUTS],
                         ids=[f"{c[0]}-{c[1]}" for c in LAYOUTS])
def test_keyboard_layouts(screen, layout, setup, keys, expected):
    name, _, variant = layout.rstrip(")").partition("(")
    subprocess.run(["setxkbmap", name, *(["-variant", variant] if variant else [])], check=True)
    try:
        screen.start(setup)
        assert screen.keys(*keys) == expected
    finally:
        subprocess.run(["setxkbmap", "us"], check=True)


def test_num_lock_makes_the_keypad_type_digits(screen):
    # With the application keypad too: mode 1035 lets Num Lock win, as xterm.
    screen.start(b"\x1b=")
    xdo("key", "Num_Lock")
    try:
        assert screen.keys("87") == b"1"
        screen.start(KITTY % 9)
        assert screen.keys("38") == b"\x1b[97;129u"
        screen.start()
        assert screen.keys("Up", "a", "ctrl+c") == b"\x1b[Aa\x03", "and changes nothing else"
    finally:
        xdo("key", "Num_Lock")


SGR, ANY, BUTTON = b"\x1b[?1000h\x1b[?1006h", b"\x1b[?1003h\x1b[?1006h", b"\x1b[?1002h\x1b[?1006h"


def test_clicks_are_reported_with_their_cell_and_button(screen):
    screen.start(SGR)
    xdo(*screen.at(4, 2), "click", 1, "click", 2, "click", 3)
    assert screen.until_end() == b"".join(b"\x1b[<%d;5;3%c" % (b, c) for b in (0, 1, 2) for c in b"Mm")


def test_clicks_carry_modifiers(screen):
    screen.start(SGR)
    xdo(*screen.at(0, 0), "keydown", "ctrl", "click", 1, "keyup", "ctrl", "keydown", "alt", "click", 1, "keyup", "alt")
    assert screen.until_end() == b"\x1b[<16;1;1M\x1b[<16;1;1m\x1b[<8;1;1M\x1b[<8;1;1m"


def test_the_last_cell_is_reported_as_itself(screen):
    screen.start(SGR)
    xdo(*screen.at(39, 9, 0.9, 0.9), "click", 1)
    assert screen.until_end() == b"\x1b[<0;40;10M\x1b[<0;40;10m"


def test_the_older_report_formats(screen):
    screen.start(b"\x1b[?9h")   # X10: presses only
    xdo(*screen.at(4, 2), "click", 1)
    assert screen.until_end() == b"\x1b[M %#"
    screen.start(b"\x1b[?1000h")
    xdo("click", 1)
    assert screen.until_end() == b"\x1b[M %#\x1b[M#%#"
    screen.start(b"\x1b[?1000h\x1b[?1015h")
    xdo("click", 1)
    assert screen.until_end() == b"\x1b[32;5;3M\x1b[35;5;3M"


def test_motion_is_reported_once_per_cell(screen):
    xdo(*screen.at(2, 2, 0.1))
    screen.start(ANY)
    for dx in (0.3, 0.5, 0.7):
        xdo(*screen.at(3, 2, dx))
        screen.frames(3)   # GTK keeps only the last motion of a frame
    xdo(*screen.at(4, 2))
    assert screen.until_end() == b"\x1b[<35;4;3M\x1b[<35;5;3M"


def test_motion_in_pixels_is_reported_within_a_cell(screen):
    xdo(*screen.at(2, 2))
    screen.start(b"\x1b[?1003h\x1b[?1016h")
    for dx in (0.2, 0.8):
        xdo(*screen.at(3, 2, dx))
        screen.frames(3)
    assert len(re.findall(rb"\x1b\[<35;\d+;\d+M", screen.until_end())) == 2


def test_button_tracking_reports_motion_only_while_dragging(screen):
    screen.start(BUTTON)
    xdo(*screen.at(2, 2))
    xdo(*screen.at(3, 2), "mousedown", 1)
    xdo(*screen.at(4, 2))
    xdo("mouseup", 1)
    xdo(*screen.at(6, 2))
    assert screen.until_end() == b"\x1b[<0;4;3M\x1b[<32;5;3M\x1b[<0;5;3m"


def test_a_drag_out_of_the_terminal_stays_in_its_last_cell(screen):
    screen.start(BUTTON)
    xdo(*screen.at(2, 2), "mousedown", 1)
    xdo("mousemove", 1200, 700)
    xdo("mouseup", 1)
    assert screen.until_end() == b"\x1b[<0;3;3M\x1b[<32;40;10M\x1b[<0;40;10m"


def test_the_wheel_is_reported_in_both_directions(screen):
    screen.term.props.wheel_scroll_lines = 1
    screen.start(SGR)
    xdo(*screen.at(4, 2), "click", 4, "click", 5, "click", 6, "click", 7)
    try:
        assert screen.until_end() == b"\x1b[<64;5;3M\x1b[<65;5;3M\x1b[<66;5;3M\x1b[<67;5;3M"
    finally:
        screen.term.props.wheel_scroll_lines = 3


def test_the_wheel_is_arrow_keys_in_a_pager(screen):
    screen.start(b"\x1b[?1049h\x1b[?1007h")
    xdo(*screen.at(4, 2), "click", 4)
    assert screen.until_end() == b"\x1b[A" * 3
    screen.start(b"\x1b[?1049h\x1b[?1007h\x1b[?1h")
    xdo("click", 5)
    assert screen.until_end() == b"\x1bOB" * 3
    screen.start(b"\x1b[?1049h\x1b[?1007l")
    xdo("click", 5)
    assert screen.until_end() == b""


TEXT = b"one two-three /usr/lib/x.so (four)\r\nsecond line\r\n\r\nfourth line"


def selected(screen):
    clipboard = screen.term.get_clipboard()
    result = []
    screen.term.copy_clipboard()

    def read(source, answer):
        try:
            result.append(source.read_text_finish(answer))
        except GLib.Error as error:   # nothing was copied
            result.append(error.message)

    clipboard.read_text_async(None, read)
    assert wait_for(lambda: result)
    return result[0]


def drag(screen, setup, start, end, clicks=1, held=()):
    """Drags over what setup shows; what the program was sent for it."""
    screen.start()
    xdo(*screen.at(39, 9), "click", 1)   # elsewhere, so that clicks do not add up between cases
    screen.until_end()
    screen.start(setup)
    for key in held:
        xdo("keydown", key)
    xdo(*screen.at(*start), *(["click", 1] * (clicks - 1)), "mousedown", 1)
    xdo(*screen.at(*end))
    xdo("mouseup", 1)
    for key in held:
        xdo("keyup", key)
    return screen.until_end()


@pytest.mark.parametrize("start, end, clicks, text", [
    ((0, 0, 0.1), (2, 0, 0.9), 1, "one"),
    ((2, 0, 0.9), (0, 0, 0.1), 1, "one"),
    ((0, 0, 0.1), (5, 1, 0.9), 1, "one two-three /usr/lib/x.so (four)\nsecond"),
    ((5, 0), (5, 0), 2, "two-three"),
    ((16, 0), (16, 0), 2, "/usr/lib/x.so"),
    ((30, 0), (30, 0), 2, "four"),
    ((1, 0), (5, 0), 2, "one two-three"),
    ((5, 0), (1, 0), 2, "one two-three"),
    ((3, 1), (3, 1), 3, "second line"),
    ((3, 1), (2, 3), 3, "second line\n\nfourth line"),
    ((2, 3), (3, 1), 3, "second line\n\nfourth line"),
], ids=["drag", "drag back", "drag lines", "word", "path", "word in brackets", "words", "words back", "line",
        "lines", "lines back"])
def test_selecting_with_the_mouse(screen, start, end, clicks, text):
    drag(screen, TEXT, start, end, clicks)
    assert selected(screen) == text


def test_selecting_a_rectangle(screen):
    drag(screen, b"abcdef\r\nghijkl\r\nmnopqr", (1, 0, 0.1), (3, 2, 0.9), held=["ctrl", "alt"])
    assert selected(screen) == "bcd\nhij\nnop"


def test_shift_selects_while_a_program_has_the_mouse(screen):
    assert drag(screen, TEXT + SGR, (0, 0, 0.1), (2, 0, 0.9), held=["shift"]) == b""
    assert selected(screen) == "one"


def test_focus_is_reported_when_asked(screen):
    other = Gtk.Window(title="gtkghostty-input-other", child=Gtk.Entry())
    screen.start(b"\x1b[?1004h")
    other.present()
    other_id = xdo("search", "--sync", "--onlyvisible", "--name", "gtkghostty-input-other").split()[0]
    xdo("windowfocus", "--sync", other_id)
    assert wait_for(lambda: bytes(screen.sent) == b"\x1b[O"), bytes(screen.sent)
    xdo("windowfocus", "--sync", screen.id)
    assert wait_for(lambda: bytes(screen.sent) == b"\x1b[O\x1b[I"), bytes(screen.sent)
    other.destroy()
