Title: Getting started
Slug: getting-started

# Getting started

GtkGhostty is one widget, [class@GtkGhostty.Terminal], and an optional helper that runs a local
program in it, [class@GtkGhostty.Pty].

## Compiling

```
cc program.c $(pkg-config --cflags --libs gtkghostty)
```

If the compiler or the program cannot find a library, see
[Installing](https://github.com/mfat/gtkghostty/blob/main/docs/BUILDING.md#installing).

From Python and other languages, use the `GtkGhostty` namespace, version `1`.

## A terminal with a shell

```c
#include <gtkghostty.h>

static GtkWidget *
make_terminal (void)
{
  const char *argv[] = { "/bin/sh", NULL };
  GtkWidget *terminal = gtk_ghostty_terminal_new ();
  g_autoptr (GError) error = NULL;
  GtkGhosttyPty *pty = gtk_ghostty_pty_spawn (argv, NULL, NULL, 80, 24, &error);

  if (pty == NULL)
    g_warning ("%s", error->message);
  else
    {
      gtk_ghostty_pty_attach (pty, GTK_GHOSTTY_TERMINAL (terminal));
      /* The program ends with the terminal. */
      g_object_set_data_full (G_OBJECT (terminal), "pty", pty, g_object_unref);
    }
  return terminal;
}
```

Put the terminal in a [class@Gtk.ScrolledWindow] for a scroll bar.

## Any other stream

The widget does not need a process. For SSH, a serial port or a socket:

- give what arrives to [method@GtkGhostty.Terminal.feed_data];
- send the data of [signal@GtkGhostty.Terminal::input], what the user types, and
  [signal@GtkGhostty.Terminal::reply], the terminal's answers to the program;
- pass on the size from [signal@GtkGhostty.Terminal::size-changed].

## Pasting safely

Connect [signal@GtkGhostty.Terminal::unsafe-paste] to ask the user before a paste that could run
commands by itself.

## Opening links safely

What a terminal shows can come from anywhere, another machine included, and a link can stand behind
any text (OSC 8). So before you open what [method@GtkGhostty.Terminal.hyperlink_at] or your own search
found:

- show where a link leads, in a tooltip for example, when its text does not say so;
- treat a `file:` link to something that can run as dangerous: show it in its folder instead. On Windows,
  opening a program starts it;
- refuse a `file:` link that names another machine;
- ask before opening a kind of link you do not know.

## Selecting

Dragging selects, two clicks select a word and three a line. Shift and a click extend the selection.
With Control and Alt held (macOS: Option) dragging selects a rectangle, and Control with three clicks
selects the output of a command, if the shell marks its prompts (OSC 133).

Connect [signal@GtkGhostty.Terminal::select-word] to have a double click select something else than a
word, such as a whole link. [Moving from VTE](https://mfat.github.io/gtkghostty/FROM_VTE.html#links) has an example.
