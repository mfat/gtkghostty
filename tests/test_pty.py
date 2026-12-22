# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright 2026 mFat <newmfat@gmail.com> and the gtkghostty contributors
"""GtkGhosttyPty: real programs on a pseudo terminal, attached to the widget."""

from __future__ import annotations

import os
import sys

import gi
import pytest

gi.require_version("Gtk", "4.0")
gi.require_version("GtkGhostty", "1")
from gi.repository import GLib, Gtk, GtkGhostty  # noqa: E402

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
    pty.terminate()
    assert pump_until(lambda: exits, 5)
    assert pty.get_foreground_pid() == -1


@pytest.mark.skipif(not WINDOWS, reason="Windows has no foreground process")
def test_foreground_is_unknown_on_windows():
    _term, pty, exits = attached(["cmd.exe", "/c", "ping -n 3 127.0.0.1 >NUL"])
    assert pty.get_foreground_pid() == -1
    assert pump_until(lambda: exits, 10)


@pytest.mark.skipif(WINDOWS, reason="POSIX pseudo terminals")
def test_open_for_a_program_started_elsewhere():
    import subprocess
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
