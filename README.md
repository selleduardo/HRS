# HRS

Small GTK 4 desktop tools for analysing Hyper-Rayleigh Scattering (HRS) measurements.

| Script | Purpose |
|---|---|
| `Absorcao.py` | Linear absorption analysis: baseline-corrects spectra, reads A(532 nm) and checks Beer-Lambert (A vs. concentration). |
| `HRS.py` | HRS analysis: fits the quadratic HRS signal I(2ω) vs. I(ω) per sample and extracts the quadratic coefficient vs. concentration. |

## Requirements

Python 3 with PyGObject and GTK 4.10 or newer (the file and message dialogs use `Gtk.FileDialog` / `Gtk.AlertDialog`), numpy, scipy and matplotlib (GTK 4 backends).
Tested with Python 3.13, matplotlib 3.10, numpy 2.2, scipy 1.15, GTK 4.18.

Debian/Ubuntu:

```
sudo apt install python3-gi python3-gi-cairo gir1.2-gtk-4.0 python3-numpy python3-scipy python3-matplotlib
```

## Usage

```
python3 Absorcao.py
python3 HRS.py
```

Both scripts import `common.py` (shared GTK window), so keep the three files in the same folder.

The status line at the bottom says what to do next. The table shows each sample's status (the current one in bold). The fit results are in the plot titles. The toolbar above the left plot zooms, pans and saves it (switch zoom/pan off again before dragging a fit range). Keys: `Enter` in the file field analyses it, `Ctrl+Enter` Next, `Ctrl+Z` Remove Last, `Ctrl+S` Save, `Ctrl+O` Browse.

### Absorcao.py

1. **Select Concentration File**: text file with two columns, `sample concentration`.
2. **Browse** to a spectrum (wavelength in nm, absorbance; 2 header lines are skipped) and click **Analyse Files**.
3. Drag on the plot to select a wavelength range with no absorption; a constant baseline is fitted, subtracted, and A(532 nm) is read. A(532 nm) is plotted against concentration with a line through the origin (Beer-Lambert) and its slope.
4. **Next** accepts the sample, **Skip** leaves it out, **Remove Last** undoes the last accepted one (samples skipped after it come up again). Buttons are only enabled when they apply.
5. **Save** writes `<sample>.blb` (tab-separated: concentration, A532, error).

### HRS.py

1. **Select Concentration/Absorption File**: first the concentration file (`sample concentration`), then the absorption file (A532 in the 2nd column; the `.blb` from `Absorcao.py` has this layout). Both must have the same number of rows.
2. **Browse** to a signal file named `<name>_s.dat`; the reference file `<name>_r.dat` must be in the same folder. Columns are repeated acquisitions (averaged); the last 21 lines of the signal file (22 of the reference file) are ignored. Click **Analyse Files**.
3. Drag on the plot to select the fit range. `a·x² + b` is fitted to I(2ω) vs. I(ω); the quadratic coefficient is plotted against concentration with a linear fit through the origin.
4. **Next** accepts the sample (writes `Params/<name>.quadratic` and `Params/<name>.fit` next to the data), **Remove Last** undoes it.
5. **Save** writes `<sample>.HRS` (tab-separated: concentration, quadratic coefficient, error).
