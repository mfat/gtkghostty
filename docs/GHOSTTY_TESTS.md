# Ghostty's key and mouse tests

Where each of Ghostty's tests of keys, the mouse and selecting is covered here. Counted in
`vt-1.1.0`, the release of libghostty-vt in use. The encoders themselves are libghostty-vt's and
tested there; `tests/test_input.py` checks with real input that the widget tells them the right
things. Go through the new ones when moving to another release.

| Ghostty's file | Tests | Here |
|---|---|---|
| `src/input/key_encode.zig` | 118 | See below |
| `src/input/mouse_encode.zig` | 24 | All, by what they send |
| `src/terminal/SelectionGesture.zig` | 37 | See below |
| `src/surface_mouse.zig` | 2 | `test_the_pointer_shows_what_dragging_will_do` |
| `src/input/paste.zig` | 17 | `test_paste_is_sanitised_and_bracketed_when_asked`; the rest is about buffers |
| `src/input/Binding.zig`, `command.zig`, `key_mods.zig`, `key.zig`, `config.zig` | - | Ghostty's own shortcuts and settings |

## Keys that are not tested the same way

| Ghostty's tests | Why |
|---|---|
| `win32: ...` | Keys as Windows records them, which gtkghostty does not send yet: see the [roadmap](ROADMAP.md) |
| `KittySequence: ...`, `modifier sequence values` | How a sequence is put together: no input can reach it |
| `... macos`, `... on macOS ...`, `macos-option-as-alt` | `tests/test_macos_keyboard.py`, on a Mac |
| `... with utf8 (dead key state)` | Input methods here give the text and not the key: the `dead key` cases |
| `kitty: composing with modifier` | GTK keeps a modifier to itself while a dead key waits |
| `legacy: f13 through f25` | F13 to F18. Keyboard maps put a laptop's touchpad and microphone keys on the ones after |
| `legacy: alt+unicode` for 界 and 😀 | No keyboard map types them; `ő` and `ф` are tested |
| `kitty: matching unshifted codepoint` | A layout whose plain letters are capitals |

## Selecting that is not tested the same way

| Ghostty's tests | Why |
|---|---|
| `... rejects empty geometry`, `... saturates overflowing geometry`, `... clamps unrepresentable positions`, `... untracks pin`, `... invalidated click ...`, `... without press ...` | Calls no pointer can cause |
| `triple-click keeps indentation` | New in 1.1.0, while 1.0.0 works here too |
| `deep press ...` | A Mac trackpad's force click, which GTK does not report |

## What Ghostty does and this does not

- A click at a shell's prompt moves the cursor there (`promptClickRelativeRow` in `src/Surface.zig`).
