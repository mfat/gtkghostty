/* SPDX-License-Identifier: LGPL-2.1-or-later
 * Copyright 2026 mFat <newmfat@gmail.com> and the gtkghostty contributors
 */
/* Draws a GtkGhosttyTerminal. Private. */
#pragma once

#include "gtk-ghostty-terminal.h"

#include <ghostty/vt.h>

G_BEGIN_DECLS

void gtk_ghostty_render_init           (GtkGhosttyTerminal *self);

/* The fonts and the cell size, if something changed them. */
void gtk_ghostty_render_ensure_metrics (GtkGhosttyTerminal *self);

void gtk_ghostty_render_snapshot       (GtkWidget *widget, GtkSnapshot *snapshot);

/* Show the cursor solid now and (re)start blinking if it should. */
void gtk_ghostty_render_restart_blink  (GtkGhosttyTerminal *self);

/* For GHOSTTY_SYS_OPT_DECODE_PNG. */
bool gtk_ghostty_render_decode_png     (void *userdata, const GhosttyAllocator *allocator, const uint8_t *data,
                                        size_t length, GhosttySysImage *out);

G_END_DECLS
