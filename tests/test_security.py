# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright 2026 mFat <newmfat@gmail.com> and the gtkghostty contributors
"""What hostile output must not get: files, the title typed back, what is on
the screen, or all of the memory. And pastes that pretend to have ended.

See "Security" in docs/DESIGN.md. Needs a display (Xvfb is fine).
"""

from __future__ import annotations

import atexit
import base64
import os
import shutil
import subprocess
import sys
import tempfile

# A temporary folder of its own, before GLib looks for it, so that what is
# beside it is outside. Not in /tmp: libghostty-vt takes all of that, and
# /dev/shm, for temporary, whatever folder it is given.
PLACE = tempfile.mkdtemp(prefix="gtkghostty-security-", dir="/var/tmp" if os.path.isdir("/var/tmp") else None)
atexit.register(shutil.rmtree, PLACE, True)
tempfile.tempdir = os.path.join(PLACE, "tmp")
os.environ.update(dict.fromkeys(("TMPDIR", "TEMP", "TMP"), tempfile.tempdir))   # the last two are Windows'
os.mkdir(tempfile.tempdir)

import gi
import pytest

gi.require_version("Gtk", "4.0")
gi.require_version("GtkGhostty", "1")
from gi.repository import GLib, Gtk, GtkGhostty  # noqa: E402

Gtk.init()


@pytest.fixture()
def term():
    terminal = GtkGhostty.Terminal()
    terminal.set_grid_size(80, 24)
    terminal.replies, terminal.typed = bytearray(), bytearray()
    terminal.connect("reply", lambda _t, data: terminal.replies.extend(data.get_data()))
    terminal.connect("input", lambda _t, data: terminal.typed.extend(data.get_data()))
    return terminal


def answers(term, output):
    """All that is sent back for output, up to the answer to a question after it."""
    term.replies.clear()
    term.feed_data(output + b"\x1b[5n")
    assert term.replies.endswith(b"\x1b[0n"), bytes(term.replies)
    return bytes(term.replies.removesuffix(b"\x1b[0n"))


PIXELS = bytes([0, 200, 0, 255]) * 4   # 2x2


def image(path, medium):
    """Shows a file as a picture, and has the terminal say how that went."""
    name = base64.b64encode(os.fsencode(path)).decode()
    return f"\x1b_Ga=T,i=7,t={medium},f=32,s=2,v=2;{name}\x1b\\".encode()


@pytest.fixture()
def files():
    """A picture outside the temporary folder, in one whose name begins the same."""
    assert GLib.get_tmp_dir() == tempfile.tempdir
    folder = os.path.join(PLACE, "tmp-not")
    os.mkdir(folder)
    path = os.path.join(folder, "tty-graphics-protocol-secret")
    with open(path, "wb") as f:
        f.write(PIXELS)
    yield path
    shutil.rmtree(folder)


def temporary(suffix=""):
    return os.path.join(GLib.get_tmp_dir(), f"tty-graphics-protocol-{os.getpid()}{suffix}")


def test_a_temporary_picture_is_read_so_the_refusals_below_mean_something(term):
    with open(temporary(), "wb") as f:
        f.write(PIXELS)
    assert answers(term, image(temporary(), "t")) == b"\x1b_Gi=7;OK\x1b\\"


@pytest.mark.parametrize("medium", ["f", "t"])
def test_a_file_a_program_names_is_not_read(term, files, medium):
    answer = answers(term, image(files, medium))
    assert answer.startswith(b"\x1b_Gi=7;E") and b"OK" not in answer, answer
    assert os.path.exists(files), "nor deleted, as temporary ones are"


def test_nor_through_the_temporary_folder(term, files):
    link = temporary("-link")
    try:
        os.symlink(files, link)
    except OSError:
        pytest.skip("Windows lets only some users make symbolic links")
    try:
        for path in (link, os.path.join(GLib.get_tmp_dir(), os.path.relpath(files, GLib.get_tmp_dir()))):
            answer = answers(term, image(path, "t"))
            assert b"OK" not in answer and answer.startswith(b"\x1b_Gi=7;E"), (path, answer)
        assert os.path.exists(files)
    finally:
        if os.path.lexists(link):
            os.unlink(link)


def test_other_temporary_files_are_not_read(term):
    fd, path = tempfile.mkstemp(prefix="someone-elses-", dir=GLib.get_tmp_dir())
    os.write(fd, PIXELS)
    os.close(fd)
    try:
        assert b"OK" not in answers(term, image(path, "t"))
        assert os.path.exists(path)
    finally:
        os.unlink(path)


def test_what_a_program_set_is_not_typed_back(term):
    evil = b"touch owned"
    answer = answers(term, b"\x1b]2;" + evil + b"\x07\x1b]1;" + evil + b"\x07"
                     b"\x1b[21t\x1b[20t"                          # the title, the icon's
                     b"\x1b]7;file:///" + evil.replace(b" ", b"%20") + b"\x07"
                     b"\x1b]8;;https://" + evil.replace(b" ", b"") + b"\x07x\x1b]8;;\x07"
                     b"\x05\x1b[>q\x1b[c\x1b[>c\x1b[=c"           # who are you
                     b"\x1bP$q\"q\x1b\\\x1bP$qtouch owned\x1b\\"  # settings, and one there is not
                     b"\x1bP+q746f756368206f776e6564\x1b\\")      # a capability of that name
    assert b"touch" not in answer and b"owned" not in answer, answer
    assert b"\r" not in answer and b"\n" not in answer, answer
    assert not term.typed


def test_what_is_on_the_screen_is_not_told(term):
    for question in (b"\x1b[1;1;1;1;1;6*y", b"\x1b[31#y\x1b[1;1;1;1;1;6*y"):
        assert answers(term, b"\x1b[Hsecret" + question) == b""


FLOOD = r"""
import base64, resource, sys
sys.path.insert(0, sys.argv[1])
import gi
gi.require_version("Gtk", "4.0"); gi.require_version("GtkGhostty", "1")
from gi.repository import GLib, Gtk, GtkGhostty
Gtk.init()
term = GtkGhostty.Terminal()
term.set_grid_size(80, 24)
def peak():
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024
before = peak()
began = int(next(line for line in open("/proc/self/status") if line.startswith("VmRSS")).split()[1]) // 1024
piece = b"A" * (1 << 20)
kind = sys.argv[2]
if kind == "endless":         # a string that never ends
    for start in (b"\x1b]2;", b"\x1b]52;c;", b"\x1b]8;;", b"\x1b_Gf=32,s=9000,v=9000,m=1;", b"\x1bP$q", b"\x1b^"):
        term.feed_data(start)
        for _ in range(100):
            term.feed_data(piece)
        term.feed_data(b"\x1b\\")
elif kind == "images":        # 200 pictures of 4 MB
    data = base64.b64encode(bytes(1024 * 1024 * 3))
    for n in range(1, 201):
        chunks = [data[i:i + 4096] for i in range(0, len(data), 4096)]
        out = b"\x1b_Ga=T,q=2,f=24,s=1024,v=1024,i=%d,m=1;" % n + chunks[0] + b"\x1b\\"
        out += b"".join(b"\x1b_Gm=1;" + c + b"\x1b\\" for c in chunks[1:-1]) + b"\x1b_Gm=0;" + chunks[-1] + b"\x1b\\"
        term.feed_data(out)
elif kind == "bomb":          # 600 MB of zeros, packed
    import zlib
    packer = zlib.compressobj(9)
    data = b"".join(packer.compress(bytes(1 << 20)) for _ in range(600)) + packer.flush()
    data = base64.b64encode(data)
    term.feed_data(b"\x1b_Ga=T,q=2,o=z,f=24,s=14481,v=14481,m=1;" + data[:4096] + b"\x1b\\")
    for i in range(4096, len(data), 4096):
        term.feed_data(b"\x1b_Gm=1;" + data[i:i + 4096] + b"\x1b\\")
    term.feed_data(b"\x1b_Gm=0;\x1b\\")
elif kind == "links":         # each cell another
    for n in range(300000):
        term.feed_data(b"\x1b]8;id=%d;https://example.com/%d\x07x" % (n, n))
if kind in ("images", "bomb"):   # that the last one was not just ignored
    replies = bytearray()
    term.connect("reply", lambda _t, data: replies.extend(data.get_data()))
    term.feed_data(b"\x1b_Ga=q,i=1,f=24,s=1,v=1;AAAA\x1b\\")
    assert replies == b"\x1b_Gi=1;OK\x1b\\", replies
term.feed_data(b"\x18\x1b[H\x1b[2Jalive")
assert term.get_text().strip().endswith("alive"), term.get_text()[-200:]
now = int(next(line for line in open("/proc/self/status") if line.startswith("VmRSS")).split()[1]) // 1024
print(now - began, peak() - before)
"""


# Unpacking the bomb takes up to libghostty-vt's limit for one picture, for a moment.
@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="reads /proc")
@pytest.mark.parametrize("kind, most", [("endless", 250), ("images", 250), ("bomb", 450), ("links", 400)])
def test_a_flood_does_not_fill_the_memory(kind, most):
    done = subprocess.run([sys.executable, "-W", "ignore", "-c", FLOOD, os.path.dirname(__file__), kind],
                          capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, done.stderr[-2000:]
    kept, peak = map(int, done.stdout.split()[-2:])
    print(kind, kept, peak, "MB")
    assert kept < 150 and peak < most, f"{kept} MB, {peak} at most"


END = "\x1b[201~"


@pytest.mark.parametrize("text", [
    f"a{END}\nrm", f"a\x1b[20{END}1~\nrm", "a\x9b201~\nrm", "a\u009b201~\nrm", f"{END}{END}rm\n",
    "a\x1b\x00[201~\nrm", "a\x1b\u200b[201~\nrm", "a\x1b[0201~\nrm", "a\x1b[201;1~\nrm",
], ids=["plain", "nested", "one byte", "one character", "twice", "a zero", "invisible", "leading zero", "more numbers"])
def test_a_paste_cannot_pretend_to_have_ended(term, text):
    term.feed_data(b"\x1b[?2004h")
    if "\x9b" in text:
        text = text.encode("latin-1", "ignore").decode("utf-8", "ignore") or text
    term.paste_text(text)
    pasted = bytes(term.typed)
    assert pasted.startswith(b"\x1b[200~") and pasted.endswith(b"\x1b[201~")
    inside = pasted[6:-6]
    assert b"\x1b" not in inside, pasted
    assert b"\x9b" not in inside.replace(b"\xc2\x9b", b"")


def test_an_unmarked_paste_has_no_control_characters(term):
    term.paste_text("a\x03b\x04c\x1a\x1b[Ad\x7f\x15e\x00")
    assert not set(bytes(term.typed)) & set(range(0x20)) and b"\x7f" not in term.typed, bytes(term.typed)
