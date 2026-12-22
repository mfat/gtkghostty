#!/bin/bash
# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright 2026 mFat <newmfat@gmail.com> and the gtkghostty contributors
# Build, test, install and use the Fedora package, in a throwaway container:
#   test.sh SOURCE ARCHIVES   (libghostty-vt-*.tar.gz, for Fedora before 46)
set -euo pipefail
if [ -e /etc/almalinux-release ]; then  # as COPR's EPEL 10
  dnf -q -y install epel-release 'dnf-command(config-manager)' >/dev/null
  dnf config-manager --set-enabled crb
fi
source=$1
version=$(sed -n "s/^  version: '\(.*\)',$/\1/p" "$source/meson.build")
spec=$source/packaging/fedora/gtkghostty.spec
dnf -q -y install 'dnf-command(builddep)' rpm-build rpmdevtools rpmlint tar >/dev/null
sources=$(rpm --eval '%{_sourcedir}')
mkdir -p "$sources" "/tmp/gtkghostty-$version"
[ "$(rpmspec -q --srpm --qf '%{version}' "$spec")" = "$version" ] || { echo "the spec is for another version"; exit 1; }
tar -C "$source" --exclude=.git --exclude='_*' -cf - . | tar -C "/tmp/gtkghostty-$version" -xf -
tar -C /tmp -czf "$sources/gtkghostty-$version.tar.gz" "gtkghostty-$version"
cp "$2"/libghostty-vt-*.tar.gz "$sources/"
# rpmbuild wants every source; the other architecture's is not used.
for arch in x86_64 aarch64; do
  for archive in "$sources"/libghostty-vt-*-linux-*.tar.gz; do
    other=$(echo "$archive" | sed "s/-linux-.*/-linux-$arch.tar.gz/")
    [ -e "$other" ] || : > "$other"
  done
done
dnf -q -y builddep "$spec" >/dev/null
rpmbuild -ba "$spec"
rpmlint "$(rpm --eval '%{_rpmdir}')"/*/*.rpm || true
dnf -q -y install "$(rpm --eval '%{_rpmdir}')"/*/gtkghostty-{"$version",devel}*.rpm gcc >/dev/null
rpm -q gtkghostty gtkghostty-devel
dnf -q -y install python3-gobject >/dev/null
if command -v xvfb-run >/dev/null; then
  xvfb-run -a python3 -W ignore "$source/packaging/try.py"
else
  python3 -W ignore -c 'import gi; gi.require_version("GtkGhostty", "1"); from gi.repository import GtkGhostty; print("loads, version 0.%d" % GtkGhostty.get_minor_version())'
fi
cc "$source/examples/terminal.c" $(pkg-config --cflags --libs gtkghostty) -o /tmp/terminal
