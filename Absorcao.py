#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
@author: Eduardo
22 de Maio de 2017
HyperRayleigh Scattering Analysis
"""

from matplotlib.backends.backend_gtk3agg import FigureCanvasGTK3Agg
from matplotlib.widgets import SpanSelector
import numpy as np
from scipy.optimize import curve_fit

from common import BaseWindow, guarded, run
from gi.repository import Gtk

APP_NAME = "Linear Absorption Analysis"


class MyWindow(BaseWindow):

    CANVAS = FigureCanvasGTK3Agg
    COLUMNS = ("Sample", "Concentration", "Abs (532)")
    SKIP = True

    def __init__(self):
        BaseWindow.__init__(self, APP_NAME)

        self.set_position(Gtk.WindowPosition.CENTER)

        self.sel = self.treeview.get_selection()
        self.sel.set_mode(Gtk.SelectionMode.NONE)

        self.ax.set_title('Absorption Spectrum')
        self.ax.set_xlabel(r'$\lambda$ (nm)')
        self.ax.set_ylabel('A (O.D)')

        self.ax2.set_title('Absorption Todas')
        self.ax2.set_xlabel(r'$\lambda$ (nm)')
        self.ax2.set_ylabel('A (O.D)')
        self.line2, = self.ax2.plot([], [])

        self.ax4.set_title('Beer-Lambert Law')
        self.line4, = self.ax4.plot([], [], 'ok')

    @guarded
    def proximo(self, event):
        line, = self.ax2.plot(self.spect[:, 0], self.corrspect)
        self.fg2.canvas.draw()

        self.accept(self.a532, np.sqrt(self.pcov[0, 0]), [line])

    @guarded
    def seleciona(self, event):
        if self.filepath.get_text() == "":
            self.alert("Empy filepath", "Please select a file to analyse")
        else:
            self.plota()    # raises if the file cannot be read: nothing is locked
            self.set_title(self.filepath.get_text())
            self.set_state(analysing=True)

    @guarded
    def EscolheConc(self, event):
        concpath = self.choose_file("Select Concentration File")
        if concpath is None:
            return

        try:
            with open(concpath, 'r') as concfile:
                rows = [[smp, phi, 0.0]
                        for smp, phi in (line.split() for line in concfile
                                         if line.strip())]
        except ValueError:
            self.alert("Unable to import file",
                       "Please check if the file has two columns: sample, concentration")
            return

        self.load_table(rows)

    def plot4(self, data):
        self.line4.set_data(data[:, 0], data[:, 1])

        # recompute the ax.dataLim
        self.ax4.relim()
        # update ax.viewLim using the new dataLim
        self.ax4.autoscale_view()

        self.fg4.canvas.draw()

    @guarded
    def onselect(self, xmin, xmax):
        if not self.analysing:    # the selector stays active after Next/Skip
            return

        imin = np.searchsorted(self.spect[:, 0], xmin)
        imax = np.searchsorted(self.spect[:, 0], xmax)

        if imax - imin < 2:
            self.alert("Too few points",
                       "Select at least 2 points to fit the baseline")
            return

        i532 = np.searchsorted(self.spect[:, 0], 532)

        p, pcov = curve_fit(
            self.Baseline,
            self.spect[imin:imax, 0],
            self.spect[imin:imax, 1])

        corrspect = self.spect[:, 1] - self.Baseline(self.spect[:, 0], *p)
        a532 = corrspect[i532]    # IndexError if the spectrum stops before 532 nm

        data = np.array(self.quad + [(
            float(self.liststore[self.listline][1]),
            a532, np.sqrt(pcov[0, 0]))])

        print(data)

        self.pcov, self.corrspect, self.a532 = pcov, corrspect, a532

        x = np.arange(300, 1100, 10)

        self.line.set_data(x, self.Baseline(x, *p))
        self.fg.canvas.draw()

        self.plotaax2()
        self.plot4(data)

        self.set_state(analysing=True, fitted=True)

    def plota(self):
        print('Analising sample: %s' % self.filepath.get_text())

        # read first: if the file is unreadable the previous sample stays untouched
        self.spect = np.genfromtxt(self.filepath.get_text(), skip_header=2)

        self.ax.cla()
        self.ax.set_title('Absorption Spectrum')
        self.ax.set_xlabel(r'$\lambda$ (nm)')
        self.ax.set_ylabel('A (O.D)')
        self.ax.set_xlim(350, 950)
        self.ax.set_ylim(-0.1, 3)

        self.ax.ticklabel_format(style='sci', scilimits=(-2, 2), axis='both')

        self.span = SpanSelector(self.ax, self.onselect, 'horizontal',
                                 useblit=False, props=dict(
                                     alpha=0.7, facecolor='#aec7e8'))

        self.ax.plot(self.spect[:, 0], self.spect[:, 1], '-', alpha=0.85)

        self.line, = self.ax.plot(self.spect[:, 0], self.spect[:, 0],
                                  lw=2, zorder=9)

        self.line.set_data([], [])
        # recompute the ax.dataLim
        self.ax.relim()
        # update ax.viewLim using the new dataLim
        self.ax.autoscale_view()

        self.fg.canvas.draw()

    def plotaax2(self):
        self.line2.set_data(self.spect[:, 0], self.corrspect)
        self.ax2.set_xlim(350, 950)
        self.ax2.set_ylim(-0.1, 3)
        self.fg2.canvas.draw()

    def default_save_name(self):
        return self.filepath.get_text().split('/')[-1].split('_')[0] + '.blb'

    @guarded
    def skip(self, event):
        self.listline += 1
        self.set_state()

    def Baseline(self, x, a):
        # array (not scalar): newer matplotlib rejects a scalar in set_data
        return np.full_like(x, a, dtype=float)


if __name__ == '__main__':
    run(MyWindow, APP_NAME)
