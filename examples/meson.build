# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright 2026 mFat <newmfat@gmail.com> and the gtkghostty contributors
executable('example-terminal', 'terminal.c', dependencies: gtkghostty_dep)

if get_option('vapi')
  add_languages('vala', native: false)
  executable('example-terminal-vala', 'terminal.vala',
    dependencies: [gtkghostty_dep, vapi, gtk],
    c_args: '-w',
  )
endif
