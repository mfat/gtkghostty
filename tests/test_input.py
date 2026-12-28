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
    """A focused terminal of 40x10 cells, or wider, and what it sent."""

    def __init__(self, title=TITLE, columns=40, scale=1.0):
        self.term = GtkGhostty.Terminal()
        self.term.set_font_scale(scale)
        self.term.set_grid_size(columns, 10)
        self.term.set_padding(7, 5)   # so that a forgotten padding shows
        self.window = Gtk.Window(title=title, decorated=False, child=self.term)
        self.window.present()
        self.sent = bytearray()
        self.term.connect("input", lambda _t, data: self.sent.extend(data.get_data()))
        self.id = xdo("search", "--sync", "--onlyvisible", "--name", title).split()[0]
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
    ("ctrl+space", b"", ["ctrl+space"], b"\x00"),
    ("ctrl with the right key", b"", ["Control_R+c"], b"\x03"),
    ("ctrl+shift+backspace", b"", ["ctrl+shift+BackSpace", "ctrl+alt+shift+BackSpace"], b"\x08\x1b\x08"),
    ("ctrl+shift and a letter or digit", b"", ["ctrl+shift+m", "ctrl+shift+2"], b"\x1b[109;6u\x1b[64;5u"),
    ("shift+up", b"", ["shift+Up"], b"\x1b[1;2A"),
    ("ctrl and function keys", b"", ["ctrl+67", "ctrl+68", "ctrl+69", "ctrl+71"],
     b"\x1b[1;5P\x1b[1;5Q\x1b[13;5~\x1b[15;5~"),
    # Their usual names on Linux are XF86Tools, XF86Launch5 and so on.
    ("F13 to F18", b"", ["191", "192", "193", "194", "195", "196"],
     b"\x1b[25~\x1b[26~\x1b[28~\x1b[29~\x1b[31~\x1b[32~"),
    ("help and menu", b"", ["146", "135"], b"\x1b[28~\x1b[29~"),
    ("modifyOtherKeys 2, more", MODIFY_OTHER, ["ctrl+p", "alt+8", "alt+Escape", "ctrl+alt+shift+BackSpace"],
     b"\x1b[27;5;112~\x1b[27;3;56~\x1b[27;3;27~\x1b[27;8;127~"),
    ("kitty 1, alt+backspace", KITTY % 1, ["alt+BackSpace"], b"\x1b[127;3u"),
    ("kitty 1, DECBKM", KITTY % 1 + b"\x1b[?67h", ["BackSpace"], b"\x7f"),
    ("kitty 1, shift+punctuation", KITTY % 1, ["shift+47"], b":"),
    ("kitty 3, no releases of these", KITTY % 3, ["Return", "BackSpace", "Tab"], b"\r\x7f\t"),
    ("kitty 13, shifted key", KITTY % 13, ["shift+a"], b"\x1b[57441;2u\x1b[97:65;2u"),
    ("kitty 13, no text for Delete", KITTY % 13, ["Delete"], b"\x1b[3~"),
    ("kitty 29, colon", KITTY % 29, ["shift+47"], b"\x1b[57441;2u\x1b[59:58;2;58u"),
    ("kitty 29, shift+j", KITTY % 29, ["shift+j"], b"\x1b[57441;2u\x1b[106:74;2;74u"),
    ("kitty 29, ctrl+j", KITTY % 29, ["ctrl+j"], b"\x1b[57442;5u\x1b[106;5u"),
    ("kitty 31, enter", KITTY % 31, ["Return"], b"\x1b[13u\x1b[13;1:3u"),
    ("kitty 31, backspace", KITTY % 31, ["BackSpace"], b"\x1b[127u\x1b[127;1:3u"),
    ("kitty 31, DECBKM", KITTY % 31 + b"\x1b[?67h", ["BackSpace"], b"\x1b[127u\x1b[127;1:3u"),
    ("kitty 31, ctrl", KITTY % 31, ["Control_L"], b"\x1b[57442;5u\x1b[57442;1:3u"),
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
    ("ru", "ctrl+shift+c", b"", ["ctrl+shift+" + C], "\x1b[%d;5u".encode() % ord("С")),
    ("ru", "kitty 29", KITTY % 29, ["47"], b"\x1b[1078::59;;1078u"),
    ("ru", "kitty 29, shift", KITTY % 29, ["shift+47"], b"\x1b[57441;2u\x1b[1078:1046:59;2;1046u"),
    ("hu", "alt", b"", ["alt+34"], b"\x1b" + "ő".encode()),
    # A dead key (the apostrophe) composes; what ends the composition is not typed.
    ("us(intl)", "dead key", b"", ["48", "e"], "é".encode()),
    ("us(intl)", "dead key, backspace", b"", ["48", "BackSpace", "x"], b"x"),
    ("us(intl)", "dead key, kitty 29", KITTY % 29, ["48", "e"], "é".encode()),
    # GTK keeps the modifier to itself then, so Ghostty's GTK build does not tell of it either.
    ("us(intl)", "dead key, a modifier", KITTY % 9, ["48", "Shift_L", "e"], "é".encode()),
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


def test_the_keypad_as_programs_set_it(screen):
    application = b"\x1b=\x1b[?1035l"   # and not digits because of Num Lock
    xdo("key", "Num_Lock")
    try:
        for setup, key, expected in (
            (b"", "87", b"1"),
            (application, "87", b"\x1bOq"),
            (MODIFY_OTHER, "ctrl+87", b"1"),
            (application + MODIFY_OTHER, "ctrl+87", b"\x1bO5q"),
            (KITTY % 29, "87", b"\x1b[57400;129;49u"),
        ):
            screen.start(setup)
            assert screen.keys(key) == expected, setup
    finally:
        xdo("key", "Num_Lock")


def test_caps_lock(screen):
    xdo("key", "Caps_Lock")
    try:
        for setup, keys, expected in (
            (b"", ["44", "ctrl+54"], b"J\x03"),
            (KITTY % 29, ["44"], b"\x1b[106;65;74u"),
        ):
            screen.start(setup)
            assert screen.keys(*keys) == expected, setup
        subprocess.run(["setxkbmap", "ru"], check=True)
        screen.start(KITTY % 29)
        assert screen.keys("47") == b"\x1b[1078::59;65;1046u"
    finally:
        subprocess.run(["setxkbmap", "us"], check=True)
        xdo("key", "Caps_Lock")


def test_a_held_key_repeats(screen):
    screen.start(KITTY % 11)
    xdo("keydown", "a")
    repeated = wait_for(lambda: b"\x1b[97;1:2u" in screen.sent)
    xdo("keyup", "a")
    data = screen.until_end()
    assert repeated and re.fullmatch(rb"\x1b\[97u(\x1b\[97;1:2u)+\x1b\[97;1:3u", data), data
    screen.start(KITTY % 1)
    xdo("keydown", "a")
    repeated = wait_for(lambda: b"aaa" in screen.sent)
    xdo("keyup", "a")
    assert repeated and not screen.until_end().strip(b"a"), "as text, where not asked for more"


def test_a_released_key_is_the_one_that_was_pressed(screen):
    # In a hand's order; "xdotool key" lets go of the modifier first.
    for layout, modifier, key, expected in (
        ("us", "Shift_L", "44", b"\x1b[57441;2u\x1b[106:74;2;74u\x1b[106:74;2:3u\x1b[57441;1:3u"),
        ("hu", "Control_L", "34", b"\x1b[57442;5u\x1b[337::91;5u\x1b[337::91;5:3u\x1b[57442;1:3u"),
    ):
        subprocess.run(["setxkbmap", layout], check=True)
        try:
            screen.start(KITTY % 31)
            xdo("keydown", modifier, "keydown", key, "keyup", key, "keyup", modifier)
            assert screen.until_end() == expected
        finally:
            subprocess.run(["setxkbmap", "us"], check=True)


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


def test_x10_reports_neither_modifiers_nor_the_wheel(screen):
    screen.start(b"\x1b[?9h")
    xdo(*screen.at(4, 2), "keydown", "ctrl", "click", 1, "click", 4, "keyup", "ctrl")
    assert screen.until_end() == b"\x1b[M %#"


def test_modifiers_and_releases_in_the_urxvt_format(screen):
    screen.start(b"\x1b[?1000h\x1b[?1015h")
    xdo(*screen.at(2, 3), "keydown", "ctrl", "keydown", "alt", "click", 1, "keyup", "alt", "keyup", "ctrl", "click", 3)
    assert screen.until_end() == b"\x1b[56;3;4M\x1b[59;3;4M\x1b[34;3;4M\x1b[35;3;4M"


def test_the_side_buttons(screen):
    screen.start(SGR)
    xdo(*screen.at(2, 3), "click", 8, "click", 9, "click", 10)
    assert screen.until_end() == b"\x1b[<128;3;4M\x1b[<128;3;4m\x1b[<129;3;4M\x1b[<129;3;4m", "and not a tenth"
    screen.start(b"\x1b[?1000h\x1b[?1005h")
    xdo("mousedown", 8)
    assert screen.until_end() == "\x1b[M\u00a0#$".encode()
    xdo("mouseup", 8)
    screen.until_end()


@pytest.fixture()
def wide(screen):
    """A terminal of as many columns as fit, in tiny letters."""
    wide = Screen("gtkghostty-input-wide", 240, 0.3)
    try:
        for scale in (0.3, 0.2):
            wide.term.set_font_scale(scale)
            wide.window.queue_resize()
            wide.frames(5)   # it has them all at first, and loses some as the window gets its size
            wide.cell_width, wide.cell_height = wide.term.get_cell_size()
            across = int(xdo("getdisplaygeometry").split()[0])
            wide.fit = min(wide.term.get_columns(), (min(wide.window.get_width(), across) - 14) // wide.cell_width)
            if wide.fit > 230:
                break
        yield wide
    finally:
        wide.window.destroy()
        xdo("windowfocus", "--sync", screen.id)
        assert wait_for(screen.term.has_focus)


def test_columns_past_95(wide):
    """The first the older format cannot put in one byte of ASCII."""
    assert wide.fit > 120
    wide.start(b"\x1b[?1000h\x1b[?1005h")
    xdo(*wide.at(119, 2), "mousedown", 1)
    assert wide.until_end() == "\x1b[M \u0098#".encode()
    xdo("mouseup", 1)
    wide.until_end()


def test_columns_past_223(wide):
    if wide.fit <= 230:
        pytest.skip(f"only {wide.fit} columns fit on this screen")
    wide.start(b"\x1b[?1000h")
    xdo(*wide.at(230, 2), "click", 1)
    assert wide.until_end() == b"", "no room for it in one byte"
    wide.start(SGR)
    xdo("click", 1)
    assert wide.until_end() == b"\x1b[<0;231;3M\x1b[<0;231;3m"


def test_clicks_in_pixels_count_from_the_first_cell(screen):
    screen.start(b"\x1b[?1000h\x1b[?1016h")
    xdo("mousemove", "--window", screen.id, 7 + 10, 5 + 20, "click", 3)
    assert screen.until_end() == b"\x1b[<2;10;20M\x1b[<2;10;20m"


def test_movement_outside_the_cells_counts_only_while_dragging(screen):
    outside = ["mousemove", "--window", screen.id, 2, 2]   # in the padding
    xdo(*screen.at(0, 0))
    screen.until_end()
    screen.start(ANY)
    xdo(*screen.at(1, 1))
    assert wait_for(lambda: bytes(screen.sent) == b"\x1b[<35;2;2M"), bytes(screen.sent)
    xdo(*outside)
    screen.frames(3)
    assert screen.until_end() == b"\x1b[<35;2;2M"
    screen.start(ANY)
    xdo(*screen.at(1, 1), "mousedown", 1)
    xdo(*outside)
    screen.frames(3)
    xdo("mouseup", 1)
    assert screen.until_end().endswith(b"\x1b[<0;2;2M\x1b[<32;1;1M\x1b[<0;1;1m")


def test_motion_is_reported_once_per_cell(screen):
    xdo(*screen.at(2, 2, 0.1))
    screen.until_end()   # that movement is over
    screen.start(ANY)
    for dx in (0.3, 0.5, 0.7):
        xdo(*screen.at(3, 2, dx))
        screen.frames(3)   # GTK keeps only the last motion of a frame
    xdo(*screen.at(4, 2))
    assert screen.until_end() == b"\x1b[<35;4;3M\x1b[<35;5;3M"


def test_motion_in_pixels_is_reported_within_a_cell(screen):
    xdo(*screen.at(2, 2))
    screen.until_end()
    screen.start(b"\x1b[?1003h\x1b[?1016h")
    for count, dx in enumerate((0.2, 0.8), 1):
        xdo(*screen.at(3, 2, dx))
        assert wait_for(lambda: len(re.findall(rb"\x1b\[<35;\d+;\d+M", screen.sent)) == count), bytes(screen.sent)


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


def test_dragging_past_the_top_scrolls_and_selects(screen):
    history = b"".join(b"line %d\r\n" % n for n in range(60)) + b"end"
    adjustment = screen.term.get_vadjustment()
    screen.start(history)
    before = adjustment.get_value()
    xdo(*screen.at(39, 5, 0.9), "mousedown", 1)
    xdo("mousemove", "--window", screen.id, 10, 1)
    scrolled = wait_for(lambda: adjustment.get_value() <= before - 5)
    xdo("mouseup", 1)
    screen.until_end()
    assert scrolled
    lines = selected(screen).splitlines()
    assert len(lines) > 10 and lines[-1] == "line 56" and lines[1:] == [f"line {n}" for n in range(57 - len(lines) + 1, 57)]


def test_clicks_apart_are_single_clicks(screen):
    drag(screen, TEXT, (0, 0), (0, 0))
    xdo(*screen.at(8, 0), "click", 1)
    screen.until_end()
    assert not screen.term.has_selection(), "too far from the last one"
    settings = Gtk.Settings.get_default()
    settings.props.gtk_double_click_time = 1
    try:
        drag(screen, TEXT, (5, 0), (5, 0), clicks=1)
        screen.frames(3)
        xdo("click", 1)
        screen.until_end()
        assert not screen.term.has_selection(), "too late after the last one"
    finally:
        settings.reset_property("gtk-double-click-time")
    drag(screen, TEXT, (5, 0), (5, 0))
    screen.term.feed_data(b"\x1b[?1049h\x1b[Hother screen")
    xdo("click", 1)
    screen.until_end()
    assert not screen.term.has_selection(), "on another screen than the last one"


def test_double_click_drag_from_a_blank_selects_whole_words(screen):
    drag(screen, b"hello\x1b[11Gworld", (7, 0), (12, 0), clicks=2)
    assert selected(screen) == "world"


def test_control_and_three_clicks_select_a_commands_output(screen):
    prompt = b"\x1b]133;A\x07$ \x1b]133;B\x07%s\r\n\x1b]133;C\x07%s\x1b]133;D;0\x07"
    drag(screen, prompt % (b"ls", b"one\r\ntwo\r\n") + prompt % (b"pwd", b"/home\r\n"), (1, 1), (1, 1), 3, ["ctrl"])
    assert selected(screen) == "one\ntwo"


def test_the_pointer_shows_what_dragging_will_do(screen):
    def pointer():
        return screen.term.get_cursor().get_name()

    screen.start()
    xdo(*screen.at(4, 2))
    screen.until_end()
    assert pointer() == "text"
    xdo("keydown", "ctrl", "keydown", "alt")
    crosshair = wait_for(lambda: pointer() == "crosshair")
    xdo("keyup", "alt", "keyup", "ctrl")
    assert crosshair, "a rectangle"
    assert wait_for(lambda: pointer() == "text")
    screen.start(SGR + b"\x1b]22;default\x07")
    assert pointer() == "default"
    xdo("keydown", "shift")
    text = wait_for(lambda: pointer() == "text")
    xdo("keyup", "shift")
    assert text, "selects, though the program has the mouse"
    assert wait_for(lambda: pointer() == "default")


def test_the_application_can_say_what_a_double_click_selects(screen):
    asked = []

    def select(term, x, y):
        column = int((x - 7) / screen.cell_width)
        asked.append(column)
        return column == 6 and term.select_rows(y, 0, 4, 2, 6)

    handler = screen.term.connect("select-word", select)
    try:
        text = b"see " + b"x-y:" * 9 + b"abcdef end"   # 40 columns, then 10
        drag(screen, text, (6, 0), (6, 0), clicks=1)
        assert asked == []
        drag(screen, text, (6, 0), (6, 0), clicks=2)
        assert asked == [6] and selected(screen) == "x-y:" * 9 + "abcdef"
        shift_click(screen, 9, 1)
        assert selected(screen).endswith("abcdef end"), "and goes on from there"
        drag(screen, text, (6, 0), (1, 0), clicks=2)
        assert selected(screen) == "see " + "x-y:" * 9 + "abcdef", "nor does dragging away break it"
        drag(screen, text, (6, 0), (12, 0), clicks=2)
        assert selected(screen) == "x-y:" * 9 + "abcdef"
        drag(screen, text, (8, 1), (8, 1), clicks=2)
        assert asked[-1] == 8 and selected(screen).endswith("end")
        drag(screen, text, (6, 0), (6, 0), clicks=3)
        assert selected(screen) == text.decode()
        drag(screen, text, (30, 0), (30, 0), clicks=2)
        assert asked[-1] == 30 and selected(screen) in ("x-y", "x", "y")
        for place in ((99, 0, 1, 5), (0, 5, 1, 5), (0, 0, 0, 5), (0, 40, 1, 40), (0, 0, 1, 41)):
            assert not screen.term.select_rows(10, *place), place
    finally:
        screen.term.disconnect(handler)


def shift_click(screen, *cell):
    screen.sent.clear()
    xdo("keydown", "shift", *screen.at(*cell), "click", 1, "keyup", "shift")
    return screen.until_end()


# The cases of Shift+click, and some others below, are after those of Kwi,
# KDE's terminal on the same library (terminalinputtest.cpp).
@pytest.mark.parametrize("tracking", [b"", SGR], ids=["", "program has the mouse"])
@pytest.mark.parametrize("start, end, then, texts", [
    ((1, 0, 0.1), (3, 0, 0.9), (6, 0, 0.9), ("123", "123456")),
    ((7, 0, 0.9), (5, 0, 0.1), (2, 0, 0.1), ("567", "234567")),
    ((1, 0, 0.1), (6, 0, 0.9), (3, 0, 0.9), ("123456", "123")),
], ids=["on", "back", "less"])
def test_shift_click_extends_the_selection(screen, tracking, start, end, then, texts):
    held = ["shift"] if tracking else []
    assert drag(screen, b"0123456789" + tracking, start, end, held=held) == b""
    assert selected(screen) == texts[0]
    assert shift_click(screen, *then) == b""
    assert selected(screen) == texts[1]


def test_shift_click_goes_on_by_words_and_lines(screen):
    drag(screen, TEXT, (5, 0), (5, 0), clicks=2)
    shift_click(screen, 1, 1)
    assert selected(screen) == "two-three /usr/lib/x.so (four)\nsecond"
    drag(screen, TEXT, (1, 0), (1, 0), clicks=3)
    shift_click(screen, 1, 1)
    assert selected(screen) == "one two-three /usr/lib/x.so (four)\nsecond line"


def test_shift_click_and_drag(screen):
    drag(screen, b"0123456789", (1, 0, 0.1), (3, 0, 0.9))
    xdo("keydown", "shift", *screen.at(5, 0, 0.9), "mousedown", 1)
    xdo(*screen.at(8, 0, 0.9), "mouseup", 1, "keyup", "shift")
    screen.until_end()
    assert selected(screen) == "12345678"


def test_shift_click_from_what_has_scrolled_away(screen):
    drag(screen, b"anchor text", (0, 0, 0.1), (5, 0, 0.9))
    screen.term.feed_data(b"\r\nmore text" * 60)
    shift_click(screen, 3, 9, 0.9)
    lines = selected(screen).splitlines()
    assert lines[0] == "anchor text" and lines[-1] == "more" and len(lines) == 61, lines


@pytest.mark.parametrize("change", ["unselect", "all", "reset", "other screen", "search"])
def test_shift_click_with_nothing_to_extend_begins_anew(screen, change):
    drag(screen, b"0123456789", (0, 0, 0.1), (2, 0, 0.9))
    if change == "unselect":
        screen.term.unselect_all()
    elif change == "all":
        screen.term.select_all()
    elif change == "reset":
        screen.term.feed_data(b"\x1bc0123456789")
    elif change == "other screen":
        screen.term.feed_data(b"\x1b[?1049h\x1b[H0123456789")
    else:
        assert screen.term.search_set_pattern("89", False, False) and screen.term.search_find(True)
    xdo("keydown", "shift", *screen.at(5, 0, 0.1), "mousedown", 1)
    xdo(*screen.at(7, 0, 0.9), "mouseup", 1, "keyup", "shift")
    screen.until_end()
    screen.term.search_set_pattern(None, False, False)
    assert selected(screen) == "567"


def test_a_composition_does_not_wait_for_the_window_to_come_back(screen):
    subprocess.run(["setxkbmap", "us", "-variant", "intl"], check=True)
    other = Gtk.Window(title="gtkghostty-input-other", child=Gtk.Entry())
    try:
        screen.start()
        xdo("key", "48")   # a dead key
        other.present()
        other_id = xdo("search", "--sync", "--onlyvisible", "--name", "gtkghostty-input-other").split()[0]
        xdo("windowfocus", "--sync", other_id)
        assert wait_for(lambda: not screen.window.is_active())
        xdo("windowfocus", "--sync", screen.id)
        assert wait_for(screen.window.is_active)
        assert screen.keys("e") == b"e"
    finally:
        other.destroy()
        subprocess.run(["setxkbmap", "us"], check=True)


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


def test_keys_held_while_the_focus_goes_are_released(screen):
    other = Gtk.Window(title="gtkghostty-input-other", child=Gtk.Entry())
    screen.start(KITTY % 11 + b"\x1b[?1004h")   # all keys, with their releases
    other.present()
    other_id = xdo("search", "--sync", "--onlyvisible", "--name", "gtkghostty-input-other").split()[0]
    xdo("windowfocus", "--sync", screen.id)
    assert wait_for(screen.term.has_focus)
    screen.sent.clear()
    try:
        xdo("keydown", "shift", "keydown", "a")
        pressed = b"\x1b[57441;2u\x1b[97;2u"
        assert wait_for(lambda: bytes(screen.sent).startswith(pressed)), bytes(screen.sent)
        xdo("windowfocus", "--sync", other_id)
        assert wait_for(lambda: screen.sent.endswith(b"\x1b[O")), bytes(screen.sent)
        # Autorepeat may have come in between; the last pressed goes first.
        after = bytes(screen.sent)[len(pressed):].replace(b"\x1b[97;2:2u", b"")
        assert after == b"\x1b[97;2:3u\x1b[57441;1:3u\x1b[O"
    finally:
        xdo("keyup", "a", "keyup", "shift")
    screen.sent.clear()
    xdo("windowfocus", "--sync", screen.id)
    assert wait_for(lambda: bytes(screen.sent) == b"\x1b[I"), bytes(screen.sent)
    xdo("key", "a")
    assert wait_for(lambda: screen.sent.endswith(b":3u")), bytes(screen.sent)
    assert bytes(screen.sent) == b"\x1b[I\x1b[97u\x1b[97;1:3u"   # a press, not a repeat
    other.destroy()
