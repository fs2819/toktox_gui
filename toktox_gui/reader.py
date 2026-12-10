"""Read a TokaMaker+TORAX run saved as IMAS netCDF (written by toktox_imas.py) into numpy.

File layout: each IDS occurrence is the netCDF group "<ids>/<occurrence>", with variables named
by their dotted Data Dictionary path (arrays of structures flattened onto a leading index). The
non-IMAS group "tmtx" holds what the DD has no home for. Conventions:

* Ragged arrays are padded with the netCDF fill value; it is read as NaN.
* A TokaMaker slice is failed when equilibrium convergence.result says so (newer files), when Ip
  is 0 or missing (older writers stored a failed solve as zeros), or when the run log beside the
  file lists it. Its TokaMaker quantities are set to NaN.
* DD units are converted to the units pulse_design plots in: psi in Wb/rad (DD: Wb),
  T in keV (DD: eV), MA, MW, 1e20 m^-3, and coil currents in MA-turns (DD: A per winding).
* Time bases: equilibrium, core_profiles, core_transport and pf_active are on the TokaMaker slice
  times; summary, core_profiles occurrence 1 ("core_profiles/1") and most of "tmtx" are on TORAX's
  own, much finer, times. Every series carries its own "t".
* Profiles are on psi_N. core_profiles/1 sits on TORAX's rho_tor grid, whose psi_N moves with time,
  so it is interpolated at each time onto PSI_FINE.
* A table entry whose series name was already found is skipped, so listing the full-resolution
  source first and the TokaMaker-time one after it takes the finer one where the file has it.
"""
import re
from pathlib import Path

import contourpy
import netCDF4
import numpy as np

TWO_PI = 2.0 * np.pi
IDS_NAMES = ("equilibrium", "core_profiles", "core_transport", "pf_active", "wall", "summary")
PSI_FINE = np.linspace(0.0, 1.0, 101) ** 2  # uniform in rho_pol, for the full-resolution profiles
N_SEPARATRIX = 1200  # points kept per slice of the psi_N = 1 contour

# Time traces: (key, label, unit, [(series name, ids, DD path, scale)]).
# A path ending in "[k]" takes element k of a profile (e.g. its axis or edge value).
# "core_transport:<model>" selects a core_transport model by identifier name; "core_profiles/1"
# is the second core_profiles occurrence; "tmtx" is the non-IMAS group.
TRACE_TABLE = [
    ("Ip", "I_p", "MA", [("TM", "equilibrium", "time_slice.global_quantities.ip", 1e-6),
                         ("TX", "summary", "global_quantities.ip.value", 1e-6),
                         ("TX non-inductive", "summary", "global_quantities.current_non_inductive.value", 1e-6),
                         ("TX bootstrap", "summary", "global_quantities.current_bootstrap.value", 1e-6),
                         ("TX ohmic", "summary", "global_quantities.current_ohm.value", 1e-6)]),
    ("Vloop", "V_loop", "V", [("TM", "tmtx", "v_loop_tm", 1.0),
                              ("TX", "summary", "global_quantities.v_loop.value", 1.0)]),
    ("q95", "q_95", "", [("TM", "equilibrium", "time_slice.global_quantities.q_95", 1.0),
                         ("TX", "summary", "global_quantities.q_95.value", 1.0)]),
    ("q0", "q_0", "", [("TM", "equilibrium", "time_slice.global_quantities.q_axis", 1.0),
                       ("TX", "core_profiles/1", "profiles_1d.q[0]", 1.0),
                       ("TX", "core_profiles", "profiles_1d.q[0]", 1.0)]),
    ("betaN", "β_N", "", [("TM", "equilibrium", "time_slice.global_quantities.beta_tor_norm", 1.0),
                          ("TX", "summary", "global_quantities.beta_tor_norm.value", 1.0)]),
    ("betap", "β_p", "", [("TM", "equilibrium", "time_slice.global_quantities.beta_pol", 1.0),
                          ("TX", "summary", "global_quantities.beta_pol.value", 1.0)]),
    ("li", "ℓ_i", "", [("TM", "equilibrium", "time_slice.global_quantities.li_3", 1.0),
                          ("TX", "summary", "global_quantities.li_3.value", 1.0)]),
    ("Q", "Q", "", [("TX", "summary", "global_quantities.fusion_gain.value", 1.0)]),
    # The DD's summary fusion.power is the power coupled to the plasma, i.e. the alpha power.
    ("P", "P", "MW", [("ohmic", "summary", "global_quantities.power_ohm.value", 1e-6),
                           ("radiated", "summary", "global_quantities.power_radiated.value", 1e-6),
                           ("loss (SOL)", "summary", "global_quantities.power_loss.value", 1e-6),
                           ("alpha", "summary", "fusion.power.value", 1e-6),
                           ("fusion", "tmtx", "P_fusion", 1e-6),
                           ("aux", "summary", "heating_current_drive.power_additional.value", 1e-6),
                           ("P_LH Martin", "tmtx", "P_LH_martin", 1e-6),
                           ("P_LH Delabie", "tmtx", "P_LH_delabie", 1e-6)]),
    ("ne", "n_e", "1e20 m^-3", [("line avg", "summary", "line_average.n_e.value", 1e-20),
                                      ("vol avg", "summary", "volume_average.n_e.value", 1e-20),
                                      ("core", "summary", "local.magnetic_axis.n_e.value", 1e-20),
                                      ("edge", "core_profiles/1", "profiles_1d.electrons.density[-1]", 1e-20),
                                      ("edge", "core_profiles", "profiles_1d.electrons.density[-1]", 1e-20)]),
    ("fGW", "f_GW", "", [("TX", "summary", "global_quantities.greenwald_fraction.value", 1.0)]),
    ("T", "T", "keV", [("T_e core", "summary", "local.magnetic_axis.t_e.value", 1e-3),
                                  ("T_i core", "summary", "local.magnetic_axis.t_i_average.value", 1e-3),
                                  ("T_e vol avg", "summary", "volume_average.t_e.value", 1e-3),
                                  ("T_i vol avg", "summary", "volume_average.t_i_average.value", 1e-3),
                                  ("T_e edge", "core_profiles/1", "profiles_1d.electrons.temperature[-1]", 1e-3),
                                  ("T_e edge", "core_profiles", "profiles_1d.electrons.temperature[-1]", 1e-3)]),
    ("H98", "H_98", "", [("TX", "summary", "global_quantities.h_98.value", 1.0)]),
    ("tauE", "τ_E", "s", [("TX", "summary", "global_quantities.tau_energy.value", 1.0)]),
    ("pax", "p_0", "MPa", [("TM", "equilibrium", "time_slice.profiles_1d.pressure[0]", 1e-6),
                              ("TX thermal", "core_profiles/1", "profiles_1d.pressure_thermal[0]", 1e-6),
                              ("TX thermal", "core_profiles", "profiles_1d.pressure_thermal[0]", 1e-6)]),
    ("psi", "ψ", "Wb/rad", [
        ("TM axis", "equilibrium", "time_slice.global_quantities.psi_axis", 1 / TWO_PI),
        ("TM LCFS", "equilibrium", "time_slice.global_quantities.psi_boundary", 1 / TWO_PI),
        ("TX axis", "core_profiles/1", "profiles_1d.grid.psi[0]", 1 / TWO_PI),
        ("TX axis", "core_profiles", "profiles_1d.grid.psi[0]", 1 / TWO_PI),
        ("TX LCFS", "core_profiles/1", "profiles_1d.grid.psi[-1]", 1 / TWO_PI),
        ("TX LCFS", "core_profiles", "profiles_1d.grid.psi[-1]", 1 / TWO_PI)]),
    ("Wmhd", "W_MHD", "MJ", [("TM", "equilibrium", "time_slice.global_quantities.energy_mhd", 1e-6)]),
    ("Efus", "E_fusion", "GJ", [("TX", "summary", "global_quantities.fusion_fluence.value", 1e-9)]),
    ("shape", "κ, δ", "", [("κ", "equilibrium", "time_slice.boundary.elongation", 1.0),
                              ("δ", "equilibrium", "time_slice.boundary.triangularity", 1.0),
                              ("δ_upper", "equilibrium", "time_slice.boundary.triangularity_upper", 1.0),
                              ("δ_lower", "equilibrium", "time_slice.boundary.triangularity_lower", 1.0),
                              ("κ target", "tmtx", "target_elongation", 1.0),
                              ("δ target", "tmtx", "target_triangularity", 1.0)]),
    ("geo", "R, a", "m", [("R_geo", "equilibrium", "time_slice.boundary.geometric_axis.r", 1.0),
                              ("R_axis", "equilibrium", "time_slice.global_quantities.magnetic_axis.r", 1.0),
                              ("a", "equilibrium", "time_slice.boundary.minor_radius", 1.0),
                              ("a target", "tmtx", "target_minor_radius", 1.0)]),
    ("Z", "Z", "m", [("Z_axis", "equilibrium", "time_slice.global_quantities.magnetic_axis.z", 1.0),
                                     ("Z_current centre", "equilibrium", "time_slice.global_quantities.current_centre.z", 1.0)]),
    ("volume", "V", "m^3", [("TM", "equilibrium", "time_slice.global_quantities.volume", 1.0)]),
    ("B0", "B_0", "T", [("TX", "summary", "global_quantities.b0.value", 1.0)]),
    ("cost", "cost", "", [("last loop", "tmtx", "coupling_cost", 1.0)]),
]

# Profiles: (key, label, unit, log axis, [(series name, ids, DD path, scale)]).
PROFILE_TABLE = [
    ("q", "q", "", False, [("TM", "equilibrium", "time_slice.profiles_1d.q", 1.0),
                           ("TX", "core_profiles/1", "profiles_1d.q", 1.0),
                           ("TX", "core_profiles", "profiles_1d.q", 1.0)]),
    ("T", "T", "keV", False, [("T_e", "core_profiles/1", "profiles_1d.electrons.temperature", 1e-3),
                                         ("T_e", "core_profiles", "profiles_1d.electrons.temperature", 1e-3),
                                         ("T_i", "core_profiles/1", "profiles_1d.t_i_average", 1e-3),
                                         ("T_i", "core_profiles", "profiles_1d.t_i_average", 1e-3)]),
    ("n", "n", "1e20 m^-3", False, [("n_e", "core_profiles/1", "profiles_1d.electrons.density", 1e-20),
                                            ("n_e", "core_profiles", "profiles_1d.electrons.density", 1e-20),
                                            ("n_i", "core_profiles/1", "profiles_1d.ion.density", 1e-20),
                                            ("n_i", "core_profiles", "profiles_1d.ion.density", 1e-20)]),
    # Toroidal current densities <j_phi/R>/<1/R>; files before the tmtx group held them, as
    # TORAX's components, in core_profiles j_total/j_ohmic/j_bootstrap/j_non_inductive.
    ("j", "j", "MA/m^2", False, [
        ("total", "core_profiles/1", "profiles_1d.j_phi", 1e-6),
        ("total", "core_profiles", "profiles_1d.j_phi", 1e-6),
        ("total", "core_profiles", "profiles_1d.j_total", 1e-6),
        ("ohmic", "tmtx", "j_ohmic_tx", 1e-6),
        ("ohmic", "tmtx", "j_ohmic", 1e-6),
        ("ohmic", "core_profiles", "profiles_1d.j_ohmic", 1e-6),
        ("bootstrap", "tmtx", "j_bootstrap_tx", 1e-6),
        ("bootstrap", "tmtx", "j_bootstrap", 1e-6),
        ("bootstrap", "core_profiles", "profiles_1d.j_bootstrap", 1e-6),
        ("non-inductive", "tmtx", "j_non_inductive_tx", 1e-6),
        ("non-inductive", "tmtx", "j_non_inductive", 1e-6),
        ("non-inductive", "core_profiles", "profiles_1d.j_non_inductive", 1e-6),
        ("external", "tmtx", "j_external_tx", 1e-6)]),
    ("p", "p", "MPa", False, [("TM", "equilibrium", "time_slice.profiles_1d.pressure", 1e-6),
                                     ("TX thermal", "core_profiles/1", "profiles_1d.pressure_thermal", 1e-6),
                                     ("TX thermal", "core_profiles", "profiles_1d.pressure_thermal", 1e-6)]),
    # TokaMaker's own convention for flux derivatives is per Wb/rad: d/dpsi[Wb/rad] = 2 pi d/dpsi[Wb].
    ("dp", "p′", "MPa/(Wb/rad)", False, [("TM", "equilibrium", "time_slice.profiles_1d.dpressure_dpsi", 1e-6 * TWO_PI)]),
    ("ffp", "FF′", "T^2 m^2/(Wb/rad)", False, [("TM", "equilibrium", "time_slice.profiles_1d.f_df_dpsi", TWO_PI)]),
    ("f", "F", "T m", False, [("TM", "equilibrium", "time_slice.profiles_1d.f", 1.0)]),
    ("psi", "ψ", "Wb/rad", False, [("TM", "equilibrium", "time_slice.profiles_1d.psi", 1 / TWO_PI),
                                               ("TX", "core_profiles/1", "profiles_1d.grid.psi", 1 / TWO_PI),
                                               ("TX", "core_profiles", "profiles_1d.grid.psi", 1 / TWO_PI)]),
    ("rhotor", "ρ_tor", "", False, [("TX", "core_profiles/1", "profiles_1d.grid.rho_tor_norm", 1.0),
                                    ("TX", "core_profiles", "profiles_1d.grid.rho_tor_norm", 1.0)]),
    ("invR", "⟨1/R⟩", "1/m", False, [("TM", "equilibrium", "time_slice.profiles_1d.gm9", 1.0)]),
    ("invR2", "⟨1/R²⟩", "1/m^2", False, [("TM", "equilibrium", "time_slice.profiles_1d.gm1", 1.0)]),
    ("shape", "κ, δ", "", False, [("κ", "equilibrium", "time_slice.profiles_1d.elongation", 1.0),
                                     ("δ_upper", "equilibrium", "time_slice.profiles_1d.triangularity_upper", 1.0),
                                     ("δ_lower", "equilibrium", "time_slice.profiles_1d.triangularity_lower", 1.0)]),
    ("Rio", "R", "m", False, [("R_inboard", "equilibrium", "time_slice.profiles_1d.r_inboard", 1.0),
                                     ("R_outboard", "equilibrium", "time_slice.profiles_1d.r_outboard", 1.0)]),
    ("chi", "χ", "m^2/s", True, [
        ("χ_e turb", "core_transport:anomalous", "model.profiles_1d.electrons.energy.d", 1.0),
        ("χ_i turb", "core_transport:anomalous", "model.profiles_1d.ion.energy.d", 1.0),
        ("χ_e neo", "core_transport:neoclassical", "model.profiles_1d.electrons.energy.d", 1.0),
        ("χ_i neo", "core_transport:neoclassical", "model.profiles_1d.ion.energy.d", 1.0)]),
    ("D", "D_e", "m^2/s", True, [
        ("turb", "core_transport:anomalous", "model.profiles_1d.electrons.particles.d", 1.0),
        ("neo", "core_transport:neoclassical", "model.profiles_1d.electrons.particles.d", 1.0)]),
]


def load_run(path):
    """Read one run. Returns a dict of numpy arrays; anything the file lacks is None."""
    path = Path(path).expanduser().resolve()
    ds = netCDF4.Dataset(path)
    # "<ids>" for occurrence 0, "<ids>/<k>" for the others
    g = {}
    for name in IDS_NAMES:
        if name in ds.groups:
            for occ in ds[name].groups:
                g[name if occ == "0" else f"{name}/{occ}"] = ds[f"{name}/{occ}"]
    if "tmtx" in ds.groups:
        g["tmtx"] = ds["tmtx"]
    if "equilibrium" not in g:
        raise ValueError(f"{path} has no equilibrium IDS; is it a toktox_imas output?")

    def get(ids, name):
        """Variable as a float array, netCDF fill read as NaN; None if absent."""
        if ids not in g or name not in g[ids].variables:
            return None
        return np.ma.filled(np.ma.asarray(g[ids][name][:], dtype=float), np.nan)

    def text(ids, name):
        return str(g[ids][name][...]) if ids in g and name in g[ids].variables else ""

    t = get("equilibrium", "time")
    nt = len(t)
    ip = get("equilibrium", "time_slice.global_quantities.ip")
    failed = ~np.isfinite(ip) | (ip == 0)
    converged = get("equilibrium", "time_slice.convergence.result.index")
    if converged is not None:
        failed |= converged != 1
    failed_from_log = failures_in_run_log(path, t)
    failed |= failed_from_log
    t_sum = get("summary", "time")
    t_fine = get("core_profiles/1", "time")
    t_tmtx = get("tmtx", "time")

    # Index of each core_transport model by identifier name ("anomalous", "neoclassical").
    ct_models = {}
    if "core_transport" in g and "model.identifier.name" in g["core_transport"].variables:
        ct_models = {str(n): k for k, n in enumerate(g["core_transport"]["model.identifier.name"][:])}

    def series_values(ids, dd_path, scale):
        """(time base, values) for one table entry, or None if the file lacks it."""
        index = None
        m = re.fullmatch(r"(.*)\[(-?\d+)\]", dd_path)
        if m:
            dd_path, index = m.group(1), int(m.group(2))
        if ids.startswith("core_transport:"):
            model = ids.split(":", 1)[1]
            y = get("core_transport", dd_path)
            if y is None or model not in ct_models:
                return None
            y = y[ct_models[model]]
            ids = "core_transport"
        else:
            y = get(ids, dd_path)
            if y is None:
                return None
        if y.ndim == 3:  # [time, ion, rho]: the run carries a single main-ion species
            y = y[:, 0, :]
        if index is not None:
            y = y[:, index]
        y = y * scale
        if ids == "equilibrium":
            y[failed] = np.nan
        if not np.isfinite(y).any():
            return None
        if ids == "summary":
            base = t_sum
        elif ids == "core_profiles/1":
            base = t_fine
        elif ids == "tmtx":
            base = t if g["tmtx"][dd_path].dimensions[0] == "time_tm" else t_tmtx
        else:
            base = t
        return base, y

    # ── Time traces ─────────────────────────────────────────────────────────────────────────
    traces = {}
    for key, label, unit, entries in TRACE_TABLE:
        series = []
        for name, ids, dd_path, scale in entries:
            if any(s["name"] == name for s in series):
                continue
            got = series_values(ids, dd_path, scale)
            if got is not None:
                series.append({"name": name, "t": got[0], "y": got[1], "tm": got[0] is t})
        if series:
            traces[key] = {"label": label, "unit": unit, "series": series}

    # Flux consumed, as pulse_design defines it: -(psi_lcfs(t) - psi_lcfs(0)) in Wb.
    flux = []
    for name, ids, dd_path in (("TM", "equilibrium", "time_slice.global_quantities.psi_boundary"),
                               ("TX", "core_profiles/1", "profiles_1d.grid.psi[-1]"),
                               ("TX", "core_profiles", "profiles_1d.grid.psi[-1]")):
        if any(s["name"] == name for s in flux):
            continue
        got = series_values(ids, dd_path, 1.0)
        if got is not None:
            y = got[1]
            flux.append({"name": name, "t": got[0], "y": -(y - y[np.isfinite(y)][0]), "tm": got[0] is t})
    if flux:
        traces["flux"] = {"label": "ΔΨ", "unit": "Wb", "series": flux}

    # ── Coils ───────────────────────────────────────────────────────────────────────────────
    coils = None
    current = get("pf_active", "coil.current.data")  # [coil, time], A per winding
    if current is not None:
        names = [str(n) for n in g["pf_active"]["coil.name"][:]]
        turns = get("pf_active", "coil.element.turns_with_sign")
        turns = None if turns is None else np.nansum(turns, axis=1)
        if turns is not None:
            amps = current * turns[:, None] / 1e6
            unit = "MA-turns"
        else:  # older files carry no turns, so only the per-winding current is known
            amps = current / 1e6
            unit = "MA per winding"
        amps[:, failed] = np.nan
        # Limits: the configured bounds and the per-solve rate-limited ones from the tmtx group
        # (A-turns), else the symmetric current_limit_max older files carry
        limit_lo = limit_hi = bound_lo = bound_hi = None
        if get("tmtx", "coil_limit_max") is not None:
            row = {str(n): k for k, n in enumerate(g["tmtx"]["coil_name"][:])}
            pick = [row[n] for n in names]
            limit_lo, limit_hi = get("tmtx", "coil_limit_min")[pick] / 1e6, get("tmtx", "coil_limit_max")[pick] / 1e6
            bound_lo, bound_hi = get("tmtx", "coil_bound_min")[:, pick].T / 1e6, get("tmtx", "coil_bound_max")[:, pick].T / 1e6
        elif get("pf_active", "coil.current_limit_max") is not None:
            limit_hi = get("pf_active", "coil.current_limit_max")[:, 0, 0] * (turns if turns is not None else 1.0) / 1e6
            limit_lo = -limit_hi
        outline_r = get("pf_active", "coil.element.geometry.outline.r")
        outline_z = get("pf_active", "coil.element.geometry.outline.z")
        outlines = None
        if outline_r is not None:
            outlines = []
            for k in range(len(names)):
                loops = []
                for e in range(outline_r.shape[1]):
                    ok = np.isfinite(outline_r[k, e])
                    if ok.any():
                        loops.append((outline_r[k, e][ok], outline_z[k, e][ok]))
                outlines.append(loops)
        coils = {"names": names, "unit": unit, "current": amps, "limit_lo": limit_lo, "limit_hi": limit_hi,
                 "outlines": outlines}
        # One trace row per coil family (CS, PF, ...), split so a row holds at most 8 up/down
        # pairs (8 distinguishable colours), and one row per coil.
        families = {}
        for k, name in enumerate(names):
            family = re.match(r"[A-Za-z]*", name).group(0) or name
            pair = re.sub(r"[UL]$", "", name)
            families.setdefault(family, {}).setdefault(pair, []).append(k)
        for family, pairs in families.items():
            pair_names = list(pairs)
            n_rows = -(-len(pair_names) // 8)
            for row, chunk in enumerate(np.array_split(pair_names, n_rows)):
                ks = [k for p in chunk for k in pairs[p]]
                key = f"coils:{family}" if n_rows == 1 else f"coils:{family}:{row + 1}"
                label = f"{family} coils" if n_rows == 1 else f"{family} coils {chunk[0]}–{chunk[-1]}"
                traces[key] = {"label": label, "unit": unit,
                               "series": [{"name": names[k], "t": t, "y": amps[k], "tm": True} for k in ks]}
        for k, name in enumerate(names):
            series = [{"name": name, "t": t, "y": amps[k], "tm": True}]
            if limit_hi is not None:
                series += [{"name": "limit", "t": t[[0, -1]], "y": np.full(2, limit_hi[k]), "tm": False},
                           {"name": "-limit", "t": t[[0, -1]], "y": np.full(2, limit_lo[k]), "tm": False}]
            if bound_hi is not None and np.isfinite(bound_hi[k]).any():
                series += [{"name": "bound", "t": t, "y": bound_hi[k], "tm": False},
                           {"name": "-bound", "t": t, "y": bound_lo[k], "tm": False}]
            traces[f"coil:{name}"] = {"label": name, "unit": unit, "series": series}

    # ── Profiles, all on psi_N ──────────────────────────────────────────────────────────────
    # TokaMaker profiles sit on psi_norm; TORAX profiles on rho_pol_norm = sqrt(psi_N).
    first_ok = int(np.flatnonzero(~failed)[0])
    grids = {"equilibrium": get("equilibrium", "time_slice.profiles_1d.psi_norm")[first_ok]}
    rho = get("core_profiles", "profiles_1d.grid.rho_pol_norm")
    if rho is not None:
        grids["core_profiles"] = rho[0] ** 2
    rho = get("core_transport", "model.profiles_1d.grid_d.rho_pol_norm")
    if rho is not None:
        grids["core_transport"] = rho[0, 0] ** 2
    if get("tmtx", "psi_norm") is not None:
        grids["tmtx"] = get("tmtx", "psi_norm")
    # psi_N of TORAX's own grid at each of its times; the tmtx group's *_tx profiles share it
    psiN_fine = get("core_profiles/1", "profiles_1d.grid.rho_pol_norm")
    if psiN_fine is not None:
        psiN_fine = psiN_fine ** 2
        if t_tmtx is not None and not np.array_equal(t_tmtx, t_fine):
            raise ValueError(f"{path}: tmtx time differs from core_profiles occurrence 1 time")

    def profile_values(ids, dd_path, scale):
        """(time base, psi_N grid, values) for one profile, or None if the file lacks it."""
        got = series_values(ids, dd_path, scale)
        if got is None:
            return None
        base, y = got
        name = ids.split(":")[0]
        on_fine = name == "core_profiles/1" or (name == "tmtx" and g["tmtx"][dd_path].dimensions[1:] == ("rho_norm",))
        if on_fine:
            y = np.array([np.interp(PSI_FINE, psiN_fine[k], y[k]) for k in range(len(y))])
            return base, PSI_FINE, y
        if name not in grids or y.shape[1] != len(grids[name]):
            return None
        return base, grids[name], y

    profiles = {}
    for key, label, unit, log, entries in PROFILE_TABLE:
        series = []
        for name, ids, dd_path, scale in entries:
            if any(s["name"] == name for s in series):
                continue
            got = profile_values(ids, dd_path, scale)
            if got is not None:
                series.append({"name": name, "t": got[0], "psiN": got[1], "y": got[2], "tm": got[0] is t})
        if series:
            profiles[key] = {"label": label, "unit": unit, "log": log, "series": series}
    for ids in ("core_profiles/1", "core_profiles"):
        got = profile_values(ids, "profiles_1d.conductivity_parallel", 1.0)
        if got is not None:
            with np.errstate(divide="ignore", invalid="ignore"):
                eta = np.where(got[2] > 0, 1.0 / got[2], np.nan)
            profiles["eta"] = {"label": "η", "unit": "Ω m", "log": True,
                               "series": [{"name": "TX", "t": got[0], "psiN": got[1], "y": eta, "tm": got[0] is t}]}
            break

    # Every other time trace and profile in the file, under its DD path and units.
    used = {(ids.split(":")[0], re.sub(r"\[-?\d+\]$", "", p)) for table in (TRACE_TABLE, PROFILE_TABLE)
            for entry in table for _, ids, p, _ in entry[-1]}
    used |= {(ids, "profiles_1d.conductivity_parallel") for ids in ("core_profiles", "core_profiles/1")}
    for ids in ("summary", "equilibrium", "core_profiles", "core_profiles/1", "tmtx"):
        if ids not in g:
            continue
        for name, var in g[ids].variables.items():
            if name.endswith(":shape") or name in ("time", "time_tm") or name.endswith(".time") or (ids, name) in used:
                continue
            if not np.issubdtype(var.dtype, np.number) or var.dimensions[:1] not in (("time",), ("time_tm",)):
                continue
            unit = getattr(var, "units", "")
            if var.ndim == 1:
                got = series_values(ids, name, 1.0)
                if got is not None:
                    traces[f"raw:{ids}:{name}"] = {"label": f"{ids}: {name}", "unit": unit, "raw": True,
                                                   "series": [{"name": name.split(".")[-1], "t": got[0], "y": got[1],
                                                               "tm": got[0] is t}]}
            elif var.ndim == 2:
                got = profile_values(ids, name, 1.0)
                if got is not None:
                    profiles[f"raw:{ids}:{name}"] = {"label": f"{ids}: {name}", "unit": unit, "log": False, "raw": True,
                                                     "series": [{"name": name.split(".")[-1], "t": got[0], "psiN": got[1],
                                                                 "y": got[2], "tm": got[0] is t}]}

    # ── Equilibrium geometry ────────────────────────────────────────────────────────────────
    r_out = get("equilibrium", "time_slice.boundary.outline.r")
    z_out = get("equilibrium", "time_slice.boundary.outline.z")
    lcfs = []
    for i in range(nt):
        ok = np.isfinite(r_out[i])
        lcfs.append((r_out[i][ok], z_out[i][ok]) if ok.any() and not failed[i] else (np.zeros(0), np.zeros(0)))

    def tm(name):
        y = get("equilibrium", name)
        if y is not None:
            y[failed] = np.nan
        return y

    maps = None
    psi_2d = tm("time_slice.profiles_2d.psi")
    if psi_2d is not None:
        first = int(np.flatnonzero(np.isfinite(get("equilibrium", "time_slice.profiles_2d.grid.dim1")[:, 0, 0]))[0])
        R = get("equilibrium", "time_slice.profiles_2d.grid.dim1")[first, 0]
        Z = get("equilibrium", "time_slice.profiles_2d.grid.dim2")[first, 0]
        psi_axis = tm("time_slice.global_quantities.psi_axis")
        psi_lcfs = tm("time_slice.global_quantities.psi_boundary")
        # Normalised flux, so a contour level means the same surface at every time slice.
        # Maps are stored [t, R, Z]; transposed here to [t, Z, R], the row order plotting wants.
        maps = {"R": R, "Z": Z,
                "psiN": ((psi_2d[:, 0] - psi_axis[:, None, None])
                         / (psi_lcfs - psi_axis)[:, None, None]).transpose(0, 2, 1)}
        j_phi = tm("time_slice.profiles_2d.j_phi")
        if j_phi is not None:
            maps["j_phi"] = j_phi[:, 0].transpose(0, 2, 1) / 1e6  # MA/m^2
        b_r, b_z = tm("time_slice.profiles_2d.b_field_r"), tm("time_slice.profiles_2d.b_field_z")
        if b_r is not None and b_z is not None:
            maps["B_pol"] = np.hypot(b_r[:, 0], b_z[:, 0]).transpose(0, 2, 1)

    xpoints = {"r": tm("time_slice.contour_tree.node.r"), "z": tm("time_slice.contour_tree.node.z")}
    if xpoints["r"] is None:
        xpoints = None
    xpoint_targets = {"r": get("equilibrium", "time_slice.constraints.x_point.position_measured.r"),
                      "z": get("equilibrium", "time_slice.constraints.x_point.position_measured.z")}
    if xpoint_targets["r"] is None:
        xpoint_targets = None
    # The writer files strike-point targets under position_reconstructed.
    strike_targets = {"r": get("equilibrium", "time_slice.constraints.strike_point.position_reconstructed.r"),
                      "z": get("equilibrium", "time_slice.constraints.strike_point.position_reconstructed.z")}
    if strike_targets["r"] is None:
        strike_targets = None
    axis = {"r": tm("time_slice.global_quantities.magnetic_axis.r"),
            "z": tm("time_slice.global_quantities.magnetic_axis.z")}

    # ── Wall ────────────────────────────────────────────────────────────────────────────────
    wall = None
    if "wall" in g:
        wall = {"limiter": [], "vessel": []}
        lim_r = get("wall", "description_2d.limiter.unit.outline.r")
        lim_z = get("wall", "description_2d.limiter.unit.outline.z")
        if lim_r is not None:
            for k in range(lim_r.shape[1]):
                ok = np.isfinite(lim_r[0, k])
                wall["limiter"].append((lim_r[0, k][ok], lim_z[0, k][ok]))
        for kind in ("annular.outline_outer", "annular.outline_inner", "element.outline"):
            v_r = get("wall", f"description_2d.vessel.unit.{kind}.r")
            v_z = get("wall", f"description_2d.vessel.unit.{kind}.z")
            if v_r is None:
                continue
            v_r, v_z = v_r[0], v_z[0]  # [unit, point] for annular, [unit, element, point] for elements
            if v_r.ndim == 2:
                v_r, v_z = v_r[:, None, :], v_z[:, None, :]
            for k in range(v_r.shape[0]):
                for e in range(v_r.shape[1]):
                    ok = np.isfinite(v_r[k, e])
                    if ok.any():
                        wall["vessel"].append((v_r[k, e][ok], v_z[k, e][ok]))

    # ── The LCFS flux surface beyond the plasma ─────────────────────────────────────────────
    # When diverted, psi_N = 1 continues past the X-point (divertor legs, the other null's
    # separatrix): its contour inside the limiter and away from the plasma's own LCFS, NaN
    # between pieces. Diverted means an X-point sits on psi_N = 1 (TokaMaker's boundary flux is
    # then the X-point's); limited slices have every X-point at psi_N >= 1.015 in the sample
    # runs. Only those X-points are kept: the nulls the plasma is diverted on.
    separatrix = None
    if maps is not None and xpoints is not None and wall is not None and wall["limiter"]:
        diverting = {"r": np.full_like(xpoints["r"], np.nan), "z": np.full_like(xpoints["z"], np.nan)}
        lim_r, lim_z = wall["limiter"][0]
        lim_r2, lim_z2 = np.roll(lim_r, -1), np.roll(lim_z, -1)
        R, Z = maps["R"], maps["Z"]
        separatrix = {"r": np.full((nt, N_SEPARATRIX), np.nan), "z": np.full((nt, N_SEPARATRIX), np.nan)}
        for i in range(nt):
            P = maps["psiN"][i]
            if not np.isfinite(P).all():
                continue
            psiN_x = np.full(xpoints["r"].shape[1], np.nan)
            for k, (r_x, z_x) in enumerate(zip(xpoints["r"][i], xpoints["z"][i])):
                if np.isfinite(r_x):  # psi_N at the X-point, bilinear in the map
                    jr, jz = np.interp(r_x, R, np.arange(len(R))), np.interp(z_x, Z, np.arange(len(Z)))
                    r0, z0 = min(int(jr), len(R) - 2), min(int(jz), len(Z) - 2)
                    fr, fz = jr - r0, jz - z0
                    psiN_x[k] = (P[z0, r0] * (1 - fr) * (1 - fz) + P[z0, r0 + 1] * fr * (1 - fz)
                                 + P[z0 + 1, r0] * (1 - fr) * fz + P[z0 + 1, r0 + 1] * fr * fz)
            on_boundary = np.abs(psiN_x - 1.0) <= 0.005
            if not on_boundary.any():
                continue
            diverting["r"][i, on_boundary] = xpoints["r"][i, on_boundary]
            diverting["z"][i, on_boundary] = xpoints["z"][i, on_boundary]
            lcfs_r, lcfs_z = lcfs[i]
            pieces = []
            for line in contourpy.contour_generator(R, Z, P).lines(1.0):
                lr, lz = line[:, 0], line[:, 1]
                # even-odd rule: points inside the limiter outline
                with np.errstate(divide="ignore", invalid="ignore"):
                    cross = (((lim_z[None] > lz[:, None]) != (lim_z2[None] > lz[:, None]))
                             & (lr[:, None] < lim_r[None] + (lz[:, None] - lim_z[None]) * (lim_r2 - lim_r)[None]
                                / (lim_z2 - lim_z)[None]))
                keep = cross.sum(axis=1) % 2 == 1
                # The plasma's own boundary is the LCFS trace; the map's contour of it lies within
                # ~6 mm of TokaMaker's outline, the legs >10 cm away. Cut at one grid cell.
                if len(lcfs_r):
                    gap = np.hypot(lr[:, None] - lcfs_r[None], lz[:, None] - lcfs_z[None]).min(axis=1)
                    keep &= gap > R[1] - R[0]
                edges = np.flatnonzero(np.diff(np.r_[0, keep.astype(int), 0]))
                pieces += [(lr[a:b], lz[a:b]) for a, b in zip(edges[::2], edges[1::2]) if b - a > 1]
            # Each piece thinned to its share of N_SEPARATRIX, one slot per piece for the NaN after it.
            n_points = sum(len(pr) for pr, _ in pieces)
            budget = N_SEPARATRIX - len(pieces)
            at = 0
            for pr, pz in pieces:
                k = np.linspace(0, len(pr) - 1, max(2, min(len(pr), len(pr) * budget // n_points))).round().astype(int)
                separatrix["r"][i, at:at + len(k)], separatrix["z"][i, at:at + len(k)] = pr[k], pz[k]
                at += len(k) + 1
        xpoints = diverting

    # ── Inventory of every numeric variable, for the File tab ───────────────────────────────
    inventory = []
    for ids, group in g.items():
        for name, var in group.variables.items():
            if name.endswith(":shape") or not np.issubdtype(var.dtype, np.number):
                continue
            inventory.append({"ids": ids, "path": name, "units": getattr(var, "units", ""),
                              "dims": " × ".join(var.dimensions) or "scalar", "shape": str(var.shape)})

    run = {
        "path": str(path), "name": path.stem,
        "comment": text("equilibrium", "ids_properties.comment"),
        "provider": text("equilibrium", "ids_properties.provider"),
        "created": text("equilibrium", "ids_properties.creation_date"),
        "dd_version": ds.getncattr("data_dictionary_version") if "data_dictionary_version" in ds.ncattrs() else "",
        "ids": list(g),
        "t": t, "failed": failed, "failed_from_log": failed_from_log,
        "failed_from_file": converged is not None, "t_summary": t_sum, "t_fine": t_fine,
        "code": {"commit": text("equilibrium", "code.commit"), "repository": text("equilibrium", "code.repository"),
                 "parameters": text("equilibrium", "code.parameters")},
        "traces": traces, "profiles": profiles,
        "lcfs": lcfs, "maps": maps, "xpoints": xpoints, "xpoint_targets": xpoint_targets,
        "strike_targets": strike_targets, "separatrix": separatrix, "axis": axis, "coils": coils, "wall": wall,
        "inventory": inventory,
    }
    ds.close()
    return run


def failures_in_run_log(path, t):
    """Slices whose G-S solve failed in the final loop, from the TokaMaker_TORAX log beside the file.

    Writers before convergence.result stored some failed solves as plausible-looking equilibria
    (notes/OFT_CHANGES.md item 15), so those files alone cannot flag them. The log's last "Loop N TokaMaker:" section
    lists them as "TM FAIL at t=...s". No log next to the file: nothing is flagged.
    """
    failed = np.zeros(len(t), dtype=bool)
    logs = sorted(Path(path).parent.glob("TokaMaker_TORAX_log_*.log"))
    if len(logs) != 1:
        return failed
    lines = logs[0].read_text(errors="replace").splitlines()
    starts = [k for k, line in enumerate(lines) if re.match(r"\s*Loop \d+ TokaMaker:", line)]
    if not starts:
        return failed
    for line in lines[starts[-1]:]:
        if re.match(r"\s*Loop \d+ timing:", line):
            break
        m = re.search(r"TM FAIL at t=([-\d.]+)s", line)
        if m:
            k = int(np.argmin(np.abs(t - float(m.group(1)))))
            if abs(t[k] - float(m.group(1))) < 0.01:  # the log prints times to 0.01 s
                failed[k] = True
    return failed


def value_at(run, key, series_name, time):
    """One trace series interpolated to a time (NaN outside its range or where it is NaN)."""
    trace = run["traces"].get(key)
    if trace is None:
        return np.nan
    for s in trace["series"]:
        if s["name"] == series_name:
            ok = np.isfinite(s["y"])
            if not ok.any() or time < s["t"][ok][0] or time > s["t"][ok][-1]:
                return np.nan
            return float(np.interp(time, s["t"][ok], s["y"][ok]))
    return np.nan
