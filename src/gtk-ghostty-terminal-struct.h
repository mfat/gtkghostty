/* SPDX-License-Identifier: LGPL-2.1-or-later
 * Copyright 2026 mFat <newmfat@gmail.com> and the gtkghostty contributors
 */
/* The fields of GtkGhosttyTerminal, for the files that make up the widget. Private. */
#pragma once

#include "gtk-ghostty-terminal.h"
#include "gtk-ghostty-accessible.h"

#include <ghostty/vt.h>

G_BEGIN_DECLS

struct _GtkGhosttyTerminal
{
  GtkWidget parent_instance;

  GhosttyTerminal terminal;
  GhosttyRenderState render_state;
  GhosttyRenderStateRowIterator rows;
  GhosttyRenderStateImageIterator images;   /* Kitty graphics on screen */
  GArray *placements;          /* ImagePlacement, gathered each frame */
  GHashTable *textures;        /* image ID -> CachedImage */
  guint animation_id;          /* the next frame of an animated image */
  GhosttyRenderStateRowCells cells;
  GhosttyKeyEncoder key_encoder;

  GtkIMContext *im;
  GMenuModel *context_menu_model;
  guint padding_x, padding_y;    /* around the grid, in the background color */
  guint natural_columns, natural_rows;   /* the size asked for: set_grid_size() */
  int sized_cell_width, sized_cell_height;   /* the cell size libghostty-vt last got */
  gboolean scroll_on_keystroke;  /* typing goes back to the bottom (default) */
  gboolean scroll_on_output;     /* new output goes back to the bottom */
  gboolean copy_on_select;       /* selecting copies to the clipboard too */
  gboolean right_click_paste;    /* a secondary click pastes; with Shift, the menu */
  GtkGhosttyEraseBinding backspace_binding, delete_binding;
  GtkWidget *context_menu;      /* GtkPopoverMenu, a child of ours */

  PangoFontDescription *font;
  PangoFontDescription *fonts[2][2];  /* [bold][italic] */
  PangoAttrList *grid_attrs;
  int cell_width, cell_height, ascent;
  gboolean metrics_valid;

  guint columns, n_rows;
  GPtrArray *row_cache;   /* Row *, per viewport row */
  GdkRGBA row_fg, row_bg; /* the default colours the cached rows were built with */

  GByteArray *pending_reply;
  gboolean pending_bell, pending_title, pending_pwd, pending_progress, pending_pointer_reset;
  GtkGhosttyProgressState progress_state;   /* OSC 9;4 */
  int progress;                   /* 0 to 100, -1 if the program gave none */
  GhosttyMouseShape pointer_shape;   /* OSC 22 */
  GhosttyMods pointer_mods;          /* held: they can change what dragging does */
  GArray *pending_events;         /* PendingEvent: prompts, commands, notifications */
  char *current_directory_uri;    /* OSC 7 / 9 / 1337 CurrentDir, raw */
  guint blink_source;             /* cursor blink timer, 0 when not blinking */
  gboolean blink_off;             /* the blinking cursor is in its hidden phase */
  gint64 blink_since;             /* last input or output, for GTK's blink timeout */
  char *title;

  gboolean legacy_keyboard;
  gboolean allow_clipboard_write;
  guint wheel_lines;              /* rows per wheel notch */
  double touchpad_speed;          /* rows per row's height of finger travel */
  GtkGhosttyOptionAsAlt option_as_alt;
  gboolean alt_right;             /* the Alt/Option held is the right one */
  char *encoding;                 /* NULL: UTF-8 */
  GIConv decoder, encoder;        /* encoding -> UTF-8, UTF-8 -> encoding */
  GByteArray *undecoded;          /* an incomplete character from the last feed */
  gboolean pull_history_on_grow;
  gboolean focused;

  /* Input-method composition (preedit), drawn at the cursor. */
  char *preedit;
  PangoAttrList *preedit_attrs;
  int preedit_cursor;           /* in characters */
  GdkRectangle im_location;     /* last caret rectangle told to the IM */

  double font_scale;
  GhosttyColorRgb builtin_fg, builtin_bg;  /* what the renderer falls back to */
  GtkGhosttyCursorShape cursor_shape;
  gboolean cursor_blink;
  gboolean cursor_reset_pending;  /* waiting for the parser to reach ground */
  GString *key_commit;          /* IM text committed while filtering a key */
  GArray *held_keys;            /* HeldKey, in the order pressed */
  GhosttySearch plain_search;   /* libghostty search for plain, caseless text */
  GtkGhosttyAccessible *accessible;   /* the text screen readers get */
  guint accessible_id;
  gboolean accessible_filled;
  GRegex *search;               /* regex or case-sensitive search, if any */
  int search_row, search_column;  /* last hit (screen row), or -1 */
  /* The link under the pointer, underlined: a screen row, so it stays with
   * its text when the view scrolls. -1 when there is none. */
  gint64 hover_row;
  guint hover_start, hover_end;   /* columns, end exclusive; the end in the last row */
  guint hover_rows;               /* how many it goes on for, wrapped */
  gboolean gesture_selection;     /* the selection is the mouse's, so Shift+click extends it */
  gboolean own_word;              /* the application chose what a double click selected: */
  GhosttyPointCoordinate word_start, word_end;   /* on the screen, history included */
  gboolean wheel_reported;        /* where the remainders of scrolling were meant for */
  gboolean dark;                  /* what programs were last told of the background */

  /* GtkScrollable: the vertical adjustment mirrors libghostty's scrollbar. */
  GtkAdjustment *hadjustment, *vadjustment;
  GtkScrollablePolicy hscroll_policy, vscroll_policy;
  gboolean syncing_adjustment;

  /* Pointer: mouse reports and libghostty's selection gesture. */
  GhosttyMouseEncoder mouse_encoder;
  GhosttyMouseEvent mouse_event;
  GhosttySelectionGesture gesture;
  GhosttySelectionGestureEvent gesture_press, gesture_drag, gesture_release, gesture_tick;
  gboolean selecting;
  char *selected_before;        /* the selected text before output came, to see it change */
  guint selection_check_id;
  gint64 selection_check_cost;  /* microseconds the last look took */
  gboolean input_refused;       /* by the pty, for the "input" being emitted */
  GByteArray *held_output;      /* fed while selecting, shown after; NULL when not holding */
  guint buttons_down;           /* bit per GDK button reported to the program */
  double pointer_x, pointer_y;
  double scroll_remainder, scroll_remainder_x;
  guint report_column, report_row;   /* the cell last reported to the program */
  guint autoscroll_id;
};

G_END_DECLS
