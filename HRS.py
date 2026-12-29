#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
@author: Eduardo
22 de Maio de 2017
HyperRayleigh Scattering Analysis
"""

from matplotlib.backends.backend_gtk4cairo import FigureCanvasGTK4Cairo
from matplotlib.widgets import SpanSelector
from matplotlib.lines import Line2D
import numpy as np
import os
from scipy.optimize import curve_fit

from common import BaseWindow, guarded, run

APP_NAME = "HRS Analysis"
APP_ID = "hrs.HRSAnalysis"


class MyWindow(BaseWindow):

    CANVAS = FigureCanvasGTK4Cairo
    TYPES = (str, str, float, float)
    COLUMNS = ("Sample", "Concentration", "Quadratic Coef.", "A (532)")
    CONC_LABEL = "Select Concentration/Absorption File"
    AQV_FILTER = ("Signal files", "*s.dat")

    def __init__(self):
        BaseWindow.__init__(self, APP_NAME)

        self.ax.set_title('HRS Signal')
        self.ax.set_xlabel(r'$I(\omega)$')
        self.ax.set_ylabel(r'$I(2\omega)$')

        self.ax.ticklabel_format(style='sci', scilimits=(-2, 2), axis='both')

        self.ax2.set_xlabel(r'$I(\omega)$')
        self.ax2.set_ylabel(r'$I(2\omega)$')
        self.line2, = self.ax2.plot([], [], 'o')
        self.ax2.ticklabel_format(style='sci', scilimits=(-2, 2), axis='both')

        self.ax4.set_xlabel('Concentration')
        self.ax4.set_ylabel(r'$I(2\omega)/I^2(\omega)$')
        self.line4, = self.ax4.plot([], [], 'ok')
        self.l4 = Line2D([], [], color='red', linewidth=1.5)
        self.ax4.add_line(self.l4)

    def Parabola(self, x, a, b):
        return a*x**2 + b

    def Slope(self, x, a):
        return a*x

    @guarded
    def proximo(self, event):
        params = os.path.join(self.foldername, 'Params', self.filename[:-6])
        data = np.column_stack((self.ref, self.sgn[:, 0], self.sgn[:, 1]))
        np.savetxt(params + '.quadratic', data, delimiter='\t')

        with open(params + '.fit', 'w') as fit:
            fit.write('%f\t%f\n' % (self.p[0], np.sqrt(self.pcov[0, 0])))
            fit.write('%f\t%f\n' % (self.p[1], np.sqrt(self.pcov[1, 1])))

        # [:-1]: the last point is left out of the plots and of the fit range
        errorbar = self.ax2.errorbar(self.ref[:-1], self.sgn[:-1, 0],
                                     yerr=self.sgn[:-1, 1], fmt='o')
        fit_line, = self.ax2.plot(self.x, self.y, 'r-', lw=2)
        self.fg2.canvas.draw()

        self.accept(self.p[0], np.sqrt(self.pcov[0, 0]), [errorbar, fit_line])

    @guarded
    def seleciona(self, event):
        path = self.filepath.get_text()

        if path == "":
            self.alert("Empy filepath", "Please select a file to analyse")

        else:
            self.plota()    # raises if the files cannot be read: nothing is locked

            self.set_title(path)

            self.filename = os.path.basename(path)
            self.foldername = os.path.dirname(path)

            os.makedirs(os.path.join(self.foldername, 'Params'), exist_ok=True)

            self.set_state(analysing=True)

    def EscolheConc(self, event):
        self.choose_file("Select Concentration File", self.EscolheAbs)

    @guarded
    def EscolheAbs(self, concfile):
        self.choose_file("Select Absorption File",
                         lambda absfile: self.importa(concfile, absfile),
                         folder=os.path.dirname(concfile))

    @guarded
    def importa(self, concfile, absfile):
        # atleast_1d/2d: a file with a single row would otherwise be 0-d/1-d
        conc = np.atleast_1d(
            np.genfromtxt(concfile, dtype=None, encoding='utf-8'))
        absorb = np.atleast_2d(np.genfromtxt(absfile, dtype=float))

        if len(conc) != len(absorb):
            self.alert("Unable to import files",
                       "Please check if concentration and absorption files have the same number of rows")
            return

        self.A532 = absorb[-1, 1]    # quirk kept: the last row's A532 is used for all samples
        self.load_table([[str(smp), str(phi), 0.0, a532]
                         for (smp, phi), a532 in zip(conc, absorb[:, 1])])

    def plot4(self, data):
        """Plot the accepted (concentration, coefficient) points and a line
        through the origin fitted to them."""
        if len(data):
            lim = max(data[:, 0])*1.1
            x4 = np.arange(0, lim, lim/15)
            p4, _ = curve_fit(self.Slope, data[:, 0], data[:, 1])
            self.l4.set_data(x4, self.Slope(x4, *p4))
        else:
            self.l4.set_data([], [])

        self.line4.set_data(data[:, 0], data[:, 1])

        self.ax4.relim()  # recompute the ax.dataLim
        self.ax4.autoscale_view()  # update ax4 lim

        self.fg4.canvas.draw()

    @guarded
    def onselect(self, xmin, xmax):
        if not self.analysing:    # the selector stays active after Next/Skip
            return

        imin = np.searchsorted(self.ref[:-1], xmin)
        imax = np.searchsorted(self.ref[:-1], xmax)

        if imax - imin < 3:
            self.alert("Too few points",
                       "Select at least 3 points to fit the parabola")
            return

        # weighted fit (disabled): add sigma=self.sgn[imin:imax, 1], absolute_sigma=True
        p, pcov = curve_fit(
            self.Parabola, self.ref[imin:imax], self.sgn[imin:imax, 0])

        data = np.array(self.quad + [(
            float(self.liststore[self.listline][1]),
            p[0],
            np.sqrt(pcov[0, 0]))])

        print(data)

        self.plot4(data)

        self.p, self.pcov = p, pcov
        self.x = np.arange(0, 1.05*max(self.ref), max(self.ref)/11.0)
        self.y = self.Parabola(self.x, *self.p)

        self.line.set_data(self.x, self.y)
        self.fg.canvas.draw()

        self.set_state(analysing=True, fitted=True)

    def plota(self):
        print('Analising sample: %s' % self.filepath.get_text())

        path = self.filepath.get_text()
        signal = np.genfromtxt(path, skip_footer=21)
        reference = np.genfromtxt(path[:-5] + 'r.dat', skip_footer=22)

        ref_temp = np.average(reference, axis=1)
        sgn_temp = np.column_stack((
            np.average(signal, axis=1),
            np.std(signal, axis=1, ddof=1)))

        medref = np.average(ref_temp[2:8])
        medsgn = np.average(sgn_temp[2:8, 0])

        ipeak = np.argmax(ref_temp)

        self.sgn = sgn_temp[ipeak:, :][::-1]
        self.sgn[:, 0] -= medsgn
        self.sgn[:, 1] = np.sqrt(self.sgn[:, 1]**2 + 1.0e-12)

        self.ref = ref_temp[ipeak:][::-1] - medref

        self.sgn[:, 0] = (2*self.sgn[:, 0])/(10**(-self.A532*0.5) + 10**(-self.A532*1.5))

        self.ax.cla()
        self.ax.set_title('HRS Signal')
        self.ax.set_xlabel(r'$I(\omega)$')
        self.ax.set_ylabel(r'$I(2\omega)$')

        self.ax.ticklabel_format(style='sci', scilimits=(-2, 2), axis='both')

        self.span = SpanSelector(self.ax, self.onselect, 'horizontal',
                                 useblit=False, props=dict(
                                     alpha=0.7, facecolor='#aec7e8'))

        self.ax.errorbar(self.ref[:-1], self.sgn[:-1, 0],
                         yerr=self.sgn[:-1, 1], fmt='ok-')

        self.line, = self.ax.plot(self.ref[:-1], self.sgn[:-1, 0], 'r-', lw=2,
                                  zorder=9)
        self.line.set_data([], [])

        self.fg.canvas.draw()

    def default_save_name(self):
        return self.filename.split('_')[0] + '.HRS'


if __name__ == '__main__':
    run(MyWindow, APP_ID)
