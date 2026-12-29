#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
GTK 4 skeleton shared by HRS.py and Absorcao.py: file picker row, three plots,
sample table and Next / Remove Last / Save buttons.
"""

import functools
import traceback
import warnings

import numpy as np
from matplotlib.collections import LineCollection
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from scipy.optimize import OptimizeWarning, curve_fit

import gi
gi.require_version('Gtk', '4.0')
from gi.repository import Gio, GLib, Gtk
from matplotlib.backends.backend_gtk4 import NavigationToolbar2GTK4


class Toolbar(NavigationToolbar2GTK4):
    """matplotlib zoom/pan/save toolbar, without "Configure subplots" (the figures
    use a constrained layout, which that tool cannot change)."""
    toolitems = [item for item in NavigationToolbar2GTK4.toolitems
                 if item[0] != 'Subplots']


def pack(box, *widgets, expand=False):
    """Append `widgets` to `box`; `expand` makes them grow along the box's axis
    (what pack_start(widget, True, ...) did in GTK 3)."""
    horizontal = box.get_orientation() == Gtk.Orientation.HORIZONTAL
    for widget in widgets:
        if expand:
            (widget.set_hexpand if horizontal else widget.set_vexpand)(True)
        box.append(widget)


def value_error(value, error):
    """'value ± error' with a few significant digits (just the value if the
    error is unknown, e.g. a fit through a single point)."""
    if np.isfinite(error):
        return '%.4g ± %.2g' % (value, error)
    return '%.4g' % value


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
    then configure the axes (self.ax, self.ax2, self.ax4) and the line
    self.line2. They must also define seleciona(), proximo(), EscolheConc() and
    default_save_name().

    State (see set_state): self.listline is the current table row, self.analysing
    and self.fitted say how far the current sample got, and self.results holds
    the accepted samples by table row (self.quad lists them in table order).
    Subclasses call load_table() to fill the table, set_state(True) once a sample
    is loaded, set_state(True, True) once it is fitted, and accept() on Next.

    Plot 1 (with the zoom/pan toolbar) is where the fit range is selected, plot 2
    collects the accepted samples and plot 4 shows value vs concentration.
    """

    CANVAS = None                         # matplotlib GTK4 canvas class
    TYPES = (str, str, float)             # table column types
    COLUMNS = ("Sample", "Concentration", "Value")
    FORMATS = {2: '%.4g'}                 # number format of table columns, by index
    CONC_LABEL = "Select Concentration File"
    AQV_FILTER = None                     # (name, pattern) of the Browse dialog
    SKIP = False                          # add a Skip button (needs a skip() method)
    SELECTABLE = True                     # False: table rows cannot be selected
    TITLE1 = "Signal"                     # plot titles
    TITLE2 = "Accepted samples"
    TITLE4 = "Value vs concentration"
    SLOPE_LABEL = "slope"                 # name of the fitted line's slope (title of plot 4)
    HINT_RANGE = "drag on the left plot to select the range to fit"

    def __init__(self, title):
        Gtk.Window.__init__(self)

        self.set_title(title)
        self.set_default_size(2000, 1000)

        self.results = {}   # table row -> (concentration, value, error)
        self.plotted = {}   # table row -> artists added to plot 2
        self.listline = 0

        self.lbEsc = Gtk.Label(label="Select file:")

        self.filepath = Gtk.Entry()
        self.filepath.connect("activate", self.on_entry_activate)

        self.btBrowse = Gtk.Button(label="Browse")
        self.btBrowse.connect("clicked", self.EscolheAqv)

        self.btFile = Gtk.Button(label="Analyse Files")
        self.btFile.connect("clicked", self.seleciona)

        self.buttonOK = Gtk.Button(label="     Next    ")
        self.buttonOK.connect("clicked", self.proximo)
        self.buttonOK.add_css_class("suggested-action")

        if self.SKIP:
            self.btSkip = Gtk.Button(label="     Skip    ")
            self.btSkip.connect("clicked", self.skip)
            self.btSkip.set_tooltip_text("Leave this sample out")

        self.buttonQuit = Gtk.Button(label="Remove Last")
        self.buttonQuit.connect("clicked", self.removelast)
        self.buttonQuit.add_css_class("destructive-action")

        self.btConcentra = Gtk.Button(label=self.CONC_LABEL)
        self.btConcentra.connect("clicked", self.EscolheConc)

        self.btSalva = Gtk.Button(label="Save")
        self.btSalva.connect("clicked", self.Salva)

        # the last column is the status of each sample (see refresh_status)
        self.liststore = Gtk.ListStore(*self.TYPES, str)
        self.treeview = Gtk.TreeView(model=self.liststore)
        for i, name in enumerate(self.COLUMNS + ("Status",)):
            renderer = Gtk.CellRendererText()
            column = Gtk.TreeViewColumn(name, renderer)
            column.set_cell_data_func(renderer, self.format_cell, i)
            self.treeview.append_column(column)
        if not self.SELECTABLE:
            self.treeview.get_selection().set_mode(Gtk.SelectionMode.NONE)

        self.scroll = Gtk.ScrolledWindow()
        self.scroll.set_child(self.treeview)
        self.scroll.set_propagate_natural_width(True)

        self.lbStatus = Gtk.Label(xalign=0)
        self.lbStatus.set_margin_start(4)

        horizontal, vertical = Gtk.Orientation.HORIZONTAL, Gtk.Orientation.VERTICAL
        self.bxchose = Gtk.Box(orientation=horizontal, spacing=6)
        self.boxgraph = Gtk.Box(orientation=horizontal, spacing=6)
        self.boxplot1 = Gtk.Box(orientation=vertical, spacing=6)
        self.boxsubgraph = Gtk.Box(orientation=vertical, spacing=6)
        self.boxV = Gtk.Box(orientation=vertical, spacing=6)
        self.bxbutton = Gtk.Box(orientation=horizontal, spacing=6)
        self.bxTodos = Gtk.Box(orientation=horizontal, spacing=6)
        self.bxlist = Gtk.Box(orientation=vertical, spacing=6)

        self.fg, self.ax, self.cv1 = self.new_plot()
        self.fg2, self.ax2, self.cv2 = self.new_plot()
        self.fg4, self.ax4, self.cv4 = self.new_plot()
        self.toolbar = Toolbar(self.cv1)

        self.ax.set_title(self.TITLE1)
        self.ax2.set_title(self.TITLE2)
        self.ax4.set_title(self.TITLE4)
        self.ax4.set_xlabel('Concentration')

        # plot 4: points, error bars and the line fitted through the origin
        self.line4, = self.ax4.plot([], [], 'ok')
        self.l4 = Line2D([], [], color='red', linewidth=1.5)
        self.ax4.add_line(self.l4)
        self.bars4 = LineCollection([], colors='k', linewidths=1)
        self.ax4.add_collection(self.bars4)

        # left to right: Remove Last, [Skip], Next
        pack(self.bxbutton, self.buttonQuit, expand=True)
        if self.SKIP:
            pack(self.bxbutton, self.btSkip, expand=True)
        pack(self.bxbutton, self.buttonOK, expand=True)

        pack(self.bxchose, self.lbEsc)
        pack(self.bxchose, self.filepath, expand=True)
        pack(self.bxchose, self.btBrowse, self.btFile)

        pack(self.boxplot1, self.toolbar)
        pack(self.boxplot1, self.cv1, expand=True)

        pack(self.boxsubgraph, self.cv2, self.cv4, expand=True)

        pack(self.boxgraph, self.boxplot1, self.boxsubgraph, expand=True)
        # equal columns: the toolbar's natural width would otherwise give plot 1 more
        self.boxgraph.set_homogeneous(True)

        pack(self.boxV, self.bxchose)
        pack(self.boxV, self.boxgraph, expand=True)
        pack(self.boxV, self.lbStatus)

        pack(self.bxlist, self.btConcentra)
        pack(self.bxlist, self.scroll, expand=True)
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

        self.shortcuts = Gtk.ShortcutController()
        self.add_controller(self.shortcuts)
        self.add_shortcut("<Control>Return", self.buttonOK, "Accept this sample")
        self.add_shortcut("<Control>z", self.buttonQuit, "Undo the last accepted sample")
        self.add_shortcut("<Control>s", self.btSalva, "Write the results to a file")
        self.add_shortcut("<Control>o", self.btBrowse, "Choose the file of this sample")

        self.set_state()

    def new_plot(self):
        """Return (figure, axes, canvas) for one plot area."""
        fig = Figure(layout='constrained')
        return fig, fig.add_subplot(111), self.CANVAS(fig)

    def add_shortcut(self, accel, button, tip):
        """Make the key combination `accel` click `button` (when it is enabled)."""
        def activate(widget, args):
            if button.get_sensitive():
                button.emit("clicked")
            return True

        self.shortcuts.add_shortcut(Gtk.Shortcut.new(
            Gtk.ShortcutTrigger.parse_string(accel),
            Gtk.CallbackAction.new(activate)))
        button.set_tooltip_text("%s (%s)" % (tip, accel.replace("<Control>", "Ctrl+")))

    def on_entry_activate(self, entry):
        """Enter in the file field analyses the file."""
        if self.btFile.get_sensitive():
            self.btFile.emit("clicked")

    @property
    def quad(self):
        """Accepted samples as (concentration, value, error), in table order."""
        return [self.results[row] for row in sorted(self.results)]

    def sample_name(self):
        """Name of the sample in the current table row."""
        return self.liststore[self.listline][0]

    def Slope(self, x, a):
        return a*x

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

        self.refresh_status()
        self.lbStatus.set_text(self.status_text())
        self.treeview.queue_draw()      # the current row is drawn in bold
        if pending:
            self.treeview.scroll_to_cell(
                Gtk.TreePath.new_from_indices([self.listline]), None, False, 0, 0)

    def refresh_status(self):
        """Fill the Status column from the state, so it cannot get out of sync."""
        col = len(self.TYPES)
        for i, row in enumerate(self.liststore):
            if i in self.results:
                status = 'accepted'
            elif i == self.listline and self.analysing:
                status = 'analysing'
            elif i < self.listline:
                status = 'skipped'
            else:
                status = 'pending'
            if row[col] != status:
                row[col] = status

    def status_text(self):
        """One-line instruction for the current state."""
        n = len(self.liststore)
        if n == 0:
            return 'Click "%s" to load the sample list.' % self.CONC_LABEL
        if self.listline >= n:
            return ('End of the list: %d of %d samples accepted. '
                    'Click Save to write the results.' % (len(self.results), n))

        where = 'Sample %d/%d (%s)' % (self.listline + 1, n, self.sample_name())
        if not self.analysing:
            return '%s: choose its file (Browse) and click "Analyse Files", or Skip it.' % where
        if not self.fitted:
            return '%s: %s.' % (where, self.HINT_RANGE)
        return '%s: fit done. Click Next to accept it, or drag again to change the range.' % where

    def format_cell(self, column, renderer, model, it, i):
        """Text of table column `i`: numbers formatted (the result column stays
        "—" until the sample is accepted) and the current row in bold."""
        row = model.get_path(it).get_indices()[0]
        value = model[it][i]
        if i == 2 and row not in self.results:
            text = "—"
        elif i in self.FORMATS:
            text = self.FORMATS[i] % value
        else:
            text = str(value)
        renderer.set_property("text", text)
        renderer.set_property("weight", 700 if row == self.listline else 400)

    def load_table(self, rows):
        """Replace the sample table (one list per sample) and start a new series."""
        for row in list(self.results):
            self.forget(row)
        self.liststore.clear()
        for row in rows:
            self.liststore.append(list(row) + ['pending'])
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
        self.update_legend()
        self.fg2.canvas.draw()

    def forget(self, row):
        """Drop the accepted result of table row `row`."""
        del self.results[row]
        for artist in self.plotted.pop(row, []):
            artist.remove()
        self.liststore[row][2] = 0.0

    def update_legend(self):
        """Legend of plot 2: one entry per accepted sample."""
        handles, labels = self.ax2.get_legend_handles_labels()
        if handles:
            self.ax2.legend(handles, labels, loc="upper left", fontsize="small")
        elif self.ax2.get_legend():
            self.ax2.get_legend().remove()

    def rescale_plot2(self):
        self.ax2.relim()
        self.ax2.autoscale_view()

    def redraw_results(self):
        """Redraw plots 2 and 4 from the accepted samples only."""
        self.line2.set_data([], [])   # preview of a sample that is no longer current
        self.rescale_plot2()
        self.update_legend()
        self.fg2.canvas.draw()
        self.plot4(np.array(self.quad).reshape(-1, 3))

    def plot4(self, data):
        """Plot the accepted (concentration, value, error) rows: points with
        error bars and a line through the origin fitted to them, whose slope
        goes in the title."""
        title = self.TITLE4
        if len(data):
            lim = max(data[:, 0])*1.1
            x4 = np.arange(0, lim, lim/15)
            with warnings.catch_warnings():
                # a single point gives no covariance: the slope is shown without error
                warnings.simplefilter("ignore", OptimizeWarning)
                p4, pcov4 = curve_fit(self.Slope, data[:, 0], data[:, 1])
            self.l4.set_data(x4, self.Slope(x4, *p4))
            title += '\n%s = %s' % (
                self.SLOPE_LABEL, value_error(p4[0], np.sqrt(pcov4[0, 0])))
        else:
            self.l4.set_data([], [])

        self.line4.set_data(data[:, 0], data[:, 1])
        err = np.nan_to_num(data[:, 2], posinf=0.0)
        self.bars4.set_segments(
            [[(x, y - e), (x, y + e)] for x, y, e in zip(data[:, 0], data[:, 1], err)])
        self.ax4.set_title(title)

        self.ax4.relim()  # recompute the ax.dataLim
        if len(data):     # relim ignores the error bars
            self.ax4.update_datalim(np.concatenate((
                np.column_stack((data[:, 0], data[:, 1] - err)),
                np.column_stack((data[:, 0], data[:, 1] + err)))))
        self.ax4.autoscale_view()  # update ax4 lim

        self.fg4.canvas.draw()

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
