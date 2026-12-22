# Building

gtkghostty needs GTK ≥ 4.14, GObject Introspection, Meson ≥ 1.1, a C compiler and libghostty-vt 1.0 or newer.
To install it without building, see the [README](../README.md#install).
Every recipe below is run by CI or was checked in a clean container.

## 1. libghostty-vt

Arch (`libghostty-vt`) and Fedora 46 (`libghostty-vt-devel`) have a package of it: install that and
continue with step 2, without `PKG_CONFIG_PATH`. Elsewhere:

`packaging/windows/build-libghostty-vt.py` builds libghostty-vt 1.0.0 from the official release
on Linux, macOS and Windows. It downloads the Zig version the release needs, checks every
download's SHA-256, and installs the library, headers and pkg-config file into a prefix:

```sh
python3 packaging/windows/build-libghostty-vt.py --target native --prefix ~/.local/opt/ghostty-vt
```

It takes about 6 minutes. No Zig or other tools need to be installed first.

Or skip it on Linux: releases carry `libghostty-vt-<version>-linux-x86_64.tar.gz` and
`-aarch64.tar.gz`, built for glibc 2.31 and newer. Unpack one anywhere and set
`PKG_CONFIG_PATH=<dir>/lib/pkgconfig`; its pkg-config file finds the rest relative to itself.
(`packaging/linux/package-libghostty-vt.sh` builds them.)

## 2. Linux

Install the build tools and GTK development files. For the tests you also need Xvfb, xdotool and
pytest.

| Distribution | Packages |
|---|---|
| Debian 13, Ubuntu 24.04 | `meson ninja-build gcc pkgconf libgtk-4-dev gobject-introspection libgirepository1.0-dev python3-gi gir1.2-gtk-4.0` · tests: `python3-pytest xvfb xauth xdotool x11-xserver-utils` |
| Fedora 44 | `meson ninja-build gcc pkgconf-pkg-config gtk4-devel gobject-introspection-devel python3-gobject` · tests: `python3-pytest xorg-x11-server-Xvfb xauth xdotool xmodmap` |
| Arch | `meson ninja gcc pkgconf gtk4 gobject-introspection python-gobject` · tests: `python-pytest xorg-server-xvfb xorg-xauth xdotool xorg-xmodmap` |

Then:

```sh
PKG_CONFIG_PATH=~/.local/opt/ghostty-vt/lib/pkgconfig meson setup _build
ninja -C _build
```

Run the tests with:

```sh
GDK_BACKEND=x11 xvfb-run -a meson test -C _build --print-errorlogs
```

Without `GDK_BACKEND=x11` the keyboard tests are skipped, and on a Wayland desktop the test windows
open there. `-Ddocumentation=true` also builds the API reference, with gi-docgen, and `-Dvapi=true`
the Vala bindings, with vapigen.

To try it without installing:

```sh
export GI_TYPELIB_PATH=$PWD/_build/src
export LD_LIBRARY_PATH=$PWD/_build/src:$HOME/.local/opt/ghostty-vt/lib
python3 examples/pty_demo.py
```

### Installing

libghostty-vt is a separate library, and programs that use gtkghostty need to find it. Arch and
Fedora 46 have a package of it; Debian and Ubuntu do not. There are two ways.

**Built in:** `-Dbuiltin_libghostty_vt=true` makes it part of gtkghostty, and nothing else is needed.
This is for systems without a package of libghostty-vt, and for applications that ship their own
copy. A fix in libghostty-vt then needs a new build of gtkghostty, and the package has to carry
libghostty-vt's licence (`share/licenses/libghostty-vt`).

```sh
PKG_CONFIG_PATH=$HOME/.local/opt/ghostty-vt/lib/pkgconfig meson setup _install \
  --prefix=$HOME/.local/opt/gtkghostty --libdir=lib -Dbuiltin_libghostty_vt=true
meson install -C _install
```

**Separate**, the default. When it is in a folder of its own, as above, let gtkghostty remember where:

```sh
vt=$HOME/.local/opt/ghostty-vt/lib
PKG_CONFIG_PATH=$vt/pkgconfig meson setup _install --prefix=$HOME/.local/opt/gtkghostty --libdir=lib \
  -Dc_link_args=-Wl,-rpath,$vt
meson install -C _install
```

Distribution packages, with libghostty-vt where the system looks for libraries, leave the last option
out. Then, to use this copy:

```sh
prefix=$HOME/.local/opt/gtkghostty
export PKG_CONFIG_PATH=$prefix/lib/pkgconfig:$HOME/.local/opt/ghostty-vt/lib/pkgconfig
export LD_LIBRARY_PATH=$prefix/lib GI_TYPELIB_PATH=$prefix/lib/girepository-1.0
cc examples/terminal.c $(pkg-config --cflags --libs gtkghostty) -o terminal && ./terminal
```

An application that ships its own copy adds `-Dprivate_libdir=myapp`: only the library and typelib
are installed, into `<libdir>/myapp`. It ships libghostty-vt too, and makes sure that both are found:
for example, both in that folder, with `-Dc_link_args='-Wl,-rpath,$ORIGIN'`.

## 3. macOS

With [Homebrew](https://brew.sh):

```sh
brew install meson ninja pkgconf gtk4 gobject-introspection pygobject3
python3 packaging/windows/build-libghostty-vt.py --target native --prefix ~/.local/opt/ghostty-vt
PKG_CONFIG_PATH=~/.local/opt/ghostty-vt/lib/pkgconfig meson setup _build
ninja -C _build
```

To run from the build tree, set `GI_TYPELIB_PATH` as on Linux and `DYLD_LIBRARY_PATH` instead of
`LD_LIBRARY_PATH`.

To install it, with libghostty-vt built in so that nothing else has to be found:

```sh
PKG_CONFIG_PATH=~/.local/opt/ghostty-vt/lib/pkgconfig meson setup _install \
  --prefix=$HOME/.local/opt/gtkghostty --libdir=lib -Dbuiltin_libghostty_vt=true
meson install -C _install
```

To use it:

```sh
prefix=$HOME/.local/opt/gtkghostty
export PKG_CONFIG_PATH=$prefix/lib/pkgconfig
export DYLD_LIBRARY_PATH=$prefix/lib GI_TYPELIB_PATH=$prefix/lib/girepository-1.0
cc examples/terminal.c $(pkg-config --cflags --libs gtkghostty) -o terminal && ./terminal
```

## 4. Windows

Windows builds use Visual Studio and a [gvsbuild](https://github.com/wingtk/gvsbuild) GTK
release, for applications that ship gvsbuild's GTK with python.org Python. From a Visual Studio
x64 developer prompt with Python 3.14 and `pip install meson ninja setuptools`:

```powershell
packaging\windows\build-gvsbuild.ps1
```

The script fetches the pinned gvsbuild GTK, builds libghostty-vt and the widget, checks that the
widget loads in gvsbuild's PyGObject, and writes
`gtkghostty-<version>-gvsbuild-<gvsbuild version>-x64.zip` (the zip each release carries).

Two things the script handles, in case you build by hand:

- gvsbuild's `bin\g-ir-scanner` names the Python of gvsbuild's own CI machine. Run it with yours
  through a Meson native file
  (`g-ir-scanner = ['C:/path/to/python.exe', 'C:/path/to/gtk/bin/g-ir-scanner']`), and install
  `setuptools`: the scanner still imports `distutils`.
- Every public symbol carries `GTK_GHOSTTY_API`; without it MSVC writes no import library and
  linking fails with LNK1181.

GTK programs must run in the logged-in desktop session; over SSH they fail before any code runs.

## Tests

```sh
LIBGHOSTTY_VT_LIBDIR=~/.local/opt/ghostty-vt/lib xvfb-run -a tests/run.sh _build
```

On macOS and Windows, run `tests/run.sh _build` (or `python -m pytest tests` with the paths set)
without `xvfb-run`; the keyboard tests need X11 and skip there.

After changing the public API, regenerate the Python stubs (a test fails until you do):

```sh
python3 tools/gen_stubs.py _build/src/GtkGhostty-1.gir
```
