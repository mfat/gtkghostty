# Fedora has libghostty-vt from 46 on; before that it is built in, from the
# archive that this project's releases carry.
%if 0%{?fedora} >= 46
%bcond builtin_vt 0
%else
%bcond builtin_vt 1
%endif
# The tests open windows; RHEL 10 has no X server to do that on.
%bcond check %{undefined rhel}
%global vt_version 1.1.0

Name:           gtkghostty
Version:        0.14.0
Release:        1%{?dist}
Summary:        GTK 4 terminal widget with Ghostty's terminal core

License:        LGPL-2.1-or-later%{?with_builtin_vt: AND MIT}
URL:            https://github.com/mfat/gtkghostty
Source0:        %{url}/archive/refs/tags/v%{version}/%{name}-%{version}.tar.gz
Source1:        %{url}/releases/download/v%{version}/libghostty-vt-%{vt_version}-linux-x86_64.tar.gz
Source2:        %{url}/releases/download/v%{version}/libghostty-vt-%{vt_version}-linux-aarch64.tar.gz
ExclusiveArch:  x86_64 aarch64

BuildRequires:  gcc
BuildRequires:  gobject-introspection-devel
BuildRequires:  meson >= 1.1
BuildRequires:  pkgconfig(gtk4) >= 4.14
BuildRequires:  vala
%if %{with builtin_vt}
Provides:       bundled(libghostty-vt) = %{vt_version}
%else
BuildRequires:  pkgconfig(libghostty-vt) >= 1.0.0
%endif
%if %{with check}
BuildRequires:  python3-gobject
BuildRequires:  python3-pytest
BuildRequires:  xauth
BuildRequires:  xdotool
BuildRequires:  xmodmap
BuildRequires:  xorg-x11-server-Xvfb
%endif

%description
A terminal for GTK 4 applications: text, colours, images, scrollback,
selection, search, links and input methods. It shows any stream of bytes, and
can run a local program.

%package        devel
Summary:        Development files for %{name}
Requires:       %{name}%{?_isa} = %{version}-%{release}

%description    devel
Headers, introspection data and Vala bindings for applications that use
%{name}.

%prep
%autosetup -p1
%if %{with builtin_vt}
%ifarch x86_64
tar -xzf %{SOURCE1}
%else
tar -xzf %{SOURCE2}
%endif
mv libghostty-vt-%{vt_version}-linux-* libghostty-vt
%endif

%build
%if %{with builtin_vt}
export PKG_CONFIG_PATH=$PWD/libghostty-vt/lib/pkgconfig
%endif
%meson -Dvapi=true %{?with_builtin_vt:-Dbuiltin_libghostty_vt=true}
%meson_build

%install
%meson_install

%if %{with check}
%check
export GDK_BACKEND=x11
# Drawn in software: a build machine has no graphics, and starting OpenGL
# there can abort inside GTK.
export GDK_DISABLE=gl,vulkan
xvfb-run -a meson test -C %{_vpath_builddir} --print-errorlogs
%endif

%files
%license COPYING NOTICE
%{?with_builtin_vt:%license libghostty-vt/share/licenses/libghostty-vt}
%doc README.md CHANGELOG.md
%{_libdir}/libgtkghostty-1.so.0*
%dir %{_libdir}/girepository-1.0
%{_libdir}/girepository-1.0/GtkGhostty-1.typelib

%files devel
%{_includedir}/gtkghostty-1/
%{_libdir}/libgtkghostty-1.so
%{_libdir}/pkgconfig/gtkghostty.pc
%dir %{_datadir}/gir-1.0
%{_datadir}/gir-1.0/GtkGhostty-1.gir
%dir %{_datadir}/vala
%dir %{_datadir}/vala/vapi
%{_datadir}/vala/vapi/gtkghostty.*

%changelog
* Tue Dec 29 2026 mFat <mfat@users.noreply.github.com> - 0.14.0-1
- Pastes say whether the program took them, and paste_line() adds Enter
- Text on the screen follows changed default colours
- Held keys are released when the focus goes

* Mon Dec 28 2026 mFat <mfat@users.noreply.github.com> - 0.13.0-1
- libghostty-vt 1.1.0 where it is built in
- Control with a letter works on layouts without Latin letters
- Rectangular selection, wrapped links, and Shift with a click

* Sat Dec 26 2026 mFat <mfat@users.noreply.github.com> - 0.12.0-1
- Progress reports, pointer shapes and touchpad speed
- Endless output no longer keeps the window from being drawn

* Tue Dec 22 2026 mFat <mfat@users.noreply.github.com> - 0.11.0-1
- First package
