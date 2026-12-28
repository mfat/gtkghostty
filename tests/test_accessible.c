/* SPDX-License-Identifier: LGPL-2.1-or-later
 * Copyright 2026 mFat <newmfat@gmail.com> and the gtkghostty contributors
 */
/* What a screen reader is told when the terminal's text changes. */
#include <gtk/gtk.h>

static GString *told;
static void contents_changed (GtkAccessibleText *widget, GtkAccessibleTextContentChange change, guint start, guint end);
static void caret_moved (GtkAccessibleText *widget);
#define gtk_accessible_text_update_contents contents_changed
#define gtk_accessible_text_update_caret_position caret_moved
#include "../src/gtk-ghostty-accessible.c"

static GtkGhosttyAccessible *text;
static guint columns;

/* Reads the range back at once, as GTK does. */
static void
contents_changed (GtkAccessibleText *widget, GtkAccessibleTextContentChange change, guint start, guint end)
{
  GBytes *bytes = gtk_ghostty_accessible_get_contents (text, start, end);
  g_string_append_printf (told, "%c%u[%s]", change == GTK_ACCESSIBLE_TEXT_CONTENT_CHANGE_INSERT ? '+' : '-',
                          start, (const char *) g_bytes_get_data (bytes, NULL));
  g_bytes_unref (bytes);
}

static void
caret_moved (GtkAccessibleText *widget)
{
  g_string_append_printf (told, "|%u", gtk_ghostty_accessible_get_caret (text));
}

static guint
cells (const char *line)
{
  guint n = 0;
  for (; *line != '\0'; line = g_utf8_next_char (line))
    n += g_unichar_iswide (g_utf8_get_char (line)) ? 2 : 1;
  return n;
}

/* Rows separated by \n; a row that ends in \ is wrapped. */
static void
expect (const char *screen, int caret_row, guint caret_column, const char *expected)
{
  char **lines = g_strsplit (screen, "\n", -1);
  guint n = g_strv_length (lines);
  GtkGhosttyAccessibleRow *rows = g_new0 (GtkGhosttyAccessibleRow, n);
  for (guint i = 0; i < n; i++)
    {
      gsize length = strlen (lines[i]);
      rows[i].wrapped = length > 0 && lines[i][length - 1] == '\\';
      if (rows[i].wrapped)
        lines[i][length - 1] = '\0';
      rows[i].text = lines[i];
      /* A wide character that had no room in the last column. */
      rows[i].columns = columns - (i + 1 < n && cells (lines[i]) == columns - 1
                                   && g_unichar_iswide (g_utf8_get_char (lines[i + 1])) ? 1 : 0);
    }
  g_string_truncate (told, 0);
  gtk_ghostty_accessible_update (text, NULL, rows, n, caret_row, caret_column);
  g_assert_cmpstr (told->str, ==, expected);
  g_free (rows);
  g_strfreev (lines);
}

static void
expect_all (const char *expected)
{
  GBytes *bytes = gtk_ghostty_accessible_get_contents (text, 0, G_MAXUINT);
  g_assert_cmpstr (g_bytes_get_data (bytes, NULL), ==, expected);
  g_bytes_unref (bytes);
}

static void
expect_at (guint offset, GtkAccessibleTextGranularity granularity, const char *expected, guint expected_start)
{
  guint start, end;
  GBytes *bytes = gtk_ghostty_accessible_get_contents_at (text, offset, granularity, &start, &end);
  g_assert_cmpstr (g_bytes_get_data (bytes, NULL), ==, expected);
  g_assert_cmpuint (start, ==, expected_start);
  g_assert_cmpuint (end - start, ==, g_utf8_strlen (expected, -1));
  g_bytes_unref (bytes);
}

static void
setup (void)
{
  told = g_string_new (NULL);
  text = gtk_ghostty_accessible_new ();
  columns = 9;
}

static void
teardown (void)
{
  gtk_ghostty_accessible_free (text);
  g_string_free (told, TRUE);
}

static void
test_typing (void)
{
  setup ();
  expect ("$\n\n\n", 0, 2, "");            /* the first text is no change */
  expect_all ("$ ");                       /* no empty rows below */
  expect ("$ l\n\n\n", 0, 3, "+2[l]|3");
  expect ("$ ls\n\n\n", 0, 4, "+3[s]|4");
  expect ("$ ls\n\n\n", 0, 3, "|3");       /* the cursor alone */
  expect ("$ ls\n\n\n", 0, 3, "");         /* nothing at all */
  expect ("$ l\n\n\n", 0, 3, "-3[s]|3");   /* Backspace */
  expect ("$ l\na  b\n$\n", 2, 2, "+3[\na  b\n$ ]|11");
  teardown ();
}

static void
test_scrolling (void)
{
  setup ();
  expect ("one\ntwo\n$ x", 2, 3, "");
  /* One line leaves, the prompt's row is finished, one comes. */
  expect ("two\n$ x\nout", 2, 3, "-0[one\n]+7[\nout]|11");
  /* Two at once, with an unfinished last row that grew. */
  expect ("output\nmore\n$", 2, 2, "-0[two\n$ x\n]+3[put\nmore\n$ ]|14");
  /* Nothing in common: all of it. */
  expect ("A\nB\nC", 2, 1, "-0[output\nmore\n$ ]+0[A\nB\nC]|5");
  /* The same line again and again. */
  expect ("y\ny\ny", 2, 1, "-0[A\nB\nC]+0[y\ny\ny]|5");
  expect ("y\ny\ny", 2, 1, "");
  teardown ();
}

static void
test_a_change_in_the_middle (void)
{
  setup ();
  expect ("top\n10%\nbottom", 2, 0, "");
  expect ("top\n20%\nbottom", 2, 0, "-4[1]+4[2]|8");
  expect ("", -1, 0, "-0[top\n20%\nbottom]|0");
  teardown ();
}

static void
test_wrapped_rows_are_one_line (void)
{
  setup ();
  expect ("a long wo\\\nrd here\nnext", 2, 4, "");
  expect_all ("a long word here\nnext");
  expect_at (8, GTK_ACCESSIBLE_TEXT_GRANULARITY_WORD, "word ", 7);
  expect_at (8, GTK_ACCESSIBLE_TEXT_GRANULARITY_LINE, "a long wo", 0);
  expect_at (9, GTK_ACCESSIBLE_TEXT_GRANULARITY_LINE, "rd here\n", 9);
  expect_at (9, GTK_ACCESSIBLE_TEXT_GRANULARITY_PARAGRAPH, "a long word here\n", 0);
  expect_at (0, GTK_ACCESSIBLE_TEXT_GRANULARITY_CHARACTER, "a", 0);
  expect_at (21, GTK_ACCESSIBLE_TEXT_GRANULARITY_LINE, "next", 17);  /* the caret after the last one */
  expect_at (999, GTK_ACCESSIBLE_TEXT_GRANULARITY_CHARACTER, "", 21);
  teardown ();
}

static void
test_wrapped_at_a_blank (void)
{
  setup ();
  expect ("one two\\\nmore", 1, 4, "");
  expect_all ("one two  more");
  gtk_ghostty_accessible_free (text);
  text = gtk_ghostty_accessible_new ();
  /* A wide character that did not fit in the last cell: no blank was there. */
  expect ("\346\274\242\346\274\242\346\274\242\346\274\242\\\n\346\274\242", 1, 2, "");
  expect_all ("\346\274\242\346\274\242\346\274\242\346\274\242\346\274\242");
  teardown ();
}

static void
test_an_empty_last_row (void)
{
  setup ();
  expect ("done\n", 1, 0, "");
  expect_all ("done\n");
  g_assert_cmpuint (gtk_ghostty_accessible_get_caret (text), ==, 5);
  expect_at (5, GTK_ACCESSIBLE_TEXT_GRANULARITY_LINE, "", 5);
  expect_at (5, GTK_ACCESSIBLE_TEXT_GRANULARITY_PARAGRAPH, "", 5);
  teardown ();
}

static void
test_cells (void)
{
  GdkRectangle cells;
  setup ();
  expect ("\346\274\242x e\314\201z\nab", 0, 2, "");   /* a wide character; e with a combining accent */
  g_assert_cmpuint (gtk_ghostty_accessible_get_caret (text), ==, 1);
  g_assert_cmpuint (gtk_ghostty_accessible_get_offset (text, 0, 1, FALSE), ==, 0);
  g_assert_cmpuint (gtk_ghostty_accessible_get_offset (text, 0, 2, FALSE), ==, 1);
  g_assert_cmpuint (gtk_ghostty_accessible_get_offset (text, 0, 4, TRUE), ==, 5);
  g_assert_cmpuint (gtk_ghostty_accessible_get_offset (text, 0, 50, TRUE), ==, 6);
  g_assert_cmpuint (gtk_ghostty_accessible_get_offset (text, 1, 1, FALSE), ==, 8);
  g_assert_true (gtk_ghostty_accessible_get_cells (text, 0, 1, &cells));
  g_assert_true (cells.x == 0 && cells.y == 0 && cells.width == 2 && cells.height == 1);
  g_assert_true (gtk_ghostty_accessible_get_cells (text, 5, 9, &cells));
  g_assert_true (cells.x == 0 && cells.y == 0 && cells.width == 6 && cells.height == 2);
  g_assert_false (gtk_ghostty_accessible_get_cells (text, 9, 9, &cells));
  teardown ();
}

int
main (int argc, char **argv)
{
  g_test_init (&argc, &argv, NULL);
  g_test_add_func ("/accessible/typing", test_typing);
  g_test_add_func ("/accessible/scrolling", test_scrolling);
  g_test_add_func ("/accessible/middle", test_a_change_in_the_middle);
  g_test_add_func ("/accessible/wrapped", test_wrapped_rows_are_one_line);
  g_test_add_func ("/accessible/wrapped-at-a-blank", test_wrapped_at_a_blank);
  g_test_add_func ("/accessible/empty-last-row", test_an_empty_last_row);
  g_test_add_func ("/accessible/cells", test_cells);
  return g_test_run ();
}
