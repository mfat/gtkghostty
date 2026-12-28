# Contributing

Bug reports and changes are welcome as
[issues](https://github.com/mfat/gtkghostty/issues) and pull requests. For a larger change, open
an issue first.

A useful bug report says which system, GTK and gtkghostty version it is, and what the program
printed. `script -c program log.txt` records that.

## Building and testing

See [docs/BUILDING.md](docs/BUILDING.md), then:

```sh
GDK_BACKEND=x11 xvfb-run -a meson test -C _build --print-errorlogs
```

The first setting matters: without it the keyboard tests are skipped.

[docs/DESIGN.md](docs/DESIGN.md) explains how the code is laid out and the rules it follows.

## Before sending a change

- Add a test that fails without it.
- Do not break programs that use the library: [docs/API_STABILITY.md](docs/API_STABILITY.md).
- Describe new functions, signals and properties in a comment with a `Since:` line.
- After a change to the API, update the Python stubs:
  `python3 tools/gen_stubs.py _build/src/GtkGhostty-1.gir`.
- Add a line to the top of [CHANGELOG.md](CHANGELOG.md) if users of the library will notice.
- It must build with GCC, Clang and Visual Studio, so no `g_autoptr` in `src/`.

## Releasing

1. Set the version in `meson.build`, `packaging/arch/PKGBUILD` and
   `packaging/fedora/gtkghostty.spec`, and date the top of `CHANGELOG.md`. CI fails if they differ.
2. When CI has passed on that commit, publish a release with the tag `v<version>`. CI attaches the
   Windows zip, the Debian packages, libghostty-vt and the compatibility reports.
3. AUR: put the checksum of the tag's source archive in the `PKGBUILD`, and push it with its
   `.SRCINFO`. COPR builds by itself once CI has
   attached the files (the repository secret `COPR_WEBHOOK`). APT: run the workflow of
   [sshpilot-ppa](https://github.com/mfat/sshpilot-ppa).
4. Point `tests/compat/baseline` at the release, and empty `tests/compat/abidiff.ignore`.

Contributions are under the project's licence, LGPL-2.1-or-later.
