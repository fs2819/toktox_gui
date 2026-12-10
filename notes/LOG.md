# Log

## 2026-10-01: survey and plan
Surveyed the writer, the example files and the reference apps; the plan is in PLAN.md and the
deferred OFT/writer changes in OFT_CHANGES.md.

## 2026-10-01: throwaway prototype (Dash + pywebview)
The prototype lives in the session scratchpad (`spike/spike.py`, `spike/assets/scrub.js`); it is
not part of the project. It reads trial_30 with netCDF4 directly and ships the run to the
browser once. Scrubbing runs client-side.

Measured in headless Chrome:
- The browser payload is 4.9 MB (ψ map only, profiles at 200 pts, LCFS at 400 pts).
- First render takes 2.3 s.
- One step to an equilibrium redraw takes about 100 ms median, including the test harness's
  click overhead.
- No console errors.

Working:
- channel pickers rebuild figures server-side, and the time cursor survives the rebuild;
- clicking a trace jumps to the nearest slice;
- play/step;
- slice 95 is flagged as a failed solve;
- profile axes stay fixed over the pulse;
- the pywebview Cocoa backend imports cleanly.

Rough edges to fix in the real build:
- In-plot legends overlap the data, and the PF coil legend overflows its row.
- The slider steps by slice index, and tm_times are non-uniform, so ramp-up takes half the
  slider.
- Traces can be clicked but not drag-scrubbed.
- Contours stop at the limiter box (a data limitation; see OFT_CHANGES item 10).

## 2026-10-09: viewer built (M0–M4)
The viewer is built in this repo. The main sample is `v3a_baseline_super.nc` (391 slices,
127 MB; kept out of git).

**Changes from PLAN.md**
- The reader uses netCDF4 directly rather than imas-python. It takes 0.8 s for the 127 MB file,
  and the file's own unit attributes are enough.
- The browser gets the run's geometry and a 16-bit ψ_N map when the file opens. Profiles go
  only for the selected quantities, and the j_φ/|B_pol| maps only when a fill is chosen. A
  400-slice run would otherwise send ~40 MB.
- The time cursor on trace plots is an HTML overlay positioned from the axis scale, so a step
  never redraws the many-row figures.

**Measured in headless Chrome, v3a_baseline_super**
- First render takes 2.6 s.
- One step takes 42 ms median.
- No console errors across all tabs, compare mode, the older-schema ARC file, or a bad path.
- The native window was smoke-tested: it loads and serves callbacks.

**Validation**
- Reader values match the ARC v4c pulse_design movie frame: Ip, R_geo and B0 exactly, p_axis
  to 0.1%. See tests/test_reader.py.
- OFT_CHANGES.md gained items 11–14: alpha power stored as fusion power, older files without
  turns, the shape-parameter definition mismatch, and coil limits that are not design limits.

**Still open**
- Drag-scrub is shift+hover rather than a true drag.
- Light theme only.
- The slider steps by slice; time-based navigation is through the traces.

## 2026-10-09: dark mode
- **Theme switch:** ◐ system / ☀ light / ☾ dark, remembered per browser. "system" follows macOS live.
- **Figures:** they take `theme=`, and `figures.THEMES` holds the palette's light and dark
  steps. In dark mode the magnitude ramp and the time ordering run dark → bright.
- **Page colours:** CSS variables prefixed `--tt-`, since DataTable defines its own `--hover`.
  Dash 4 components are themed through their `--Dash-*` variables.
- **Fixed: Dash dropdown persistence.** It restored an empty selection over the defaults, so
  the trace and profile pickers showed nothing while traces were drawn. A `picks` store in
  localStorage replaces it.

## 2026-12-10: full-resolution TORAX playback, configurable plots, writer fixes
**Writer (toktox_imas.py, now editable here)**
- core_profiles occurrence 1 holds TORAX profiles at every TORAX output time; occurrence 0 stays
  on the TokaMaker slices.
- New non-IMAS `tmtx` group: diagnostics, the coil-bound tunnel, shape targets, coupling cost.
- NaN for missing values, convergence status per slice, configured coil limits, `code` info
  with the run config, filled rho_tor. OFT_CHANGES.md marks which items this closes.

**Viewer**
- Time is an index into the play timeline (all TM slices ∪ all TORAX times). Playing and
  shift-hover move through it finely; clicks, ←/→ and ◀ ▶ land on equilibria. Each profile
  series is drawn at its own nearest sample; the equilibrium is the nearest slice.
- Plots are specs, `{"left": [...], "right": [...]}`, with channels `key` or `key|series`.
  Defaults come from `toktox_gui/default_plots.py`; the "✎ plots" editor changes them per
  browser.
- Relabelled groups: Powers [MW], Densities, Temperatures, and others. New groups: Coupling cost,
  ρ_tor, and shape targets.
- App icon: the TokaMaker doughnut inside the TORAX torus, whose near side covers it (scripts/make_icon.py).

**Measured in headless Chrome, v3a fine copy (150 equilibria, 1578 play times)**
- First render takes 3.1 s.
- A step takes 60 ms median.
- No console errors.
