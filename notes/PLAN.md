# toktox_gui plan

Local app to visualize TokaMaker+TORAX (toktox) runs from the IMAS netCDF file written by
`tmtx_to_imas.py`. Phase 2 (later): set up and launch runs from the same app.

## What exists (surveyed 2026-10-01)

**Writer.** `~/fsheehan_drive/02_areas/Columbia/02_Columbia_areas/TokaMaker_TORAX/tmtx_to_imas/tmtx_to_imas.py`.
Standalone, not in OFT: no copy of `pulse_design.py` (fork, upstream, installed venv) contains IMAS
code. Uses imas-python 2.1.0, Data Dictionary 4.1.1, netCDF backend. Called by hand after `fly()`:
`save_tmtx_imas(tmtx, "run.nc")`.

**Example files** (the test set):

| file | date | IDSs | eq slices | 2-D ψ, wall, coil geometry |
|---|---|---|---|---|
| `tmtx_to_imas/trial_30_remake_nc_output.nc` (34 MB) | Sep 2 | equilibrium, core_profiles, core_transport, pf_active, wall, summary | 98 (slice 95 failed) | yes |
| `Scenarios-Control/ARC/ARC_TMTX/arc_v4c_from_toktox_975s_*/arc_v4c_from_toktox_975s.nc` (18 MB) | Aug 18 | same, no wall | 73 | no |
| `tmtx_to_imas/v3a_open_rampup_50s.nc` (12 MB) | Aug 24 | same, no wall | 50 | no |

Two of three files predate the 2-D maps, so the viewer must work without them.

**File conventions the reader must handle**
- Each IDS is the netCDF group `<ids>/0`; variables are named by dotted DD path
  (`time_slice.profiles_1d.q`), with arrays of structures flattened onto a leading index.
- Ragged arrays are padded with fill (9.97e36) and the true length sits in a `:shape` companion
  (named after the structure for arrays of structures, e.g. `contour_tree.node:shape`).
- A failed G-S slice has a zero-length `profiles_2d` and zeros elsewhere (the writer applies
  `nan_to_num(nan=0)`), so Ip = 0 there. The reader has to infer and mask these.
- Units are DD units: ψ in Wb (TokaMaker's Wb/rad × 2π), T in eV, β_pol/β_tor as fractions,
  coil current per winding (A-turns = `current.data × element.turns_with_sign`).
- core_profiles and core_transport sit on `rho_pol_norm = sqrt(ψ_N)`; `rho_tor_norm` is empty.
- `summary` is on TORAX's fine time base (734–4023 points); everything else on `tm_times`.
- X-point targets live in `equilibrium.time_slice.constraints.x_point.position_measured`,
  achieved X-points in `position_reconstructed` and in `contour_tree.node` (critical_type 1).

**Read speed.** imas-python reads every IDS in ~0.4 s (+1 s import); raw netCDF4 ~0.1 s.

**Environment.** `TokaMaker_TORAX_project/.venv` (Python 3.12) has imas-python, xarray, netCDF4,
plotly 7.0.0, but no Dash. uv 0.12 is installed; node is not. PyPI reachable: Dash 4.4.1,
pywebview 6.2.1.

**What the user looks at today.** pulse_design's movie frame: R–Z equilibrium (ψ contours,
coils colored by A-turns, wall, vessel, X-point targets) | stacked scalar traces with a time
cursor | profiles at that time, with TM-vs-TX overlays. Plus `plot_scalars` (15-panel grid),
profile evolution, coil current tunnel, LCFS evolution, P_LH components, errors, coupling
convergence.

## Reference apps (surveyed 2026-10-01)

- **fusionsimulator.io** ([d-burg/fusion-sim](https://github.com/d-burg/fusion-sim)): the UX
  target. It runs a Rust physics engine compiled to WebAssembly under a React/TypeScript frontend
  of about 14.6k lines. The plots are hand-drawn on canvas with no chart library, and the 3-D
  port view uses three.js. Every snapshot stays in browser memory, so scrubbing never waits on a
  server. Patterns worth copying:
  - a trace panel whose channels are picked from a dropdown, with a shared time cursor and
    click/drag scrubbing;
  - profile tiles with axis limits fixed across the whole pulse, so scrubbing shows evolution
    rather than rescaling;
  - an equilibrium canvas;
  - a status panel of key parameters at t.
- **HEAT** ([plasmapotential/HEAT](https://github.com/plasmapotential/HEAT), `source/dashGUI.py`):
  a fusion code with a Dash GUI that both sets up and runs simulations and shows the results,
  including an equilibrium time slider. It is the precedent for Phase 2. Its GUI is a single
  4.2k-line file; ours stays split into reader / figures / app.
- **IMAS-MUSCLE3 visualization actor**: Panel/HoloViews live dashboards of IDS data, with a time
  parameter.
- **pywebview**: provides only the window (a WKWebView on macOS); the look comes entirely from
  the web UI. [Dash-Standalone-Boilerplate](https://github.com/Ivorforce/Dash-Standalone-Boilerplate)
  wraps Dash in pywebview and builds a `.app` with Nuitka.

## Stack

Python server with a browser UI: **Dash 4 + Plotly** on localhost, laid out like fusion-sim. A
**pywebview** window on the same server gives the native-app feel. The same code also runs in a
plain browser tab.

Scrubbing runs client-side. On file open, Python reads the `.nc` and sends the whole run to the
browser once. Profiles are cut to about 200 points and outlines to about 400, which brings
trial_30 to roughly 11 MB as float32; the five 2-D maps are 8 MB of that, and ψ alone is 1.7 MB.
A small JavaScript clientside callback then redraws on slider moves with no Python round trip.
Everything else stays in Python:
- reading the file;
- choosing channels;
- building figures;
- later, launching runs.

Rejected:
- **fusion-sim's own stack** (React/TS plus a FastAPI backend): the most polish, but it costs a
  second language and a node toolchain (not installed), around 10k lines of TypeScript, and
  figures that can't be reused in a notebook. The reader and its run payload don't depend on the
  frontend, so a custom frontend could still replace Dash later.
- **Panel/HoloViz**: viable, and the IMAS community uses it. But it is Bokeh rather than Plotly,
  and it leans on `param` classes.
- **Native SwiftUI**: IMAS reading and every plot would be reimplemented in Swift, with no code
  shared with the Python stack Phase 2 has to drive.
- **Static HTML export**: there would be no server to launch runs from in Phase 2.
- **Streamlit**: it reruns the whole script on every slider move.
- **NiceGUI**: it resends whole Plotly figures on each update, and it leans on stateful objects.

## Plotting duplication

There are two paths, by design:
- **pulse_design matplotlib plots**, from the live run object, in scripts and notebooks;
- **the GUI**, from the `.nc`.

The GUI's figure functions are Python and Plotly, so they also work in a notebook given a `.nc`,
which is a third path at no extra cost. The real duplication risk is in derived quantities
(flux consumed, A-turns, TM-vs-TX comparisons). The GUI should derive as little as possible and
match pulse_design's definitions for what it does derive. Once the writer moves into
pulse_design (planned, possibly within this project, but deferred), those quantities can be
written to the file instead.

The viewer gets its own uv venv (numpy, imas-python + netCDF4, plotly, dash, pywebview),
separate from the OFT/TORAX venv, so it never imports JAX or OFT. Reading goes through
imas-python: it already handles ragged arrays and DD version conversion, and it supplies units
and documentation for every node.

> **Status 2026-10-09:** M0–M4 done; see LOG.md. The reader uses netCDF4 directly (not imas-python),
> and the browser payload is lazy (see LOG.md). Next: the separate run-setup GUI project (`toktox_studio`).

## Layout

```
toktox_gui/
  pyproject.toml
  toktox_gui/
    reader.py     load_run(path) -> dict of numpy arrays with units; failed-slice mask
    figures.py    Plotly figure builders: functions of (run, time index)
    app.py        Dash layout and callbacks
    __main__.py   toktox-gui [run.nc] [--browser]
  notebooks/reader_check.ipynb   reader output against the pulse_design PNGs (matplotlib)
  tests/test_reader.py           the three example files
  notes/          PLAN.md, OFT_CHANGES.md, LOG.md
```

## Views (Phase 1)

1. **Pulse dashboard.** The movie frame made interactive, with a layout like fusion-sim's
   control room. Every panel is user-configured.
   - **Equilibrium panel.** Layers toggle on and off:
     - ψ contours, with an optional j_φ or |B| fill;
     - the LCFS, with a ghost of earlier LCFS outlines;
     - the limiter and vessel;
     - coils colored by A-turns at t;
     - X-point targets vs achieved, and the magnetic axis.

     Older files offer only the LCFS and X-point layers.
   - **Trace panel.** Add or remove rows, and pick channels for each row from any time series
     in the file:
     - summary, equilibrium, and core_profiles globals;
     - coil currents;
     - any profile evaluated at a chosen ρ.

     Overlays such as TM vs TX are on by default. The time cursor is shared across rows, and
     clicking or dragging on any row scrubs.
   - **Profile panel.** Pick the quantities to show. Axis limits are fixed over the pulse, and
     there is an optional ghost of t₀. Defaults are q (TM vs TX), Te/Ti/ne, the j components,
     p and p′, ⟨1/R⟩, ψ, and η.
   - **Status strip.** Key values at t (Ip, q95, β_N, l_i, Q, H98, f_GW, κ, δ) and the slice
     index, flagged when the solve failed.
   - **Time control.** A slider over the equilibrium slices with play, speed, and step. Traces
     use the summary's fine time base, while profiles and equilibria snap to the nearest slice.
   - The chosen layout persists between sessions, so the next file opens the same view.
2. **Scalars.** The `plot_scalars` grid on the summary's fine time base, with TM vs TX overlays.
3. **Profile evolution.** Pick a quantity to see a ρ–t heatmap plus line overlays colored by time.
4. **Coils.** Per-coil traces in A or A-turns, with limits from `current_limit_max`.
5. **Shape.** LCFS overlay colored by time; R, a, κ, δ_u, δ_l vs t; X-point target–achieved
   distance.
6. **Data browser.** A tree of every node in the file with DD units and documentation. Any time
   trace or profile can be plotted ad hoc, which covers whatever the fixed views miss.
7. **Compare runs.** Overlay scalars and profiles from several files, for sweeps and
   toktox_optimize trials.

Every figure exports PNG/SVG from the Plotly toolbar.

## Milestones

| | deliverable | done when |
|---|---|---|
| M0 | git init, uv venv, pyproject, notes | `uv run python -c "import toktox_gui"` works |
| M1 | `reader.py`, reader_check notebook, tests | all three files load; ψ, T, Ip, coil A-turns match pulse_design PNG values at a chosen t; slice 95 masked |
| M2 | Dash app: pulse dashboard and file open | time scrubs smoothly on trial_30 and ARC files; old schema loses only the missing layers |
| M3 | Scalars, Profiles, Coils, Shape, Data browser views | each view renders for all three files |
| M4 | native window and launcher | `toktox-gui run.nc` opens a Mac window; optional `.app` shim that calls the venv |
| M5 | multi-run comparison | two runs overlaid on the scalar and profile views |

Phase 1 comes to roughly 2–3k lines of Python, mostly figure code. The main risk is the data
contract (the gaps listed in `OFT_CHANGES.md`), not the GUI.

## Phase 2 (later): set up and run

- Load a saved `tmtx_config_*.py` (`tmtx_dict` + `torax_dict`), edit it, and save a new config.
- Launch `run_tmtx_from_config(config_file=...)` followed by the IMAS export as a subprocess
  under the OFT/TORAX venv's Python. Tail the TokaMaker_TORAX log into the GUI and open the `.nc`
  when it lands.
- Phase 1 already sets this up: a Python server rather than a static page, and a viewer venv
  kept separate from the run venv.
