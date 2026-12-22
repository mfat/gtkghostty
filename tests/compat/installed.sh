# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright 2026 mFat <newmfat@gmail.com> and the gtkghostty contributors
# For check.sh: install both ways, as docs/BUILDING.md says, and use only what
# was installed. No path to libghostty-vt is given at run time, and the linker
# is as strict as it is for everyone.

check_installed() { # source, work dir
  dependency=$(pkg-config --variable=libdir libghostty-vt)
  use='import gi
gi.require_version("GtkGhostty", "1")
from gi.repository import GtkGhostty
terminal = GtkGhostty.Terminal()
terminal.feed_data(b"installed")
assert terminal.get_text() == "installed"'
  for mode in system private; do
    private=; [ $mode = private ] && private=compat-app
    prefix=$2/installed-$mode
    [ -f "$2/build-$mode/build.ninja" ] || \
      meson setup "$2/build-$mode" "$1" --prefix="$prefix" --libdir=lib -Dprivate_libdir=$private \
        -Dc_link_args="-Wl,-rpath,$dependency" >>"$2/build.log" || return 1
    meson install -C "$2/build-$mode" >>"$2/build.log" || return 1
    libs=$prefix/lib${private:+/$private}
    (cd / && GI_TYPELIB_PATH="$libs/girepository-1.0" LD_LIBRARY_PATH="$libs" python3 -W ignore -c "$use") || return 1
    echo "$mode install: ok from Python"
  done
  # With libghostty-vt built in, nothing else is needed, to compile or to run.
  if pkg-config --exists libghostty-vt-static; then
    prefix=$2/installed-builtin
    [ -f "$2/build-builtin/build.ninja" ] || \
      meson setup "$2/build-builtin" "$1" --prefix="$prefix" --libdir=lib -Dbuiltin_libghostty_vt=true \
        >>"$2/build.log" || return 1
    meson install -C "$2/build-builtin" >>"$2/build.log" || return 1
    (
      unset LD_LIBRARY_PATH LIBGHOSTTY_VT_LIBDIR
      export PKG_CONFIG_PATH="$prefix/lib/pkgconfig"
      ${CC:-cc} -Wall -Werror "$1/tests/compat/consumer.c" $(pkg-config --cflags --libs gtkghostty) \
        -o "$2/consumer-builtin" || exit 1
      export LD_LIBRARY_PATH="$prefix/lib" GI_TYPELIB_PATH="$prefix/lib/girepository-1.0"
      cd /
      if ldd "$prefix/lib/libgtkghostty-1.so.0" | grep ghostty-vt; then exit 1; fi
      python3 -W ignore -c "$use" &&
      "$2/consumer-builtin" &&
      python3 -m pytest -q -p no:cacheprovider -W ignore "$1/tests/test_exports.py"
    ) || return 1
    echo "built-in install: ok"
  fi
  # A private copy brings nothing for compiling.
  [ -z "$(find "$2/installed-private" -name '*.h' -o -name '*.pc' -o -name '*.gir')" ] || return 1
  # Headers and library as pkg-config gives them.
  (
    export PKG_CONFIG_PATH="$2/installed-system/lib/pkgconfig${PKG_CONFIG_PATH:+:$PKG_CONFIG_PATH}"
    unset LD_LIBRARY_PATH
    ${CC:-cc} "$1/examples/terminal.c" $(pkg-config --cflags --libs gtkghostty) -o "$2/example-installed" &&
    ${CC:-cc} -Wall -Werror "$1/tests/compat/consumer.c" $(pkg-config --cflags --libs gtkghostty) \
      -o "$2/consumer-installed"
  ) || return 1
  (cd / && LD_LIBRARY_PATH="$2/installed-system/lib" "$2/consumer-installed") || return 1
}
