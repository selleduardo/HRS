#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
GTK 4 skeleton shared by HRS.py and Absorcao.py: file picker row, three plots,
sample table and Next / Remove Last / Save buttons.
"""

import functools
import traceback

import numpy as np
from matplotlib.figure import Figure

import gi
gi.require_version('Gtk', '4.0')
from gi.repository import Gio, GLib, Gtk


def pack(box, *widgets, expand=False):
    """Append `widgets` to `box`; `expand` makes them grow along the box's axis
    (what pack_start(widget, True, ...) did in GTK 3)."""
    horizontal = box.get_orientation() == Gtk.Orientation.HORIZONTAL
    for widget in widgets:
        if expand:
            (widget.set_hexpand if horizontal else widget.set_vexpand)(True)
        box.append(widget)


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

    CANVAS = None                         # matplotlib GTK4 canvas class
    TYPES = (str, str, float)             # table column types
    COLUMNS = ("Sample", "Concentration", "Value")
    CONC_LABEL = "Select Concentration File"
    AQV_FILTER = None                     # (name, pattern) of the Browse dialog
    SKIP = False                          # add a Skip button (needs a skip() method)
    SELECTABLE = True                     # False: table rows cannot be selected

    def __init__(self, title):
        Gtk.Window.__init__(self)

        self.set_title(title)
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
        if not self.SELECTABLE:
            self.treeview.get_selection().set_mode(Gtk.SelectionMode.NONE)

        horizontal, vertical = Gtk.Orientation.HORIZONTAL, Gtk.Orientation.VERTICAL
        self.bxchose = Gtk.Box(orientation=horizontal, spacing=6)
        self.boxgraph = Gtk.Box(orientation=horizontal, spacing=6)
        self.boxsubgraph = Gtk.Box(orientation=vertical, spacing=6)
        self.boxV = Gtk.Box(orientation=vertical, spacing=6)
        self.bxbutton = Gtk.Box(orientation=horizontal, spacing=6)
        self.bxTodos = Gtk.Box(orientation=horizontal, spacing=6)
        self.bxlist = Gtk.Box(orientation=vertical, spacing=6)

        self.fg, self.ax, self.cv1 = self.new_plot()
        self.fg2, self.ax2, self.cv2 = self.new_plot()
        self.fg4, self.ax4, self.cv4 = self.new_plot()

        # left to right: Remove Last, [Skip], Next
        pack(self.bxbutton, self.buttonQuit, expand=True)
        if self.SKIP:
            pack(self.bxbutton, self.btSkip, expand=True)
        pack(self.bxbutton, self.buttonOK, expand=True)

        pack(self.bxchose, self.lbEsc)
        pack(self.bxchose, self.filepath, expand=True)
        pack(self.bxchose, self.btBrowse, self.btFile)

        pack(self.boxsubgraph, self.cv2, self.cv4, expand=True)

        pack(self.boxgraph, self.cv1, self.boxsubgraph, expand=True)

        pack(self.boxV, self.bxchose)
        pack(self.boxV, self.boxgraph, expand=True)

        pack(self.bxlist, self.btConcentra)
        pack(self.bxlist, self.treeview, expand=True)
        pack(self.bxlist, self.bxbutton, self.btSalva)
        self.bxlist.set_margin_start(5)
        self.bxlist.set_margin_end(5)
        # GTK 4 propagates the buttons' hexpand up to their parents: without this
        # the table column would take half of the window
        self.bxlist.set_hexpand(False)

        pack(self.bxTodos, self.boxV, expand=True)
        pack(self.bxTodos, self.bxlist)
        for margin in ('start', 'end', 'top', 'bottom'):    # was set_border_width(10)
            getattr(self.bxTodos, 'set_margin_' + margin)(10)
        self.set_child(self.bxTodos)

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
        """Show a message. Returns at once: GTK 4 dialogs are asynchronous."""
        Gtk.AlertDialog(message=title, detail=text, buttons=["OK"]).show(self)

    def choose_file(self, title, callback, save=False, folder=None,
                    file_filter=None, name=None):
        """Open a file dialog and call callback(path) if a file is chosen.

        GTK 4 dialogs are asynchronous, so the code that needs the path goes in
        `callback` (it should be @guarded). file_filter: (name, pattern);
        name: suggested file name when saving.
        """
        dialog = Gtk.FileDialog(title=title)

        if folder:
            dialog.set_initial_folder(Gio.File.new_for_path(folder))

        if file_filter:
            flt = Gtk.FileFilter()
            flt.set_name(file_filter[0])
            flt.add_pattern(file_filter[1])
            filters = Gio.ListStore.new(Gtk.FileFilter)
            filters.append(flt)
            dialog.set_filters(filters)

        if save:
            dialog.set_initial_name(name)

        def done(dialog, result):
            try:
                chosen = (dialog.save_finish if save else dialog.open_finish)(result)
            except GLib.Error as err:
                if err.matches(Gtk.dialog_error_quark(), Gtk.DialogError.DISMISSED):
                    print("Cancel clicked")
                else:
                    self.alert("Error", err.message)
                return
            callback(chosen.get_path())

        (dialog.save if save else dialog.open)(self, None, done)

    def EscolheAqv(self, event):
        self.choose_file("Selecione o arquivo", self.filepath.set_text,
                         file_filter=self.AQV_FILTER)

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

        self.choose_file("Save file", self.save_to, save=True,
                         name=self.default_save_name())

    @guarded
    def save_to(self, path):
        print('Saving file: ' + path)
        np.savetxt(path, np.array(self.quad), delimiter='\t')
        print('Done')


def run(window_class, app_id):
    """Open `window_class` and start the GTK main loop. app_id (for example
    "hrs.HRSAnalysis") names the application; on Wayland it is the window's
    app_id."""
    # NON_UNIQUE: a second run opens a second window, as with plain Gtk.Window
    app = Gtk.Application(application_id=app_id,
                          flags=Gio.ApplicationFlags.NON_UNIQUE)

    def activate(app):
        win = window_class()
        win.set_application(app)
        win.present()

    app.connect("activate", activate)
    app.run(None)
