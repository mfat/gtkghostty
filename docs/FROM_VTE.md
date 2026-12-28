# Moving from VTE

For an application that uses `Vte.Terminal` with GTK 4. Most of it is renaming. Two things work
differently: the program is a separate object, and links in plain text are found by the application.

The examples are Python; the names are the same in other languages.

## The program

With VTE the terminal runs the program. Here [class@GtkGhostty.Pty] does, and the terminal only
shows it.

```python
# VTE
terminal.spawn_async(Vte.PtyFlags.DEFAULT, folder, ["/bin/bash"], None,
                     GLib.SpawnFlags.DEFAULT, None, None, -1, None, on_spawned)
terminal.connect("child-exited", on_exited)

# gtkghostty
environment = GLib.environ_setenv(GLib.get_environ(), "TERM", "xterm-256color", True)
self.pty = GtkGhostty.Pty.spawn(["/bin/bash"], environment, folder, 80, 24)
self.pty.connect("exited", on_exited)
self.pty.attach(terminal)
```

- **Keep a reference to the pty.** Dropping the last one ends the program.
- `spawn()` returns at once, and raises an error if there is no terminal to be had. A program that
  cannot be started exits with status 127.
- `exited` gives the exit code itself (128 and the signal's number if a signal ended it), not a value
  for `WEXITSTATUS()`.
- `TERM` is not set for you.

If your application moves the bytes itself, over SSH for example, it needs no pty. Where VTE has
`commit`, connect both `input` (what the user types) and `reply` (the terminal's own answers), and
send the bytes of both.

| VTE | gtkghostty |
|---|---|
| `spawn_async()` | `Pty.spawn()`, then `Pty.attach()` |
| `set_pty()`, `watch_child()` | `Pty.open()`, `Pty.attach()`, `Pty.child_exited()` |
| `child-exited` | `Pty::exited` |
| `feed()` | `feed_data()` |
| `feed_child()` | `Pty.write_data()` |
| `commit` | `input` and `reply`, with `GLib.Bytes` |

## Appearance and size

| VTE | gtkghostty |
|---|---|
| `set_font()` | `set_font_desc()` |
| `set_font_scale()` | the same |
| `set_colors()`, `set_color_cursor()` | `set_colors(foreground, background, cursor, palette)` |
| `set_cursor_shape()` | the same |
| `set_cursor_blink_mode()` | `set_cursor_blink()`; the desktop's setting is followed too |
| `set_scrollback_lines()` | the same, but there is no unlimited (-1) |
| `set_size()` | `set_grid_size()` |
| `get_column_count()`, `get_row_count()` | `get_columns()`, `get_rows()` |
| `get_char_width()`, `get_char_height()` | `get_cell_size()` |
| padding in CSS | `set_padding()` |

## Clipboard, selection and search

| VTE | gtkghostty |
|---|---|
| `copy_clipboard_format()` | `copy_clipboard()`, which offers plain text and HTML |
| `paste_clipboard()`, `paste_text()` | the same |
| `get_has_selection()` | `has_selection()` |
| `get_text_selected()` | `get_selected_text()`, `get_selected_html()` |
| `select_all()`, `unselect_all()` | the same |
| `get_text_format()` | `get_text()`, which includes the history |
| `search_set_regex()` | `search_set_pattern(text, regex, case_sensitive)` |
| `search_find_next()` | `search_find(False)` |
| `search_find_previous()` | `search_find(True)` |

A search always wraps around. New here: `unsafe-paste` lets you ask before a paste that could run
commands by itself.

## Links

Links that programs mark as such (OSC 8) are always recognised:

| VTE | gtkghostty |
|---|---|
| `check_hyperlink_at()` | `hyperlink_at()` |
| `hyperlink-hover-uri-changed` | `hyperlink_at()` when the pointer moves |

There is no `match_add_regex()`. Look at the line under the pointer instead, and mark what you find.
A long line takes several rows, and [method@GtkGhostty.Terminal.get_wrapped_line_at] gives all of
them, so that a link is found whole:

```python
URL = re.compile(r"https?://[^\s<>\"']+")

def link_at(terminal, x, y):
    """The link at a position, and its place as set_hovered_link_rows() takes it."""
    uri = terminal.hyperlink_at(x, y)
    if uri:
        _found, start, end = terminal.hyperlink_extent_at(x, y)
        return uri, (0, start, 1, end)
    text, row, column = terminal.get_wrapped_line_at(x, y)
    rows = text.split("\n")   # the breaks say where a row ends; they were not printed
    cells = [(r, c) for r, line in enumerate(rows) for c in range(len(line))]
    for match in URL.finditer("".join(rows)):
        if (row, column) in cells[match.start():match.end()]:
            (first, start), (last, end) = cells[match.start()], cells[match.end() - 1]
            return match.group(), (row - first, start, last - first + 1, end + 1)
    return None

def on_motion(controller, x, y):
    terminal = controller.get_widget()
    link = link_at(terminal, x, y)
    if link:
        terminal.set_hovered_link_rows(y, *link[1])
    else:
        terminal.clear_hovered_link()
    terminal.set_cursor_from_name("pointer" if link else terminal.get_pointer_shape())

def on_select_word(terminal, x, y):
    """A double click on a link selects all of it."""
    link = link_at(terminal, x, y)
    return bool(link) and terminal.select_rows(y, *link[1])

motion = Gtk.EventControllerMotion()
motion.connect("motion", on_motion)
terminal.add_controller(motion)
terminal.connect("select-word", on_select_word)
```

The places are columns. They differ from positions in the text when there are wide characters, such
as Chinese ones, before the link in its row.

Before you open a link, read [Opening links safely](https://mfat.github.io/gtkghostty/start.html#opening-links-safely).

## Everything else

| VTE | gtkghostty |
|---|---|
| `window-title-changed`, `get_window_title()` | `notify::title`, `get_title()` |
| `current-directory-uri-changed` | `notify::current-directory-uri` |
| `contents-changed`, `selection-changed`, `bell` | the same; `bell` makes no sound by itself |
| `char-size-changed`, `resize-window` | `size-changed` |
| `set_context_menu_model()` | the same |
| `setup-context-menu` | the same, but it gives the position, and only comes before the menu opens |
| `reset(clear_tabstops, clear_history)` | `reset()`, which clears the history too; `clear()` |
| `set_backspace_binding()`, `set_delete_binding()` | the same |
| `set_scroll_on_output()`, `set_scroll_on_keystroke()` | the same |
| `Gtk.Scrollable` | the same: put it in a `Gtk.ScrolledWindow` |
| SIXEL images | Kitty graphics |

## Not there

- Hiding the pointer while typing, and bold text in bright colours
- Setting which characters belong to a word; `select-word` lets you select something else instead
- `set_input_enabled()`: leave the pty unattached, or do not send what `input` gives
- Unlimited history
- Moving or resizing the window at a program's request

If one of these keeps you from switching, please
[open an issue](https://github.com/mfat/gtkghostty/issues).
