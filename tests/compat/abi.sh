#!/bin/sh
# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright 2026 mFat <newmfat@gmail.com> and the gtkghostty contributors
# abidiff on the public interface; fails on anything but additions.
#   tests/compat/abi.sh OLD_SOURCE OLD_BUILD NEW_SOURCE NEW_BUILD
set -eu
lib=src/libgtkghostty-1.so.0
exec abidiff --no-added-syms --suppressions "$(dirname "$0")/abidiff.ignore" \
  --headers-dir1 "$1/src" --headers-dir2 "$3/src" "$2/$lib" "$4/$lib"
