"""Plotly figures of a run (from reader.load_run), each drawn at one equilibrium slice i.

The app builds these once and then moves them through time in assets/scrub.js, which finds
the time-dependent traces by their `meta` tag. They work the same way in a notebook:

    run = load_run("run.nc")
    equilibrium_figure(run, 40).show()
    traces_figure(run, ["Ip", "P", "psi"], 40).show()
"""
import re

import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots

# Colours per theme (the validated default palette, light and dark steps; see notes/LOG.md).
# Categorical colours go in fixed order. Dark mode is its own set of steps rather than an
# inversion: the magnitude ramp and the time ordering run dark -> bright there, so low values
# and early times recede into the dark surface as light ones do into white.
THEMES = {
    "light": {
        "surface": "#fcfcfb", "ink": "#0b0b0b", "muted": "#52514e", "grid": "#e8e7e3",
        "colors": ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#4a3aa7", "#e34948"],
        "red": "#c23b3a", "contour": "#5598e7", "ghost": "#b7b5af", "vessel": "#9a9893", "empty": "rgb(200,200,200)",
        "diverging": [[0.0, "#1c5cab"], [0.5, "#f0efec"], [1.0, "#c23b3a"]],
        "div_rgb": ((28, 92, 171), (240, 239, 236), (194, 59, 58)),
        "sequential": [[0.0, "#cde2fb"], [0.25, "#86b6ef"], [0.5, "#3987e5"], [0.75, "#1c5cab"], [1.0, "#0d366b"]],
        "ordinal": ["#86b6ef", "#6da7ec", "#5598e7", "#3987e5", "#2a78d6", "#256abf", "#1c5cab", "#184f95",
                    "#104281", "#0d366b"],
    },
    "dark": {
        "surface": "#1a1a19", "ink": "#f4f3ef", "muted": "#c3c2b7", "grid": "#33332f",
        "colors": ["#3987e5", "#d95926", "#199e70", "#c98500", "#d55181", "#008300", "#9085e9", "#e66767"],
        "red": "#e66767", "contour": "#6da7ec", "ghost": "#5b5a55", "vessel": "#77756f", "empty": "rgb(90,90,88)",
        "diverging": [[0.0, "#3987e5"], [0.5, "#383835"], [1.0, "#e66767"]],
        "div_rgb": ((57, 135, 229), (56, 56, 53), (230, 103, 103)),
        "sequential": [[0.0, "#0d366b"], [0.25, "#1c5cab"], [0.5, "#3987e5"], [0.75, "#86b6ef"], [1.0, "#cde2fb"]],
        "ordinal": ["#184f95", "#1c5cab", "#256abf", "#2a78d6", "#3987e5", "#5598e7", "#6da7ec", "#86b6ef",
                    "#9ec5f4", "#cde2fb"],
    },
}
# Light-theme names, kept for code that imports them directly.
COLORS = THEMES["light"]["colors"]
INK, MUTED, GRID = THEMES["light"]["ink"], THEMES["light"]["muted"], THEMES["light"]["grid"]
REF_OPACITY = 0.45
DASHES = ["solid", "dash", "dot", "dashdot"]
FONT = "-apple-system, BlinkMacSystemFont, Helvetica, Arial, sans-serif"


def series_styles(names, theme="light"):
    """Colour and dash per series name, so the same quantity looks the same everywhere.

    TokaMaker vs TORAX pairs: TM blue, TX orange, dash steps within each code.
    Coils: one colour per coil number, dashed for the lower (L) coil of an up/down pair.
    Anything else: the categorical colours in order.
    """
    colors = THEMES[theme]["colors"]
    tm_color, tx_color = colors[0], colors[1]
    styles = []
    if all(n.startswith(("TM", "TX")) for n in names):
        seen = {"TM": 0, "TX": 0}
        for n in names:
            code = n[:2]
            styles.append({"color": tm_color if code == "TM" else tx_color, "dash": DASHES[seen[code] % 4]})
            seen[code] += 1
        return styles
    coil = [re.fullmatch(r"([A-Za-z]+\d+)([UL]?)", n) for n in names]
    if all(coil):
        bases = list(dict.fromkeys(m.group(1) for m in coil))
        return [{"color": colors[bases.index(m.group(1)) % len(colors)],
                 "dash": "dash" if m.group(2) == "L" else "solid"} for m in coil]
    k = 0
    for n in names:
        if n in ("limit", "-limit"):
            styles.append({"color": THEMES[theme]["muted"], "dash": "dot"})
        elif n.startswith("TM"):
            styles.append({"color": tm_color, "dash": "solid"})
        elif n.startswith("TX"):
            styles.append({"color": tx_color, "dash": "solid"})
        else:
            styles.append({"color": colors[k % len(colors)], "dash": "solid"})
            k += 1
    return styles


def coil_color(value, clim, theme="light"):
    """Diverging colour for one coil current; scrub.js:coilColor is the same map."""
    th = THEMES[theme]
    if not np.isfinite(value):
        return th["empty"]
    a = min(1.0, abs(value) / clim)
    low, mid, high = th["div_rgb"]
    end = low if value < 0 else high
    c = [round(m + a * (e - m)) for m, e in zip(mid, end)]
    return f"rgb({c[0]},{c[1]},{c[2]})"


def base_layout(fig, theme="light"):
    th = THEMES[theme]
    fig.update_layout(template="plotly_white" if theme == "light" else "plotly_dark",
                      font=dict(family=FONT, size=12, color=th["ink"]),
                      paper_bgcolor=th["surface"], plot_bgcolor=th["surface"],
                      hoverlabel=dict(font_size=11), margin=dict(l=64, r=150, t=12, b=44))
    fig.update_xaxes(gridcolor=th["grid"], zeroline=False, linecolor=th["muted"], ticks="outside", tickcolor=th["grid"])
    fig.update_yaxes(gridcolor=th["grid"], zeroline=False, linecolor=th["muted"], ticks="outside", tickcolor=th["grid"])
    return fig


def stacked(n_rows, x_title, theme="light"):
    """Rows sharing one x axis; each row gets its own legend, beside the row on the right."""
    n_rows = max(n_rows, 1)
    fig = make_subplots(rows=n_rows, cols=1, shared_xaxes=True, vertical_spacing=0.06 / n_rows ** 0.5)
    base_layout(fig, theme)
    for row in range(1, n_rows + 1):
        suffix = "" if row == 1 else str(row)
        top = fig.layout[f"yaxis{suffix}"].domain[1]
        fig.update_layout({f"legend{suffix}": dict(x=1.01, y=top, xanchor="left", yanchor="top",
                                                   font=dict(size=10, color=THEMES[theme]["muted"]), tracegroupgap=0,
                                                   itemwidth=30, bgcolor="rgba(0,0,0,0)")})
    fig.update_xaxes(title_text=x_title, row=n_rows, col=1)
    return fig


def axis_title(entry):
    return f"{entry['label']} [{entry['unit']}]" if entry["unit"] else entry["label"]


def traces_figure(run, keys, i, ref=None, cursor=True, theme="light"):
    """Time traces, one row per key, with a dotted time cursor at slice i.

    `ref` is a second run drawn faded in the same rows, for comparison. The app passes
    cursor=False and draws its own (assets/scrub.js).
    """
    keys = [k for k in keys if k in run["traces"]]
    fig = stacked(len(keys), "t [s]", theme)
    for row, key in enumerate(keys, start=1):
        entry = run["traces"][key]
        legend = "legend" if row == 1 else f"legend{row}"
        styles = series_styles([s["name"] for s in entry["series"]], theme)
        for s, style in zip(entry["series"], styles):
            fig.add_trace(go.Scatter(x=s["t"], y=s["y"], name=s["name"], legend=legend,
                                     mode="lines+markers" if s["tm"] else "lines",
                                     line=dict(color=style["color"], dash=style["dash"], width=1.6),
                                     marker=dict(size=5 if len(run["t"]) <= 120 else 3, color=style["color"]),
                                     hovertemplate=f"{s['name']}: %{{y:.4g}}<extra></extra>"),
                          row=row, col=1)
        if ref is not None and key in ref["traces"]:
            ref_entry = ref["traces"][key]
            ref_styles = series_styles([s["name"] for s in ref_entry["series"]], theme)
            for s, style in zip(ref_entry["series"], ref_styles):
                fig.add_trace(go.Scatter(x=s["t"], y=s["y"], name=f"{s['name']} (ref)", showlegend=False,
                                         mode="lines", opacity=REF_OPACITY,
                                         line=dict(color=style["color"], dash=style["dash"], width=1.2),
                                         hovertemplate=f"{s['name']} (ref): %{{y:.4g}}<extra></extra>"),
                              row=row, col=1)
        fig.update_yaxes(title_text=axis_title(entry), row=row, col=1)
    if cursor:
        t = run["t"][i]
        fig.add_shape(type="line", xref="x", yref="paper", x0=t, x1=t, y0=0, y1=1,
                      line=dict(color=THEMES[theme]["ink"], width=1, dash="dot"))
    if ref is not None:
        add_ref_note(fig, ref, theme)
    fig.update_layout(hovermode="x", uirevision="traces")
    return fig


def add_ref_note(fig, ref, theme="light"):
    """Name the comparison run once, in the bottom-right corner, instead of in every legend."""
    fig.add_annotation(text=f"faded: {ref['name']}", xref="paper", yref="paper", x=1.0, y=0.0, xanchor="left",
                       yanchor="top", showarrow=False, font=dict(size=10, color=THEMES[theme]["muted"]), xshift=6, yshift=-18)


def profile_x(psiN, x_coord):
    return np.sqrt(psiN) if x_coord == "rho" else psiN


def decimate_index(n, n_points):
    """Indices of n_points evenly spaced samples of n, endpoints included (all if None)."""
    if n_points is None or n <= n_points:
        return np.arange(n)
    return np.linspace(0, n - 1, n_points).round().astype(int)


def profile_range(entry, ref=None):
    """One y range over the whole pulse, so scrubbing shows evolution rather than rescaling."""
    values = [s["y"].ravel() for s in entry["series"]]
    if ref is not None:
        values += [s["y"].ravel() for s in ref["series"]]
    y = np.concatenate(values)
    y = y[np.isfinite(y)]
    if entry["log"]:
        y = y[y > 0]
    if y.size == 0:
        return None
    lo, hi = float(y.min()), float(y.max())
    if entry["log"]:
        lo, hi = np.log10(lo), np.log10(hi)
    pad = 0.05 * (hi - lo) if hi > lo else 0.5
    return [lo - pad, hi + pad]


def profiles_figure(run, keys, i, x_coord="psiN", n_points=None, ref=None, i_ref=None, theme="light"):
    """Profiles at slice i, one row per key, on fixed axes over the pulse.

    Each trace carries meta = [key, series index, "run" or "ref"] for scrub.js.
    """
    keys = [k for k in keys if k in run["profiles"]]
    fig = stacked(len(keys), "ρ_pol" if x_coord == "rho" else "ψ_N", theme)
    for row, key in enumerate(keys, start=1):
        entry = run["profiles"][key]
        ref_entry = ref["profiles"].get(key) if ref is not None else None
        legend = "legend" if row == 1 else f"legend{row}"
        sources = [("run", entry, i, 1.0)]
        if ref_entry is not None:
            sources.append(("ref", ref_entry, i_ref, REF_OPACITY))
        for source, e, idx, opacity in sources:
            styles = series_styles([s["name"] for s in e["series"]], theme)
            for k, (s, style) in enumerate(zip(e["series"], styles)):
                cut = decimate_index(len(s["psiN"]), n_points)
                name = s["name"] if source == "run" else f"{s['name']} (ref)"
                fig.add_trace(go.Scatter(x=profile_x(s["psiN"][cut], x_coord), y=s["y"][idx, cut], name=name,
                                         meta=[key, k, source], legend=legend, mode="lines", opacity=opacity,
                                         showlegend=source == "run",
                                         line=dict(color=style["color"], dash=style["dash"],
                                                   width=1.8 if source == "run" else 1.2),
                                         hovertemplate=f"{name}: %{{y:.4g}}<extra></extra>"),
                              row=row, col=1)
        fig.update_yaxes(title_text=axis_title(entry), type="log" if entry["log"] else "linear",
                         range=profile_range(entry, ref_entry), row=row, col=1)
    if ref is not None:
        add_ref_note(fig, ref, theme)
    fig.update_xaxes(range=[0, 1])
    fig.update_layout(hovermode="x", uirevision="profiles")
    return fig


def machine_bounds(run):
    """(R range, Z range) that holds the wall, coils and every LCFS, padded by 5%."""
    r, z = [], []
    for lr, lz in run["lcfs"]:
        r.append(lr)
        z.append(lz)
    if run["wall"] is not None:
        for lr, lz in run["wall"]["limiter"] + run["wall"]["vessel"]:
            r.append(lr)
            z.append(lz)
    if run["coils"] is not None and run["coils"]["outlines"] is not None:
        for loops in run["coils"]["outlines"]:
            for lr, lz in loops:
                r.append(lr)
                z.append(lz)
    r, z = np.concatenate(r), np.concatenate(z)
    pad = 0.05 * max(r.max() - r.min(), z.max() - z.min())
    return [r.min() - pad, r.max() + pad], [z.min() - pad, z.max() + pad]


def loops_xy(loops):
    """Several closed outlines as one x/y pair with None between them."""
    x, y = [], []
    for lr, lz in loops:
        x += list(lr) + [lr[0], None]
        y += list(lz) + [lz[0], None]
    return x, y


def map_range(values):
    v = values[np.isfinite(values) & (values != 0)]
    return (float(np.percentile(v, 1)), float(np.percentile(v, 99.5))) if v.size else (0.0, 1.0)


def equilibrium_figure(run, i, fill=None, layers=("contours", "lcfs", "coils", "wall", "xpoints"), ref=None,
                       i_ref=None, theme="light"):
    """The R-Z picture at slice i: wall, coils coloured by current, psi_N contours, LCFS, nulls.

    Layers absent from the file are skipped. `fill` is None, "j_phi" or "B_pol".
    Time-dependent traces carry a `meta` tag that scrub.js uses to find them.
    """
    th = THEMES[theme]
    layers = set(layers)
    fig = go.Figure()
    maps, coils, wall = run["maps"], run["coils"], run["wall"]

    if maps is not None:
        for name in ("j_phi", "B_pol"):
            if name not in maps:
                continue
            # j_phi is exactly zero outside the plasma; draw that as empty rather than as a colour.
            z = np.where(maps[name][i] == 0, np.nan, maps[name][i])
            lo, hi = map_range(maps[name])
            title = "j_φ [MA/m²]" if name == "j_phi" else "|B_pol| [T]"
            fig.add_trace(go.Heatmap(x=maps["R"], y=maps["Z"], z=z, meta=f"fill:{name}", visible=fill == name,
                                     colorscale=th["sequential"], zmin=max(lo, 0.0), zmax=hi, hoverinfo="skip",
                                     colorbar=dict(title=title, orientation="h", y=-0.12, len=0.7,
                                                   thickness=10, title_side="top")))
    if wall is not None:
        x, y = loops_xy(wall["vessel"])
        fig.add_trace(go.Scatter(x=x, y=y, meta="wall", mode="lines", line=dict(color=th["vessel"], width=1),
                                 hoverinfo="skip", visible="wall" in layers))
        x, y = loops_xy(wall["limiter"])
        fig.add_trace(go.Scatter(x=x, y=y, meta="wall", mode="lines", line=dict(color=th["ink"], width=1.5),
                                 hoverinfo="skip", visible="wall" in layers))
    if maps is not None:
        fig.add_trace(go.Contour(x=maps["R"], y=maps["Z"], z=maps["psiN"][i], meta="psi", showscale=False,
                                 hoverinfo="skip", visible="contours" in layers,
                                 contours=dict(start=0.1, end=1.6, size=0.1, coloring="none"),
                                 line=dict(color=th["contour"], width=0.9)))
    # Every earlier LCFS, faded, so the shape history is visible behind the current one.
    x, y = loops_xy([run["lcfs"][k] for k in range(i) if len(run["lcfs"][k][0])])
    fig.add_trace(go.Scatter(x=x, y=y, meta="ghost", mode="lines", line=dict(color=th["ghost"], width=0.7),
                             hoverinfo="skip", visible="history" in layers))
    if coils is not None and coils["outlines"] is not None:
        clim = float(np.nanmax(np.abs(coils["current"])))
        for k, name in enumerate(coils["names"]):
            v = coils["current"][k, i]
            x, y = loops_xy(coils["outlines"][k])
            fig.add_trace(go.Scatter(x=x, y=y, meta=f"coil{k}", mode="lines", fill="toself",
                                     fillcolor=coil_color(v, clim, theme), line=dict(color=th["ink"], width=0.5),
                                     hoveron="fills", hoverinfo="text", text=f"{name}: {v:.2f} {coils['unit']}",
                                     visible="coils" in layers))
        fig.add_trace(go.Scatter(x=[None], y=[None], meta="coilbar", mode="markers", hoverinfo="skip",
                                 visible="coils" in layers,
                                 marker=dict(colorscale=th["diverging"], cmin=-clim, cmax=clim, showscale=True,
                                             colorbar=dict(title=coils["unit"], thickness=10, len=0.7))))
    if ref is not None:
        lr, lz = ref["lcfs"][i_ref]
        fig.add_trace(go.Scatter(x=list(lr) + list(lr[:1]), y=list(lz) + list(lz[:1]), meta="ref_lcfs",
                                 mode="lines", line=dict(color=th["colors"][1], width=1.5, dash="dash"),
                                 name="LCFS (ref)", hoverinfo="name"))
    lr, lz = run["lcfs"][i]
    fig.add_trace(go.Scatter(x=list(lr) + list(lr[:1]), y=list(lz) + list(lz[:1]), meta="lcfs", mode="lines",
                             line=dict(color=th["red"], width=2), name="LCFS", hoverinfo="name",
                             visible="lcfs" in layers))
    for meta, points, symbol, color, name in (
            ("stg", run["strike_targets"], "circle-open", th["colors"][5], "strike point target"),
            ("xtg", run["xpoint_targets"], "square-open", th["colors"][6], "X-point target"),
            ("xpt", run["xpoints"], "x-thin", th["red"], "X-point")):
        if points is None:
            continue
        fig.add_trace(go.Scatter(x=points["r"][i], y=points["z"][i], meta=meta, mode="markers", name=name,
                                 hoverinfo="name", visible="xpoints" in layers,
                                 marker=dict(symbol=symbol, size=10, color=color, line=dict(width=2, color=color))))
    fig.add_trace(go.Scatter(x=[run["axis"]["r"][i]], y=[run["axis"]["z"][i]], meta="axis", mode="markers",
                             name="magnetic axis", hoverinfo="name",
                             marker=dict(symbol="cross-thin", size=10, line=dict(width=2, color=th["ink"]))))

    r_range, z_range = machine_bounds(run)
    base_layout(fig, theme)
    fig.update_layout(showlegend=False, uirevision="eq", margin=dict(l=56, r=10, t=36, b=40),
                      title=dict(text=f"t = {run['t'][i]:.2f} s", x=0.5, font_size=14),
                      xaxis=dict(title="R [m]", range=r_range, constrain="domain"),
                      yaxis=dict(title="Z [m]", range=z_range, scaleanchor="x", constrain="domain"))
    return fig


def evolution_figure(run, key, series, i, x_coord="psiN", n_points=200, cursor=True, theme="light"):
    """One profile over the whole pulse: a time-by-radius map with a time cursor."""
    s = run["profiles"][key]["series"][series]
    entry = run["profiles"][key]
    cut = decimate_index(len(s["psiN"]), n_points)
    z = s["y"][:, cut].T
    if entry["log"]:
        with np.errstate(divide="ignore", invalid="ignore"):
            z = np.log10(np.where(z > 0, z, np.nan))
    fig = go.Figure(go.Heatmap(x=run["t"], y=profile_x(s["psiN"][cut], x_coord), z=z, colorscale=THEMES[theme]["sequential"],
                               colorbar=dict(title=("log₁₀ " if entry["log"] else "") + axis_title(entry),
                                             thickness=10),
                               hovertemplate="t = %{x:.2f} s<br>%{y:.3f}<br>%{z:.4g}<extra></extra>"))
    base_layout(fig, theme)
    if cursor:
        t = run["t"][i]
        fig.add_shape(type="line", xref="x", yref="paper", x0=t, x1=t, y0=0, y1=1,
                      line=dict(color=THEMES[theme]["red"], width=1.5))
    fig.update_layout(margin=dict(l=64, r=20, t=30, b=44), uirevision=f"evo:{key}",
                      title=dict(text=f"{entry['label']} — {s['name']}", x=0.01, font_size=13),
                      xaxis_title="t [s]", yaxis_title="ρ_pol" if x_coord == "rho" else "ψ_N")
    return fig


def profile_snapshots_figure(run, key, series, x_coord="psiN", n_times=10, theme="light"):
    """One profile at n_times slices spread over the pulse; the later, the further from the background."""
    s = run["profiles"][key]["series"][series]
    entry = run["profiles"][key]
    # Evenly spaced in time, not in slice index: slices bunch up in ramp-up and ramp-down.
    ok = np.flatnonzero(np.isfinite(s["y"]).any(axis=1))
    targets = np.linspace(run["t"][ok[0]], run["t"][ok[-1]], min(n_times, len(ok)))
    picks = np.unique([ok[np.argmin(np.abs(run["t"][ok] - tt))] for tt in targets])
    ordinal = THEMES[theme]["ordinal"]
    fig = go.Figure()
    for n, k in enumerate(picks):
        color = ordinal[round(n * (len(ordinal) - 1) / max(len(picks) - 1, 1))]
        fig.add_trace(go.Scatter(x=profile_x(s["psiN"], x_coord), y=s["y"][k], mode="lines", name=f"{run['t'][k]:.1f} s",
                                 line=dict(color=color, width=1.6),
                                 hovertemplate=f"t = {run['t'][k]:.2f} s: %{{y:.4g}}<extra></extra>"))
    base_layout(fig, theme)
    fig.update_layout(margin=dict(l=64, r=110, t=30, b=44), legend=dict(font=dict(size=10, color=THEMES[theme]["muted"])),
                      title=dict(text=f"{entry['label']} — {s['name']} at {len(picks)} times", x=0.01, font_size=13),
                      xaxis_title="ρ_pol" if x_coord == "rho" else "ψ_N", yaxis_title=axis_title(entry),
                      yaxis_type="log" if entry["log"] else "linear")
    return fig


def lcfs_evolution_figure(run, i, n_outline=200, max_outlines=60, theme="light"):
    """Every LCFS of the pulse (the later, the further from the background), with the wall; the slice-i LCFS in red."""
    th = THEMES[theme]
    fig = go.Figure()
    if run["wall"] is not None:
        x, y = loops_xy(run["wall"]["limiter"])
        fig.add_trace(go.Scatter(x=x, y=y, mode="lines", line=dict(color=th["ink"], width=1.2), hoverinfo="skip",
                                 showlegend=False))
    # One trace per colour step (not per slice), each outline resampled: a 400-slice run would
    # otherwise put ~100 MB of points on the page.
    ok = [k for k in range(len(run["t"])) if len(run["lcfs"][k][0])]
    ok = [ok[k] for k in decimate_index(len(ok), max_outlines)]
    n_steps = len(th["ordinal"])
    for step in range(n_steps):
        members = [k for n, k in enumerate(ok) if min(n * n_steps // len(ok), n_steps - 1) == step]
        if not members:
            continue
        loops = []
        for k in members:
            lr, lz = run["lcfs"][k]
            cut = decimate_index(len(lr), n_outline)
            loops.append((lr[cut], lz[cut]))
        x, y = loops_xy(loops)
        t_lo, t_hi = run["t"][members[0]], run["t"][members[-1]]
        fig.add_trace(go.Scatter(x=x, y=y, mode="lines", showlegend=False, line=dict(color=th["ordinal"][step], width=0.8),
                                 hoverinfo="text", text=f"t = {t_lo:.1f}–{t_hi:.1f} s"))
    lr, lz = run["lcfs"][i]
    fig.add_trace(go.Scatter(x=list(lr) + list(lr[:1]), y=list(lz) + list(lz[:1]), meta="lcfs", mode="lines",
                             line=dict(color=th["red"], width=2.2), showlegend=False, hoverinfo="skip"))
    r_range, z_range = machine_bounds(run)
    base_layout(fig, theme)
    fig.update_layout(margin=dict(l=56, r=10, t=30, b=40), uirevision="lcfs-evo",
                      title=dict(text=f"LCFS at {len(ok)} times ({'darker' if theme == 'light' else 'brighter'} = later)",
                                 x=0.01, font_size=13),
                      xaxis=dict(title="R [m]", range=r_range, constrain="domain"),
                      yaxis=dict(title="Z [m]", range=z_range, scaleanchor="x", constrain="domain"))
    return fig


def coil_bars_figure(run, i, theme="light"):
    """Coil currents at slice i, one bar per coil, with the design limits when the file has them."""
    coils = run["coils"]
    clim = float(np.nanmax(np.abs(coils["current"])))
    v = coils["current"][:, i]
    th = THEMES[theme]
    fig = go.Figure(go.Bar(x=coils["names"], y=v, meta="coilbars", marker_color=[coil_color(c, clim, theme) for c in v],
                           marker_line=dict(color=th["ink"], width=0.5),
                           hovertemplate="%{x}: %{y:.3f} " + coils["unit"] + "<extra></extra>"))
    if coils["limit"] is not None:
        for sign in (1, -1):
            fig.add_trace(go.Scatter(x=coils["names"], y=sign * coils["limit"], mode="markers",
                                     marker=dict(symbol="line-ew", size=18, line=dict(width=2, color=th["muted"])),
                                     hovertemplate="%{x} current_limit_max: %{y:.3f}<extra></extra>", showlegend=False))
    base_layout(fig, theme)
    span = clim if coils["limit"] is None else max(clim, float(np.nanmax(coils["limit"])))
    fig.update_layout(showlegend=False, margin=dict(l=64, r=20, t=30, b=44), uirevision="coilbars",
                      title=dict(text="Coil currents at t" + (" (ticks: current_limit_max in file)" if coils["limit"] is not None else ""),
                                 x=0.01, font_size=13),
                      yaxis=dict(title=coils["unit"], range=[-1.08 * span, 1.08 * span]))
    return fig
