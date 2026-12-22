# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright 2026 mFat <newmfat@gmail.com> and the gtkghostty contributors
"""tools/check_api.py notices what breaks callers, and lets additions pass."""

from __future__ import annotations

import subprocess
import sys

import pytest
from test_stubs import ROOT, _built_gir


def check(old, new):
    done = subprocess.run([sys.executable, str(ROOT / "tools" / "check_api.py"), str(old), str(new)],
                          capture_output=True, text=True)
    return done.returncode, done.stdout + done.stderr


@pytest.fixture
def gir():
    path = _built_gir()
    if path is None:
        pytest.skip("no built GtkGhostty-1.gir next to the typelib")
    return path


def edited(gir, tmp_path, start, old, new):
    """A copy with the first @old after @start replaced."""
    text = gir.read_text(encoding="utf-8")
    at = text.index(old, text.index(start))
    copy = tmp_path / "edited.gir"
    copy.write_text(text[:at] + new + text[at + len(old):], encoding="utf-8")
    return copy


def test_the_same_api_is_compatible(gir):
    code, output = check(gir, gir)
    assert code == 0 and " 0 added, 0 incompatible" in output


BREAKS = [
    ("a removed method", '<method name="select_all"', 'name="select_all"', 'name="select_everything"',
     "method select_all: removed"),
    ("a changed parameter", '<method name="scroll_lines"', 'name="gint" c:type="int"', 'name="gint64" c:type="gint64"',
     "parameter lines: type was"),
    ("a renamed parameter", '<method name="scroll_lines"', 'name="lines"', 'name="rows"', "parameter lines: name was"),
    ("a signal's return type", '<glib:signal name="unsafe-paste"', 'name="gboolean"', 'name="none"', "returns was"),
    ("a property that became read-only", '<property name="copy-on-select"', 'writable="1"', 'writable="0"',
     "writable was 1, is 0"),
    ("a renumbered enumeration", '<member name="ibeam"', 'value="1"', 'value="4"', "value was 1, is 4"),
    ("a result that can now be NULL", '<method name="get_text"', 'transfer-ownership="full"',
     'transfer-ownership="full" nullable="1"', "return nullable was 0, is 1"),
    ("a result the caller must now free", '<method name="get_title"', 'transfer-ownership="none"',
     'transfer-ownership="full"', "return transfer was none, is full"),
]


@pytest.mark.parametrize("start, old, new, message", [b[1:] for b in BREAKS], ids=[b[0] for b in BREAKS])
def test_a_break_is_noticed(gir, tmp_path, start, old, new, message):
    code, output = check(gir, edited(gir, tmp_path, start, old, new))
    assert code == 1 and message in output, output


def test_additions_pass(gir, tmp_path):
    # As seen from an older version without the method.
    text = gir.read_text(encoding="utf-8")
    start = text.index('<method name="select_all"')
    end = text.index("</method>", start) + len("</method>")
    older = tmp_path / "older.gir"
    older.write_text(text[:start] + text[end:], encoding="utf-8")
    code, output = check(older, gir)
    assert code == 0 and " 1 added, 0 incompatible" in output, output
