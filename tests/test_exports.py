# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright 2026 mFat <newmfat@gmail.com> and the gtkghostty contributors
"""The library has its fixed name and exports what the headers declare, no more."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SOURCE = Path(__file__).resolve().parents[1] / "src"
NAME = {"win32": "gtkghostty-1.dll", "darwin": "libgtkghostty-1.0.dylib"}.get(sys.platform, "libgtkghostty-1.so.0")
TOOL = {"win32": ["dumpbin", "/nologo", "/exports"], "darwin": ["nm", "-gU"]}.get(
    sys.platform, ["nm", "-D", "--defined-only"])


def library():
    # In the build tree next to the typelib; installed, in lib or bin above it.
    for entry in os.environ.get("GI_TYPELIB_PATH", "").split(os.pathsep):
        for folder in (Path(entry), Path(entry).parent, Path(entry).parent.parent / "bin"):
            if entry and (folder / NAME).is_file():
                return folder / NAME
    raise AssertionError(f"{NAME} not found from GI_TYPELIB_PATH")


def declared():
    names = set()
    for header in [*SOURCE.glob("*.h"), *SOURCE.glob("*.h.in")]:
        if header.name in ("gtk-ghostty-accessible.h", "gtk-ghostty-render.h", "gtk-ghostty-tables.h",
                           "gtk-ghostty-terminal-struct.h", "gtk-ghostty-terminal-private.h"):  # not installed
            continue
        text = re.sub(r"/\*.*?\*/", "", header.read_text(encoding="utf-8"), flags=re.S)
        text = re.sub(r"^#.*(\\\n.*)*", "", text, flags=re.M)
        names.update(re.findall(r"\b(gtk_ghostty_\w+) *\(", text))
        names.update(f"{name}_get_type" for name in re.findall(r"G_DECLARE_FINAL_TYPE \(\w+, (\w+)", text))
    return names


@pytest.mark.skipif(shutil.which(TOOL[0]) is None, reason=f"needs {TOOL[0]}")
def test_exports_are_what_the_headers_declare():
    listing = subprocess.run([*TOOL, str(library())], capture_output=True, text=True, check=True).stdout
    if sys.platform == "win32":
        exported = set(re.findall(r"^ +\d+ +[0-9A-F]+ +[0-9A-F]+ +(\w+)", listing, flags=re.M))
    else:
        exported = {line.split()[-1] for line in listing.splitlines() if len(line.split()) == 3}
    if sys.platform == "darwin":
        exported = {name.removeprefix("_") for name in exported}
    assert len(declared()) > 50
    assert exported == declared()
