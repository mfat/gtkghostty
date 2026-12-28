# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright 2026 mFat <newmfat@gmail.com> and the gtkghostty contributors
"""GtkGhosttyTerminal from Python through GObject Introspection.

Run from a build directory (see tests/run.sh): needs the typelib on
GI_TYPELIB_PATH, the library on LD_LIBRARY_PATH and a display (Xvfb is fine).
"""

from __future__ import annotations

import base64
import random
import re
from pathlib import Path

import gi
import pytest

gi.require_version("Gtk", "4.0")
gi.require_version("GtkGhostty", "1")
gi.require_version("Pango", "1.0")
from gi.repository import Gdk, Gio, GLib, Gtk, GtkGhostty, Pango  # noqa: E402

Gtk.init()

FIXTURE = (
    "\x1b[31mRED\x1b[0m \x1b[38;2;10;200;30mtruecolor\x1b[0m wide: 漢字 emoji: 🧪 ok\r\n"
    "combining: é box: ┌─┐ ╭─╮ █▓░\r\n"
    + "\x1b[" + ";".join(["1"] * 40) + "mlong-CSI survived\x1b[0m\r\n"
    + "\x1b[?1049h\x1b[Halt screen\x1b[?1049l"
    + "back on main\r\n"
).encode()


def make(columns=60, rows=8):
    term = GtkGhostty.Terminal()
    term.set_grid_size(columns, rows)
    return term


def lines(term):
    return term.get_text().splitlines()


def test_fixture_byte_by_byte_without_a_shell():
    term = make()
    for index in range(len(FIXTURE)):  # split UTF-8 and split escape sequences
        term.feed(GLib.Bytes.new(FIXTURE[index:index + 1]))
    assert lines(term)[:4] == [
        "RED truecolor wide: 漢字 emoji: 🧪 ok",
        "combining: é box: ┌─┐ ╭─╮ █▓░",
        "long-CSI survived",
        "back on main",
    ]


def test_the_version_is_the_projects():
    source = (Path(__file__).parents[1] / "meson.build").read_text(encoding="utf-8")
    version = tuple(int(n) for n in re.search(r"version: '(\d+)\.(\d+)\.(\d+)'", source).groups())
    assert (GtkGhostty.MAJOR_VERSION, GtkGhostty.MINOR_VERSION, GtkGhostty.MICRO_VERSION) == version
    assert (GtkGhostty.get_major_version(), GtkGhostty.get_minor_version(),
            GtkGhostty.get_micro_version()) == version


def test_replies_come_out_after_the_write():
    term = make()
    replies = []
    term.connect("reply", lambda _t, data: replies.append(data.get_data()))
    term.feed_data(b"\x1b[5n\x1b[6n")
    assert b"".join(replies) == b"\x1b[0n\x1b[1;1R"


def test_title_and_bell():
    term = make()
    titles, bells = [], []
    term.connect("notify::title", lambda t, _p: titles.append(t.get_title()))
    term.connect("bell", lambda _t: bells.append(True))
    term.feed_data("\x1b]2;café\x07\x07".encode())
    assert titles == ["café"] and term.props.title == "café"
    assert bells == [True]


def test_paste_is_sanitised_and_bracketed_when_asked():
    term = make()
    sent = []
    term.connect("input", lambda _t, data: sent.append(data.get_data()))
    term.paste_text("echo hi\x1b[201~\n")
    term.feed_data(b"\x1b[?2004h")
    term.paste_text("ls\n")
    assert sent[0] == b"echo hi [201~\r"
    assert sent[1] == b"\x1b[200~ls\n\x1b[201~"
    assert not GtkGhostty.Terminal.paste_is_safe("rm -rf ~\n")
    assert GtkGhostty.Terminal.paste_is_safe("plain")


def test_resize_reports_the_grid_and_reflows():
    term = make(20, 4)
    sizes = []
    term.connect("size-changed", lambda _t, c, r, w, h: sizes.append((c, r, w > 0, h > 0)))
    term.feed_data(b"0123456789abcdefghij")
    term.set_grid_size(10, 4)
    assert sizes == [(10, 4, True, True)]
    assert (term.get_columns(), term.get_rows()) == (10, 4)
    assert lines(term)[:2] == ["0123456789", "abcdefghij"]


def test_properties():
    term = make()
    assert term.props.pull_history_on_grow and not term.props.legacy_keyboard
    term.props.legacy_keyboard = True
    term.props.pull_history_on_grow = False
    assert term.get_legacy_keyboard() and not term.get_pull_history_on_grow()


def test_renders_a_frame_in_a_window():
    term = GtkGhostty.Terminal()
    window = Gtk.Window()
    window.set_default_size(640, 300)
    window.set_child(term)
    window.present()
    term.feed_data(FIXTURE)
    context = GLib.MainContext.default()
    deadline = GLib.get_monotonic_time() + 3_000_000
    while term.get_columns() in (0, 80) and GLib.get_monotonic_time() < deadline:
        context.iteration(False)
    # The allocation decided the grid, not the 80x24 default.
    assert term.get_columns() != 80
    paintable = Gtk.WidgetPaintable.new(term)
    snapshot = Gtk.Snapshot()
    paintable.snapshot(snapshot, term.get_width(), term.get_height())
    node = snapshot.to_node()
    assert node is not None
    window.destroy()


def _pump(seconds=0.3):
    context = GLib.MainContext.default()
    deadline = GLib.get_monotonic_time() + int(seconds * 1_000_000)
    while GLib.get_monotonic_time() < deadline:
        context.iteration(False)


def test_scrollback_drives_the_scrolled_window_adjustment():
    term = make(20, 5)
    scrolled = Gtk.ScrolledWindow()
    scrolled.set_child(term)
    term.set_grid_size(20, 5)
    term.feed_data(b"".join(b"line%d\r\n" % n for n in range(100)))
    adjustment = scrolled.get_vadjustment()
    assert adjustment.get_upper() >= 100
    assert adjustment.get_page_size() == 5
    bottom = adjustment.get_value()
    assert bottom == adjustment.get_upper() - adjustment.get_page_size()

    term.scroll_lines(-10)
    assert adjustment.get_value() == bottom - 10
    adjustment.set_value(0)  # dragging the scrollbar moves the viewport
    term.scroll_lines(1)
    assert adjustment.get_value() == 1

    term.paste_text("x")  # input jumps back to the prompt
    assert adjustment.get_value() == bottom


def test_output_keeps_a_scrolled_back_view_in_place():
    term = make(20, 5)
    scrolled = Gtk.ScrolledWindow()
    scrolled.set_child(term)
    term.set_grid_size(20, 5)
    term.feed_data(b"".join(b"line%d\r\n" % n for n in range(50)))
    adjustment = scrolled.get_vadjustment()
    term.scroll_lines(-20)
    held = adjustment.get_value()
    term.feed_data(b"".join(b"more%d\r\n" % n for n in range(30)))
    assert adjustment.get_value() == held


def test_select_all_and_selected_text():
    term = make(20, 4)
    term.feed_data(b"alpha\r\nbeta  \r\n0123456789012345678901234")
    assert not term.has_selection() and term.get_selected_text() is None
    term.select_all()
    assert term.has_selection()
    # Soft-wrapped lines come out joined, trailing blanks trimmed.
    assert term.get_selected_text() == "alpha\nbeta\n0123456789012345678901234"
    term.unselect_all()
    assert not term.has_selection()


def test_an_empty_screen_reads_as_empty_text():
    term = make()
    assert term.get_text() == ""


def test_size_version_and_colour_scheme_queries_are_answered():
    term = make(40, 10)
    replies = []
    term.connect("reply", lambda _t, data: replies.append(data.get_data()))
    term.feed_data(b"\x1b[18t")  # text area in characters
    term.feed_data(b"\x1b[>q")   # XTVERSION
    term.feed_data(b"\x1b[?996n")  # colour scheme
    assert replies[0] == b"\x1b[8;10;40t"
    assert replies[1].startswith(b"\x1bP>|gtkghostty ") and replies[1].endswith(b"\x1b\\")
    assert replies[2] == b"\x1b[?997;1n"  # dark: the default background is black
    term.feed_data(b"\x1b]11;#ffffff\x1b\\\x1b[?996n")
    assert replies[-1] == b"\x1b[?997;2n"  # light once the program sets a white background


def _osc_colour(term, number):
    replies = []
    handler = term.connect("reply", lambda _t, data: replies.append(data.get_data()))
    term.feed_data(b"\x1b]%d;?\x1b\\" % number)
    term.disconnect(handler)
    return replies[-1] if replies else None


def _rgba(spec):
    colour = Gdk.RGBA()
    assert colour.parse(spec)
    return colour


def test_theme_colours_are_the_defaults_programs_see():
    term = make()
    palette = [_rgba("#%02x0000" % n) for n in range(16)]
    term.set_colors(_rgba("#112233"), _rgba("#fafafa"), _rgba("#ff0000"), palette)
    assert _osc_colour(term, 10).startswith(b"\x1b]10;rgb:1111/2222/3333")
    assert _osc_colour(term, 11).startswith(b"\x1b]11;rgb:fafa/fafa/fafa")
    replies = []
    term.connect("reply", lambda _t, data: replies.append(data.get_data()))
    term.feed_data(b"\x1b]4;3;?\x1b\\\x1b]4;100;?\x1b\\")
    answer = b"".join(replies)  # replies to one write come out together
    assert answer.startswith(b"\x1b]4;3;rgb:0303/0000/0000")
    assert b"\x1b]4;100;rgb:" in answer
    assert b"\x1b]4;100;rgb:0000/0000/0000" not in answer  # 256-colour cube kept
    term.feed_data(b"\x1b[?996n")
    assert replies[-1] == b"\x1b[?997;2n"  # a light theme reads as light
    term.set_colors(None, None, None, None)
    assert _osc_colour(term, 11).startswith(b"\x1b]11;rgb:0000/0000/0000")


def test_cursor_scrollback_and_font_scale_settings():
    term = make(20, 4)
    term.set_cursor_shape(GtkGhostty.CursorShape.IBEAM)
    term.set_cursor_blink(True)
    assert term.get_cursor_shape() == GtkGhostty.CursorShape.IBEAM
    term.set_font_scale(1.5)
    assert term.get_font_scale() == 1.5
    term.set_font_scale(100)
    assert term.get_font_scale() == 4.0
    term.set_scrollback_lines(50)
    term.feed_data(b"".join(b"line%d\r\n" % n for n in range(5000)))
    kept = len(lines(term))
    assert 50 <= kept < 2000, kept  # pruned by whole pages, so about 50


def _selected_after_find(term, backwards=False):
    assert term.search_find(backwards)
    return term.get_selected_text()


def test_plain_search_walks_history_with_libghostty():
    term = make(30, 4)
    term.feed_data(b"".join(b"row%02d %s\r\n" % (n, b"ERROR" if n % 10 == 3 else b"ok") for n in range(40)))
    selected = []
    term.connect("selection-changed", lambda _t: selected.append(True))
    assert term.search_set_pattern("error", False, False)
    assert _selected_after_find(term, backwards=True) == "ERROR"  # newest first
    assert term.search_find(True) and term.search_find(True)
    assert selected
    assert term.search_set_pattern(None, False, False)
    assert not term.search_find(False)


def test_regex_and_case_sensitive_search_select_the_match():
    term = make(30, 4)
    term.feed_data(b"".join(b"row%02d %s\r\n" % (n, b"Error 42" if n == 7 else b"error 1") for n in range(30)))
    assert term.search_set_pattern("Error", False, True)
    assert _selected_after_find(term) == "Error"
    assert term.search_set_pattern(r"Error \d+", True, False)
    assert _selected_after_find(term) in ("error 1", "Error 42")
    assert not term.search_set_pattern("(unclosed", True, False)  # searched as text instead
    assert not term.search_find(False)


def test_links_and_line_text_under_the_pointer():
    term = make(40, 4)
    term.feed_data(b"see \x1b]8;;https://example.org/x\x1b\\here\x1b]8;;\x1b\\ and https://plain.example\r\n")
    contents = []
    term.connect("contents-changed", lambda _t: contents.append(True))
    term.feed_data(b"\x1b[s\x1b[u")
    assert contents
    # Cell metrics come from the font: find the link by scanning the row.
    found = None
    for x in range(0, 400, 2):
        found = term.hyperlink_at(x, 2)
        if found:
            break
    assert found == "https://example.org/x"
    text, column = term.get_line_at(1, 2)
    assert text.startswith("see here and https://plain.example") and column == 0


def test_a_new_terminal_answers_colour_queries():
    term = make()
    for number in (10, 11):
        assert _osc_colour(term, number).startswith(b"\x1b]%d;rgb:" % number)
    term.feed_data(b"\x1bc")  # a full reset keeps the defaults
    assert _osc_colour(term, 11).startswith(b"\x1b]11;rgb:")


def test_a_search_hit_in_history_scrolls_into_view():
    for regex in (False, True):
        term = make(20, 5)
        scrolled = Gtk.ScrolledWindow()
        scrolled.set_child(term)
        term.set_grid_size(20, 5)
        term.feed_data(b"needle at the top\r\n" + b"".join(b"line%d\r\n" % n for n in range(100)))
        adjustment = scrolled.get_vadjustment()
        bottom = adjustment.get_value()
        assert term.search_set_pattern("needle", regex, False)
        assert term.search_find(True)
        assert term.get_selected_text() == "needle"
        assert adjustment.get_value() < bottom - 50, (regex, adjustment.get_value())


def test_a_cursor_change_waits_for_an_unfinished_sequence():
    # Issue #1: changing the cursor injected bytes into a half-received OSC.
    term = make()
    term.feed_data(b"\x1b]2;hello")
    term.set_cursor_shape(GtkGhostty.CursorShape.UNDERLINE)
    term.set_cursor_blink(True)
    term.feed_data(b" world\x07")
    assert term.get_title() == "hello world"
    assert term.get_text() == ""
    assert term.get_cursor_shape() == GtkGhostty.CursorShape.UNDERLINE


def test_annotations_match_what_the_code_accepts():
    # Issue #2: the title can be NULL and a NULL font restores the default.
    term = make()
    assert term.get_title() is None and term.props.title is None
    default = term.get_font_desc().to_string()
    term.set_font_desc(Pango.FontDescription.from_string("Serif 20"))
    assert term.get_font_desc().to_string() != default
    term.set_font_desc(None)
    assert term.get_font_desc().to_string() == default
    text, column = term.get_line_at(1, 1)
    assert text == "" and column >= 0


def _clipboard_text(clipboard):
    result = []
    clipboard.read_text_async(None, lambda c, r: result.append(c.read_text_finish(r)))
    context = GLib.MainContext.default()
    deadline = GLib.get_monotonic_time() + 2_000_000
    while not result and GLib.get_monotonic_time() < deadline:
        context.iteration(False)
    return result[0] if result else None


def test_programs_can_set_but_never_read_the_clipboard():
    # OSC 52, as tmux and editors use to copy over SSH.
    term = make()
    replies = []
    term.connect("reply", lambda _t, data: replies.append(data.get_data()))
    clipboard, primary = term.get_clipboard(), term.get_primary_clipboard()
    term.feed_data(b"\x1b]52;c;" + base64.b64encode("copié over ssh".encode()) + b"\x1b\\")
    assert _clipboard_text(clipboard) == "copié over ssh"
    term.feed_data(b"\x1b]52;p;cHJpbWFyeQ==\x07")
    assert _clipboard_text(primary) == "primary"
    term.feed_data(b"\x1b]52;c;?\x1b\\")  # a read request
    assert all(b"copi" not in reply for reply in replies)
    assert not any(reply.startswith(b"\x1b]52") and len(reply) > 12 for reply in replies)
    term.props.allow_clipboard_write = False
    term.feed_data(b"\x1b]52;c;bm9wZQ==\x1b\\")
    assert _clipboard_text(clipboard) == "copié over ssh"
    assert term.get_text() == ""


def test_the_shell_reported_directory_is_a_property():
    term = make()
    seen = []
    term.connect("notify::current-directory-uri", lambda t, _p: seen.append(t.get_current_directory_uri()))
    assert term.get_current_directory_uri() is None
    term.feed_data(b"\x1b]7;file://myhost/home/me/src\x1b\\")
    assert term.props.current_directory_uri == "file://myhost/home/me/src"
    term.feed_data(b"\x1b]7;\x1b\\")  # cleared
    assert seen == ["file://myhost/home/me/src", None]


def test_the_selection_copies_as_html_with_its_colours():
    term = make(30, 3)
    term.feed_data(b"\x1b[31mred\x1b[0m plain")
    assert term.get_selected_html() is None
    term.select_all()
    html = term.get_selected_html()
    assert "red" in html and "plain" in html and "<" in html
    assert "color" in html.lower()


def test_the_line_under_the_pointer_follows_a_scrolled_back_view():
    term = make(30, 4)
    scrolled = Gtk.ScrolledWindow()
    scrolled.set_child(term)
    term.set_grid_size(30, 4)
    term.feed_data(b"".join(b"line %d https://e.example/%d\r\n" % (n, n) for n in range(50)))
    term.scroll_lines(-20)
    text, _column = term.get_line_at(1, 1)
    assert text.startswith("line ") and text != "line 49 https://e.example/49"
    assert text.split()[1] in {str(n) for n in range(25, 35)}


def test_legacy_encodings_are_converted_both_ways():
    term = make(30, 4)
    sent = []
    term.connect("input", lambda _t, data: sent.append(data.get_data()))
    term.connect("reply", lambda _t, data: sent.append(data.get_data()))
    assert term.get_encoding() is None
    assert not term.set_encoding("NOT-AN-ENCODING") and term.get_encoding() is None

    assert term.set_encoding("ISO-8859-1") and term.props.encoding == "ISO-8859-1"
    term.feed_data("café \x1b[1mbold\x1b[0m".encode("latin-1"))
    assert term.get_text().splitlines()[0] == "café bold"
    term.paste_text("né")
    assert sent[-1].endswith("né".encode("latin-1")) and b"\xc3" not in sent[-1]
    term.paste_text("€")  # not in Latin-1: a placeholder, never broken bytes
    assert sent[-1].endswith(b"?")

    term.feed_data(b"\x1b[2J\x1b[H")
    assert term.set_encoding("Shift_JIS")
    data = "日本語".encode("shift_jis")
    term.feed_data(data[:3])  # a character split across two reads
    term.feed_data(data[3:])
    assert term.get_text().splitlines()[0] == "日本語"
    term.feed_data(b"\x1b[6n")  # replies are ASCII and pass unchanged
    assert sent[-1] == b"\x1b[1;7R"
    # Backslash stays a backslash (not iconv's JIS-Roman yen), so ST works.
    term.feed_data(b"\x1b]2;C:\\dir\x1b\\ ~")
    assert term.get_title() == "C:\\dir" and term.get_text().splitlines()[0].endswith(" ~")
    term.paste_text("\\")
    assert sent[-1].endswith(b"\\")

    assert term.set_encoding("UTF-8") and term.get_encoding() is None
    term.feed_data("\r\nütf".encode())
    assert term.get_text().splitlines()[1] == "ütf"


def _shown(columns=60):
    term = GtkGhostty.Terminal()
    window = Gtk.Window()
    window.set_default_size(columns * 12 + 5, 203)  # not whole cells, as on macOS
    window.set_child(term)
    window.present()
    _pump(1.0)
    return term, window


def _underlines(term):
    """(x, y, width) of the one-pixel lines drawn, from the render node."""
    _pump(0.2)
    paintable = Gtk.WidgetPaintable.new(term)
    snapshot = Gtk.Snapshot()
    paintable.snapshot(snapshot, term.get_width(), term.get_height())
    text = snapshot.to_node().serialize().get_data().decode()
    found = re.findall(r"bounds: ([\d.]+) ([\d.]+) ([\d.]+) 1;", text)
    return [(float(x), float(y), float(w)) for x, y, w in found]


LINKED = b"see \x1b]8;;https://example.org/x\x1b\\here\x1b]8;;\x1b\\ and https://plain.example\r\n"


def test_an_osc8_link_is_dashed_and_its_extent_is_known():
    term, window = _shown()
    term.feed_data(LINKED)
    cw = term.get_cell_size()[0]
    ok, start, end = term.hyperlink_extent_at(5.5 * cw, 2)
    assert (ok, start, end) == (True, 4, 8)
    assert not term.hyperlink_extent_at(1, 2)[0]
    dashes = _underlines(term)
    assert len(dashes) > 1  # several short dashes
    assert all(4 * cw <= x and x + w <= 8 * cw for x, _y, w in dashes)
    window.destroy()


def test_the_hovered_link_is_underlined_until_cleared():
    term, window = _shown()
    term.feed_data(LINKED)
    cw = term.get_cell_size()[0]
    term.set_hovered_link(2, 13, 33)  # the plain https://plain.example
    solid = [line for line in _underlines(term) if line[2] >= 20 * cw - 1]
    assert solid and solid[0][0] == 13 * cw
    # The OSC 8 link turns solid too when it is the hovered one.
    term.set_hovered_link(2, 4, 8)
    lines = _underlines(term)
    assert (4 * cw, lines[0][1], 4 * cw) in lines and len(lines) == 1
    term.clear_hovered_link()
    assert all(w < 4 * cw for _x, _y, w in _underlines(term))
    window.destroy()


def test_the_hovered_link_stays_with_its_text_when_output_scrolls():
    term, window = _shown()
    rows = term.get_rows()
    ch = term.get_cell_size()[1]
    term.feed_data(b"\r\n" * (rows - 1) + LINKED.rstrip(b"\r\n"))  # link on the last row
    term.set_hovered_link((rows - 0.5) * ch, 13, 33)
    before = [line for line in _underlines(term) if line[2] > 50]
    term.feed_data(b"\r\nnext")  # the screen scrolls up one row
    after = [line for line in _underlines(term) if line[2] > 50]
    assert before and after and before[0][1] - after[0][1] == ch  # one row up
    window.destroy()


def _hits(term, count, backwards=True):
    return [term.search_find(backwards) and term.get_selected_text() for _ in range(count)]


# After Kwi's terminalsearchtest.cpp.
def test_search_goes_round_in_both_directions():
    term = make()
    term.feed_data(b"alpha\r\nALPHA\r\nAlpha\r\n")
    assert term.search_set_pattern("alpha", False, False)
    assert _hits(term, 4) == ["Alpha", "ALPHA", "alpha", "Alpha"]
    assert _hits(term, 2, backwards=False) == ["alpha", "ALPHA"]


def test_search_keeps_its_place_while_output_goes_on():
    term = make(40, 5)
    term.feed_data(b"marker\r\nMARKER\r\nMarker\r\n")
    term.search_set_pattern("marker", False, False)
    found = _hits(term, 1)
    for n in range(50):
        term.feed_data(b"other output\r\n\x1b]2;title %d\x07" % n)
    found += _hits(term, 1)
    term.feed_data(b"more\r\n" * 50)
    assert found + _hits(term, 1) == ["Marker", "MARKER", "marker"]


def test_search_after_the_lines_were_broken_anew():
    term = make(30, 6)
    term.feed_data("prefix 界é needle suffix\r\nother text".encode())
    term.search_set_pattern("界é needle", False, False)
    assert _hits(term, 1) == ["界é needle"]
    term.set_grid_size(8, 8)
    assert _hits(term, 1) == ["界é needle"]


def test_search_forgets_what_left_the_history():
    term = make(40, 3)
    term.set_scrollback_lines(10)
    term.feed_data(b"MARKER old\r\n")
    term.search_set_pattern("marker", False, False)
    assert _hits(term, 1) == ["MARKER"]
    term.feed_data(b"ordinary output\r\n" * 3000 + b"marker kept\r\n")
    assert _hits(term, 3) == ["marker"] * 3


def test_search_is_on_the_screen_that_is_shown():
    term = make()
    term.feed_data(b"primary marker")
    term.search_set_pattern("primary", False, False)
    assert _hits(term, 1) == ["primary"]
    term.feed_data(b"\x1b[?1049h\x1b[2J\x1b[Halternate marker")
    assert _hits(term, 1) == [False]
    term.search_set_pattern("alternate", False, False)
    assert _hits(term, 1) == ["alternate"]
    term.feed_data(b"\x1b[?1049l")
    term.search_set_pattern("primary", False, False)
    assert _hits(term, 1) == ["primary"]
    term.feed_data(b"\x1bcnew text")
    assert _hits(term, 1) == [False]


def _wrapped(term, column, row):
    width, height = term.get_cell_size()
    return tuple(term.get_wrapped_line_at((column + 0.5) * width, (row + 0.5) * height))


# No window for these: ten columns are fewer than one can have on Windows.
def test_a_wrapped_line_is_whole():
    term = make(10, 4)
    term.feed_data(b"before\r\nhttps://ab/path/to/file.html\r\nafter")
    # 30 characters in three rows, from each of them.
    text = "https://ab\n/path/to/f\nile.html"
    assert _wrapped(term, 3, 1) == (text, 1, 3)
    term.scroll_lines(-1)
    assert [_wrapped(term, 4, row) for row in range(4)] == [("before", 0, 4), (text, 0, 4), (text, 1, 4), (text, 2, 4)]
    term.scroll_to_bottom()
    # Begun above what is in view, and gone on below it.
    term.feed_data(b"\r\nx\r\ny")
    assert _wrapped(term, 0, 0) == (text, 2, 0)
    term.scroll_lines(-10)
    term.feed_data(b"")
    term.set_grid_size(10, 4)
    assert _wrapped(term, 0, 3)[1] == 2 and _wrapped(term, 0, 3)[0] == text


def test_the_guides_example_finds_wrapped_links():
    """The Python of docs/FROM_VTE.md, as it stands there."""
    guide = (Path(__file__).parents[1] / "docs" / "FROM_VTE.md").read_text(encoding="utf-8")
    example = re.search(r"```python\n(URL = .*?)```", guide, re.S).group(1)
    term = make(10, 6)
    names = {"re": re, "Gtk": Gtk, "terminal": term}
    exec(example, names)   # connects its handlers, too
    term.feed_data(b"see https://ab/path/to/file.html now\r\n\x1b]8;;https://cd/\x07text\x1b]8;;\x07")
    width, height = term.get_cell_size()

    def at(column, row):
        return (column + 0.5) * width, (row + 0.5) * height

    for column, row in ((4, 0), (0, 1), (1, 3)):
        assert names["link_at"](term, *at(column, row)) == ("https://ab/path/to/file.html", (row, 4, 4, 2)), row
    assert names["link_at"](term, *at(3, 3)) is None and names["link_at"](term, *at(0, 0)) is None
    assert names["link_at"](term, *at(2, 4)) == ("https://cd/", (0, 0, 1, 4))
    assert term.emit("select-word", *at(5, 1)) and term.get_selected_text() == "https://ab/path/to/file.html"
    assert not term.emit("select-word", *at(0, 0))


def test_blanks_where_a_line_was_wrapped_are_its_own():
    term = make(10, 4)
    for printed, text in (("a file    name", "a file    \nname"), ("a file na界", "a file na\n界"),
                          ("a file n 界", "a file n \n界"), ("a file    界", "a file    \n界")):
        term.reset()
        term.feed_data(printed.encode())
        assert _wrapped(term, 0, 0)[0] == text


def test_a_line_that_ends_at_the_edge_is_not_joined():
    term = make(10, 4)
    term.feed_data(b"0123456789\r\nnext")
    assert _wrapped(term, 0, 0)[0] == "0123456789" and _wrapped(term, 0, 1)[0] == "next"


def test_programs_that_ask_hear_of_a_dark_or_light_theme():
    term = make()
    replies = []
    term.connect("reply", lambda _t, data: replies.append(data.get_data()))
    term.set_colors(_rgba("white"), _rgba("black"), None, None)
    term.set_colors(_rgba("black"), _rgba("white"), None, None)
    assert replies == [], "not asked"
    term.feed_data(b"\x1b[?2031h")
    term.set_colors(_rgba("white"), _rgba("black"), None, None)
    term.set_colors(_rgba("yellow"), _rgba("#101010"), None, None)   # as dark
    term.set_colors(_rgba("black"), _rgba("white"), None, None)
    assert replies == [b"\x1b[?997;1n", b"\x1b[?997;2n"]
    term.feed_data(b"\x1b[?2031l")
    term.set_colors(_rgba("white"), _rgba("black"), None, None)
    assert len(replies) == 2


def test_paused_progress_keeps_its_place():
    term = make()
    term.feed_data(b"\x1b]9;4;1;42\x07\x1b]9;4;4\x07")
    assert term.get_progress() == 42
    term.feed_data(b"\x1b]9;4;4;50\x07")
    assert term.get_progress() == 50
    term.feed_data(b"\x1b]9;4;0\x07\x1b]9;4;4\x07")
    assert term.get_progress() == -1


def test_shell_integration_reports_prompts_and_commands():
    term = make(40, 10)
    events = []
    term.connect("shell-prompt", lambda _t: events.append(("prompt",)))
    term.connect("command-started", lambda _t, command: events.append(("started", command)))
    term.connect("command-finished", lambda _t, known, code: events.append(("finished", known, code)))
    # As a shell with integration writes it: prompt, input, output, end.
    term.feed_data(b"\x1b]133;A\x07$ \x1b]133;B\x07make all\r\n"
                   b"\x1b]133;C;cmdline_url=make%20all\x07building\r\n"
                   b"\x1b]133;D;2\x07")
    assert events == [("prompt",), ("started", "make all"), ("finished", True, 2)]

    events.clear()
    term.feed_data(b"\x1b]133;A\x07$ \x1b]133;C\x07\x1b]133;D\x07")  # no command line, no status
    assert events == [("prompt",), ("started", None), ("finished", False, 0)]


def test_desktop_notifications_are_reported():
    term = make()
    notes = []
    term.connect("notification", lambda _t, title, body: notes.append((title, body)))
    term.feed_data(b"\x1b]777;notify;Build;finished\x07")
    term.feed_data(b"\x1b]9;tests passed\x1b\\")
    assert notes == [("Build", "finished"), (None, "tests passed")]


def test_progress_reports_are_kept():
    term = make()
    seen = []
    term.connect("notify::progress-state", lambda *_: seen.append((term.get_progress_state(), term.get_progress())))
    state = GtkGhostty.ProgressState
    assert (term.get_progress_state(), term.get_progress()) == (state.NONE, -1)
    term.feed_data(b"\x1b]9;4;1;40\x07")
    term.feed_data(b"\x1b]9;4;3\x07")
    term.feed_data(b"\x1b]9;4;2;70\x1b\\")
    term.feed_data(b"\x1b]9;4;4;70\x07")
    term.feed_data(b"\x1b]9;4;0\x07")
    assert seen == [(state.NORMAL, 40), (state.INDETERMINATE, -1), (state.ERROR, 70), (state.PAUSED, 70),
                    (state.NONE, -1)]
    for reset in (term.reset, lambda: term.feed_data(b"\x1bc")):   # ours, and a program's (RIS)
        term.feed_data(b"\x1b]9;4;1;90\x07")
        reset()
        assert seen[-2:] == [(state.NORMAL, 90), (state.NONE, -1)]
    assert term.props.progress == -1 and term.props.progress_state == state.NONE


def test_programs_choose_the_pointer():
    term = make()
    seen = []
    term.connect("notify::pointer-shape", lambda *_: seen.append(term.get_pointer_shape()))
    assert term.get_pointer_shape() == "text" and term.get_cursor().get_name() == "text"
    term.feed_data(b"\x1b]22;pointer\x07")
    assert seen == ["pointer"] and term.get_cursor().get_name() == "pointer"
    term.feed_data(b"\x1b]22;no-such-shape\x07")   # not a pointer: as it was
    term.feed_data(b"\x1b]22;crosshair\x1b\\")
    assert seen == ["pointer", "crosshair"] and term.get_cursor().get_name() == "crosshair"
    for reset in (term.reset, lambda: term.feed_data(b"\x1bc")):   # ours, and a program's (RIS)
        term.feed_data(b"\x1b]22;crosshair\x07")
        reset()
        assert seen[-2:] == ["crosshair", "text"] and term.get_cursor().get_name() == "text"


def test_scroll_to_prompt_moves_between_marked_prompts():
    term = make(20, 5)
    scrolled = Gtk.ScrolledWindow()
    scrolled.set_child(term)
    term.set_grid_size(20, 5)
    for n in range(3):
        term.feed_data(b"\x1b]133;A\x07$ cmd%d\r\n" % n)
        term.feed_data(b"".join(b"out%d.%d\r\n" % (n, k) for k in range(20)))
    adjustment = scrolled.get_vadjustment()
    # Each block is a prompt line and 20 lines of output: the prompts are
    # rows 0, 21 and 42, and the view's top lands on them.
    term.scroll_to_prompt(-1)
    assert adjustment.get_value() == 42
    term.scroll_to_prompt(-1)
    assert adjustment.get_value() == 21
    term.scroll_to_prompt(1)
    assert adjustment.get_value() == 42


def test_clear_erases_screen_and_scrollback():
    term = make(columns=20, rows=4)
    term.feed_data(b"".join(b"line %d\r\n" % i for i in range(30)))
    assert "line 29" in term.get_text()
    term.clear()
    assert term.get_text().strip() == ""
    term.feed_data(b"after")
    assert lines(term)[0] == "after"   # the cursor went to the top left


def test_reset_restores_a_clean_terminal():
    term = make(columns=20, rows=4)
    term.feed_data(b"\x1b[31mred\x1b[?1049h\x1b[Halt")
    term.reset()
    assert term.get_text().strip() == ""
    term.feed_data(b"plain")
    assert lines(term)[0] == "plain"   # back on the main screen


def test_context_menu_needs_a_model_and_asks_the_host_first():
    term = make()
    window = Gtk.Window(child=term)
    window.present()
    assert not term.popup_context_menu()           # no model: nothing opens

    seen = []
    term.connect("setup-context-menu", lambda _t, x, y: seen.append((x, y)))
    menu = Gio.Menu()
    menu.append("Copy", "clipboard.copy")
    term.set_context_menu_model(menu)
    assert term.get_property("context-menu-model") is menu
    assert term.popup_context_menu()
    assert len(seen) == 1 and seen[0][0] > 0 and seen[0][1] > 0
    popover = next(c for c in _children(term) if isinstance(c, Gtk.PopoverMenu))
    assert popover.get_menu_model() is menu
    term.set_context_menu_model(None)               # takes the popover away
    assert not any(isinstance(c, Gtk.PopoverMenu) for c in _children(term))
    window.destroy()


def _children(widget):
    child = widget.get_first_child()
    while child is not None:
        yield child
        child = child.get_next_sibling()


def _allocate(term, width, height):
    """Present the terminal in a window of a fixed size and let GTK lay it out."""
    window = Gtk.Window(child=term, default_width=width, default_height=height)
    window.present()
    _wait(lambda: term.get_mapped() and term.get_width() > 0)
    _wait(lambda: False, seconds=0.3)   # a frame or two more
    return window


def _wait(done, seconds=5.0):
    """Run the main loop until done() or the time is up."""
    context = GLib.MainContext.default()
    deadline = GLib.get_monotonic_time() + int(seconds * 1000000)
    while not done() and GLib.get_monotonic_time() < deadline:
        if not context.iteration(False):
            GLib.usleep(10000)
    return done()


def test_padding_shrinks_the_grid_and_shifts_positions():
    term = make()
    window = _allocate(term, 600, 300)
    columns, rows = term.get_columns(), term.get_rows()
    cell_w = term.get_cell_size()[0]
    cell_h = term.get_cell_size()[1]
    term.feed_data(b"abcdefghijklmnop")
    # Without padding: the third cell is "c".
    line, column = term.get_line_at(cell_w * 2 + 1, 1)
    assert column == 2

    term.set_padding(20, 20)
    assert term.props.padding_x == 20 and term.props.padding_y == 20
    # GTK lays out on its next frame: wait for it.
    context = GLib.MainContext.default()
    deadline = GLib.get_monotonic_time() + 3 * 1000000
    while term.get_columns() == columns and GLib.get_monotonic_time() < deadline:
        context.iteration(True)
    assert term.get_columns() == (term.get_width() - 40) // cell_w
    assert term.get_rows() == (term.get_height() - 40) // cell_h
    # The same cell is now 20 px further right and down.
    line, column = term.get_line_at(20 + cell_w * 2 + 1, 20 + 1)
    assert column == 2 and line.startswith("abc")
    # In the padding: clamped to the first cell.
    line, column = term.get_line_at(5, 5)
    assert column == 0
    window.destroy()


def test_an_osc8_link_is_found_whole_inside_padding():
    term = make()
    window = _allocate(term, 600, 300)
    cell_w = term.get_cell_size()[0]
    cell_h = term.get_cell_size()[1]
    term.set_padding(20, 30)
    term.feed_data(b"\r\n" + LINKED)  # on the second row, columns 4 to 8
    y = 30 + cell_h * 1.5
    for column in range(12):
        x = 20 + cell_w * (column + 0.5)
        linked = 4 <= column < 8
        assert (term.hyperlink_at(x, y) is not None) == linked
        assert tuple(term.hyperlink_extent_at(x, y)) == ((True, 4, 8) if linked else (False, 0, 0))
    window.destroy()


def test_grid_size_is_the_natural_size():
    term = make(columns=60, rows=8)   # make() sets the grid size: the natural size follows
    natural_60 = term.measure(Gtk.Orientation.HORIZONTAL, -1)[1]
    cell = natural_60 // 60
    assert natural_60 == cell * 60
    term.set_grid_size(100, 30)
    natural_100 = term.measure(Gtk.Orientation.HORIZONTAL, -1)[1]
    natural_h = term.measure(Gtk.Orientation.VERTICAL, -1)[1]
    assert natural_100 == cell * 100
    assert natural_h % 30 == 0
    term.set_padding(10, 5)
    assert term.measure(Gtk.Orientation.HORIZONTAL, -1)[1] == cell * 100 + 20
    assert term.measure(Gtk.Orientation.VERTICAL, -1)[1] == natural_h + 10


def _render(widget):
    """The widget as drawn, as (width, height, RGBA bytes)."""
    paintable = Gtk.WidgetPaintable.new(widget)
    width, height = widget.get_width(), widget.get_height()
    snapshot = Gtk.Snapshot()
    paintable.snapshot(snapshot, width, height)
    node = snapshot.to_node()
    texture = widget.get_native().get_renderer().render_texture(node, None)
    downloader = Gdk.TextureDownloader.new(texture)
    downloader.set_format(Gdk.MemoryFormat.R8G8B8A8)
    data, stride = downloader.download_bytes()
    return texture.get_width(), texture.get_height(), data.get_data(), stride


def _pixel(image, x, y):
    width, height, data, stride = image
    offset = y * stride + x * 4
    return tuple(data[offset:offset + 4])


def test_kitty_graphics_image_is_drawn():
    term = make()
    window = _allocate(term, 600, 300)
    cell_w = term.get_cell_size()[0]
    cell_h = term.get_cell_size()[1]
    # A 2x2 red RGBA image, shown over 4 columns and 2 rows at the cursor (top left).
    red = base64.b64encode(bytes([255, 0, 0, 255]) * 4).decode()
    term.feed_data(f"\x1b_Ga=T,f=32,s=2,v=2,c=4,r=2,q=2;{red}\x1b\\".encode())
    _wait(lambda: False, seconds=0.3)
    image = _render(term)
    inside = _pixel(image, cell_w * 2, cell_h)            # in the 4x2 cells
    outside = _pixel(image, cell_w * 8, cell_h * 4)       # well away from them
    assert inside[0] > 200 and inside[1] < 60 and inside[2] < 60, inside
    assert not (outside[0] > 200 and outside[1] < 60), outside
    window.destroy()


def test_kitty_graphics_png_is_decoded_and_drawn():
    term = make()
    window = _allocate(term, 600, 300)
    cell_w = term.get_cell_size()[0]
    cell_h = term.get_cell_size()[1]
    # A 4x4 blue PNG (what kitten icat and most tools send: f=100).
    blue = Gdk.MemoryTexture.new(4, 4, Gdk.MemoryFormat.R8G8B8A8, GLib.Bytes.new(bytes([0, 0, 255, 255]) * 16), 16)
    png = base64.b64encode(blue.save_to_png_bytes().get_data()).decode()
    term.feed_data(f"\x1b_Ga=T,f=100,c=4,r=2,q=2;{png}\x1b\\".encode())
    _wait(lambda: False, seconds=0.3)
    inside = _pixel(_render(term), cell_w * 2, cell_h)
    assert inside[2] > 200 and inside[0] < 60 and inside[1] < 60, inside
    window.destroy()


def test_a_new_font_on_the_same_grid_still_sizes_images():
    """The grid stays 80x24 while the font changes (a window sized to the
    grid): images are still placed with the new cell size."""
    term = make(columns=80, rows=24)
    term.set_font_desc(Pango.FontDescription.from_string("Monospace 14"))
    window = Gtk.Window(child=term)
    window.present()
    _wait(lambda: term.get_mapped() and term.get_width() > 0)
    _wait(lambda: False, seconds=0.3)
    cell_w, cell_h = term.get_cell_size()
    red = base64.b64encode(bytes([255, 0, 0, 255]) * 4).decode()
    term.feed_data(f"\x1b_Ga=T,f=32,s=2,v=2,c=4,r=2,q=2;{red}\x1b\\".encode())
    _wait(lambda: False, seconds=0.3)
    inside = _pixel(_render(term), cell_w * 2, cell_h)
    assert inside[0] > 200 and inside[1] < 60, inside
    window.destroy()


def test_kitty_graphics_from_a_temporary_file():
    """t=t: the program writes the image to a temporary file (the name must
    say tty-graphics-protocol) and the terminal reads and deletes it."""
    import os
    import tempfile
    term = make()
    window = _allocate(term, 600, 300)
    cell_w, cell_h = term.get_cell_size()
    fd, path = tempfile.mkstemp(prefix="tty-graphics-protocol-", dir=GLib.get_tmp_dir())
    os.write(fd, bytes([0, 200, 0, 255]) * 4)   # 2x2 green RGBA
    os.close(fd)
    name = base64.b64encode(path.encode()).decode()
    term.feed_data(f"\x1b_Ga=T,t=t,f=32,s=2,v=2,c=4,r=2,q=2;{name}\x1b\\".encode())
    _wait(lambda: False, seconds=0.3)
    inside = _pixel(_render(term), cell_w * 2, cell_h)
    assert inside[1] > 150 and inside[0] < 60 and inside[2] < 60, inside
    assert not os.path.exists(path), "the terminal deletes the temporary file"
    window.destroy()


def test_a_selection_goes_when_its_text_changes_and_not_otherwise():
    term = make(20, 5)
    term.feed_data(b"\x1b[Hsame\r\nother")
    term.select_all()
    term.feed_data(b"\x1b[Hsame\r\nother")  # drawn again
    _pump(0.1)
    assert term.get_selected_text() == "same\nother"
    term.feed_data(b"\x1b[Hnew!")
    _pump(0.1)
    assert not term.has_selection()
    # Output below a selection leaves it alone, also as it scrolls away.
    term.search_set_pattern("other", False, True)
    assert term.search_find(True)
    term.feed_data(b"\x1b[5;1H" + b"more\r\n" * 20)
    _pump(0.1)
    assert term.get_selected_text() == "other"


def test_copying_right_after_a_change_does_not_copy_the_new_text():
    term = make(20, 5)
    term.feed_data(b"picked")
    term.select_all()
    term.feed_data(b"\x1b[Hchanged")
    term.copy_clipboard()  # before the main loop had a chance to look
    assert not term.has_selection()


def test_output_stays_fast_with_a_long_history_selected():
    def feed(select):
        term = make(80, 24)
        term.set_scrollback_lines(50000)
        term.feed_data(b"some text that fills the line a bit\r\n" * 40000)
        if select:
            term.select_all()
        start = GLib.get_monotonic_time()
        for _ in range(300):
            term.feed_data(b"one more line\r\n" * 20)
            GLib.MainContext.default().iteration(False)
        return (GLib.get_monotonic_time() - start) / 1e6

    plain, selected = feed(False), feed(True)
    assert selected < plain + 1.0, (plain, selected)


def test_mouse_copy_and_paste_settings():
    term = make()
    assert not term.props.copy_on_select and not term.props.right_click_paste
    term.props.copy_on_select = term.props.right_click_paste = True
    assert term.get_copy_on_select() and term.get_right_click_paste()


def test_unsafe_pastes_ask_the_host_first():
    term = make()
    window = Gtk.Window(child=term)
    window.present()
    asked, sent = [], []
    answer = [True]

    def on_unsafe(_term, text):
        asked.append(text)
        return answer[0]

    def paste(text):
        asked.clear()
        sent.clear()
        term.get_clipboard().set(text)
        term.paste_clipboard()
        _pump(0.2)
        return list(asked), b"".join(sent)

    term.connect("input", lambda _t, data: sent.append(data.get_data()))
    term.connect("unsafe-paste", on_unsafe)
    assert paste("one line") == ([], b"one line")
    assert paste("a\nb") == (["a\nb"], b"")
    answer[0] = False
    assert paste("a\n") == (["a\n"], b"a\r")
    # The program marks pastes: line breaks are safe, ending the mark is not.
    answer[0] = True
    term.feed_data(b"\x1b[?2004h")
    assert paste("a\nb")[0] == []
    assert paste("a\x1b[201~b") == (["a\x1b[201~b"], b"")
    window.destroy()


# Rows are drawn again only when they changed. Whatever a program does, the
# picture must be the one a terminal shows that gets the same output at once.

@pytest.fixture(scope="module")
def two_terminals():
    terms = [make(24, 8), make(24, 8)]
    box = Gtk.Box()
    for term in terms:
        term.set_cursor_blink(False)
        term.set_size_request(300, 200)
        box.append(term)
    window = Gtk.Window(child=box)
    window.present()
    assert _wait(lambda: all(term.get_mapped() and term.get_width() > 0 for term in terms))
    yield terms
    window.destroy()


def _draw(term):
    """Wait until the terminal was drawn once more."""
    drawn = []
    clock = term.get_frame_clock()
    handler = clock.connect("after-paint", lambda _clock: drawn.append(True))
    term.queue_draw()
    done = _wait(lambda: drawn)
    clock.disconnect(handler)
    assert done, "no frame"


def _difference(terms):
    """Where the pictures of two terminals of one size differ, or None."""
    (width, height, one, stride), (*size, other, other_stride) = map(_render, terms)
    if [width, height, stride] != [*size, other_stride]:
        return "sizes"
    if one == other:
        return None
    points = [(i % stride // 4, i // stride) for i in range(0, len(one), 4) if one[i:i + 4] != other[i:i + 4]]
    if not points:
        return None
    xs, ys = zip(*points)
    return f"{len(points)} pixels of {width}x{height}, x {min(xs)}-{max(xs)}, y {min(ys)}-{max(ys)}"


def _assert_same_picture(terms, pieces):
    """One terminal draws after every piece, the other gets them all at once."""
    begin = b"\x1bc\x1b]104\x1b\\\x1b]110\x1b\\\x1b]111\x1b\\\x1b]112\x1b\\"
    end = b"\x1b[?2026l\x1b[?25l"   # the cursor differs: one terminal has the focus
    pieces = [piece.encode() for piece in pieces]
    for piece in [begin, *pieces, end]:
        terms[0].feed_data(piece)
        _draw(terms[0])
    terms[1].feed_data(begin + b"".join(pieces) + end)
    # On macOS a frame may end before the window was drawn, so look more than
    # once. A row that was missed stays as it is however often it is drawn.
    deadline = GLib.get_monotonic_time() + 2000000
    while True:
        for term in terms:
            _draw(term)
        difference = _difference(terms)
        if difference is None:
            return
        assert GLib.get_monotonic_time() < deadline, (difference, pieces)


RED_TEXT, BLUE_BACK = "\x1b]10;#ff0000\x1b\\", "\x1b]11;#0000ff\x1b\\"


@pytest.mark.parametrize("pieces", [
    ["hello", RED_TEXT],
    [RED_TEXT, "hello", "\x1b]110\x1b\\"],
    ["hello", BLUE_BACK],
    ["\x1b[7mhello", BLUE_BACK],
    [BLUE_BACK, "\x1b[7mhello", "\x1b]111\x1b\\"],
    ["hello", "\x1b[?5h"],
    ["\x1b[31mhello", "\x1b]4;1;#00ff00\x1b\\"],
], ids=["text", "text restored", "background", "background, inverse", "background restored, inverse",
        "reversed screen", "palette"])
def test_text_on_the_screen_follows_the_colours(two_terminals, pieces):
    _assert_same_picture(two_terminals, pieces)


def _random_piece(rng):
    """Some output. No combining character begins a piece: libghostty-vt 1.1.0
    does not mark the row of one that comes later than its letter."""
    text = "".join(rng.choice("abc 漢éب🧪❤─█") for _ in range(rng.randint(1, 12)))
    colour = f"#{rng.randrange(1 << 24):06x}"
    return rng.choice([
        text, text, text,
        f"\x1b[{rng.randint(1, 8)};{rng.randint(1, 24)}H",
        f"\x1b[{rng.randint(1, 5)}{rng.choice('ABCDEFGLMPX@STbIZ')}",
        f"\x1b[{rng.randint(0, 2)}{rng.choice('JK')}",
        f"\x1b[{rng.choice(['0', '1', '3', '4', '7', '31', '44', '38;2;9;200;30', '4:3', '8', '9', '53'])}m",
        "\r\n" * rng.randint(1, 4),
        rng.choice(["\r", "\b", "\t", "\x1bM", "\x1bD", "\x1bE", "\x1b7", "\x1b8", "\x1b#8"]),
        f"\x1b[{rng.randint(1, 4)};{rng.randint(5, 8)}r",
        f"\x1b[?{rng.choice([5, 6, 7, 25, 47, 1047, 1049, 69, 2026])}{rng.choice('hl')}",
        f"\x1b[4{rng.choice('hl')}",
        f"\x1b]8;;{rng.choice(['', 'http://x.y/1', 'http://x.y/2'])}\x1b\\",
        f"\x1b]4;{rng.randint(1, 7)};{colour}\x1b\\",
        f"\x1b]1{rng.randint(0, 2)};{colour}\x1b\\",
        rng.choice(["\x1b]104\x1b\\", "\x1b]110\x1b\\", "\x1b]111\x1b\\"]),
        "\x1b(0qqx\x1b(B",
    ])


@pytest.mark.parametrize("seed", range(40))
def test_where_output_is_split_does_not_change_the_picture(two_terminals, seed):
    rng = random.Random(seed)
    pieces = [_random_piece(rng) for _ in range(rng.randint(3, 14))]
    _assert_same_picture(two_terminals, pieces)
