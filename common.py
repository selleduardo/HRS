#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
GTK skeleton shared by HRS.py and Absorcao.py: file picker row, three plots,
sample table and Next / Remove Last / Save buttons.
"""

import functools
import traceback

import numpy as np
from matplotlib.figure import Figure

import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
from gi.repository import Gdk, GLib, Gtk


def guarded(method):
    """Decorator for GTK handlers. GTK only prints exceptions raised in a handler
    to the terminal, so show them in an alert instead."""
    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        try:
            return method(self, *args, **kwargs)
        except Exception as exc:
            traceback.print_exc()
            self.alert("Error", "%s: %s" % (type(exc).__name__, exc))
    return wrapper


class BaseWindow(Gtk.Window):
    """Subclasses set the class attributes below, call BaseWindow.__init__() and
    then configure the axes (self.ax, self.ax2, self.ax4) and the lines
    self.line2 and self.line4. They must also define seleciona(), proximo(),
    EscolheConc(), plot4(data) and default_save_name().

    State (see set_state): self.listline is the current table row, self.analysing
    and self.fitted say how far the current sample got, and self.results holds
    the accepted samples by table row (self.quad lists them in table order).
    Subclasses call load_table() to fill the table, set_state(True) once a sample
    is loaded, set_state(True, True) once it is fitted, and accept() on Next.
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

        self.results = {}   # table row -> (concentration, value, error)
        self.plotted = {}   # table row -> artists added to plot 2
        self.listline = 0

        self.lbEsc = Gtk.Label(label="Select file:")

        self.filepath = Gtk.Entry()

        self.btBrowse = Gtk.Button(label="Browse")
        self.btBrowse.connect("clicked", self.EscolheAqv)

        self.btFile = Gtk.Button(label="Analyse Files")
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

        self.set_state()

    def new_plot(self):
        """Return (figure, axes, canvas) for one plot area."""
        fig = Figure()
        return fig, fig.add_subplot(111), self.CANVAS(fig)

    @property
    def quad(self):
        """Accepted samples as (concentration, value, error), in table order."""
        return [self.results[row] for row in sorted(self.results)]

    def set_state(self, analysing=False, fitted=False):
        """Record the state and enable only the controls that make sense in it.

        analysing: a sample file is loaded and not yet accepted or skipped;
        fitted: that sample has a fit, so it can be accepted (Next).
        """
        self.analysing, self.fitted = analysing, fitted
        pending = self.listline < len(self.liststore)   # table rows left to do

        for widget in (self.filepath, self.lbEsc, self.btBrowse):
            widget.set_sensitive(not analysing)
        self.btFile.set_sensitive(pending and not analysing)
        self.buttonOK.set_sensitive(fitted)
        self.buttonQuit.set_sensitive(bool(self.results))
        if self.SKIP:
            self.btSkip.set_sensitive(pending)

    def load_table(self, rows):
        """Replace the sample table (one list per sample) and start a new series."""
        for row in list(self.results):
            self.forget(row)
        self.liststore.clear()
        for row in rows:
            self.liststore.append(row)
        self.listline = 0

        self.set_state()
        self.redraw_results()

    def accept(self, value, error, artists):
        """Store the result of the current sample (`artists`: what it added to
        plot 2) and move on to the next table row."""
        row = self.liststore[self.listline]
        row[2] = value
        self.results[self.listline] = (float(row[1]), row[2], error)
        self.plotted[self.listline] = artists
        self.listline += 1

        self.set_state()

    def forget(self, row):
        """Drop the accepted result of table row `row`."""
        del self.results[row]
        for artist in self.plotted.pop(row, []):
            artist.remove()
        self.liststore[row][2] = 0.0

    def redraw_results(self):
        """Redraw plots 2 and 4 from the accepted samples only."""
        self.line2.set_data([], [])   # preview of a sample that is no longer current
        self.ax2.relim()
        self.ax2.autoscale_view()
        self.fg2.canvas.draw()
        self.plot4(np.array(self.quad).reshape(-1, 3))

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

    @guarded
    def removelast(self, event):
        if not self.results:
            return

        # Back to the last accepted sample (rows skipped after it come up again)
        self.listline = max(self.results)
        self.forget(self.listline)

        self.set_state()
        self.redraw_results()

    @guarded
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
