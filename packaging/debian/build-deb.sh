#!/bin/sh
# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright 2026 mFat <newmfat@gmail.com> and the gtkghostty contributors
# Build the Debian packages, with libghostty-vt built in.
#   packaging/debian/build-deb.sh VT_DIR OUTDIR
# VT_DIR is an unpacked libghostty-vt-<version>-linux-<arch>.tar.gz. Build on
# the oldest system they are for (Ubuntu 24.04): newer ones run them too.
set -eu
here=$(cd "$(dirname "$0")/../.." && pwd)
VT_DIR=$(cd "$1" && pwd)
export VT_DIR
mkdir -p "$2"
out=$(cd "$2" && pwd)
version=$(sed -n "s/^  version: '\(.*\)',$/\1/p" "$here/meson.build")
work=$(mktemp -d)
source=$work/gtkghostty-$version
mkdir "$source"
for part in COPYING NOTICE meson.build meson_options.txt src tests tools stubs docs examples packaging; do
  cp -R "$here/$part" "$source/"
done
cp -R "$here/packaging/debian/debian" "$source/debian"
cat > "$source/debian/changelog" <<END
gtkghostty ($version-1~mfat1) unstable; urgency=medium

  * Version $version; see https://github.com/mfat/gtkghostty/blob/v$version/CHANGELOG.md

 -- mFat <mfat@users.noreply.github.com>  $(date -R)
END
sed -i 's/-1~mfat1//' "$source/debian/changelog"
(cd "$source" && dpkg-buildpackage -b -uc -us)
cp "$work"/*.deb "$out/"
ls -l "$out"/*.deb
