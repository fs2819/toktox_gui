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
