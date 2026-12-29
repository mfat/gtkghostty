#!/bin/sh
# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright 2026 mFat <newmfat@gmail.com> and the gtkghostty contributors
# The binary check must fail when the interface is broken on purpose.
#   tests/compat/negative.sh [build dir]
# Works in a new temporary folder and leaves it there.
set -eu
here=$(cd "$(dirname "$0")/../.." && pwd)
build=$(cd "${1:-$here/_build}" && pwd)
work=$(mktemp -d)
broken() { # name, sed expression
  mkdir "$work/$1"
  cp -R "$here/meson.build" "$here/meson_options.txt" "$here/COPYING" "$here/src" "$here/tests" "$work/$1/"
  sed -i -E "$2" "$work/$1"/src/*.[ch]
  if diff -r "$here/src" "$work/$1/src" >/dev/null; then echo "FAILED: $1 changed nothing"; return 1; fi
  { meson setup -Dintrospection=false "$work/$1/_b" "$work/$1" && meson compile -C "$work/$1/_b"; } \
    >"$work/$1.log" 2>&1 || { cat "$work/$1.log"; return 1; }
  # abidiff's result has bit 1 or 2 set for errors, 4 for a change.
  result=0
  "$here/tests/compat/abi.sh" "$here" "$build" "$work/$1" "$work/$1/_b" >"$work/$1.log" 2>&1 || result=$?
  if [ $((result & 3)) != 0 ] || [ $((result & 4)) = 0 ]; then
    cat "$work/$1.log"; echo "FAILED: $1 was not noticed (abidiff: $result)"; return 1
  fi
  echo "noticed: $1"
}
broken removed-function 's/\bgtk_ghostty_terminal_clear\b/gtk_ghostty_terminal_clear_all/g' & one=$!
broken changed-parameter '/gtk_ghostty_terminal_scroll_lines +\(GtkGhosttyTerminal/,/\)/s/\bint( +)lines/gint64\1lines/' & two=$!
broken changed-enum 's/(GTK_GHOSTTY_CURSOR_SHAPE_IBEAM) = 1/\1 = 7/' & three=$!
status=0
for job in $one $two $three; do wait $job || status=1; done
exit $status
