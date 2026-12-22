#!/bin/sh
# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright 2026 mFat <newmfat@gmail.com> and the gtkghostty contributors
# Do programs built for an older release work with this one, unchanged? (Linux)
#   tests/compat/check.sh BASELINE_SOURCE [build dir] [work dir]
# BASELINE_SOURCE is a checkout of the release to compare with. Needs a display,
# abidiff (abigail-tools), and libghostty-vt on PKG_CONFIG_PATH; as in
# tests/run.sh, LIBGHOSTTY_VT_LIBDIR says where its library is.
set -eu
here=$(cd "$(dirname "$0")/../.." && pwd)
baseline=$(cd "$1" && pwd)
build=$(cd "${2:-$here/_build}" && pwd)
work=${3:-$build/compat}
mkdir -p "$work"
[ -f "$work/base/build.ninja" ] || meson setup "$work/base" "$baseline" >"$work/build.log"
meson compile -C "$work/base" >>"$work/build.log" || { cat "$work/build.log"; exit 1; }
old=$work/base/src new=$build/src lib=libgtkghostty-1.so.0
vt=${LIBGHOSTTY_VT_LIBDIR:+:$LIBGHOSTTY_VT_LIBDIR}
. "$here/tests/compat/installed.sh"
status=0
fail() { echo "FAILED: $1"; status=1; }

echo "gtkghostty $(git -C "$here" describe --tags --always 2>/dev/null || echo unknown) compared with" \
  "$(cat "$here/tests/compat/baseline"), on $(uname -m) with GTK $(pkg-config --modversion gtk4)"
echo
echo "== Introspected API"
python3 "$here/tools/check_api.py" "$old/GtkGhostty-1.gir" "$new/GtkGhostty-1.gir" || fail "introspected API"

echo "== Binary interface"
"$here/tests/compat/abi.sh" "$baseline" "$work/base" "$here" "$build" || fail "binary interface"

echo "== Exported symbols"
# Only the public prefix: nothing internal has leaked out.
if nm -D --defined-only "$new/$lib" | awk '{print $3}' | grep -v '^gtk_ghostty_'; then fail "internal symbols exported"; fi

echo "== The old program: source with the new headers, binary with the new library"
cc=${CC:-cc}
flags="$(pkg-config --cflags gtk4) -Wall -Werror"
$cc $flags -I"$baseline/src" -I"$old" "$here/tests/compat/consumer.c" -o "$work/consumer-old" \
  -L"$old" -l:$lib $(pkg-config --libs gtk4) -Wl,--allow-shlib-undefined
$cc $flags -I"$here/src" -I"$new" "$here/tests/compat/consumer.c" -o "$work/consumer-new" \
  -L"$new" -l:$lib $(pkg-config --libs gtk4) -Wl,--allow-shlib-undefined || fail "compiling with the new headers"
for run in "old old" "old new" "new new"; do
  set -- $run
  [ "$2" = old ] && libs=$old || libs=$new
  loaded=$(LD_LIBRARY_PATH="$libs$vt" ldd "$work/consumer-$1" | awk -v lib=$lib '$1 == lib {print $3}')
  [ "$loaded" -ef "$libs/$lib" ] || fail "loaded $loaded, not $libs/$lib"
  echo "consumer-$1 with the $2 library:"
  LD_LIBRARY_PATH="$libs$vt" "$work/consumer-$1" || fail "consumer-$1 with the $2 library"
done

echo "== Installed, used from outside the source"
check_installed "$here" "$work" || fail "the installed library"

echo "== The old release's own Python tests with the new library"
# All but the one that expects that release's version number.
for test in pty terminal; do
  GI_TYPELIB_PATH="$new" LD_LIBRARY_PATH="$new$vt" \
    python3 -m pytest -q -p no:cacheprovider -W ignore -k "not version_is" "$baseline/tests/test_$test.py" >"$work/$test.log" 2>&1 &
  eval "pid_$test=$!"
done
for test in pty terminal; do
  eval "wait \$pid_$test" || fail "the old test_$test.py"
  grep -E '^(FAILED|ERROR|E  )|passed|failed' "$work/$test.log" || cat "$work/$test.log"
done
[ $status = 0 ] && echo "Compatible."
exit $status
