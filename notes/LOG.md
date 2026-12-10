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
  browser. The editor and the defaults name single series only; a bare key (all of a group's
  series) is still accepted, for the Coils tab and notebooks.
- Legends start just right of each plot, or of its right axis: scrub.js measures the axis once
  drawn (`layout.meta.legend_axis`) and moves the legend there.
- Plots start as empty transparent figures, so an unloaded page is not a grid of white boxes in
  dark mode. The tab bar no longer shrinks under the File tab (Dash's `.tab-parent` wrapper).
- Axis labels are symbols (P, T, n_e, ψ, ΔΨ, ℓ_i, ...). The plot editor opens as a panel over the
  plots, which keep their size.
- Profiles can be drawn on ρ_tor as well as ψ_N and ρ_pol: TORAX's ρ_tor(ψ_N) at the sample
  nearest t, so the x values move while scrubbing (sent per sample in the profile payload); the
  Evolution map regrids each sample onto one ρ_tor grid. Files without ρ_tor grey the option out.
- Files open as soon as the path names an `.nc` (picked, typed, Browse…); "Open" is now "Load",
  which drops the cached run and rereads the file (the payload uid carries the file's mtime).
- The ψ_N = 1 surface beyond the plasma (reader.py `separatrix`): its contour inside the limiter,
  drawn with the LCFS layer on diverted slices only. Diverted = an X-point at ψ_N = 1 within 0.005
  (exactly 1.000 when diverted in v3a; limited slices sit at ≥ 1.015). Tracing each X-point's own
  separatrix and strike points was tried and dropped: it drew legs on limited slices.
  contourpy is now a dependency.
- Between TokaMaker slices the equilibrium plot shows what TORAX uses: TORAX's
  `InterpolatedGeometry.get_value` (torax geometry/base.py) blends its geometry linearly between
  neighbouring slices, clamped at the ends, and pulse_design leaves failed slices out of that map.
  scrub.js (`bracket`, `blend`) mixes the ψ_N map, the fill, the LCFS, the magnetic axis and the coil
  currents with the same weight, skipping failed slices; X-points, targets and the open ψ_N = 1
  surface come from the nearer slice. TORAX blends flux-surface averages at fixed ρ, not ψ(R, Z),
  so the mixed map is a close picture of its geometry, not the same object. LCFS outlines are sent
  at common poloidal angles about each slice's axis (all outlines in v3a_fine and v3a_baseline_super
  are star-shaped about it) so they mix point by point. The plot title is only t; the status line
  names the two slices and the weight, at fixed widths (`white-space: pre`).
- The ψ_N = 1 trace ("sep") is now the legs only: points within one map cell (2 cm) of the slice's
  LCFS are cut (the map's own contour of the boundary lies within ~6 mm of TokaMaker's outline,
  the legs >10 cm away). Drawn whole from the nearer slice it read as a second boundary next to the
  blended LCFS. `xpoints` keeps only the nulls on ψ_N = 1 (diverting), so none show while limited;
  drawn as open squares; X-point and strike targets moved to their own "targets" layer, off by
  default. The file has no isoflux (shape) targets: toktox_imas does not write pulse_schedule.
- Time scale toggle (`timescale`): "tx" plays every TORAX step with the blended equilibrium; "tm"
  snaps every view to the TokaMaker slice nearest the slider, unblended, with profiles at the
  TORAX sample nearest the slice time. Play runs on a clock in time (tx) or slice (tm) units, so the
  uneven TORAX steps (0.07 s in the ramp, 1 s in flat-top) no longer change the pace; the tick is
  40 ms (TICK_MS in scrub.js), and a 1x play is 30 s. Measured 24.7 fps on v3a_fine, 1.0-2.0 s of
  pulse per frame.
- Relabelled groups: Powers [MW], Densities, Temperatures, and others. New groups: Coupling cost,
  ρ_tor, and shape targets.
- App icon: the TokaMaker doughnut inside the TORAX torus, whose near side covers it (scripts/make_icon.py).

**Measured in headless Chrome, v3a fine copy (150 equilibria, 1578 play times)**
- First render takes 3.1 s.
- A step takes 60 ms median.
- No console errors.
