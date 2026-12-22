#!/bin/bash
# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright 2026 mFat <newmfat@gmail.com> and the gtkghostty contributors
# Build, test, install and use the Arch package, in a throwaway Arch container:
#   test.sh SOURCE   (a folder with the source; read only is fine)
set -euo pipefail
source=$1
version=$(sed -n "s/^  version: '\(.*\)',$/\1/p" "$source/meson.build")
pacman -Syu --noconfirm --needed base-devel namcap >/dev/null
useradd -m builder
echo 'builder ALL=(ALL) NOPASSWD: ALL' > /etc/sudoers.d/builder
work=/home/builder/package
mkdir -p "$work/gtkghostty-$version"
cp "$source/packaging/arch/PKGBUILD" "$work/"
tar -C "$source" --exclude=.git --exclude='_*' -cf - . | tar -C "$work/gtkghostty-$version" -xf -
# This source instead of the release, which is not there yet.
tar -C "$work" -czf "$work/gtkghostty-$version.tar.gz" "gtkghostty-$version"
sed -i "s/^sha256sums=.*/sha256sums=('SKIP')/" "$work/PKGBUILD"
grep -q "^pkgver=$version$" "$work/PKGBUILD" || { echo "PKGBUILD is for another version"; exit 1; }
chown -R builder "$work"
cd "$work"
su builder -c 'makepkg --syncdeps --noconfirm --nocolor'
pacman -Q libghostty-vt gtk4
namcap PKGBUILD ./*.pkg.tar.zst
pacman -U --noconfirm ./*.pkg.tar.zst
xvfb-run -a python -W ignore "$source/packaging/try.py"
cc "$source/examples/terminal.c" $(pkg-config --cflags --libs gtkghostty) -o /tmp/terminal
