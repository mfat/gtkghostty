#!/bin/sh
# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright 2026 mFat <newmfat@gmail.com> and the gtkghostty contributors
# Install and use the built packages, in a throwaway Debian or Ubuntu container:
#   test.sh SOURCE PACKAGES
set -eu
export DEBIAN_FRONTEND=noninteractive
apt-get -qq update
apt-get -qq install -y "$2"/*.deb gcc pkgconf python3-gi xauth xvfb >/dev/null
dpkg -l 'libgtkghostty*' 'gir1.2-gtkghostty*' | tail -3
xvfb-run -a python3 -W ignore "$1/packaging/try.py"
cc "$1/examples/terminal.c" $(pkg-config --cflags --libs gtkghostty) -o /tmp/terminal
