#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
@author: Eduardo
22 de Maio de 2017
HyperRayleigh Scattering Analysis
"""

from matplotlib.backends.backend_gtk4agg import FigureCanvasGTK4Agg
from matplotlib.widgets import SpanSelector
import numpy as np
from scipy.optimize import curve_fit

from common import BaseWindow, guarded, run, value_error

APP_NAME = "Linear Absorption Analysis"
APP_ID = "hrs.LinearAbsorption"

XMIN, XMAX = 350, 950    # wavelength range shown in plots 1 and 2 (nm)


def fit_ylim(ax, xmin, xmax):
    """Set the y limits to the data inside [xmin, xmax]. A fixed range would hide
    small absorbances, and the large UV values outside the range would
    squash them."""
    values = []
    for line in ax.lines:
        x, y = (np.asarray(v) for v in line.get_data())
        inside = (x >= xmin) & (x <= xmax)
        if inside.any():
            values.append(y[inside])
    if values:
        values = np.concatenate(values)
        pad = 0.05*(values.max() - values.min()) or 0.1
        ax.set_ylim(values.min() - pad, values.max() + pad)


class MyWindow(BaseWindow):

    CANVAS = FigureCanvasGTK4Agg
    COLUMNS = ("Sample", "Concentration", "Abs (532)")
    FORMATS = {2: '%.4f'}
    SKIP = True
    SELECTABLE = False
    TITLE1 = "Absorption Spectrum"
    TITLE2 = "Accepted spectra"
    TITLE4 = "Beer-Lambert law"
    HINT_RANGE = ("drag on the left plot to select a range without absorption "
                  "(it sets the baseline)")

    def __init__(self):
        BaseWindow.__init__(self, APP_NAME)

        self.ax.set_xlabel(r'$\lambda$ (nm)')
        self.ax.set_ylabel('A (O.D)')

        self.ax2.set_xlabel(r'$\lambda$ (nm)')
        self.ax2.set_ylabel('A (O.D)')
        self.line2, = self.ax2.plot([], [])

        self.ax4.set_ylabel('A (532 nm)')

    @guarded
    def proximo(self, event):
        line, = self.ax2.plot(self.spect[:, 0], self.corrspect,
                              label=self.sample_name())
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

    def EscolheConc(self, event):
        self.choose_file("Select Concentration File", self.importa)

    @guarded
    def importa(self, concpath):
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
        self.ax.set_title('%s\nbaseline = %s   A(532) = %.4f' % (
            self.TITLE1, value_error(p[0], np.sqrt(pcov[0, 0])), a532))
        self.fg.canvas.draw()

        self.plotaax2()
        self.plot4(data)

        self.set_state(analysing=True, fitted=True)

    def plota(self):
        print('Analising sample: %s' % self.filepath.get_text())

        # read first: if the file is unreadable the previous sample stays untouched
        self.spect = np.genfromtxt(self.filepath.get_text(), skip_header=2)

        self.ax.cla()
        self.ax.set_title(self.TITLE1)
        self.ax.set_xlabel(r'$\lambda$ (nm)')
        self.ax.set_ylabel('A (O.D)')
        self.ax.set_xlim(XMIN, XMAX)

        self.ax.ticklabel_format(style='sci', scilimits=(-2, 2), axis='y')

        self.span = SpanSelector(self.ax, self.onselect, 'horizontal',
                                 useblit=False, props=dict(
                                     alpha=0.7, facecolor='#aec7e8'))

        self.ax.plot(self.spect[:, 0], self.spect[:, 1], '-', alpha=0.85)

        self.line, = self.ax.plot(self.spect[:, 0], self.spect[:, 0],
                                  lw=2, zorder=9)

        self.line.set_data([], [])
        fit_ylim(self.ax, XMIN, XMAX)

        self.toolbar.update()    # zoom history of the previous sample
        self.fg.canvas.draw()

    def plotaax2(self):
        self.line2.set_data(self.spect[:, 0], self.corrspect)
        self.rescale_plot2()
        self.fg2.canvas.draw()

    def rescale_plot2(self):
        self.ax2.set_xlim(XMIN, XMAX)
        fit_ylim(self.ax2, XMIN, XMAX)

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
    run(MyWindow, APP_ID)
