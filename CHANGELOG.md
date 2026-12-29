# Changes

The names below are those of the C API; other languages use their own spelling.

## 0.14.0 (2026-12-29)

### New

- **Pastes:** `paste_text()` says whether the program's pty took the text, as `gtk_ghostty_pty_write()` does. `paste_line()` presses Enter after it: the program gets both or neither.

### Fixed

- **Colours:** text already on the screen follows when a program changes the default text or background colour (OSC 10 and 11).
- **Keys:** programs that ask for key releases (the kitty protocol) are told of the release of keys held while the focus goes elsewhere. Their next press was reported as a repeat.

## 0.13.0 (2026-12-28)

### New

- **Rectangular selection:** dragging with Control and Alt held (macOS: Option) selects a rectangle, as in Ghostty.
- **A command's output:** Control and three clicks select it, with shell integration.
- **Shift and a click** extend the selection made last, by words or lines if it was made so.
- **Wrapped links:** `get_wrapped_line_at()` gives the whole line under a point, and `set_hovered_link_rows()` underlines a link over several rows.
- **Double clicks:** `select-word` lets the application select more than a word, a whole link for example, with `select_rows()`.
- **libghostty-vt 1.1.0** is what the Windows zip, the packages that build it in and the Linux archives have now. 1.0.0 still works.
- **Pointer:** it shows what dragging will do while Control and Alt, or Shift, are held.

### Fixed

- **Keyboard layouts:** Control with a letter works on Cyrillic, Greek, Persian and other layouts without Latin letters: Control and the key marked C is Control+C. Programs that ask for the kitty protocol's alternate keys get them.
- **Keys:** programs that ask for all keys (the kitty protocol) are told of modifier and lock keys pressed by themselves, and of Num Lock, and with a key's release of its shifted character. F13 to F18 work also where the keyboard map names them otherwise.
- **Themes:** programs that ask (mode 2031) are told when the background turns dark or light.
- **Input methods:** a composition that was begun does not go on after the window lost the focus.
- **Screen readers:** no blank too many where a wide character had no room at the end of a row.
- **Progress reports:** a pause that says no percentage keeps the last one.
- **Mouse:** programs are told of sideways scrolling, and of a movement once per cell instead of at every pixel.
- **Context menu:** a click elsewhere in the window closes the menu also after one of its submenus was open.

## 0.12.0 (2026-12-26)

### New

- **Progress reports** (OSC 9;4): `progress-state` and `progress` say what a program reports of its progress, for a bar on a tab.
- **Pointer shapes** (OSC 22): programs choose the pointer, a hand over what can be clicked for example; `pointer-shape` names it.
- **Touchpad speed:** `touchpad-scroll-speed` sets how far a touchpad scrolls (default 1, as far as the finger moves), apart from the mouse wheel's `wheel-scroll-lines`.

### Fixed

- **Endless output:** a program that prints without a pause no longer keeps the window from being drawn (Linux, macOS), and a shell that exits while a job it started goes on printing no longer hangs the application.
- **macOS:** Command with a letter that is no shortcut types nothing, and programs that ask for it (the kitty protocol) are told of Command.

### Changed

- **Context menu:** submenus open beside the menu, as in Ghostty, instead of taking its place.

## 0.11.0 (2026-12-22)

### New

- **`-Dbuiltin_libghostty_vt=true`** builds libghostty-vt into the library, for systems without a package of it. The ready-made libghostty-vt for Linux now includes what that needs.
- **Packages** for Debian and Ubuntu, attached to releases, and files for Arch and Fedora.
- **Guides:** [moving from VTE](docs/FROM_VTE.md), and installing on macOS.

## 0.10.0 (2026-12-22)

### New

- **Screen readers:** the text, the cursor and the selection are available to assistive technologies, and new output is announced.
- **Images:** programs can show pictures (the Kitty graphics protocol).
- **`unsafe-paste` signal:** a host can ask before a paste that could run commands by itself.
- **Mouse and scrolling:** `copy-on-select`, `right-click-paste`, `scroll-on-keystroke` and `scroll-on-output`.
- **`backspace-binding` and `delete-binding`:** what these keys send.
- **`gtk_ghostty_terminal_set_padding()`** and **`gtk_ghostty_terminal_get_cell_size()`**.
- **`gtk_ghostty_pty_detach()`:** takes a program off its terminal without ending it.
- **`writable` signal** and results for `gtk_ghostty_pty_write()` and `gtk_ghostty_pty_write_data()`: with 16 MiB of input unread, more is refused, and the signal says when to try again.
- **Vala bindings** (`-Dvapi=true`), and an example in C.
- **Version macros and functions**, a [compatibility policy](docs/API_STABILITY.md) checked by CI, and an API reference.

### Changed

- `gtk_ghostty_terminal_set_grid_size()` also sets the natural size.
- While a selection is dragged out, the terminal holds the program's output.
- A pty has one terminal: attaching the same one again does nothing, and attaching another detaches the first.
- Meson 1.1 is needed to build.

### Fixed

- Large pastes no longer take quadratic time, and unread input no longer grows without limit.
- Windows: writing to a program that does not read cannot block the main thread, and closing the console is really waited for.
- `gtk_ghostty_terminal_hyperlink_extent_at()` counted the padding twice.
- Programs started with an ignored SIGINT, as from a script's background job, could not be stopped with Ctrl+C.
- Programs got no terminal for input or output when the application had closed its own standard input, output or error.
- The building guide covers how an installed copy finds libghostty-vt.
- Python stubs: a missing import, properties that may be `None`, enumeration members.

## 0.9.0 (2026-12-21)

### New

- **Context menu:** `context-menu-model` takes a menu from the host and shows it on a secondary click. Programs that asked for mouse reports get the click instead, unless Shift is held. `setup-context-menu` is emitted just before it opens, with where, so the host can adapt items (a link under it, with `gtk_ghostty_terminal_hyperlink_at()`). `gtk_ghostty_terminal_popup_context_menu()` opens it at the cursor, for the keyboard. Off unless a model is set: existing hosts see no change.
- **`gtk_ghostty_terminal_reset()`:** a full reset (modes, colours, screen, scrollback), for a terminal left in a bad state.
- **`gtk_ghostty_terminal_clear()`:** erases the screen and the scrollback and puts the cursor at the top left.

## 0.8.0 (2026-12-21)

### New

- **Shell integration events:** `shell-prompt`, `command-started` (with the command line, when the shell sends `cmdline_url`) and `command-finished` (with the exit code, when the shell reports it), from the OSC 133 marks libghostty-vt parses.
- **`gtk_ghostty_terminal_scroll_to_prompt()`:** moves the view by shell prompts, for "jump to previous/next prompt".
- **`notification` signal:** desktop notifications programs ask for (OSC 9, OSC 777). The text is the program's: untrusted, plain text.

### Fixed

- Windows: no unused-variable warning in `gtk_ghostty_pty_open()`.

## 0.7.0 (2026-12-20)

### New

- **`gtk_ghostty_pty_open()`:** a pseudo terminal for a program started some other way, for example on the host from a Flatpak sandbox (Flatpak's HostCommand, with the returned fd as the program's standard input, output and error). `gtk_ghostty_pty_set_pid()` names that program, if it is yours to signal. `gtk_ghostty_pty_child_exited()` reports its end, and `exited` follows after the last output, as for a spawned program. POSIX only: a Windows pseudo console cannot exist without its program.

## 0.6.0 (2026-12-20)

### New

- **`gtk_ghostty_pty_get_foreground_pid()`:** the foreground process group of the pseudo terminal (`tcgetpgrp` on its master). It is the program's own while a shell waits at its prompt, and another while the shell runs a job. Compare it with `get_pid()` to ask before closing a terminal with something running in it. Windows pseudo consoles have no foreground process: there, and once the program has exited, it returns -1.

## 0.5.1 (2026-12-20)

### Fixed

- **Windows: no more crash when a window closes.** A terminal closed while it had keyboard focus left GTK's Windows input-method filter pointing at a freed object, and the process crashed (0xC000041D) on a later window message, typically when another window closed. The terminal now drops input-method focus before it is unrealized.
- **Pty: `terminate()` is never lost.** Spawn now waits until the child has started its own session, so a `terminate()` right after spawning always reaches it.
- **Windows: builds with `-Werror`.** A POSIX-only helper is no longer compiled on Windows.

## 0.5.0 (2026-12-06)

### New

- **Link underlines, as VTE draws them:** OSC 8 hyperlinks get a dashed underline, and the link under the pointer a solid one. Applications report the hovered link with `set_hovered_link()` / `clear_hovered_link()`; `hyperlink_extent_at()` gives the columns an OSC 8 link covers. Plain-text URL detection stays with the application (`get_line_at()`). The hovered link stays with its text when output scrolls the view.

## 0.4.0 (2026-11-16)

### New

- **macOS Option key:** `option-as-alt` (never, always, left, right). By default Option types the character the keyboard layout gives it, as Terminal.app does (`|` for Option+Shift+L on a French layout), also for programs using the kitty keyboard protocol. With Option as Alt, Option+B sends Alt+B (ESC b). Tested with real key presses on macOS CI.

### Fixed

- **macOS:** programs started by `GtkGhostty.Pty` began with a 0x0 terminal size. The terminal side is now opened before its size is set, as `forkpty` does.

## 0.3.1 (2026-11-16)

### Fixed

- **Ctrl+Alt+Space** now reaches programs as ESC NUL (Midnight Commander, Emacs). A workaround for Windows' AltGr turned it into a plain space on every platform; it now applies on Windows only.

## 0.3.0 (2026-11-16)

### New

- **Encodings:** `encoding` converts legacy encodings (Latin-1, Windows-1252, KOI8-R, EUC-JP, EUC-KR, GBK, GB18030, Big5, Shift_JIS, ...) at the widget's edges: program output to UTF-8, and typed text, pastes and replies back. Shift_JIS means Windows' CP932, which keeps the backslash.
- **Wheel speed:** `wheel-scroll-lines` sets the rows per mouse-wheel notch (default 3). Touchpads still scroll by pixels.
- **Cursor blinking:** the cursor blinks when asked to, following the desktop's blink time and timeout, and only while focused.
- **Current directory:** `current-directory-uri` follows the shell's OSC 7 reports.
- **Copy as HTML:** copying offers plain text and HTML with the colours; `get_selected_html()` returns the HTML.
- **Faster link lookups:** `get_line_at()` formats only the row under the pointer (about 4 µs with 10,000 lines of history), cheap enough for hover feedback.

## 0.2.0 (2026-11-15)

### New

- **Keyboard:** programs that ask for the kitty keyboard protocol now get it for every key, with key releases and repeats; input methods (dead keys, CJK) still send their text.
- **Clipboard (OSC 52):** programs such as tmux and Neovim can copy to the clipboard over SSH. They can never read it. `allow-clipboard-write` turns copying off.
- **Fixes:** changing the cursor no longer corrupts a half-received escape sequence; dropping a running `Pty` no longer leaves a zombie process.
- **Python:** corrected introspection annotations (nullable title, `set_font_desc(None)`), type stubs in `stubs/`, and an example that drives the widget over SSH (`examples/ssh_demo.py`).
- **Packaging:** `-Dprivate_libdir=APP` installs only the library and typelib for one application; the library has a soversion on Linux and macOS (`libgtkghostty-1.so.0`).
- **CI:** Linux, macOS and Windows.

## 0.1.0 (2026-11-15)

First release of gtkghostty, a GTK 4 terminal widget written in C on [libghostty-vt](https://libghostty.tip.ghostty.org/) 1.0, usable from C or from any language through GObject Introspection (`GtkGhostty-1`).

### What it does

- Parses and draws terminal output with libghostty-vt, including scrollback (a `GtkScrollable`), selection, colours and themes, and OSC 8 links.
- Encodes keys and the mouse with libghostty's encoders: the legacy protocol, or the kitty keyboard protocol with key release and repeat reports.
- Input methods: dead keys and CJK, with the composition drawn at the cursor.
- Draws box drawing, block elements, Powerline separators, braille and sextants on the cell grid.
- Search through history (libghostty's search for plain text; regex and case-sensitive search as well).
- `GtkGhostty.Pty` runs a program on a pseudo terminal: POSIX ptys, or ConPTY on Windows.

### Building

See the README. On Linux, `packaging/windows/build-libghostty-vt.py --target native` builds libghostty-vt first.
