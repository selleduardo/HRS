#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
GTK skeleton shared by HRS.py and Absorcao.py: file picker row, three plots,
sample table and Next / Remove Last / Save buttons.
"""

import numpy as np
from matplotlib.figure import Figure

import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
from gi.repository import Gdk, GLib, Gtk


class BaseWindow(Gtk.Window):
    """Subclasses set the class attributes below, call BaseWindow.__init__() and
    then configure the axes (self.ax, self.ax2, self.ax4). They must also define
    seleciona(), proximo(), EscolheConc() and default_save_name().

    State shared with the subclasses: self.quad (accepted samples as
    (concentration, value, error)) and self.listline (current table row).
    """

    CANVAS = None                         # matplotlib GTK3 canvas class
    TYPES = (str, str, float)             # table column types
    COLUMNS = ("Sample", "Concentration", "Value")
    CONC_LABEL = "Select Concentration File"
    AQV_FILTER = None                     # (name, pattern) of the Browse dialog
    SKIP = False                          # add a Skip button (needs a skip() method)

    def __init__(self, title):
        Gtk.Window.__init__(self)

        self.set_title(title)
        self.set_border_width(10)
        self.set_default_size(2000, 1000)

        self.quad = []
        self.listline = 0

        self.lbEsc = Gtk.Label(label="Select file:")

        self.filepath = Gtk.Entry()

        self.btBrowse = Gtk.Button(label="Browse")
        self.btBrowse.connect("clicked", self.EscolheAqv)

        self.btFile = Gtk.Button(label="Analyse Files")
        self.btFile.set_sensitive(False)
        self.btFile.connect("clicked", self.seleciona)

        self.buttonOK = Gtk.Button(label="     Next    ")
        self.buttonOK.connect("clicked", self.proximo)

        if self.SKIP:
            self.btSkip = Gtk.Button(label="     Skip    ")
            self.btSkip.connect("clicked", self.skip)

        self.buttonQuit = Gtk.Button(label="Remove Last")
        self.buttonQuit.connect("clicked", self.removelast)

        self.btConcentra = Gtk.Button(label=self.CONC_LABEL)
        self.btConcentra.connect("clicked", self.EscolheConc)

        self.btSalva = Gtk.Button(label="Save")
        self.btSalva.connect("clicked", self.Salva)

        self.liststore = Gtk.ListStore(*self.TYPES)
        self.treeview = Gtk.TreeView(model=self.liststore)
        for i, name in enumerate(self.COLUMNS):
            self.treeview.append_column(
                Gtk.TreeViewColumn(name, Gtk.CellRendererText(), text=i))

        self.bxchose = Gtk.HBox(spacing=6)
        self.boxgraph = Gtk.HBox(spacing=6)
        self.boxsubgraph = Gtk.VBox(spacing=6)
        self.boxV = Gtk.VBox(spacing=6)
        self.bxbutton = Gtk.HBox(spacing=6)
        self.bxTodos = Gtk.HBox(spacing=6)
        self.bxlist = Gtk.VBox(spacing=6)

        self.fg, self.ax, self.cv1 = self.new_plot()
        self.fg2, self.ax2, self.cv2 = self.new_plot()
        self.fg4, self.ax4, self.cv4 = self.new_plot()

        self.bxbutton.pack_end(self.buttonOK, True, True, 0)
        if self.SKIP:
            self.bxbutton.pack_end(self.btSkip, True, True, 0)
        self.bxbutton.pack_end(self.buttonQuit, True, True, 0)

        self.bxchose.pack_start(self.lbEsc, False, True, 0)
        self.bxchose.pack_start(self.filepath, True, True, 0)
        self.bxchose.pack_start(self.btBrowse, False, True, 0)
        self.bxchose.pack_start(self.btFile, False, True, 0)

        self.boxsubgraph.pack_start(self.cv2, True, True, 0)
        self.boxsubgraph.pack_start(self.cv4, True, True, 0)

        self.boxgraph.pack_start(self.cv1, True, True, 0)
        self.boxgraph.pack_start(self.boxsubgraph, True, True, 0)

        self.boxV.pack_start(self.bxchose, False, True, 0)
        self.boxV.pack_start(self.boxgraph, True, True, 0)

        self.bxlist.pack_start(self.btConcentra, False, True, 0)
        self.bxlist.pack_start(self.treeview, True, True, 0)
        self.bxlist.pack_start(self.bxbutton, False, False, 0)
        self.bxlist.pack_end(self.btSalva, False, True, 0)

        self.bxTodos.pack_start(self.boxV, True, True, 0)
        self.bxTodos.pack_start(self.bxlist, False, True, 5)
        self.add(self.bxTodos)

    def new_plot(self):
        """Return (figure, axes, canvas) for one plot area."""
        fig = Figure()
        return fig, fig.add_subplot(111), self.CANVAS(fig)

    def set_file_controls(self, sensitive):
        """Enable/disable the file picker row (locked while a sample is analysed)."""
        for widget in (self.filepath, self.lbEsc, self.btBrowse, self.btFile):
            widget.set_sensitive(sensitive)

    def alert(self, title, text):
        dialog = Gtk.MessageDialog(
            transient_for=self, message_type=Gtk.MessageType.INFO,
            buttons=Gtk.ButtonsType.OK, text=title)
        dialog.format_secondary_text(text)
        dialog.run()

        dialog.destroy()

    def choose_file(self, title, action=Gtk.FileChooserAction.OPEN,
                    folder=None, file_filter=None, name=None):
        """Run a file dialog and return the chosen path, or None if cancelled.

        file_filter: (name, pattern); name: suggested file name when saving.
        """
        save = action == Gtk.FileChooserAction.SAVE
        dialog = Gtk.FileChooserDialog(title=title, action=action)
        dialog.add_buttons(
            Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL,
            Gtk.STOCK_SAVE if save else Gtk.STOCK_OPEN, Gtk.ResponseType.OK)
        dialog.set_transient_for(self)

        if folder:
            dialog.set_current_folder(folder)

        if file_filter:
            flt = Gtk.FileFilter()
            flt.set_name(file_filter[0])
            flt.add_pattern(file_filter[1])
            dialog.add_filter(flt)

        if save:
            dialog.set_current_name(name)
            dialog.set_do_overwrite_confirmation(True)

        response = dialog.run()
        path = dialog.get_filename() if response == Gtk.ResponseType.OK else None
        if response == Gtk.ResponseType.CANCEL:
            print("Cancel clicked")

        dialog.destroy()
        return path

    def EscolheAqv(self, event):
        path = self.choose_file("Selecione o arquivo",
                                file_filter=self.AQV_FILTER)
        if path:
            self.filepath.set_text(path)

    def removelast(self, event):
        if not self.quad:
            return

        self.quad.pop()
        self.listline -= 1
        self.liststore[self.listline][2] = 0.0

        self.set_file_controls(True)

    def Salva(self, event):
        if not self.quad:
            self.alert("Nothing to save",
                       "Please analyse at least one sample (Next) before saving")
            return

        path = self.choose_file("Save file", Gtk.FileChooserAction.SAVE,
                                name=self.default_save_name())
        if path:
            print('Saving file: ' + path)
            np.savetxt(path, np.array(self.quad), delimiter='\t')
            print('Done')


def run(window_class, app_name):
    """Open `window_class` and start the GTK main loop."""
    # Replaces the deprecated Gtk.Window.set_wmclass(): must run before the
    # window is created (WM_CLASS on X11, app_id on Wayland)
    GLib.set_prgname(app_name)
    Gdk.set_program_class(app_name)

    win = window_class()
    win.connect("delete-event", Gtk.main_quit)
    win.show_all()
    Gtk.main()
