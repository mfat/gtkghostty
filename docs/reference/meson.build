# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright 2026 mFat <newmfat@gmail.com> and the gtkghostty contributors
gidocgen = find_program('gi-docgen')

config = configure_file(
  input: 'gtkghostty.toml.in',
  output: 'gtkghostty.toml',
  configuration: {'VERSION': meson.project_version()},
)

# These are read on GitHub too, where a title for gi-docgen would show as text.
fs = import('fs')
foreach page, title : {'API_STABILITY.md': 'API and ABI stability', 'FROM_VTE.md': 'Moving from VTE'}
  configure_file(
    input: 'page.md.in',
    output: page,
    configuration: {'TITLE': title, 'TEXT': fs.read('..' / page)},
  )
endforeach

custom_target('reference',
  input: [config, gir[0]],
  output: 'gtkghostty-' + api_version,
  command: [
    gidocgen, 'generate', '--quiet', '--fatal-warnings',
    '--config=@INPUT0@',
    '--output-dir=@OUTPUT@', '--no-namespace-dir',
    '--content-dir=' + meson.current_source_dir(),
    '--content-dir=' + meson.current_build_dir(),
    '@INPUT1@',
  ],
  depend_files: ['start.md', '../API_STABILITY.md', '../FROM_VTE.md'],
  build_by_default: true,
  install: true,
  install_dir: get_option('datadir') / 'doc',
)

test('every public item is documented', gidocgen,
  args: ['check', '--config', config, gir[0]],
)
