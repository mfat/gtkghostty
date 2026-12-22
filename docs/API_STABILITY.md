# API and ABI stability

gtkghostty is **before 1.0**. Compatibility is already checked against the last release
(see [Checks](#checks)), but until 1.0 an incompatible change may still be made on purpose; the
release notes then say so. From 1.0 on, the rules below hold for the whole 1.x series.

## The promise

A program that works with one 1.x release works with every later one: compiled C programs without
recompiling, C source without changes, and Python and other GObject Introspection programs as they
are. The other direction is not promised: a program that uses something added in 1.2 needs 1.2.

This covers:

- what the installed headers declare: functions, types, enumeration values, macros;
- the `GtkGhostty-1` introspection data: names (parameter names too, which are keyword arguments
  in Python), types, ownership, whether `NULL` is allowed, signals and properties;
- behaviour the documentation comments describe.

It does not cover:

- the contents of objects, which are private, and anything not in the installed headers;
- the exact pixels drawn, debug messages, the text of warnings and errors;
- the order in which different signals are emitted, unless it is documented;
- libghostty-vt's and GTK's own interfaces and behaviour;
- the Python type stubs, which may become more precise.

## What may change within 1.x

| Allowed | Not allowed |
|---|---|
| New functions, signals, properties, types | Removing or renaming any of them |
| New values at the end of an enumeration, so handle unknown ones | Renumbering values |
| Accepting `NULL` or input that was an error | Refusing what was accepted |
| Never returning `NULL` any more | Returning `NULL` where the documentation does not allow for it |
| A result where a function returned nothing, if it needs no freeing | Any other change to a function's parameters or result |
| Fixing behaviour that contradicts the documentation | Changing documented behaviour or a property's default |

**Deprecation:** something that is to go away is first marked deprecated in the documentation and
the headers, with its replacement named. It keeps working for the rest of 1.x and is removed only
with a new ABI.

## Using it correctly

- All calls are made on the thread that runs GTK's main loop, and all signals are emitted there.
- Ownership follows the annotations: results marked `transfer full` are the caller's to free,
  others belong to the object and are valid until it changes.
- An invalid argument is a programming error: it logs a critical message and does nothing.
  Failures that can happen in a correct program are reported with a `GError` or a result.
- `GtkGhosttyPty` ends its program when the last reference to it is dropped.
- `gtk_ghostty_pty_open()` and `gtk_ghostty_pty_get_foreground_pid()` have no equivalent on
  Windows and say so in their results.

## Versions

| | Now | Changes when |
|---|---|---|
| Project version | `meson.build` | every release: minor for additions, micro for fixes only |
| Introspection namespace, pkg-config and header folder | `GtkGhostty-1`, `gtkghostty`, `gtkghostty-1` | the API breaks |
| Linux library | `libgtkghostty-1.so.0` | the ABI breaks |
| macOS library | `libgtkghostty-1.0.dylib` | the ABI breaks |
| Windows library | `gtkghostty-1.dll` | the API or ABI breaks |

`GTK_GHOSTTY_CHECK_VERSION()` tells what a program is compiled against, and
`gtk_ghostty_get_major_version()` and its siblings what it runs with. Releases before 0.2.0 had no
versioned Linux library name; programs linked to those must be linked again.

## Checks

CI runs `tests/compat/check.sh` on Linux, x86-64 and ARM64, against the release named in
`tests/compat/baseline`:

1. `tools/check_api.py` compares the introspection data.
2. `abidiff` compares the compiled libraries' public interface.
3. The exported symbols are exactly the functions the headers declare (`tests/test_exports.py`,
   on Windows and macOS too).
4. A C program compiled against the old release runs with the new library, the same binary; and
   its source compiles against the new headers without warnings.
5. The old release's own Python tests run with the new library, on Windows and macOS too.
6. The library is installed, for the system and privately, and used with only what was installed.

Releases carry the result for each architecture as `compatibility-<arch>.txt`. A type checker
(mypy) reads the Python stubs in `tests/test_stubs.py`.

`tests/compat/negative.sh` and `tests/test_check_api.py` break the interface on purpose and expect
the checks to notice.

Intentional exceptions are listed with a reason in `tests/compat/abidiff.ignore`. After a release,
point `tests/compat/baseline` at it and empty that list; do not change either just to make a
failing check pass.

## Tested versions

| | Oldest | Newest |
|---|---|---|
| GTK | 4.14 (Ubuntu 24.04, in CI) | what Homebrew has (macOS, in CI) |
| libghostty-vt | 1.0.0 (in CI) | 1.0.0 |

Not checked: a compiled old C program on Windows and macOS (Linux only), and a libghostty-vt
packaged by a distribution rather than built by this project's script.
