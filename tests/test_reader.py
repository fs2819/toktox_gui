import numpy as np
import pytest

from conftest import ARC_V4C, FINE, TRIAL_30
from toktox_gui import default_plots, figures
from toktox_gui.app import play_times
from toktox_gui.reader import load_run, value_at


def test_loads(any_file):
    run = load_run(any_file)
    nt = len(run["t"])
    assert nt >= 5 and np.all(np.diff(run["t"]) > 0)
    for key in ("Ip", "q95", "P", "T", "psi", "flux"):
        assert key in run["traces"], key
    for key in ("q", "T", "n", "j", "p", "psi", "chi", "eta"):
        assert key in run["profiles"], key
        for s in run["profiles"][key]["series"]:
            assert s["y"].shape == (len(s["t"]), len(s["psiN"]))
            assert s["tm"] == (len(s["t"]) == nt and np.array_equal(s["t"], run["t"]))
            assert 0.0 <= s["psiN"][0] < 0.01 and abs(s["psiN"][-1] - 1.0) < 1e-6
    assert len(run["lcfs"]) == nt
    assert run["coils"]["current"].shape == (len(run["coils"]["names"]), nt)


def test_units_plausible(any_file):
    run = load_run(any_file)
    ip_tm = run["traces"]["Ip"]["series"][0]["y"]
    assert 0 < np.nanmax(ip_tm) < 30  # MA
    t_e = run["profiles"]["T"]["series"][0]["y"]
    assert 0 < np.nanmax(t_e) < 100  # keV, not eV
    n_e = run["profiles"]["n"]["series"][0]["y"]
    assert 0 < np.nanmax(n_e) < 10  # 1e20 m^-3
    assert np.nanmax(np.abs(run["coils"]["current"])) < 200  # MA-turns or MA


def test_tm_and_tx_flux_agree():
    # TM psi is converted from Wb to Wb/rad; TX psi carries TokaMaker's sign convention in the file.
    run = load_run(TRIAL_30)
    series = {s["name"]: s["y"] for s in run["traces"]["psi"]["series"]}
    ok = np.isfinite(series["TM axis"])
    rel = np.abs(series["TM axis"][ok] - series["TX axis"][ok]) / np.abs(series["TM axis"][ok]).max()
    assert np.median(rel) < 0.05


def test_failed_slice_masked():
    run = load_run(TRIAL_30)
    assert list(np.flatnonzero(run["failed"])) == [95]
    assert np.isnan(run["traces"]["Ip"]["series"][0]["y"][95])
    assert np.isnan(run["maps"]["psiN"][95]).all()
    assert len(run["lcfs"][95][0]) == 0
    assert np.isnan(run["coils"]["current"][:, 95]).all()
    # TORAX quantities are unaffected by a failed G-S solve.
    assert np.isfinite(run["profiles"]["T"]["series"][0]["y"][95]).all()


def test_new_schema_extras():
    run = load_run(TRIAL_30)
    assert run["maps"]["psiN"].shape == (98, 65, 65)
    assert run["wall"]["limiter"] and run["wall"]["vessel"]
    assert run["coils"]["unit"] == "MA-turns" and run["coils"]["outlines"] is not None
    assert run["xpoint_targets"] is not None


def test_old_schema_degrades():
    run = load_run(ARC_V4C)
    assert run["maps"] is None and run["wall"] is None and run["xpoint_targets"] is None
    assert run["coils"]["unit"] == "MA per winding" and run["coils"]["outlines"] is None


def test_matches_pulse_design_movie_frame():
    # Values printed on the pulse_design movie frame of the ARC v4c run (loop 3, i = 31, t = 91.72 s).
    run = load_run(ARC_V4C)
    t = run["t"][31]
    assert t == pytest.approx(91.72, abs=0.01)
    assert value_at(run, "Ip", "TM", t) == pytest.approx(14.000, abs=1e-3)
    assert value_at(run, "geo", "R_geo", t) == pytest.approx(4.602, abs=1e-3)
    assert value_at(run, "B0", "TX", t) == pytest.approx(8.497, abs=1e-3)
    assert value_at(run, "pax", "TM", t) == pytest.approx(2.4799, rel=2e-3)  # MPa


def test_failures_read_from_run_log():
    # The original run directory keeps the log beside the .nc; its last loop lists 10 failed solves
    # that the file itself stores as plausible equilibria (notes/OFT_CHANGES.md item 15).
    from pathlib import Path
    path = Path("~/fsheehan_drive/02_areas/Columbia/01_Columbia_projects/arc_v3a/TokaMaker_TORAX_outputs/"
                "v3a_baseline_super_2026-10-09_114710/v3a_baseline_super.nc").expanduser()
    if not path.exists():
        pytest.skip("original run directory not found")
    run = load_run(path)
    assert run["t"][run["failed"]].tolist() == [0.8, 20.0, 30.0, 915.6, 933.2, 937.2, 940.4, 943.2, 943.6, 944.4]
    assert np.isnan(run["traces"]["Ip"]["series"][0]["y"][run["failed"]]).all()


def test_full_resolution_profiles():
    if not FINE.exists():
        pytest.skip(f"{FINE} not found")
    run = load_run(FINE)
    assert len(run["t_fine"]) > len(run["t"])
    t_e = {s["name"]: s for s in run["profiles"]["T"]["series"]}["T_e"]
    assert not t_e["tm"] and np.array_equal(t_e["t"], run["t_fine"])
    assert run["coils"]["limit_lo"] is not None and np.all(run["coils"]["limit_lo"] < run["coils"]["limit_hi"])
    assert "fusion" in [s["name"] for s in run["traces"]["P"]["series"]]
    assert run["code"]["commit"]
    # Every equilibrium slice sits on the play timeline
    tp = play_times(run)
    assert np.array_equal(tp[np.searchsorted(tp, run["t"])], run["t"])


def test_plot_specs(any_file):
    run = load_run(any_file)
    plots = default_plots.TRACE_PLOTS + [{"left": ["T"], "right": ["ne|edge"]}, {"left": ["no such key"]}]
    shown = figures.expand_plots(run["traces"], plots)
    assert {"left": ["no such key"]} not in shown
    picked = figures.resolve(run["traces"], {"left": ["T"], "right": ["ne|edge"]})
    assert {side for side, _, _ in picked} == {"left", "right"}
    assert [run["traces"][k]["series"][i]["name"] for side, k, i in picked if side == "right"] == ["edge"]
    fig = figures.traces_figure(run, plots, float(run["t"][len(run["t"]) // 2]))
    assert len(fig.data) > 0
    fig = figures.profiles_figure(run, default_plots.PROFILE_PLOTS, float(run["t"][0]), n_points=100)
    assert any(d.yaxis != "y" for d in fig.data)
