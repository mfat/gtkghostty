# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright 2026 mFat <newmfat@gmail.com> and the gtkghostty contributors
"""The committed type stubs match the API that was just built."""

from __future__ import annotations

import ast
import importlib.metadata
import importlib.util
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
COMMITTED = ROOT / "stubs" / "gi-stubs" / "repository" / "GtkGhostty.pyi"


def _built_gir() -> Path | None:
    for directory in os.environ.get("GI_TYPELIB_PATH", "").split(os.pathsep):
        for candidate in (Path(directory) / "GtkGhostty-1.gir",
                          Path(directory).parent.parent / "share" / "gir-1.0" / "GtkGhostty-1.gir"):
            if candidate.is_file():
                return candidate
    return None


def test_stubs_are_up_to_date(tmp_path):
    gir = _built_gir()
    if gir is None:
        pytest.skip("no built GtkGhostty-1.gir next to the typelib")
    fresh = tmp_path / "GtkGhostty.pyi"
    subprocess.run([sys.executable, str(ROOT / "tools" / "gen_stubs.py"), str(gir), str(fresh)],
                   check=True, capture_output=True)
    assert fresh.read_text(encoding="utf-8") == COMMITTED.read_text(encoding="utf-8"), (
        "stubs are stale: run python3 tools/gen_stubs.py <build>/src/GtkGhostty-1.gir")


def test_stubs_import_every_namespace_they_name():
    tree = ast.parse(COMMITTED.read_text(encoding="utf-8"))
    imported = {alias.name for node in tree.body if isinstance(node, (ast.Import, ast.ImportFrom))
                for alias in node.names}
    used = {node.value.id for node in ast.walk(tree)
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)}
    assert used <= imported


def test_stubs_say_what_may_be_none_and_what_handlers_return():
    stub = COMMITTED.read_text(encoding="utf-8")
    for prop in ("title: typing.Optional[str]", "current_directory_uri: typing.Optional[str]",
                 "encoding: typing.Optional[str]", "context_menu_model: typing.Optional[Gio.MenuModel]"):
        assert f"        {prop}\n" in stub
    assert 'Literal["unsafe-paste"], handler: typing.Callable[[Terminal, str], bool]' in stub


TYPED = """
from gi.repository import GtkGhostty

def ask(terminal: GtkGhostty.Terminal, text: str) -> bool: return True

terminal = GtkGhostty.Terminal()
terminal.connect("unsafe-paste", ask)
terminal.set_cursor_shape(GtkGhostty.CursorShape.IBEAM)
version: int = GtkGhostty.get_major_version()
text: str = terminal.get_text()
model = terminal.props.context_menu_model
if model is not None:
    model.get_n_items()
model.get_n_items()  # wrong: may be None
number: int = terminal.get_text()  # wrong
"""


def test_a_type_checker_understands_the_stubs(tmp_path):
    if importlib.util.find_spec("mypy") is None:
        pytest.skip("needs mypy")
    try:
        installed = importlib.metadata.distribution("PyGObject-stubs").locate_file("gi-stubs")
    except importlib.metadata.PackageNotFoundError:
        pytest.skip("needs PyGObject-stubs")
    # As installed next to PyGObject-stubs; MYPYPATH wants the plain name.
    shutil.copytree(installed, tmp_path / "path" / "gi")
    stub = shutil.copy(COMMITTED, tmp_path / "path" / "gi" / "repository")
    program = tmp_path / "typed.py"
    program.write_text(TYPED, encoding="utf-8")
    done = subprocess.run([sys.executable, "-m", "mypy", "--no-site-packages", "--check-untyped-defs",
                           "--cache-dir", str(tmp_path / "cache"), str(program), str(stub)],
                          env=dict(os.environ, MYPYPATH=str(tmp_path / "path")), cwd=tmp_path,
                          capture_output=True, text=True)
    errors = [line for line in done.stdout.splitlines() if ": error: " in line]
    lines = TYPED.splitlines()
    ours = [line for line in errors if "typed.py:" in line or "GtkGhostty.pyi:" in line]
    assert all("typed.py:" in line for line in ours), done.stdout
    found = {int(line.split("typed.py:")[1].split(":")[0]) for line in ours}
    assert found == {n for n, line in enumerate(lines, 1) if "# wrong" in line}, done.stdout + done.stderr
