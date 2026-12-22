/* SPDX-License-Identifier: LGPL-2.1-or-later
 * Copyright 2026 mFat <newmfat@gmail.com> and the gtkghostty contributors
 */
/* An application written for an older gtkghostty. check.sh compiles it
 * against the baseline release and runs the same binary with the new library:
 * use only what the baseline has (0.10.0 at present). */
#include <gtkghostty.h>
#include <string.h>

typedef struct
{
  GString *replies, *input;
  int titles, sizes, selections, exits, status;
} Seen;

static void
on_reply (GtkGhosttyTerminal *terminal, GBytes *data, Seen *seen)
{
  g_string_append_len (seen->replies, g_bytes_get_data (data, NULL), (gssize) g_bytes_get_size (data));
}

static void
on_input (GtkGhosttyTerminal *terminal, GBytes *data, Seen *seen)
{
  g_string_append_len (seen->input, g_bytes_get_data (data, NULL), (gssize) g_bytes_get_size (data));
}

static void
on_size (GtkGhosttyTerminal *terminal, guint columns, guint rows, guint cell_width, guint cell_height, Seen *seen)
{
  seen->sizes++;
  g_assert_cmpuint (columns, ==, gtk_ghostty_terminal_get_columns (terminal));
  g_assert_cmpuint (rows, ==, gtk_ghostty_terminal_get_rows (terminal));
}

static void
on_title (GObject *terminal, GParamSpec *pspec, Seen *seen)
{
  seen->titles++;
}

static void
on_selection (GtkGhosttyTerminal *terminal, Seen *seen)
{
  seen->selections++;
}

static void
on_exited (GtkGhosttyPty *pty, int status, Seen *seen)
{
  seen->exits++;
  seen->status = status;
}

static void
feed (GtkGhosttyTerminal *terminal, const char *text)
{
  gtk_ghostty_terminal_feed_data (terminal, (const guint8 *) text, strlen (text));
}

int
main (void)
{
  Seen seen = { g_string_new (NULL), g_string_new (NULL), 0, 0, 0, 0, -1 };
  GtkGhosttyTerminal *terminal;
  GtkGhosttyPty *pty;
  GError *error = NULL;
  GBytes *bytes;
  char *text;
  gboolean legacy = FALSE;
  gint64 deadline;
  const char *program[] = { "/bin/sh", "-c", "read line; echo got:$line; exit 3", NULL };
  const char *sleeper[] = { "/bin/sh", "-c", "sleep 30", NULL };

  g_log_set_always_fatal (G_LOG_LEVEL_CRITICAL | G_LOG_FATAL_MASK);
  gtk_init ();
  terminal = GTK_GHOSTTY_TERMINAL (g_object_ref_sink (gtk_ghostty_terminal_new ()));
  g_assert_true (GTK_IS_WIDGET (terminal));
  g_signal_connect (terminal, "reply", G_CALLBACK (on_reply), &seen);
  g_signal_connect (terminal, "input", G_CALLBACK (on_input), &seen);
  g_signal_connect (terminal, "size-changed", G_CALLBACK (on_size), &seen);
  g_signal_connect (terminal, "notify::title", G_CALLBACK (on_title), &seen);
  g_signal_connect (terminal, "selection-changed", G_CALLBACK (on_selection), &seen);

  /* Size */
  gtk_ghostty_terminal_set_grid_size (terminal, 60, 10);
  g_assert_cmpuint (gtk_ghostty_terminal_get_columns (terminal), ==, 60);
  g_assert_cmpuint (gtk_ghostty_terminal_get_rows (terminal), ==, 10);
  g_assert_cmpint (seen.sizes, >, 0);

  /* Output and replies */
  bytes = g_bytes_new_static ("hello", 5);
  gtk_ghostty_terminal_feed (terminal, bytes);
  g_bytes_unref (bytes);
  feed (terminal, "\033]2;a title\007\033[5n");
  text = gtk_ghostty_terminal_get_text (terminal);
  g_assert_cmpstr (text, ==, "hello");
  g_free (text);
  g_assert_cmpstr (gtk_ghostty_terminal_get_title (terminal), ==, "a title");
  g_assert_cmpint (seen.titles, ==, 1);
  g_assert_cmpstr (seen.replies->str, ==, "\033[0n");

  /* Input */
  g_assert_false (gtk_ghostty_terminal_paste_is_safe ("ls\n"));
  gtk_ghostty_terminal_paste_text (terminal, "typed");
  g_assert_cmpstr (seen.input->str, ==, "typed");

  /* Selection and search */
  gtk_ghostty_terminal_select_all (terminal);
  text = gtk_ghostty_terminal_get_selected_text (terminal);
  g_assert_cmpstr (text, ==, "hello");
  g_free (text);
  g_assert_cmpint (seen.selections, >, 0);
  gtk_ghostty_terminal_unselect_all (terminal);
  g_assert_false (gtk_ghostty_terminal_has_selection (terminal));
  g_assert_true (gtk_ghostty_terminal_search_set_pattern (terminal, "l+", TRUE, FALSE));
  g_assert_true (gtk_ghostty_terminal_search_find (terminal, FALSE));

  /* Properties and enumerations */
  g_object_set (terminal, "legacy-keyboard", TRUE, NULL);
  g_object_get (terminal, "legacy-keyboard", &legacy, NULL);
  g_assert_true (legacy && gtk_ghostty_terminal_get_legacy_keyboard (terminal));
  gtk_ghostty_terminal_set_cursor_shape (terminal, GTK_GHOSTTY_CURSOR_SHAPE_UNDERLINE);
  g_assert_cmpint (gtk_ghostty_terminal_get_cursor_shape (terminal), ==, GTK_GHOSTTY_CURSOR_SHAPE_UNDERLINE);
  gtk_ghostty_terminal_set_option_as_alt (terminal, GTK_GHOSTTY_OPTION_AS_ALT_RIGHT);
  g_assert_cmpint (gtk_ghostty_terminal_get_option_as_alt (terminal), ==, GTK_GHOSTTY_OPTION_AS_ALT_RIGHT);
  gtk_ghostty_terminal_set_backspace_binding (terminal, GTK_GHOSTTY_ERASE_ASCII_DELETE);
  g_assert_cmpint (gtk_ghostty_terminal_get_backspace_binding (terminal), ==, GTK_GHOSTTY_ERASE_ASCII_DELETE);
  gtk_ghostty_terminal_reset (terminal);
  g_assert_true (gtk_ghostty_get_major_version () > GTK_GHOSTTY_MAJOR_VERSION
                 || gtk_ghostty_get_minor_version () >= GTK_GHOSTTY_MINOR_VERSION);

  /* A program, from start to end */
  pty = gtk_ghostty_pty_spawn (program, NULL, NULL, 60, 10, &error);
  g_assert_no_error (error);
  g_signal_connect (pty, "exited", G_CALLBACK (on_exited), &seen);
  gtk_ghostty_pty_attach (pty, terminal);
  g_assert_cmpint (gtk_ghostty_pty_get_pid (pty), >, 0);
  g_assert_true (gtk_ghostty_pty_is_running (pty));
  g_assert_true (gtk_ghostty_pty_write_data (pty, (const guint8 *) "abc\n", 4));
  deadline = g_get_monotonic_time () + 10 * G_USEC_PER_SEC;
  while (seen.exits == 0 && g_get_monotonic_time () < deadline)
    g_main_context_iteration (NULL, FALSE);
  g_assert_cmpint (seen.exits, ==, 1);
  g_assert_cmpint (seen.status, ==, 3);
  g_assert_false (gtk_ghostty_pty_is_running (pty));
  text = gtk_ghostty_terminal_get_text (terminal);
  g_assert_nonnull (strstr (text, "got:abc"));
  g_free (text);
  g_object_unref (pty);

  /* Dropping a running one, then the terminal */
  pty = gtk_ghostty_pty_spawn (sleeper, NULL, NULL, 60, 10, &error);
  g_assert_no_error (error);
  gtk_ghostty_pty_attach (pty, terminal);
  gtk_ghostty_pty_detach (pty);
  gtk_ghostty_pty_attach (pty, terminal);
  g_object_add_weak_pointer (G_OBJECT (pty), (gpointer *) &pty);
  g_object_unref (pty);
  g_assert_null (pty);
  g_object_add_weak_pointer (G_OBJECT (terminal), (gpointer *) &terminal);
  g_object_unref (terminal);
  g_assert_null (terminal);
  g_string_free (seen.replies, TRUE);
  g_string_free (seen.input, TRUE);
  g_print ("consumer: ok\n");
  return 0;
}
