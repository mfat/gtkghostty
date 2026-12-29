# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright 2026 mFat <newmfat@gmail.com> and the gtkghostty contributors
"""GtkGhosttyPty: real programs on a pseudo terminal, attached to the widget."""

from __future__ import annotations

import os
import shutil
import signal
import subprocess
import sys
from pathlib import Path

import gi
import pytest

gi.require_version("Gtk", "4.0")
gi.require_version("GtkGhostty", "1")
from gi.repository import Gdk, GLib, Gtk, GtkGhostty  # noqa: E402

Gtk.init()
WINDOWS = sys.platform == "win32"


def pump_until(predicate, seconds=10.0):
    context = GLib.MainContext.default()
    deadline = GLib.get_monotonic_time() + int(seconds * 1_000_000)
    while not predicate() and GLib.get_monotonic_time() < deadline:
        context.iteration(False)
    return predicate()


def shell(script_posix, script_windows):
    if WINDOWS:
        return [os.environ.get("ComSpec", "cmd.exe"), "/d", "/q", "/c", script_windows]
    return ["/bin/sh", "-c", script_posix]


def attached(argv, columns=60, rows=10):
    term = GtkGhostty.Terminal()
    term.set_grid_size(columns, rows)
    pty = GtkGhostty.Pty.spawn(argv, None, None, columns, rows)
    exits = []
    pty.connect("exited", lambda _p, status: exits.append(status))
    pty.attach(term)
    return term, pty, exits


def test_output_reaches_the_terminal_and_exit_comes_last():
    outputs = []
    term, pty, exits = attached(shell("printf 'hello from sh\\n'; exit 3", "echo hello from cmd& exit /b 3"))
    pty.connect("output", lambda _p, data: outputs.append((len(exits), data.get_data())))
    assert pty.get_pid() > 0 and pty.is_running()
    assert pump_until(lambda: exits)
    assert exits == [3]
    assert all(seen_exit == 0 for seen_exit, _ in outputs)  # no output after "exited"
    assert "hello from" in term.get_text()
    assert not pty.is_running()


@pytest.mark.skipif(WINDOWS, reason="a pseudo console draws the screen, not every byte")
def test_all_of_a_last_long_output_arrives():
    received = []
    _term, pty, exits = attached([sys.executable, "-c",
                                  "import sys; sys.stdout.buffer.write(b'x' * 2097152)"])
    pty.connect("output", lambda _p, data: received.append(data.get_size()))
    assert pump_until(lambda: exits)
    assert exits == [0] and sum(received) == 2097152


def test_typed_input_reaches_the_program():
    term, pty, exits = attached(shell("read line; echo got:$line", "set /p line=& call echo got:%line%"))
    term.paste_text("abc\n" if not WINDOWS else "abc\r")
    assert pump_until(lambda: exits)
    assert "got:abc" in term.get_text()


def test_the_environment_reaches_the_program():
    env = [f"{key}={value}" for key, value in os.environ.items()] + ["GG_PROBE=über-42"]
    term = GtkGhostty.Terminal()
    term.set_grid_size(60, 10)
    pty = GtkGhostty.Pty.spawn(shell("echo probe:$GG_PROBE", "echo probe:%GG_PROBE%"), env, None, 60, 10)
    exits = []
    pty.connect("exited", lambda _p, status: exits.append(status))
    pty.attach(term)
    assert pump_until(lambda: exits)
    assert "probe:über-42" in term.get_text()


@pytest.mark.skipif(WINDOWS, reason="stty is POSIX")
def test_the_starting_size_reaches_the_program():
    # macOS resets a terminal's size on its first open: lost unless the
    # terminal side is opened before the size is set.
    term, pty, exits = attached(["/bin/sh", "-c", "stty size"], 60, 10)
    assert pump_until(lambda: exits)
    assert "10 60" in term.get_text()


@pytest.mark.skipif(WINDOWS, reason="stty is POSIX")
def test_resize_reaches_the_program():
    term, pty, exits = attached(["/bin/sh", "-c", "sleep 0.3; stty size"], 60, 10)
    term.set_grid_size(77, 13)
    assert pump_until(lambda: exits)
    assert "13 77" in term.get_text()


@pytest.mark.skipif(WINDOWS, reason="SIGHUP status is POSIX")
def test_terminate_hangs_up_the_session():
    term, pty, exits = attached(["/bin/sh", "-c", "sleep 30"])
    pty.terminate()
    assert pump_until(lambda: exits, 5)
    assert exits == [128 + 1]  # SIGHUP


@pytest.mark.skipif(WINDOWS, reason="POSIX process groups")
def test_terminate_right_after_spawn_is_never_lost():
    # SIGHUP goes to the child's process group, which exists only once the
    # child called setsid(); spawn waits for that. Lost 1 in 3 on one CPU.
    for _ in range(20):
        _term, pty, exits = attached(["/bin/sh", "-c", "sleep 30"])
        pty.terminate()
        assert pump_until(lambda: exits, 5)
        assert exits == [128 + 1]


@pytest.mark.skipif(WINDOWS, reason="POSIX write queue")
def test_a_program_that_does_not_read_cannot_block_input():
    # Raw mode first: a line-mode TTY keeps only ~4 KB of an unfinished line.
    term, pty, exits = attached(["/bin/sh", "-c", "stty raw -echo; echo ready; sleep 1; head -c 300000 >/dev/null; echo drained"])
    assert pump_until(lambda: "ready" in term.get_text())
    start = GLib.get_monotonic_time()
    term.paste_text("x" * 300_000)  # far more than the PTY buffer
    assert GLib.get_monotonic_time() - start < 500_000  # returned at once
    assert pump_until(lambda: exits, 15)
    assert "drained" in term.get_text()


@pytest.mark.skipif(WINDOWS, reason="POSIX process groups")
def test_foreground_is_the_shell_at_its_prompt_and_the_job_while_it_runs():
    term, pty, exits = attached(["/bin/sh", "-i"])
    # sh puts itself in the foreground once it is interactive.
    assert pump_until(lambda: pty.get_foreground_pid() == pty.get_pid())
    pty.write_data(b"sleep 30\n")
    assert pump_until(lambda: pty.get_foreground_pid() not in (-1, pty.get_pid()))
    job = pty.get_foreground_pid()

    # Ctrl+C ends the job: back at the prompt. Sent until it takes: a Ctrl+C
    # between the shell's fork and the job's exec reaches the shell's own
    # handler in the child, and the job runs on (bash, the macOS /bin/sh).
    def interrupted():
        pty.write_data(b"\x03")
        return pump_until(lambda: pty.get_foreground_pid() == pty.get_pid(), 1.0)

    assert any(interrupted() for _ in range(10))
    assert job != pty.get_pid()

    # Sent until it takes, too: macOS' shell can miss a hangup that comes just
    # as it goes back to waiting at its prompt (seen once in CI).
    def ended():
        pty.terminate()
        return pump_until(lambda: exits, 1.0)

    assert any(ended() for _ in range(10))
    assert pty.get_foreground_pid() == -1


@pytest.mark.skipif(not WINDOWS, reason="Windows has no foreground process")
def test_foreground_is_unknown_on_windows():
    _term, pty, exits = attached(["cmd.exe", "/c", "ping -n 3 127.0.0.1 >NUL"])
    assert pty.get_foreground_pid() == -1
    assert pump_until(lambda: exits, 10)


@pytest.mark.skipif(WINDOWS, reason="POSIX pseudo terminals")
def test_open_for_a_program_started_elsewhere():
    term = GtkGhostty.Terminal()
    term.set_grid_size(60, 10)
    pty, peer = GtkGhostty.Pty.open(60, 10)
    exits = []
    pty.connect("exited", lambda _p, status: exits.append(status))
    pty.attach(term)
    child = subprocess.Popen(["/bin/sh", "-c", "stty size; echo hello-from-elsewhere; exit 7"],
                             stdin=peer, stdout=peer, stderr=peer, start_new_session=True)
    os.close(peer)
    pty.set_pid(child.pid)
    assert pty.get_pid() == child.pid
    assert pump_until(lambda: child.poll() is not None, 10)
    assert pump_until(lambda: "hello-from-elsewhere" in term.get_text(), 5)
    assert exits == []                   # the caller says when it ended
    pty.child_exited(child.returncode)
    assert pump_until(lambda: exits, 5)
    assert exits == [7]
    assert "10 60" in term.get_text()    # the program saw the pty's size
    assert not pty.is_running()


@pytest.mark.skipif(not WINDOWS, reason="Windows has no pseudo console without a program")
def test_open_is_not_available_on_windows():
    with pytest.raises(GLib.Error):
        GtkGhostty.Pty.open(60, 10)


def echoing():
    """A program that sends every byte back once, and a terminal showing it."""
    term, pty, exits = attached(["/bin/sh", "-c", "stty raw -echo; echo ready; exec cat"])
    assert pump_until(lambda: "ready" in term.get_text())
    return term, pty, exits


def typed(term, *texts):
    for text in texts:
        term.paste_text(text)
    pump_until(lambda: False, 0.5)


@pytest.mark.skipif(WINDOWS, reason="stty and cat are POSIX")
def test_attaching_the_same_terminal_again_changes_nothing():
    term, pty, _exits = echoing()
    pty.attach(term)
    typed(term, "Q")
    assert term.get_text().count("Q") == 1


@pytest.mark.skipif(WINDOWS, reason="stty and cat are POSIX")
def test_attaching_another_terminal_moves_the_program_there():
    first, pty, _exits = echoing()
    second = GtkGhostty.Terminal()
    second.set_grid_size(60, 10)
    pty.attach(second)
    typed(first, "Q")
    typed(second, "Z")
    assert "Q" not in first.get_text() + second.get_text()
    assert "Z" not in first.get_text() and second.get_text().count("Z") == 1
    pty.attach(first)  # and back
    typed(first, "Y")
    assert first.get_text().count("Y") == 1 and "Y" not in second.get_text()


@pytest.mark.skipif(WINDOWS, reason="stty and cat are POSIX")
def test_detach_leaves_the_program_running():
    term, pty, exits = echoing()
    outputs = []
    pty.connect("output", lambda _p, data: outputs.append(data.get_data()))
    pty.detach()
    pty.detach()  # nothing attached: nothing to do
    typed(term, "Q")
    assert outputs == [] and pty.is_running()
    pty.write_data(b"Z")
    assert pump_until(lambda: outputs)
    assert "Z" not in term.get_text()
    pty.attach(term)
    typed(term, "Y")
    assert term.get_text().count("Y") == 1


@pytest.mark.skipif(WINDOWS, reason="stty and cat are POSIX")
def test_the_program_outlives_its_terminal():
    import gc
    import weakref
    term, pty, _exits = echoing()
    gone = []
    weakref.finalize(term, gone.append, True)
    del term
    gc.collect()
    assert gone
    pty.detach()
    second = GtkGhostty.Terminal()
    second.set_grid_size(60, 10)
    pty.attach(second)
    typed(second, "Z")
    assert second.get_text().count("Z") == 1


@pytest.mark.skipif(WINDOWS, reason="POSIX signals")
def test_programs_do_not_inherit_ignored_signals():
    # As when the application is a script's background job.
    before = signal.signal(signal.SIGINT, signal.SIG_IGN)
    try:
        term, pty, exits = attached(["/bin/sh", "-c", "kill -INT $$; echo survived"])
    finally:
        signal.signal(signal.SIGINT, before)
    assert pump_until(lambda: exits)
    assert exits == [128 + signal.SIGINT] and "survived" not in term.get_text()


WITHOUT_STANDARD_STREAMS = """
import os, sys
import gi
gi.require_version("GtkGhostty", "1")
from gi.repository import GLib, GtkGhostty
for number in map(int, sys.argv[1:]):
    os.close(number)
pty = GtkGhostty.Pty.spawn(["/bin/sh", "-c", "test -t 0 && test -t 1 && test -t 2"], None, None, 60, 10)
loop, result = GLib.MainLoop(), []
pty.connect("exited", lambda _p, status: (result.append(status), loop.quit()))
GLib.timeout_add_seconds(20, loop.quit)
loop.run()
os._exit(result[0] if result else 99)
"""


@pytest.mark.skipif(WINDOWS, reason="POSIX descriptors")
@pytest.mark.parametrize("closed", ["0", "1", "2", "0 1 2"])
def test_programs_get_a_terminal_when_the_application_closed_its_own_streams(closed):
    done = subprocess.run([sys.executable, "-W", "ignore", "-c", WITHOUT_STANDARD_STREAMS, *closed.split()],
                          timeout=60)
    assert done.returncode == 0


def cksum(data):
    return subprocess.run(["cksum"], input=data, capture_output=True, check=True).stdout.decode().split()[0]


@pytest.mark.skipif(WINDOWS, reason="stty and cksum are POSIX")
def test_a_large_paste_arrives_complete_and_in_order():
    data = os.urandom(8 << 20)
    term, pty, exits = attached(["/bin/sh", "-c", f"stty raw -echo; echo ready; head -c {len(data)} | cksum"])
    assert pump_until(lambda: "ready" in term.get_text())
    assert pty.write_data(data)
    assert pump_until(lambda: exits, 60)
    assert cksum(data) in term.get_text()


@pytest.mark.skipif(WINDOWS, reason="stty and cksum are POSIX")
def test_input_is_refused_not_dropped_when_too_much_waits(tmp_path):
    chunks = [os.urandom(1 << 20) for _ in range(24)]
    go = tmp_path / "go"
    term, pty, exits = attached(["/bin/sh", "-c", f"stty raw -echo; echo ready; "
                                 f"until [ -e '{go}' ]; do sleep 0.1; done; head -c {24 << 20} | cksum"])
    assert pump_until(lambda: "ready" in term.get_text())
    waiting = list(chunks)
    writable = []

    def write():
        while waiting and pty.write_data(waiting[0]):
            waiting.pop(0)

    def on_writable(_pty):
        writable.append(len(waiting))
        write()

    pty.connect("writable", on_writable)
    write()
    assert 7 <= len(waiting) <= 8     # 16 MiB waits, and a little is in the terminal
    assert not pty.write_data(b"x")   # not even one byte more
    assert not pump_until(lambda: writable, 0.3)
    go.touch()
    assert pump_until(lambda: exits, 60)
    assert writable and not waiting
    assert cksum(b"".join(chunks)) in term.get_text()
    assert not pty.write_data(b"x")   # the program is gone


@pytest.mark.skipif(WINDOWS, reason="stty and wc are POSIX")
def test_a_paste_says_whether_it_was_taken(tmp_path):
    go = tmp_path / "go"
    term, pty, exits = attached(["/bin/sh", "-c", f"stty raw -echo; echo ready; "
                                 f"until [ -e '{go}' ]; do sleep 0.1; done; "
                                 "echo got-$(head -c $(cat '" + str(go) + "') | tr -cd '\\r' | wc -c | tr -d ' ')"])
    assert pump_until(lambda: "ready" in term.get_text())
    line = "x" * (1 << 20)
    lines = 0
    while term.paste_line(line):   # until it is refused, wherever in a line the limit is
        lines += 1
        assert lines < 40
    assert lines >= 16
    assert not term.paste_text("x") and not term.paste_line("")
    assert term.paste_text("")     # nothing to refuse
    # A handler that sends something itself does not hide the refusal.
    term.connect("input", lambda t, data: data.get_data() == b"a" and t.paste_text(""))
    assert not term.paste_text("a")
    (tmp_path / "new").write_text(str(lines * (len(line) + 1)))
    (tmp_path / "new").rename(go)
    assert pump_until(lambda: exits, 60)
    # What was refused left nothing behind: every line that arrived has its Enter.
    assert f"got-{lines}" in term.get_text()
    assert not term.paste_text("x")   # the program is gone


def test_a_paste_without_a_pty_is_taken():
    term, sent = GtkGhostty.Terminal(), []
    term.connect("input", lambda _t, data: sent.append(data.get_data()))
    assert term.paste_text("one") and term.paste_line("two") and term.paste_line("")
    term.feed_data(b"\x1b[?2004h")
    assert term.paste_line("three")
    assert sent == [b"one", b"two\r", b"\r", b"\x1b[200~three\x1b[201~\r"]


# Counts what arrives up to a "Z", from the console in raw mode.
WINDOWS_READER = """
import ctypes, msvcrt, sys
k = ctypes.windll.kernel32
k.ReadConsoleW.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_void_p]
k.SetConsoleMode.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
console = open("CONIN$", "r+b", buffering=0)
handle = msvcrt.get_osfhandle(console.fileno())
assert k.SetConsoleMode(handle, 0x200)
print("ready", flush=True)
buf, n, total = ctypes.create_unicode_buffer(8192), ctypes.c_uint32(), 0
while True:
    assert k.ReadConsoleW(handle, buf, 8192, ctypes.byref(n), None)
    text = buf[:n.value]
    total += text.count("x")
    if "Z" in text:
        break
print("got", total, flush=True)
"""


@pytest.mark.skipif(not WINDOWS, reason="ConPTY")
def test_a_large_paste_arrives_complete_on_windows(tmp_path):
    script = tmp_path / "reader.py"
    script.write_text(WINDOWS_READER)
    term, pty, exits = attached([sys.executable, str(script)])
    assert pump_until(lambda: "ready" in term.get_text(), 20), term.get_text()
    start = GLib.get_monotonic_time()
    assert pty.write_data(b"x" * (2 << 20) + b"Z")
    assert GLib.get_monotonic_time() - start < 500_000
    assert pump_until(lambda: exits, 90), term.get_text()
    assert f"got {2 << 20}" in term.get_text()


@pytest.mark.skipif(not WINDOWS, reason="ConPTY")
def test_a_program_that_does_not_read_cannot_block_input_on_windows():
    # It also ends with input still waiting: "exited" must come all the same.
    term, pty, exits = attached(["cmd.exe", "/d", "/q", "/c", "echo ready& ping -n 4 127.0.0.1 >NUL"])
    assert pump_until(lambda: "ready" in term.get_text(), 20)
    ticks = []
    GLib.timeout_add(20, lambda: ticks.append(GLib.get_monotonic_time()) or not exits)
    start = GLib.get_monotonic_time()
    for _ in range(8):
        assert pty.write_data(b"x" * (1 << 20))
    assert GLib.get_monotonic_time() - start < 500_000
    assert pump_until(lambda: exits, 30)
    assert max(b - a for a, b in zip(ticks, ticks[1:])) < 500_000  # the main loop kept running
    assert not pty.write_data(b"x")


# A program that exits at once, through a conpty.dll whose close is slow.
WINDOWS_SLOW_CLOSE = """
import gi
gi.require_version("GtkGhostty", "1")
from gi.repository import GLib, GtkGhostty
pty = GtkGhostty.Pty.spawn(["cmd.exe", "/d", "/c", "exit 5"], None, None, 60, 10)
loop = GLib.MainLoop()
pty.connect("exited", lambda _p, status: (print("exited", status, flush=True), loop.quit()))
GLib.timeout_add_seconds(30, loop.quit)
loop.run()
"""


@pytest.mark.skipif(not WINDOWS or shutil.which("cl") is None, reason="needs Windows and Visual Studio")
@pytest.mark.parametrize("delay, warns", [(500, False), (4000, True)])
def test_a_slow_console_close_is_waited_for_and_reported(tmp_path, delay, warns):
    source = Path(__file__).parent / "fixtures" / "slow_conpty.c"
    subprocess.run(["cl", "/nologo", "/LD", f"/DDELAY_MS={delay}", str(source), "/Fe:conpty.dll"],
                   cwd=tmp_path, check=True)
    env = dict(os.environ, GTK_GHOSTTY_CONPTY_DLL=str(tmp_path / "conpty.dll"))
    done = subprocess.run([sys.executable, "-c", WINDOWS_SLOW_CLOSE], env=env, capture_output=True,
                          text=True, timeout=60)
    assert "exited 5" in done.stdout, done.stderr
    assert ("ClosePseudoConsole did not return" in done.stderr) == warns, done.stderr


def test_missing_program_is_reported():
    if WINDOWS:
        with pytest.raises(GLib.Error):
            GtkGhostty.Pty.spawn(["no-such-program-xyz.exe"], None, None, 80, 24)
    else:
        exits = []
        pty = GtkGhostty.Pty.spawn(["no-such-program-xyz"], None, None, 80, 24)
        pty.connect("exited", lambda _p, status: exits.append(status))
        assert pump_until(lambda: exits)
        assert exits == [127]


@pytest.mark.skipif(sys.platform == "win32" or not os.path.exists("/proc"), reason="reads /proc")
def test_dropping_a_running_pty_leaves_no_zombie():
    # Issue #1: disposal hung up the child but nothing reaped it.
    pty = GtkGhostty.Pty.spawn(["sleep", "30"], None, None, 40, 10)
    pid = pty.get_pid()
    assert pid > 0
    del pty
    import gc

    gc.collect()

    def gone():
        try:
            with open(f"/proc/{pid}/stat") as stat:
                return stat.read().split(") ")[1][0] not in "RSDTZ"
        except FileNotFoundError:
            return True

    assert pump_until(gone, 5), "child still present (zombie?)"


# Prints for ever, and faster than a terminal takes it.
FLOOD = ["/bin/sh", "-c", "exec yes 'redrawn again and again and again'"]


@pytest.mark.skipif(WINDOWS, reason="the POSIX reader")
def test_endless_output_leaves_time_to_draw():
    # A prompt or a script that redraws without a pause: output came before
    # drawing, so the window stood still and seemed to take no input.
    outputs, turns = [], []
    term, pty, _exits = attached(FLOOD)

    def slowly(_pty, data):
        # A terminal slower than the program: there is always more to read.
        outputs.append(data.get_size())
        GLib.usleep(2000)

    pty.connect("output", slowly)
    assert pump_until(lambda: len(outputs) > 10)

    def drawn():
        turns.append(len(outputs))
        return len(turns) < 20

    GLib.timeout_add(1, drawn, priority=Gdk.PRIORITY_REDRAW)
    assert pump_until(lambda: len(turns) == 20, 5), f"{len(turns)} turns to draw"
    assert turns[-1] > turns[0]  # and the output goes on
    pty.terminate()


@pytest.mark.skipif(WINDOWS, reason="the POSIX reader")
def test_endless_drawing_leaves_time_to_read():
    outputs = []
    term, pty, _exits = attached(FLOOD)
    pty.connect("output", lambda _p, data: outputs.append(data.get_size()))
    drawing = GLib.idle_add(lambda: True, priority=Gdk.PRIORITY_REDRAW)
    try:
        assert pump_until(lambda: len(outputs) > 200, 5), f"{len(outputs)} reads"
    finally:
        GLib.source_remove(drawing)
        pty.terminate()


@pytest.mark.skipif(WINDOWS, reason="the POSIX reader")
def test_a_shell_that_exits_beside_endless_output_is_reported(tmp_path):
    # What a job left behind prints is not waited for.
    pid = tmp_path / "pid"
    script = f"trap '' HUP; yes 'left behind and printing' & echo $! > {pid}; sleep 0.3; exit 5"
    outputs = []
    term, pty, exits = attached(["/bin/sh", "-c", script])

    def slowly(_pty, data):
        outputs.append(data.get_size())
        GLib.usleep(2000)

    pty.connect("output", slowly)
    try:
        # Timed: all of it could happen in one turn of the main loop.
        start = GLib.get_monotonic_time()
        assert pump_until(lambda: exits, 5)
        assert exits == [5]
        assert GLib.get_monotonic_time() - start < 5_000_000
    finally:
        if pid.exists():
            try:
                os.kill(int(pid.read_text()), signal.SIGKILL)
            except ProcessLookupError:
                pass
