/* SPDX-License-Identifier: LGPL-2.1-or-later
 * Copyright 2026 mFat <newmfat@gmail.com> and the gtkghostty contributors
 */
#include "gtk-ghostty-version.h"

/**
 * gtk_ghostty_get_major_version:
 *
 * Returns: the major version of the library that is running
 */
guint
gtk_ghostty_get_major_version (void)
{
  return GTK_GHOSTTY_MAJOR_VERSION;
}

/**
 * gtk_ghostty_get_minor_version:
 *
 * Returns: the minor version of the library that is running
 */
guint
gtk_ghostty_get_minor_version (void)
{
  return GTK_GHOSTTY_MINOR_VERSION;
}

/**
 * gtk_ghostty_get_micro_version:
 *
 * Returns: the micro version of the library that is running
 */
guint
gtk_ghostty_get_micro_version (void)
{
  return GTK_GHOSTTY_MICRO_VERSION;
}
