# toktox_gui

Viewer for TokaMaker+TORAX (toktox) runs saved as IMAS netCDF (`toktox_imas.py` output).
It scrubs equilibria, time traces and profiles together, and you pick what is plotted.

## Run

```bash
uv sync                                         # once: creates .venv
.venv/bin/toktox-gui v3a_baseline_super.nc      # opens in its own window
.venv/bin/toktox-gui run.nc --browser           # or serve for a browser tab (http://127.0.0.1:8050)
scripts/make_mac_app.sh                         # builds dist/toktox.app; drag it to Applications
uv run python scripts/make_icon.py              # redraws the icon (needs the TORAX logo checkout)
```

A path picked from the list, typed, or chosen with Browse… opens as soon as it names an `.nc`
file; **Load** reads the open file again from disk, e.g. after a run rewrites it.

**Pulse tab**
- **Equilibrium.** Toggle layers (ψ contours, LCFS, LCFS history, coils colored by MA-turns,
  wall, X-points, and the X-point and strike-point targets) and an optional j_φ or |B_pol| fill.
  When diverted, the LCFS layer also draws the rest of the ψ_N = 1 surface inside the wall (the
  divertor legs) and the X-points layer marks the nulls it is diverted on; limited, neither
  shows. On the TORAX time scale it is blended linearly between the two TokaMaker slices around t,
  as TORAX interpolates its geometry; the status line says which two and how far along.
- **Traces and profiles.** Each plot has a left and a right y axis. Open "✎ plots" above
  either column to choose the series on each, e.g. "Powers › alpha", a coil's current or
  bound, or any other time series in the file (marked ⋯). "↺ defaults"
  goes back to `toktox_gui/default_plots.py`, which sets what every new view starts with.
  Profiles can be drawn on ψ_N, ρ_pol or ρ_tor, and their axes stay fixed over the pulse.
- **Time.** "TORAX steps" plays at full TORAX resolution when the file has it (core_profiles
  occurrence 1), at an even pace, with the blended equilibrium; "TM slices" shows everything at
  the TokaMaker slices only, each equilibrium as solved. Clicking a trace jumps to the nearest
  equilibrium, and ← → and ◀ ▶ step through equilibria. Hold shift and hover to scrub.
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
| `toktox_gui/figures.py` | Plotly figures at one slice or time; usable in notebooks (`notebooks/explore_run.ipynb`) |
| `toktox_gui/default_plots.py` | the trace and profile plots shown by default |
| `toktox_gui/app.py` | Dash layout and callbacks; builds the browser payload |
| `toktox_gui/assets/scrub.js` | moves every view through time in the browser, with no round trip to Python |
| `tests/` | `pytest tests` checks the reader and plot specs against five runs; `tests/ui_check.py` drives the app in headless Chrome |

Notes, the plan, and the list of writer/OFT changes are in `notes/`.

To configure and launch runs as well, see `../toktox_studio`, which embeds this viewer as its Results tab.
