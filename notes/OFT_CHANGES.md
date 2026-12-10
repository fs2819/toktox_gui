# Changes deferred to OFT and the IMAS writer

They are for a new branch of `fs2819-OpenFUSIONToolkit`. The writer `toktox_imas.py` currently
lives outside OFT, in `~/github/toktox_imas/`, and several items were done there on 2026-12-10
without touching OFT; each says so below. Still open: 1 (needs OFT), 4, 5.

1. **Move the writer into OFT and call it automatically.** Put it under `TokaMaker/` and call it
   at the end of `fly()` (or in `run_tmtx_from_config`), so every run writes its `.nc`. Today
   it is run by hand, and two of the three existing files use an older schema (no 2-D maps,
   wall, or coil geometry).

2. **Missing values are written as 0.** The writer applies `nan_to_num(nan=0.0)` in
   `_put_profile`, `_fill_profiles_2d`, `_build_core_profiles`, `_put_summary`, and to the coil
   currents. A failed G-S slice therefore reads as real data with Ip = 0 (trial_30, slice 95).
   Leave the node unset (empty in IMAS terms) or write NaN. Until then the GUI infers failures.

   **Done in toktox_imas:** missing values are now written as NaN; the viewer masks them.

3. **Embed the run config and code versions.** Every IDS has
   `code.name/version/commit/repository/parameters`, and the DD defines `parameters` as an XML
   string. Store `tmtx_dict` and `torax_dict` there, with the OFT commit and TORAX version in
   the other fields. The GUI needs this to show run settings and, in Phase 2, to re-run from a
   file.

   **Done in toktox_imas:** every IDS's `code` has the OFT commit (git describe in the OFT package dir) and repository, the full `save_tmtx_config` text as `<parameters><tmtx_config_py><![CDATA[…]]>`, and the TORAX version in `code.library[0]`. OFT's own `__version__` is still the unfilled CMake placeholder, so `code.version` is empty.

4. **Put targets in `pulse_schedule`.** DD 4.1.1 has homes for them:
   - Ip waveform: `flux_control.ip`
   - LCFS isoflux targets: `position_control.boundary_outline`
   - X-point and strike-point targets: `position_control.x_point`, `position_control.strike_point`
   - Density reference: `density_control.n_e_line`

   X-point targets currently go into `equilibrium.constraints.x_point.position_measured`, and the
   LCFS targets are not written at all.

5. **Put sources in `core_sources`.** ECRH, generic heating, NBI current, gas puff, pellets,
   ohmic, and fusion alpha would each become a `source[]` with powers, profiles, and
   `j_parallel`. pulse_design's "Sources" panel and the per-actuator current profiles need these.

6. **Diagnostics with no DD home.** These are P_LH (Martin, Delabie), coupling errors and cost
   per loop, the coil-bound tunnel, the flattop/phase mask, TM V_loop and resistance, and the
   loop count. Options are a non-IMAS group (e.g. `/tmtx`) in the same `.nc`, after checking that
   imas-python ignores it, or a sidecar file.

   **Done in toktox_imas:** a non-IMAS `tmtx` netCDF group (imas-python ignores it) holds P_fusion, P_LH Martin/Delabie, the TORAX current components at full resolution, coupling errors per TM time, coupling cost per loop, the coil-bound tunnel, the flattop mask, TM V_loop and the final loop number. TM resistance is not written.

7. **The volume averages are not volume-weighted.**
   `core_profiles.global_quantities.t_e_volume_average` and `n_e_volume_average` are plain means
   over the ψ_N grid. Weight them by dV/dψ or drop them.

   **Done in toktox_imas:** the volume averages now come from TORAX's own volume-weighted `T_e_volume_avg` and `n_e_volume_avg`.

8. **`rho_tor_norm` is empty by design.** Many IMAS tools key on it. It could be filled from
   toroidal flux (∫ q dψ), since `boundary.phi` is already computed.

   **Done in toktox_imas:** `rho_tor_norm` and `rho_tor` are filled, from ∫ q dψ.

9. **2-D grid resolution.** At 65×65 the contours are coarse near the X-point. Consider allowing
   129×129 for final runs, at roughly 4× the cost.

10. **The 2-D grid covers only the limiter's bounding box** (R 3.4–5.8 m, Z ±4.1 m for
    trial_30). pulse_design's movie frames draw flux contours out past the PF coils, which the
    `.nc` can't reproduce. Consider making the extent configurable, e.g. the mesh bounding box.

    **Done in toktox_imas:** `box_2d` takes `"mesh"` (the whole mesh) or an explicit `(R0, R1, Z0, Z1)`; the default is still the limiter box.

11. **`summary.fusion.power` holds the alpha power.** `_SUMMARY_MAP` maps TORAX
    `P_alpha_total` to `fusion.power`, but the DD defines that as the total fusion power. In
    trial_30 at 500 s, `fusion.power` = 185 MW, and Q = 18.15 = 5 × 185 / (50 + 0.98). Write
    `5 × P_alpha` (or TORAX's `P_fusion`) there and keep alpha power for
    `fusion.power_alpha`, if the DD has one.

    **Not a bug:** DD 4.1.1 defines `summary.fusion.power` as the power coupled to the plasma by fusion, i.e. the alpha power, so the mapping is right. toktox_imas now also writes `fusion.neutron_power_total` (P_fusion − P_alpha) and P_fusion in the `tmtx` group.

12. **Older files carry no coil turns.** Files written before the coil geometry was added store
    only the current per winding, so A-turns (what pulse_design plots) can't be recovered. Fixed
    in the current writer through `coil.element.turns_with_sign`.

13. **Shape parameters differ from the ones pulse_design displays.** For the ARC v4c run at
    t = 91.72 s, the movie frame shows κ = 2.061, δ = 0.618, a = 1.242 m, while the file has
    κ = 2.107, δ = 0.609, a = 1.239 m. The writer prefers `get_stats()` values (measured to the
    X-point), while pulse_design shows its traced-LCFS values. Pick one definition, or write
    both.

    **Explained, and done in toktox_imas:** the movie frame prints the scheduled shape *targets* (TMTX state `a`, `kappa`, `delta`, interpolated from the schedule), not a traced-LCFS measurement. The file keeps the measured values and now also writes the targets (`tmtx` group, `target_*`); the viewer shows both.

14. **`pf_active.coil.current_limit_max` is not the design limit.** In v3a_baseline_super, CS1L's
    limit works out to 12.2 MA-turns (10.6 kA/winding × 1150), but the coil carries up to 47.9
    MA-turns. The writer takes `tmtx._coil_bounds` as it stands after `fly()`, which looks like
    the rate-limited bound of the last solve. Write the user's static bounds instead, and the
    per-solve bounds (the "tunnel") as their own time series.

    **Done in toktox_imas:** `current_limit_max` comes from `_coil_bounds_global` (the configured bounds), and the per-solve rate-limited box is written as `coil_bound_min/max` in the `tmtx` group.

15. **Failed solves in the final loop look like real equilibria.** In the v3a_baseline_super run,
    the log reports 10 failed solves in loop 3 (t = 0.8, 20, 30, 915.6, 933.2, …). The `.nc`
    holds plausible values at those times: Ip, q95, the LCFS, the 2-D maps, all close to their
    neighbours. That is likely the previous loop's equilibrium or the unconverged last iterate,
    and nothing in the file marks it. Ip == 0 only catches failures where no equilibrium object
    exists. Write the solve status per slice to `equilibrium.time_slice.convergence.result`
    (plus `iterations_n`), or leave failed slices empty. The viewer reads the run log as a
    stopgap.

    **Done in toktox_imas:** `equilibrium.time_slice.convergence.result` is set per slice (converged, or unconverged where the final loop has no successful solve), and the viewer reads it before falling back to the run log. `iterations_n` is not written.
