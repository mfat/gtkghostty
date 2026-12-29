# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright 2026 mFat <newmfat@gmail.com> and the gtkghostty contributors
# GDK_BACKEND=x11 xvfb-run -a meson test -C _build
test('accessible',
  executable('test-accessible', 'test_accessible.c', dependencies: [gtk, libghostty_vt]),
)

# The other tests use the library from Python, through its typelib.
if not get_option('introspection')
  warning('Only the accessible test is run: the others need -Dintrospection=true')
  subdir_done()
endif

python = import('python').find_installation('python3', modules: ['gi', 'pytest'], required: false)

if not python.found()
  warning('Only the accessible test is run: the others need Python 3 with PyGObject (gi) and pytest')
else
  env = environment()
  env.prepend('GI_TYPELIB_PATH', meson.project_build_root() / 'src')
  libdirs = [meson.project_build_root() / 'src']
  if not vt_builtin
    libdirs += libghostty_vt.get_variable('libdir')
  endif
  env.prepend(host_machine.system() == 'darwin' ? 'DYLD_LIBRARY_PATH' : 'LD_LIBRARY_PATH', libdirs)
  env.set('PYTHONDONTWRITEBYTECODE', '1')

  names = ['accessible_widget', 'check_api', 'exports', 'pty', 'stubs', 'terminal', 'keyboard', 'input', 'security']
  if host_machine.system() == 'darwin'
    names += 'macos_keyboard'
  endif
  foreach name : names
    test(name, python,
      args: ['-m', 'pytest', '-q', '-p', 'no:cacheprovider', files('test_' + name + '.py')],
      env: env,
      depends: [libgtkghostty] + gir,
      # These open windows, and a display has one focus: what is drawn and
      # where keys go depends on it.
      is_parallel: name not in ['accessible_widget', 'input', 'keyboard', 'macos_keyboard', 'terminal'],
      timeout: 180,
    )
  endforeach
endif
