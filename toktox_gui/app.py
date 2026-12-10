"""Dash app: open a run, then scrub equilibria, time traces and profiles together.

Python reads the file (reader.py) and builds the figures (figures.py) whenever the user picks
something new to show. The whole run is also sent to the browser once as a compact payload,
so moving through time happens in assets/scrub.js without a round trip to Python.

Time is an index into the play timeline (play_times): every TokaMaker slice and every
full-resolution TORAX profile time. The equilibrium shown is the slice nearest that time.
Playing and shift-hovering move through the whole timeline; clicking a plot, the arrow keys and
◀ ▶ land on equilibrium slices.
"""
import base64
import json
import re
import traceback
import uuid
from pathlib import Path

import dash
import numpy as np
from dash import ALL, ClientsideFunction, Input, Output, State, dash_table, dcc, html

from . import default_plots, figures
from .reader import load_run

N_PROF = 200      # points per profile sent to the browser and drawn
N_OUTLINE = 400   # points per LCFS outline sent to the browser
PSI_LO, PSI_HI = -1.0, 3.0  # psi_N range kept in the browser's 16-bit map
RECENT_FILE = Path("~/.toktox_gui/recent.json").expanduser()
NATIVE = {"window": None}  # set by __main__ when running inside a pywebview window

RUNS = {}  # path -> run, so switching views never re-reads a file


def get_run(path):
    if not path:
        return None
    if path not in RUNS:
        RUNS[path] = load_run(path)
    return RUNS[path]


def b64(a):
    """float32 bytes as base64; scrub.js decodes each blob once into a Float32Array."""
    return base64.b64encode(np.ascontiguousarray(a, dtype="<f4").tobytes()).decode()


def jlist(a):
    return [float(v) if np.isfinite(v) else None for v in np.asarray(a, dtype=float)]


def play_times(run):
    """The play timeline: every TokaMaker slice and every full-resolution TORAX profile time."""
    return run["t"] if run["t_fine"] is None else np.union1d(run["t"], run["t_fine"])


def browser_payload(run, lite=False):
    """What scrub.js needs to redraw the R-Z picture at any slice, as flat float32 blobs.

    Profiles and the fill maps are sent separately, only for what is on screen (profile_payload,
    fill_payload): a 400-slice run would otherwise be ~40 MB. `lite` (for a comparison run)
    keeps only the times and LCFS outlines.
    """
    nt = len(run["t"])
    # LCFS outlines resampled at the same N_OUTLINE poloidal angles about each slice's magnetic
    # axis, so scrub.js can blend two slices point by point (outlines are star-shaped about the
    # axis); closed, with a NaN after each so that the first k rows read back-to-back are k
    # separate loops (the shape-history layer).
    n_l = N_OUTLINE + 2
    theta = np.linspace(-np.pi, np.pi, N_OUTLINE, endpoint=False)
    lcfs_r = np.full((nt, n_l), np.nan)
    lcfs_z = np.full((nt, n_l), np.nan)
    for i, (r, z) in enumerate(run["lcfs"]):
        if len(r) and np.isfinite(run["axis"]["r"][i]):
            angle = np.arctan2(z - run["axis"]["z"][i], r - run["axis"]["r"][i])
            order = np.argsort(angle)
            lcfs_r[i, :N_OUTLINE] = np.interp(theta, angle[order], r[order], period=2 * np.pi)
            lcfs_z[i, :N_OUTLINE] = np.interp(theta, angle[order], z[order], period=2 * np.pi)
            lcfs_r[i, N_OUTLINE], lcfs_z[i, N_OUTLINE] = lcfs_r[i, 0], lcfs_z[i, 0]
    tp = play_times(run)
    payload = {
        "uid": f"{run['path']}:{Path(run['path']).stat().st_mtime}",
        "nt": nt, "t": jlist(run["t"]), "failed": [bool(f) for f in run["failed"]],
        # play timeline, and where on it each slice sits
        "tp": jlist(tp), "p_tm": [int(k) for k in np.searchsorted(tp, run["t"])],
        "n_lcfs": n_l, "lcfs_r": b64(lcfs_r), "lcfs_z": b64(lcfs_z),
        "axis_r": jlist(run["axis"]["r"]), "axis_z": jlist(run["axis"]["z"]),
        "maps": None, "points": {}, "coils": None,
    }
    if lite:
        return payload
    if run["maps"] is not None:
        # psi_N as 16-bit steps over [PSI_LO, PSI_HI] (NaN -> 65535): the drawn contours span
        # 0.1-1.6, so a step of 5e-5 is invisible, and the map is half the size of float32.
        psiN = run["maps"]["psiN"]
        q = np.round((np.clip(psiN, PSI_LO, PSI_HI) - PSI_LO) / (PSI_HI - PSI_LO) * 65534)
        q = np.where(np.isfinite(psiN), q, 65535).astype("<u2")
        payload["maps"] = {"nR": len(run["maps"]["R"]), "nZ": len(run["maps"]["Z"]), "lo": PSI_LO, "hi": PSI_HI,
                           "psiN": base64.b64encode(q.tobytes()).decode()}
    for meta, key in (("xpt", "xpoints"), ("xtg", "xpoint_targets"), ("stg", "strike_targets"),
                      ("sep", "separatrix")):
        if run[key] is not None:
            payload["points"][meta] = {"n": run[key]["r"].shape[1], "r": b64(run[key]["r"]), "z": b64(run[key]["z"])}
    if run["coils"] is not None:
        coils = run["coils"]
        payload["coils"] = {"names": coils["names"], "unit": coils["unit"], "current": b64(coils["current"]),
                            "clim": float(np.nanmax(np.abs(coils["current"])))}
    # Status strip at each play time: TokaMaker values on the slice shown, TORAX values
    # interpolated to the time itself.
    i_tm = np.abs(tp[:, None] - run["t"][None, :]).argmin(axis=1)
    rows = [("Ip", "Ip", "TM", 2, "MA"), ("q95", "q95", "TM", 2, ""), ("β_N", "betaN", "TM", 2, ""),
            ("l_i", "li", "TM", 3, ""), ("κ", "shape", "κ", 2, ""), ("δ", "shape", "δ", 2, ""),
            ("Q", "Q", "TX", 2, ""), ("P_α", "P", "alpha", 0, "MW"), ("H98", "H98", "TX", 2, ""),
            ("f_GW", "fGW", "TX", 2, ""), ("n_e,line", "ne", "line avg", 2, "e20"), ("T_e0", "T", "T_e core", 1, "keV")]
    payload["status"] = []
    for label, key, name, digits, unit in rows:
        s = next((s for s in run["traces"].get(key, {"series": []})["series"] if s["name"] == name), None)
        if s is None:
            continue
        ok = np.isfinite(s["y"])
        v = s["y"][i_tm] if s["tm"] else np.interp(tp, s["t"][ok], s["y"][ok], left=np.nan, right=np.nan)
        payload["status"].append({"label": label, "digits": digits, "unit": unit, "v": jlist(v)})
    return payload


def profile_payload(run, keys, x_coord):
    """Every sample of the chosen profiles, with its times, at the N_PROF points the profile figure
    draws; on rho_tor, which moves with time, their x at each sample too."""
    out = {}
    for key in keys:
        if key in run["profiles"]:
            out[key] = []
            for s in run["profiles"][key]["series"]:
                cut = figures.decimate_index(len(s["psiN"]), N_PROF)
                out[key].append({"n": len(cut), "t": jlist(s["t"]), "y": b64(s["y"][:, cut])})
                if x_coord == "rhotor" and "rhotor" in run["profiles"]:
                    out[key][-1]["x"] = b64(np.array([figures.profile_x(run, s["psiN"][cut], x_coord, tk)
                                                      for tk in s["t"]]))
    return out


def plotted_keys(entries, plots):
    return sorted({key for plot in figures.expand_plots(entries, plots) for _, key, _ in figures.resolve(entries, plot)})


def channel_options(run, which):
    """Plot-editor options, one per series ("key|series"): curated groups, coils, then raw file variables."""
    entries = run["traces"] if which == "trace" else run["profiles"]
    options = []
    for raw in (False, True):
        for key, e in entries.items():
            if bool(e.get("raw")) != raw or key.startswith("coils:"):  # a coil family repeats its coils
                continue
            for s in e["series"]:
                one = len(e["series"]) == 1 or s["name"] == e["label"]
                label = figures.axis_title(e) if one else f"{e['label']} › {s['name']}" + (f" [{e['unit']}]" if e["unit"] else "")
                options.append({"label": ("⋯ " if raw else "") + label, "value": f"{key}|{s['name']}"})
    return options


def trace_options(run, which):
    """Dropdown options: curated channels first, then coils, then every other variable in the file."""
    if which == "profiles":
        entries = run["profiles"]
    else:
        entries = {k: v for k, v in run["traces"].items()
                   if (which == "coils") == k.startswith(("coils:", "coil:"))}
    options = [{"label": figures.axis_title(e), "value": k} for k, e in entries.items() if not e.get("raw")]
    options += [{"label": f"⋯ {figures.axis_title(e)}", "value": k} for k, e in entries.items() if e.get("raw")]
    return options


def read_recent():
    return json.loads(RECENT_FILE.read_text()) if RECENT_FILE.exists() else []


def remember(path):
    recent = [path] + [p for p in read_recent() if p != path]
    RECENT_FILE.parent.mkdir(parents=True, exist_ok=True)
    RECENT_FILE.write_text(json.dumps(recent[:20], indent=1))


# ── Layout ──────────────────────────────────────────────────────────────────────────────────

GRAPH_CONFIG = {"displaylogo": False, "responsive": True, "toImageButtonOptions": {"format": "svg"},
                "modeBarButtonsToRemove": ["lasso2d", "select2d"]}
# What a plot shows before there is anything to draw: nothing, on the page's own background
# (light or dark), rather than Plotly's white default.
EMPTY_FIGURE = {"data": [], "layout": {"paper_bgcolor": "rgba(0,0,0,0)", "plot_bgcolor": "rgba(0,0,0,0)",
                                       "xaxis": {"visible": False}, "yaxis": {"visible": False}}}
COLUMN = {"display": "flex", "flexDirection": "column", "minHeight": 0, "minWidth": 0}
CONTROL_ROW = {"display": "flex", "gap": "10px", "alignItems": "center", "flexWrap": "wrap",
               "padding": "2px 4px", "fontSize": "12px"}

LAYERS = [("contours", "ψ contours"), ("lcfs", "LCFS"), ("history", "LCFS history"), ("coils", "coils"),
          ("wall", "wall"), ("xpoints", "X-points"), ("targets", "targets")]


def tab(label, value):
    return dcc.Tab(label=label, value=value, className="tt-tab", selected_className="tt-tab--selected")


def file_bar(prefix, placeholder, button):
    return html.Div(className="tt-filebar", children=[
        dcc.Input(id=f"{prefix}-input", type="text", placeholder=placeholder, list="recent-files",
                  debounce=0.6, className="tt-path"),
        html.Button("Browse…", id=f"{prefix}-browse", className="tt-btn",
                    style={} if NATIVE["window"] is not None else {"display": "none"}),
        html.Button(button, id=f"{prefix}-open", className="tt-btn tt-btn--primary",
                    title="read the file again from disk"),
    ])


def theme_controls():
    """The theme switch and the resolved theme ("light"/"dark") that figure callbacks read.

    toktox_studio puts these in its own header and builds the viewer without them.
    """
    return [dcc.Dropdown(id="theme-choice", options=[{"label": "◐ system", "value": "system"},
                                                    {"label": "☀ light", "value": "light"},
                                                    {"label": "☾ dark", "value": "dark"}],
                         value="system", clearable=False, searchable=False, persistence=True,
                         persistence_type="local", className="tt-theme"),
            dcc.Store(id="theme", data="light")]


def register_theme(app):
    app.clientside_callback(ClientsideFunction("toktox", "theme"), Output("theme", "data"), Input("theme-choice", "value"))


def plot_editor(which):
    """Collapsible list of the plots in one column: per plot, the channels on its left and right axes."""
    return html.Details(className="tt-editor", children=[
        html.Summary("✎ plots"),
        html.Div(className="tt-editor-panel", children=[
            html.Div(id=f"{which}-editor"),
            html.Div(className="tt-editor-buttons", children=[
                html.Button("+ plot", id=f"{which}-add", className="tt-btn"),
                html.Button("↺ defaults", id=f"{which}-reset", className="tt-btn",
                            title="back to default_plots.py"),
            ]),
        ]),
    ])


def editor_rows(which, plots, options):
    return [html.Div(className="tt-editor-row", children=[
        html.Span(str(n + 1), className="tt-editor-n"),
        dcc.Dropdown(id={"type": f"{which}-left", "index": n}, options=options, value=plot["left"], multi=True,
                     placeholder="left axis…", className="tt-pick"),
        dcc.Dropdown(id={"type": f"{which}-right", "index": n}, options=options, value=plot["right"], multi=True,
                     placeholder="right axis…", className="tt-pick"),
        html.Button("✕", id={"type": f"{which}-remove", "index": n}, className="tt-btn tt-btn--icon",
                    title="remove this plot"),
    ]) for n, plot in enumerate(plots)]


def build_layout(initial_path=None, own_theme=True):
    return html.Div(className="tt-root", children=[
        html.Datalist(id="recent-files", children=[html.Option(value=p) for p in read_recent()]),
        html.Div(className="tt-header", children=[
            html.Div("toktox", className="tt-brand"),
            file_bar("run", "path to a toktox IMAS .nc file", "Load"),
            file_bar("ref", "compare with another run (optional)", "Compare"),
            html.Button("✕ ref", id="ref-clear", className="tt-btn", title="stop comparing"),
            html.Div(id="message", className="tt-message"),
            *(theme_controls() if own_theme else []),
        ]),
        html.Div(className="tt-timebar", children=[
            html.Button("▶ Play", id="play", className="tt-btn tt-btn--primary", style={"width": "78px"}),
            html.Button("◀", id="prev", className="tt-btn", title="previous equilibrium (←)"),
            html.Button("▶", id="next", className="tt-btn", title="next equilibrium (→)"),
            # 1x plays the whole pulse in about 30 s
            dcc.Dropdown(id="speed", options=[{"label": f"{s}×", "value": s} for s in (0.5, 1, 2, 4)],
                         value=1, clearable=False, searchable=False, style={"width": "72px"}),
            dcc.RadioItems(id="timescale", options=[
                {"label": html.Span("TORAX steps", title="every TORAX time step; the equilibrium blended "
                                                         "between TokaMaker slices as TORAX interpolates it"),
                 "value": "tx"},
                {"label": html.Span("TM slices", title="TokaMaker slices only; everything at the slice time"),
                 "value": "tm"}],
                value="tx", inline=True, persistence=True, persistence_type="local",
                inputStyle={"marginRight": "3px"}, labelStyle={"marginRight": "8px", "whiteSpace": "nowrap"}),
            html.Div(dcc.Slider(id="tidx", min=0, max=1, step=1, value=0, updatemode="drag"),
                     style={"flex": 1, "minWidth": 0}),
        ]),
        html.Div(id="status", className="tt-status"),
        dcc.Tabs(id="tab", value="pulse", className="tt-tabs", children=[
            tab("Pulse", "pulse"), tab("Evolution", "evolution"), tab("Coils", "coils"), tab("File", "file")]),
        html.Div(id="page-pulse", className="tt-page tt-pulse", children=[
            html.Div(style=COLUMN, children=[
                html.Div(style=CONTROL_ROW, children=[
                    dcc.Checklist(id="layers", options=[{"label": lab, "value": v} for v, lab in LAYERS],
                                  value=["contours", "lcfs", "coils", "wall", "xpoints"], inline=True,
                                  persistence=True, persistence_type="local", inputStyle={"marginRight": "3px"}),
                    dcc.RadioItems(id="fill", options=[{"label": "no fill", "value": "none"},
                                                       {"label": "j_φ", "value": "j_phi"},
                                                       {"label": "|B_pol|", "value": "B_pol"}],
                                   value="none", inline=True, persistence=True, persistence_type="local",
                                   inputStyle={"marginRight": "3px"}),
                ]),
                dcc.Graph(id="eq-graph", className="tt-graph", config=GRAPH_CONFIG, figure=EMPTY_FIGURE),
            ]),
            html.Div(style=COLUMN, children=[
                plot_editor("trace"),
                dcc.Graph(id="traces", className="tt-graph", config=GRAPH_CONFIG, figure=EMPTY_FIGURE),
                html.Div("click a trace to jump to an equilibrium · hold shift and hover to scrub · ← → step",
                         className="tt-hint"),
            ]),
            html.Div(style=COLUMN, children=[
                html.Div(style={"display": "flex", "gap": "8px", "alignItems": "flex-start"}, children=[
                    html.Div(plot_editor("prof"), style={"flex": 1, "minWidth": 0}),
                    dcc.RadioItems(id="prof-x", options=[{"label": "ψ_N", "value": "psiN"},
                                                         {"label": "ρ_pol", "value": "rho"},
                                                         {"label": "ρ_tor", "value": "rhotor"}],
                                   value="psiN", inline=True, persistence=True, persistence_type="local",
                                   inputStyle={"marginRight": "3px"}, style={"fontSize": "12px", "paddingTop": "2px"}),
                ]),
                dcc.Graph(id="profiles", className="tt-graph", config=GRAPH_CONFIG, figure=EMPTY_FIGURE),
            ]),
        ]),
        html.Div(id="page-evolution", className="tt-page tt-evolution", style={"display": "none"}, children=[
            html.Div(style={**CONTROL_ROW, "gridColumn": "1 / -1"}, children=[
                html.Span("profile"),
                dcc.Dropdown(id="evo-key", clearable=False, style={"width": "320px"}),
                html.Span("series"),
                dcc.Dropdown(id="evo-series", value=0, clearable=False, style={"width": "200px"}),
            ]),
            dcc.Graph(id="evo-map", className="tt-graph", config=GRAPH_CONFIG, figure=EMPTY_FIGURE),
            dcc.Graph(id="evo-snapshots", className="tt-graph", config=GRAPH_CONFIG, figure=EMPTY_FIGURE),
            dcc.Graph(id="lcfs-evo", className="tt-graph", config=GRAPH_CONFIG, figure=EMPTY_FIGURE),
        ]),
        html.Div(id="page-coils", className="tt-page tt-coils", style={"display": "none"}, children=[
            dcc.Graph(id="coil-bars", className="tt-graph", config=GRAPH_CONFIG, figure=EMPTY_FIGURE),
            html.Div(style=COLUMN, children=[
                dcc.Dropdown(id="coil-pick", multi=True, placeholder="add coils…", className="tt-pick"),
                dcc.Graph(id="coil-traces", className="tt-graph", config=GRAPH_CONFIG, figure=EMPTY_FIGURE),
            ]),
        ]),
        html.Div(id="page-file", className="tt-page tt-file", style={"display": "none"}),
        # What was picked last time, so the next file opens on the same view. Dash's own dropdown
        # persistence fights with options that arrive after the value, so it is not used here.
        dcc.Store(id="picks", storage_type="local"),
        dcc.Store(id="trace-plots", storage_type="local"),
        dcc.Store(id="prof-plots", storage_type="local"),
        dcc.Store(id="run-path", data=initial_path),
        dcc.Store(id="ref-path"),
        dcc.Store(id="run-data"),
        dcc.Store(id="ref-data"),
        dcc.Store(id="prof-data"),
        dcc.Store(id="fill-data"),
        dcc.Store(id="eq-base"), dcc.Store(id="trace-base"), dcc.Store(id="prof-base"),
        dcc.Store(id="evo-base"), dcc.Store(id="lcfs-base"), dcc.Store(id="coilbar-base"),
        dcc.Store(id="coiltrace-base"),
        dcc.Interval(id="tick", interval=40, disabled=True),
    ])


ASSETS_DIR = Path(__file__).parent / "assets"


def create_app(initial_path=None):
    app = dash.Dash(__name__, title="toktox", update_title=None, assets_folder=str(ASSETS_DIR))
    app.layout = lambda: build_layout(initial_path)
    register_callbacks(app)
    register_theme(app)
    return app


def register_callbacks(app):
    """All of the viewer's callbacks, on any Dash app whose layout includes build_layout().

    toktox_studio mounts the viewer this way, as one page of a larger app.
    """
    # ── Opening files ───────────────────────────────────────────────────────────────────────
    def full_path(path):
        return str(Path(path.strip()).expanduser().resolve())

    def open_path(path, which, current):
        """(path or no_update, message) after reading the file. A path picked or typed opens once it
        names an .nc file other than the one open; the button or Enter reads it again from disk."""
        reread = any(t["prop_id"].endswith((".n_clicks", ".n_submit")) for t in dash.ctx.triggered)
        if not reread and (not path or not path.strip().endswith(".nc") or full_path(path) == current):
            return dash.no_update, dash.no_update
        path = full_path(path)
        try:
            if reread:
                RUNS.pop(path, None)
            get_run(path)
        except Exception as exc:  # show it in the app; the full traceback goes to the terminal
            traceback.print_exc()
            return dash.no_update, f"Could not open {path}: {exc}"
        remember(path)
        return path, f"{which}: {path}"

    @app.callback(Output("run-path", "data"), Output("message", "children"),
                  Input("run-open", "n_clicks"), Input("run-input", "n_submit"), Input("run-input", "value"),
                  State("run-path", "data"), prevent_initial_call=True)
    def open_run(_clicks, _submit, path, current):
        if not path:
            return dash.no_update, "Type or paste the path to a .nc file."
        return open_path(path, "run", current)

    @app.callback(Output("ref-path", "data"), Output("message", "children", allow_duplicate=True),
                  Input("ref-open", "n_clicks"), Input("ref-input", "n_submit"), Input("ref-input", "value"),
                  Input("ref-clear", "n_clicks"), State("ref-path", "data"), prevent_initial_call=True)
    def open_ref(_clicks, _submit, path, _clear, current):
        if dash.ctx.triggered_id == "ref-clear":
            return None, "comparison cleared"
        if not path:
            return dash.no_update, "Type or paste the path to a run to compare with."
        return open_path(path, "comparing with", current)

    @app.callback(Output("run-input", "value"), Output("ref-input", "value"),
                  Input("run-browse", "n_clicks"), Input("ref-browse", "n_clicks"), prevent_initial_call=True)
    def browse(_run, _ref):
        import webview
        picked = NATIVE["window"].create_file_dialog(webview.FileDialog.OPEN, allow_multiple=False,
                                                     file_types=("netCDF files (*.nc)", "All files (*.*)"))
        if not picked:
            return dash.no_update, dash.no_update
        if dash.ctx.triggered_id == "run-browse":
            return picked[0], dash.no_update
        return dash.no_update, picked[0]

    @app.callback(Output("run-data", "data"), Output("tidx", "max"), Output("tidx", "marks"),
                  Output("tidx", "value"), Output("run-input", "value", allow_duplicate=True),
                  Output("recent-files", "children"), Output("page-file", "children"),
                  Input("run-path", "data"), State("tidx", "value"), prevent_initial_call="initial_duplicate")
    def run_opened(path, i):
        run = get_run(path)
        recent = [html.Option(value=p) for p in read_recent()]
        if run is None:
            return None, 1, {}, 0, dash.no_update, recent, html.Div("No file open.", className="tt-empty")
        tp = play_times(run)
        marks = {int(k): f"{tp[k]:.0f}" for k in np.linspace(0, len(tp) - 1, 10).round().astype(int)}
        return (browser_payload(run), len(tp) - 1, marks, min(i or 0, len(tp) - 1), path, recent, file_page(run))

    @app.callback(Output("ref-data", "data"), Input("ref-path", "data"))
    def ref_opened(path):
        ref = get_run(path)
        return None if ref is None else browser_payload(ref, lite=True)

    @app.callback(Output("coil-pick", "options"), Output("coil-pick", "value"),
                  Output("evo-key", "options"), Output("evo-key", "value"),
                  Input("run-path", "data"), State("picks", "data"))
    def options(path, picks):
        """Options for this file, with the last selection kept where the file has it."""
        run = get_run(path)
        if run is None:
            return [], dash.no_update, [], dash.no_update
        picks = picks or {}
        profiles, coils = trace_options(run, "profiles"), trace_options(run, "coils")
        keys = [o["value"] for o in coils]
        coil_default = [k for k in keys if k.startswith("coils:")]
        evo = picks.get("evo")
        evo = evo if evo in run["profiles"] else "T" if "T" in run["profiles"] else next(iter(run["profiles"]))
        return (coils, [k for k in (picks.get("coils") or []) if k in keys] or coil_default, profiles, evo)

    @app.callback(Output("picks", "data"), Input("coil-pick", "value"), Input("evo-key", "value"),
                  State("coil-pick", "options"), State("picks", "data"), prevent_initial_call=True)
    def remember_picks(coils, evo, coil_options_now, picks):
        if not coil_options_now:  # nothing loaded yet: an empty picker here is not a choice
            return dash.no_update
        return {**(picks or {}), "coils": coils, "evo": evo}

    # ── Plot editors: what each trace and profile plot shows, on which axis ─────────────────
    for which, default in (("trace", default_plots.TRACE_PLOTS), ("prof", default_plots.PROFILE_PLOTS)):
        register_plot_editor(app, which, default)

    # ── Figures, rebuilt only when the selection or the file changes ─────────────────────────
    @app.callback(Output("eq-base", "data"), Output("lcfs-base", "data"), Output("coilbar-base", "data"),
                  Input("run-path", "data"), Input("ref-path", "data"), Input("theme", "data"))
    def machine_figures(path, ref_path, theme):
        run, ref = get_run(path), get_run(ref_path)
        if run is None:
            return None, None, None
        eq = figures.equilibrium_figure(run, 0, ref=ref, i_ref=0 if ref is not None else None, theme=theme)
        bars = figures.coil_bars_figure(run, 0, theme) if run["coils"] is not None else None
        return eq.to_dict(), figures.lcfs_evolution_figure(run, 0, theme=theme).to_dict(), bars and bars.to_dict()

    def time_at(run, p):
        tp = play_times(run)
        return float(tp[min(p or 0, len(tp) - 1)])

    @app.callback(Output("trace-base", "data"), Input("trace-plots", "data"), Input("run-path", "data"),
                  Input("ref-path", "data"), Input("theme", "data"), State("tidx", "value"))
    def trace_figure(plots, path, ref_path, theme, p):
        run = get_run(path)
        if run is None or plots is None:
            return None
        return figures.traces_figure(run, plots, time_at(run, p), ref=get_run(ref_path),
                                     cursor=False, theme=theme).to_dict()

    @app.callback(Output("coiltrace-base", "data"), Input("coil-pick", "value"), Input("run-path", "data"),
                  Input("ref-path", "data"), Input("theme", "data"), State("tidx", "value"))
    def coil_trace_figure(keys, path, ref_path, theme, p):
        run = get_run(path)
        if run is None:
            return None
        return figures.traces_figure(run, keys or [], time_at(run, p), ref=get_run(ref_path),
                                     cursor=False, theme=theme).to_dict()

    @app.callback(Output("prof-base", "data"), Output("prof-data", "data"), Input("prof-plots", "data"),
                  Input("prof-x", "value"), Input("run-path", "data"), Input("ref-path", "data"),
                  Input("theme", "data"), State("tidx", "value"))
    def profile_figure(plots, x_coord, path, ref_path, theme, p):
        run, ref = get_run(path), get_run(ref_path)
        if run is None or plots is None:
            return None, None
        keys = plotted_keys(run["profiles"], plots)
        data = {"uid": uuid.uuid4().hex, "run": profile_payload(run, keys, x_coord),
                "ref": profile_payload(ref, keys, x_coord) if ref is not None else {}}
        return (figures.profiles_figure(run, plots, time_at(run, p), x_coord, N_PROF, ref=ref, theme=theme).to_dict(),
                data)

    @app.callback(Output("prof-x", "options"), Output("prof-x", "value"),
                  Input("run-path", "data"), State("prof-x", "value"))
    def profile_coordinates(path, x_coord):
        """rho_tor only for files with TORAX's rho_tor(psi_N); older files go back to psi_N."""
        run = get_run(path)
        has_rhotor = run is not None and "rhotor" in run["profiles"]
        options = [{"label": "ψ_N", "value": "psiN"}, {"label": "ρ_pol", "value": "rho"},
                   {"label": "ρ_tor", "value": "rhotor", "disabled": not has_rhotor}]
        return options, "psiN" if x_coord == "rhotor" and not has_rhotor else x_coord

    @app.callback(Output("fill-data", "data"), Input("fill", "value"), Input("run-path", "data"))
    def fill_maps(fill, path):
        run = get_run(path)
        if run is None or run["maps"] is None or fill not in run["maps"]:
            return None
        return {"uid": uuid.uuid4().hex, "name": fill, "map": b64(run["maps"][fill])}

    @app.callback(Output("evo-series", "options"), Output("evo-series", "value"),
                  Input("evo-key", "value"), Input("run-path", "data"))
    def evo_series(key, path):
        run = get_run(path)
        if run is None or key not in run["profiles"]:
            return [], None
        return [{"label": s["name"], "value": k} for k, s in enumerate(run["profiles"][key]["series"])], 0

    @app.callback(Output("evo-base", "data"), Output("evo-snapshots", "figure"),
                  Input("evo-key", "value"), Input("evo-series", "value"), Input("prof-x", "value"),
                  Input("run-path", "data"), Input("theme", "data"), State("tidx", "value"))
    def evo_figures(key, series, x_coord, path, theme, p):
        run = get_run(path)
        if run is None or key not in run["profiles"] or series is None:
            return None, EMPTY_FIGURE
        series = min(series, len(run["profiles"][key]["series"]) - 1)
        return (figures.evolution_figure(run, key, series, time_at(run, p), x_coord, N_PROF, cursor=False,
                                         theme=theme).to_dict(),
                figures.profile_snapshots_figure(run, key, series, x_coord, theme=theme))

    # ── Time: everything below runs in the browser (assets/scrub.js) ────────────────────────
    app.clientside_callback(
        ClientsideFunction("toktox", "scrub"),
        Output("eq-graph", "figure"), Output("traces", "figure"), Output("profiles", "figure"),
        Output("evo-map", "figure"), Output("lcfs-evo", "figure"), Output("coil-bars", "figure"),
        Output("coil-traces", "figure"), Output("status", "children"),
        Input("tidx", "value"), Input("timescale", "value"), Input("tab", "value"), Input("layers", "value"),
        Input("fill", "value"),
        Input("run-data", "data"), Input("ref-data", "data"), Input("prof-data", "data"),
        Input("fill-data", "data"), Input("eq-base", "data"), Input("trace-base", "data"), Input("prof-base", "data"),
        Input("evo-base", "data"), Input("lcfs-base", "data"), Input("coilbar-base", "data"),
        Input("coiltrace-base", "data"))
    app.clientside_callback(
        ClientsideFunction("toktox", "step"), Output("tidx", "value", allow_duplicate=True),
        Input("tick", "n_intervals"), Input("traces", "clickData"), Input("coil-traces", "clickData"),
        Input("evo-map", "clickData"), Input("prev", "n_clicks"), Input("next", "n_clicks"),
        State("tidx", "value"), State("run-data", "data"), State("speed", "value"), State("timescale", "value"),
        prevent_initial_call=True)
    app.clientside_callback(
        ClientsideFunction("toktox", "play"), Output("tick", "disabled"), Output("play", "children"),
        Input("play", "n_clicks"), State("tick", "disabled"), prevent_initial_call=True)
    app.clientside_callback(
        ClientsideFunction("toktox", "pages"),
        Output("page-pulse", "style"), Output("page-evolution", "style"), Output("page-coils", "style"),
        Output("page-file", "style"), Input("tab", "value"))


def register_plot_editor(app, which, default):
    """Callbacks of one plot editor; its plots live in the "<which>-plots" store, kept in the browser."""

    @app.callback(Output(f"{which}-editor", "children"), Output(f"{which}-plots", "data"),
                  Input("run-path", "data"), Input(f"{which}-add", "n_clicks"), Input(f"{which}-reset", "n_clicks"),
                  Input({"type": f"{which}-remove", "index": ALL}, "n_clicks"), State(f"{which}-plots", "data"))
    def render(path, _add, _reset, _remove, plots):
        """Rebuild the editor's rows: on a new file, a plot added or removed, or a reset."""
        run = get_run(path)
        if run is None:
            return [], dash.no_update
        trigger = dash.ctx.triggered_id
        if isinstance(trigger, dict) and not dash.ctx.triggered[0]["value"]:
            return dash.no_update, dash.no_update  # a remove button just drawn, not clicked
        options = channel_options(run, which)
        valid = {o["value"] for o in options}

        def keep(plots):
            return [{side: [c for c in (plot.get(side) or []) if c in valid] for side in ("left", "right")}
                    for plot in plots]

        plots = plots or default
        if trigger == f"{which}-reset":
            plots = default
        elif trigger == f"{which}-add":
            plots = plots + [{"left": [], "right": []}]
        elif isinstance(trigger, dict):
            plots = [plot for n, plot in enumerate(plots) if n != trigger["index"]]
        plots = keep(plots)
        if not any(plot["left"] or plot["right"] for plot in plots) and trigger != f"{which}-add":
            plots = keep(default)
        return editor_rows(which, plots, options), plots

    @app.callback(Output(f"{which}-plots", "data", allow_duplicate=True),
                  Input({"type": f"{which}-left", "index": ALL}, "value"),
                  Input({"type": f"{which}-right", "index": ALL}, "value"),
                  State(f"{which}-plots", "data"), prevent_initial_call=True)
    def edited(left, right, plots):
        new = [{"left": lv or [], "right": rv or []} for lv, rv in zip(left, right)]
        return dash.no_update if new == plots else new


def file_page(run):
    """Metadata and an inventory of every numeric variable in the file."""
    t, ts, tf = run["t"], run["t_summary"], run["t_fine"]
    failed = np.flatnonzero(run["failed"])
    if run["failed_from_file"]:
        found_via = "equilibrium convergence.result in the file"
    elif run["failed_from_log"].any():
        found_via = "run log beside the file"
    else:
        found_via = "Ip = 0 or missing in the file (no run log beside it)"
    config = re.search(r"<!\[CDATA\[(.*)\]\]>", run["code"]["parameters"], re.S)
    facts = [
        ("file", run["path"]), ("comment", run["comment"]), ("provider", run["provider"]),
        ("created", run["created"]), ("Data Dictionary", run["dd_version"]), ("IDSs", ", ".join(run["ids"])),
        ("equilibrium slices", f"{len(t)} from {t[0]:.2f} to {t[-1]:.2f} s"),
        ("summary samples", f"{len(ts)} from {ts[0]:.2f} to {ts[-1]:.2f} s" if ts is not None else "none"),
        ("TORAX profile samples", f"{len(tf)} from {tf[0]:.2f} to {tf[-1]:.2f} s (core_profiles occurrence 1)"
         if tf is not None else "TokaMaker slices only (older file)"),
        ("failed G-S solves", ", ".join(f"{k} (t = {t[k]:.2f} s)" for k in failed) or "none"),
        ("failures found via", found_via),
        ("OFT commit", run["code"]["commit"] or "not recorded"),
        ("2-D maps", "yes" if run["maps"] is not None else "no (older file)"),
        ("wall", "yes" if run["wall"] is not None else "no (older file)"),
        ("coil currents", run["coils"]["unit"] if run["coils"] is not None else "none"),
    ]
    return html.Div(className="tt-filepage", children=[
        html.Table(className="tt-facts", children=[html.Tr([html.Th(k), html.Td(v)]) for k, v in facts]),
        html.Details([html.Summary("run config (tmtx_dict, torax_dict)"),
                      html.Pre(config.group(1), style={"fontSize": "11px", "background": "var(--tt-code-bg)",
                                                       "padding": "6px", "overflowX": "auto"})])
        if config else html.Div(),
        html.H4(f"Variables ({len(run['inventory'])})"),
        dash_table.DataTable(
            data=run["inventory"], columns=[{"name": c, "id": c} for c in ("ids", "path", "units", "dims", "shape")],
            filter_action="native", sort_action="native", page_size=40,
            style_cell={"fontFamily": "Menlo, monospace", "fontSize": "11px", "textAlign": "left",
                        "padding": "2px 8px", "backgroundColor": "var(--tt-panel)", "color": "var(--tt-ink)",
                        "border": "1px solid var(--tt-line)"},
            style_filter={"backgroundColor": "var(--tt-panel)", "color": "var(--tt-ink)"},
            style_header={"fontWeight": "600", "backgroundColor": "var(--tt-hover)", "color": "var(--tt-ink)"}),
    ])
