// SPDX-License-Identifier: LGPL-2.1-or-later
// Copyright 2026 mFat <newmfat@gmail.com> and the gtkghostty contributors
//
// A window with a shell in it.
//
//   valac --pkg gtk4 --pkg gtkghostty terminal.vala

int main (string[] args) {
    var application = new Gtk.Application ("io.github.mfat.gtkghostty.ValaExample",
                                           ApplicationFlags.NON_UNIQUE);
    GtkGhostty.Pty? pty = null;  // dropping it ends the program
    application.activate.connect (() => {
        var terminal = new GtkGhostty.Terminal ();
        terminal.set_grid_size (80, 24);
        var window = new Gtk.ApplicationWindow (application) { child = terminal, title = "Terminal" };
        try {
            pty = GtkGhostty.Pty.spawn ({ "/bin/sh" }, null, null, 80, 24);
            pty.exited.connect ((status) => window.close ());
            pty.attach (terminal);
        } catch (Error error) {
            warning ("%s", error.message);
        }
        window.present ();
        terminal.grab_focus ();
    });
    return application.run (args);
}
