# gtkghostty

A GTK 4 terminal widget on [libghostty-vt](https://lib.ghostty.org/vt/), Ghostty's terminal
core. Written in C, usable from any GObject language, on Linux, macOS and Windows.

- Ghostty's emulation, scrollback, selection and search
- Kitty and legacy keyboard protocols, input methods, mouse reporting
- Images (Kitty graphics)
- Readable by screen readers
- OSC 8 links, OSC 52 copy (programs can set the clipboard, never read it), OSC 7 directory,
  copy as HTML, themes, zoom
- Legacy encodings (Latin-1, Shift_JIS, GBK, ...) alongside UTF-8
- Box drawing, Powerline, braille and block glyphs drawn on the grid
- Feed it any byte stream; `GtkGhostty.Pty` optionally runs a local program (PTY or ConPTY)

## Use

```python
import gi
gi.require_version("GtkGhostty", "1")
from gi.repository import GtkGhostty

terminal = GtkGhostty.Terminal()
pty = GtkGhostty.Pty.spawn(["bash"], None, None, terminal.get_columns(), terminal.get_rows())
pty.attach(terminal)
```

For other streams (SSH, serial, sockets), pass output to `feed_data()` and write the `input`
and `reply` signals back. See [`examples/`](examples/); Python type stubs are in
[`stubs/`](stubs/gi-stubs/repository/GtkGhostty.pyi).

## Install

| System | How |
|---|---|
| Debian 13, Ubuntu 24.04 and newer | Add the [APT repository](https://github.com/mfat/sshpilot-ppa#readme), then `sudo apt install gir1.2-gtkghostty-1` for Python or `libgtkghostty-dev` for C and Vala |
| Fedora 43 and newer, EPEL 10 | `sudo dnf copr enable mahdif62/sshpilot`, then `sudo dnf install gtkghostty` for Python or `gtkghostty-devel` for C and Vala |
| Arch Linux | [`gtkghostty`](https://aur.archlinux.org/packages/gtkghostty) in the AUR |
| Windows | Unzip a [release](https://github.com/mfat/gtkghostty/releases) over its gvsbuild GTK |
| macOS, other Linux | [Build from source](docs/BUILDING.md) |

An application can also [ship its own copy](docs/BUILDING.md#installing), as the ones below do.

## Used by

- [SSH Pilot](https://github.com/mfat/sshpilot), an SSH connection manager, in Python
- [Flickterm](https://github.com/mfat/flickterm), a terminal with tabs, splits and plugins, in C

## More

- [API reference](https://mfat.github.io/gtkghostty/)
- [Building](docs/BUILDING.md)
- [Moving from VTE](docs/FROM_VTE.md)
- [API stability](docs/API_STABILITY.md): what stays compatible, and how it is checked
- [Design](docs/DESIGN.md): how it works, platform notes, what is not done yet
- [Roadmap](docs/ROADMAP.md): what could come next
- [Changes](CHANGELOG.md), [Contributing](CONTRIBUTING.md), [Security](SECURITY.md)

LGPL-2.1-or-later ([`COPYING`](COPYING)); credits in [`NOTICE`](NOTICE).
