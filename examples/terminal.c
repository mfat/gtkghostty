/* SPDX-License-Identifier: LGPL-2.1-or-later
 * Copyright 2026 mFat <newmfat@gmail.com> and the gtkghostty contributors
 */
/* A window with your shell in it.
 *
 *   cc terminal.c $(pkg-config --cflags --libs gtkghostty) -o terminal
 */
#include <gtkghostty.h>

static void
on_exited (GtkGhosttyPty *pty, int status, GtkWindow *window)
{
  gtk_window_close (window);
}

static void
on_title (GtkGhosttyTerminal *terminal, GParamSpec *pspec, GtkWindow *window)
{
  const char *title = gtk_ghostty_terminal_get_title (terminal);
  gtk_window_set_title (window, title != NULL ? title : "Terminal");
}

static void
activate (GtkApplication *application)
{
  GtkWidget *window = gtk_application_window_new (application);
  GtkWidget *terminal = gtk_ghostty_terminal_new ();
  GtkWidget *scrolled = gtk_scrolled_window_new ();
  const char *shell = g_getenv ("SHELL");
  const char *argv[] = { shell != NULL ? shell : "/bin/sh", NULL };
  char **environment = g_environ_setenv (g_get_environ (), "TERM", "xterm-256color", TRUE);
  GtkGhosttyPty *pty;
  GError *error = NULL;

  gtk_ghostty_terminal_set_grid_size (GTK_GHOSTTY_TERMINAL (terminal), 80, 24);
  gtk_scrolled_window_set_child (GTK_SCROLLED_WINDOW (scrolled), terminal);
  gtk_scrolled_window_set_propagate_natural_width (GTK_SCROLLED_WINDOW (scrolled), TRUE);
  gtk_scrolled_window_set_propagate_natural_height (GTK_SCROLLED_WINDOW (scrolled), TRUE);
  gtk_window_set_child (GTK_WINDOW (window), scrolled);
  gtk_window_set_title (GTK_WINDOW (window), "Terminal");
  g_signal_connect_object (terminal, "notify::title", G_CALLBACK (on_title), window, 0);

  pty = gtk_ghostty_pty_spawn (argv, (const char * const *) environment, NULL, 80, 24, &error);
  g_strfreev (environment);
  if (pty == NULL)
    {
      gtk_ghostty_terminal_feed_data (GTK_GHOSTTY_TERMINAL (terminal), (const guint8 *) error->message,
                                      strlen (error->message));
      g_error_free (error);
    }
  else
    {
      g_signal_connect_object (pty, "exited", G_CALLBACK (on_exited), window, 0);
      gtk_ghostty_pty_attach (pty, GTK_GHOSTTY_TERMINAL (terminal));
      /* The last reference: closing the window ends the program. */
      g_object_set_data_full (G_OBJECT (terminal), "pty", pty, g_object_unref);
    }

  gtk_window_present (GTK_WINDOW (window));
  gtk_widget_grab_focus (terminal);
}

int
main (int argc, char **argv)
{
  GtkApplication *application = gtk_application_new ("io.github.mfat.gtkghostty.Example",
                                                     G_APPLICATION_NON_UNIQUE);
  int status;
  g_signal_connect (application, "activate", G_CALLBACK (activate), NULL);
  status = g_application_run (G_APPLICATION (application), argc, argv);
  g_object_unref (application);
  return status;
}
