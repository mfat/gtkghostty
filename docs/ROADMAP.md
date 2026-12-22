# Roadmap

What libghostty-vt offers that gtkghostty does not use yet. It comes from comparing every function
and option in the headers of libghostty-vt 1.0.0 with this code, in December 2026 (gtkghostty
0.11.0). Newer versions may offer more. The order is a plan, not a promise.

Names are short: `OPT_X` is `GHOSTTY_TERMINAL_OPT_X`, and `DATA_X` is `GHOSTTY_TERMINAL_DATA_X`.

## Next: small and visible

| Feature | What it gives | In libghostty-vt |
|---|---|---|
| **Synchronized output** (mode 2026) | No half-drawn screens or flicker in Neovim, tmux and others: drawing waits until the program has finished | `OPT_RENDER_HOLD` |
| **All search matches highlighted**, with a count | Today a search selects one match at a time | `GHOSTTY_SEARCH_DATA_VIEWPORT_MATCHES`, `_TOTAL_MATCHES`, `_SELECTED_INDEX` |
| **Progress reports** (OSC 9;4) | A signal, so that applications can show a progress bar on a tab | `OPT_PROGRESS_REPORT` |
| **Pointer shapes** (OSC 22) | Programs choose the pointer; it is always the text one today | `DATA_MOUSE_SHAPE` |

A hold needs a time limit, so that a program that never ends it cannot freeze the view. The regex and
case-sensitive searches are gtkghostty's own and need their own list of matches.

## After that

| Feature | What it gives | In libghostty-vt |
|---|---|---|
| **Select a command's output** | Copy the result of a command in one step; needs shell integration | `ghostty_terminal_select_output()` |
| **Rectangular selection** | Copy one column of a table | `GHOSTTY_SELECTION_GESTURE_EVENT_OPT_RECTANGLE` |
| **Snapshots** | Save a terminal with its text, colours, history and modes, and restore it: tabs that survive a restart or a reconnect | `ghostty_snapshot_encode()`, `ghostty_snapshot_decoder_*()`, `OPT_CONTINUATION_MAX_BYTES` |
| **Compressed history** | Longer history in less memory | `ghostty_terminal_compress()`, `DATA_MEMORY_USAGE` |
| **Smooth scrolling** | By pixels instead of rows | `GHOSTTY_RENDER_STATE_DATA_OVERSCAN`, `GHOSTTY_RENDER_STATE_ROW_DATA_ID` |
| **Program status** (OSC 7501) | Programs report working, done or blocked, for example on a permission question: for badges on tabs | `OPT_PROGRAM_STATUS` |
| **Password prompts** | Show that what is typed is hidden | `GHOSTTY_RENDER_STATE_DATA_CURSOR_PASSWORD_INPUT` |

The format of snapshots is not covered by libghostty-vt's stability promise. They are for restoring
sessions, not for keeping.

## Smaller options

- Which characters end a word on a double click: `GHOSTTY_SELECTION_GESTURE_EVENT_OPT_WORD_BOUNDARY_CODEPOINTS`
- A limit on the memory for images (10 MB by default): `OPT_KITTY_IMAGE_STORAGE_LIMIT`
- Changing the selection with the keyboard: `ghostty_terminal_selection_adjust()`
- Whether the cursor is at a shell prompt: `DATA_CURSOR_AT_PROMPT`
- Glyphs that programs supply: `OPT_GLYPH_PROTOCOL`
- Escape sequences libghostty-vt does not know, for applications with their own: `OPT_UNKNOWN_SEQUENCE`

## Left out on purpose

- **Programs reading the clipboard** (`OPT_CLIPBOARD_READ`): a remote machine could take what the user
  copied. The call must also be answered at once, and GTK reads the clipboard asynchronously.
- **Images from any file a program names** (`OPT_KITTY_IMAGE_MEDIUM_FILE`): a remote program could have
  local files shown.
- **Programs resizing the window** (`OPT_RESIZE_WINDOW`): if ever, as a signal that the application
  decides on.

See [Design](DESIGN.md#security) for the reasons behind the first two, and
[what is not done yet](DESIGN.md#not-done-yet) in gtkghostty itself.
