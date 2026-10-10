# toktox_gui

Viewer for TokaMaker+TORAX (toktox) runs saved as IMAS netCDF (`tmtx_to_imas.py` output).
It scrubs equilibria, time traces and profiles together, and you pick what is plotted.

## Run

```bash
uv sync                                         # once: creates .venv
.venv/bin/toktox-gui v3a_baseline_super.nc      # opens in its own window
.venv/bin/toktox-gui run.nc --browser           # or serve for a browser tab (http://127.0.0.1:8050)
scripts/make_mac_app.sh                         # builds dist/toktox.app; drag it to Applications
```

**Pulse tab**
- **Equilibrium.** Toggle layers (ψ contours, LCFS, LCFS history, coils colored by MA-turns,
  wall, X-points and targets) and an optional j_φ or |B_pol| fill.
- **Traces.** Add any row from the dropdown: curated TM-vs-TX channels first, then coils, then
  every other time series in the file (marked ⋯). Click a trace to jump to that time; hold
  shift and hover to scrub. ← and → step through slices.
- **Profiles.** Pick any quantities, on ψ_N or ρ_pol. Axes stay fixed over the pulse.
- **Compare.** Overlay a second run, drawn faded.

**Other tabs**
- **Evolution:** a profile as a time × radius map, snapshots at ten times, and the LCFS over the pulse.
- **Coils:** currents at t, plus traces per coil.
- **File:** metadata and a searchable list of every variable.

Selections persist between sessions.

## Code

| file | what it does |
|---|---|
| `toktox_gui/reader.py` | `load_run(path)`: the `.nc` into numpy arrays, converted to pulse_design units; failed G-S slices masked |
| `toktox_gui/figures.py` | Plotly figures at one slice; usable in notebooks (`notebooks/explore_run.ipynb`) |
| `toktox_gui/app.py` | Dash layout and callbacks; builds the browser payload |
| `toktox_gui/assets/scrub.js` | moves every view through time in the browser, with no round trip to Python |
| `tests/` | `pytest tests` checks the reader against four runs; `tests/ui_check.py` drives the app in headless Chrome |

Notes, the plan, and the list of writer/OFT changes are in `notes/`.

To configure and launch runs as well, see `../toktox_studio`, which embeds this viewer as its Results tab.
