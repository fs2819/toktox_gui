// Moving through time, in the browser. The whole run is already in the "run-data" store
// (app.py:browser_payload), so a new slice only re-slices arrays that are in memory; Python is
// asked for nothing. Figures arrive from Python as "bases" and every time-dependent trace in
// them carries a `meta` tag naming what it shows.
//
// The slider value p indexes the play timeline run.tp (every equilibrium slice and every
// full-resolution TORAX profile time). The equilibrium drawn there is TORAX's: the two successful
// slices around tp[p] blended linearly (bracket), and each profile series is drawn at its own
// sample nearest tp[p].

const DECODED = new Map();  // payload uid -> decoded Float32Arrays, a few kept
const NOW = {p: 0, run: null};  // last play index drawn and its run, for the keyboard and shift-hover handlers

function f32(s) {
    const bin = atob(s);
    const bytes = new Uint8Array(bin.length);
    for (let k = 0; k < bin.length; k++) bytes[k] = bin.charCodeAt(k);
    return new Float32Array(bytes.buffer);
}

function cached(uid, build) {
    // Decode each payload once, not once per frame; keep the few most recent.
    if (!DECODED.has(uid)) {
        if (DECODED.size >= 6) DECODED.delete(DECODED.keys().next().value);
        DECODED.set(uid, build());
    }
    return DECODED.get(uid);
}

function decodeRun(p) {
    return cached(p.uid, () => {
        const d = {lcfs_r: f32(p.lcfs_r), lcfs_z: f32(p.lcfs_z), points: {}};
        if (p.maps) {
            // 16-bit psi_N steps back to float (app.py:browser_payload); 65535 marks NaN.
            const bin = atob(p.maps.psiN);
            const u8 = new Uint8Array(bin.length);
            for (let k = 0; k < bin.length; k++) u8[k] = bin.charCodeAt(k);
            const q = new Uint16Array(u8.buffer);
            const scale = (p.maps.hi - p.maps.lo) / 65534;
            d.psiN = Float32Array.from(q, v => (v === 65535 ? NaN : p.maps.lo + v * scale));
        }
        for (const [meta, pts] of Object.entries(p.points)) d.points[meta] = {r: f32(pts.r), z: f32(pts.z)};
        if (p.coils) d.current = f32(p.coils.current);
        return d;
    });
}

function stepSlice(run, p, dir) {
    // Play index of the next (dir = 1) or previous (dir = -1) equilibrium slice from play index p.
    const t = run.tp[p];
    if (dir > 0) {
        for (let k = 0; k < run.nt; k++) if (run.t[k] > t + 1e-9) return run.p_tm[k];
        return run.p_tm[run.nt - 1];
    }
    for (let k = run.nt - 1; k >= 0; k--) if (run.t[k] < t - 1e-9) return run.p_tm[k];
    return run.p_tm[0];
}

function decodeProfiles(p) {
    return cached(p.uid, () => {
        const d = {run: {}, ref: {}};
        for (const source of ["run", "ref"]) {
            for (const [key, series] of Object.entries(p[source])) d[source][key] = series.map(s => ({n: s.n, t: s.t, y: f32(s.y), x: s.x ? f32(s.x) : null}));
        }
        return d;
    });
}

function nearest(times, t) {
    let best = 0;
    for (let k = 1; k < times.length; k++) if (Math.abs(times[k] - t) < Math.abs(times[best] - t)) best = k;
    return best;
}

// Same stops as figures.py:THEMES[...]["div_rgb"] and ["empty"].
const DIVERGING = {
    light: {low: [28, 92, 171], mid: [240, 239, 236], high: [194, 59, 58], empty: "rgb(200,200,200)"},
    dark: {low: [57, 135, 229], mid: [56, 56, 53], high: [230, 103, 103], empty: "rgb(90,90,88)"},
};

function isDark() {
    return document.documentElement.dataset.theme === "dark";
}

function coilColor(v, clim) {
    // Same blue <-> grey <-> red map as figures.py:coil_color.
    const d = DIVERGING[isDark() ? "dark" : "light"];
    if (!Number.isFinite(v)) return d.empty;
    const a = Math.min(1, Math.abs(v) / clim);
    const end = v < 0 ? d.low : d.high;
    const c = d.mid.map((m, k) => Math.round(m + a * (end[k] - m)));
    return `rgb(${c[0]},${c[1]},${c[2]})`;
}

function rows(flat, i, nR, nZ, zeroAsGap) {
    // One [Z][R] map out of the flat [t, Z, R] array.
    const base = i * nR * nZ;
    return Array.from({length: nZ}, (_, r) => {
        const row = flat.subarray(base + r * nR, base + (r + 1) * nR);
        return zeroAsGap ? Array.from(row, v => (v === 0 ? NaN : v)) : row;
    });
}

function slice(arr, i, n) {
    return arr.subarray(i * n, (i + 1) * n);
}

function bracket(run, t) {
    // The successful slices i0 <= t < i1 and the weight w of i1, as TORAX interpolates its
    // geometry between them (torax geometry/base.py InterpolatedGeometry.get_value): linear,
    // clamped at the ends. Failed slices are skipped, as pulse_design leaves them out of TORAX.
    let i0 = -1, i1 = -1;
    for (let k = 0; k < run.nt; k++) {
        if (run.failed[k]) continue;
        if (run.t[k] <= t + 1e-9) i0 = k;
        else { i1 = k; break; }
    }
    if (i0 < 0 && i1 < 0) return {i0: 0, i1: 0, w: 0, near: 0};
    if (i0 < 0) return {i0: i1, i1: i1, w: 0, near: i1};
    if (i1 < 0) return {i0: i0, i1: i0, w: 0, near: i0};
    const w = (t - run.t[i0]) / (run.t[i1] - run.t[i0]);
    return {i0: i0, i1: i1, w: w, near: w < 0.5 ? i0 : i1};
}

function blend(arr, b, n) {
    // Row i0 and row i1 of length n, mixed (1 - w) : w.
    const a = slice(arr, b.i0, n);
    if (b.w === 0) return a;
    const c = slice(arr, b.i1, n);
    const out = new Float32Array(n);
    for (let k = 0; k < n; k++) out[k] = (1 - b.w) * a[k] + b.w * c[k];
    return out;
}

function blendAt(arr, b, stride, k) {
    // Element k of the [.., t] rows of length stride (e.g. coil k's current), mixed (1 - w) : w.
    return (1 - b.w) * arr[k * stride + b.i0] + b.w * arr[k * stride + b.i1];
}

// Play: the tick period (app.py's dcc.Interval "tick"), the length of a 1x play, and the clock:
// the time (or slice) the last tick aimed for and the index it landed on.
const TICK_MS = 40;
const PLAY_S = 30;
const PLAY = {p: -1, t: 0};  // play clock: the time the last tick aimed for, and the index it landed on
const CURSOR_T = {};  // graph id -> time the cursor marks

function placeCursor(id) {
    // The time cursor is a thin HTML line over the plot, placed from the x axis' own scale.
    // Moving it touches no Plotly state, so scrubbing never redraws a many-row figure.
    const gd = document.querySelector(`#${id} .js-plotly-plot`);
    if (!gd || !gd._fullLayout || !gd._fullLayout.xaxis || CURSOR_T[id] === undefined) return;
    let line = gd.parentElement.querySelector(":scope > .tt-cursor");
    if (!line) {
        line = document.createElement("div");
        line.className = "tt-cursor";
        gd.parentElement.appendChild(line);
    }
    const xa = gd._fullLayout.xaxis, size = gd._fullLayout._size;
    const x = xa.l2p(CURSOR_T[id]);
    line.style.display = x >= 0 && x <= xa._length ? "block" : "none";
    line.style.left = `${gd.offsetLeft + xa._offset + x}px`;
    line.style.top = `${gd.offsetTop + size.t}px`;
    line.style.height = `${size.h}px`;
    if (!gd._ttCursorHooked && gd.on) {  // keep it in place through zoom, pan and resize
        gd._ttCursorHooked = true;
        gd.on("plotly_afterplot", () => placeCursor(id));
        gd.on("plotly_relayout", () => placeCursor(id));
    }
}

const LEGEND_X = {};  // graph id -> {legend name: fitted x}, reapplied when a figure is re-sent

function fitLegends(id) {
    // Each row's legend starts just right of its plot, or of its right axis' labels and title,
    // whose width is known only now that they are drawn (figures.stacked).
    const gd = document.querySelector(`#${id} .js-plotly-plot`);
    if (!gd || !gd._fullLayout || !gd.layout.meta || !gd.layout.meta.legend_axis) return;
    const size = gd._fullLayout._size, gap = 10;
    const plotRight = gd.getBoundingClientRect().left + size.l + size.w;
    const update = {};
    for (const name of Object.keys(gd._fullLayout).filter(k => /^legend\d*$/.test(k))) {
        const axis = gd.layout.meta.legend_axis[name];
        let px = gap;
        if (axis) {
            for (const el of gd.querySelectorAll(`.${axis}tick text, .g-${axis}title`)) {
                px = Math.max(px, el.getBoundingClientRect().right - plotRight + gap);
            }
        }
        const x = 1 + px / size.w;
        LEGEND_X[id] = {...LEGEND_X[id], [name]: x};
        if (Math.abs((x - gd._fullLayout[name].x) * size.w) > 2) update[`${name}.x`] = x;
    }
    if (Object.keys(update).length) Plotly.relayout(gd, update);
}

function hookLegends(id) {
    // Refit the legends after every draw (new figure, resize); done once per plot.
    const gd = document.querySelector(`#${id} .js-plotly-plot`);
    if (!gd || !gd.on) return;
    if (!gd._ttLegendsHooked) {
        gd._ttLegendsHooked = true;
        gd.on("plotly_afterplot", () => fitLegends(id));
    }
    fitLegends(id);
}

function moveCursor(id, fig, t, drawn) {
    // Returns the figure to draw (only when the base changed) and moves the overlay cursor.
    CURSOR_T[id] = t;
    placeCursor(id);
    if (!fig || drawn[id] === fig) return window.dash_clientside.no_update;
    drawn[id] = fig;
    return fig;
}

const DRAWN = {};  // graph id -> base figure it shows

function fmt(v, digits) {
    return Number.isFinite(v) ? v.toFixed(digits) : "—";
}

function hook(id) {
    // Shift + hover on a time-trace plot scrubs; done once per plot.
    const gd = document.querySelector(`#${id} .js-plotly-plot`);
    if (!gd || gd._ttHooked || !gd.on) return;
    gd._ttHooked = true;
    gd.on("plotly_hover", ev => {
        if (!ev.event || !ev.event.shiftKey || !ev.points.length) return;
        if (!NOW.run) return;
        const k = nearest(NOW.run.tp, ev.points[0].x);
        if (k !== NOW.p) window.dash_clientside.set_props("tidx", {value: k});
    });
}

document.addEventListener("keydown", ev => {
    const tag = (ev.target.tagName || "").toLowerCase();
    if (tag === "input" || tag === "textarea" || ev.metaKey || ev.ctrlKey) return;
    if ((ev.key !== "ArrowLeft" && ev.key !== "ArrowRight") || !NOW.run) return;
    window.dash_clientside.set_props("tidx", {value: stepSlice(NOW.run, NOW.p, ev.key === "ArrowRight" ? 1 : -1)});
    ev.preventDefault();
});

window.dash_clientside = Object.assign({}, window.dash_clientside, {
    toktox: {
        scrub: function (p, timescale, tab, layers, fill, run, ref, profData, fillData, eqBase, trBase, prBase, evoBase, lcfsBase, cbBase, ctBase) {
            const nu = window.dash_clientside.no_update;
            const out = [nu, nu, nu, nu, nu, nu, nu];
            if (!run) return [...out, "Open a toktox IMAS .nc file to begin."];
            p = Math.min(p || 0, run.tp.length - 1);
            // On the TokaMaker time scale everything is shown at the slice nearest the slider, as
            // solved; on TORAX's, at the TORAX step, with the equilibrium blended as TORAX does.
            const tm = timescale === "tm";
            if (tm) p = run.p_tm[nearest(run.t, run.tp[p])];
            const t = run.tp[p];
            const solved = k => ({i0: k, i1: k, w: 0, near: k});
            const b = tm ? solved(nearest(run.t, t)) : bracket(run, t);
            const i = b.near;  // for what cannot be blended: X-points, targets, open flux surfaces
            Object.assign(NOW, {p: p, run: run});
            const d = decodeRun(run);
            const dr = ref ? decodeRun(ref) : null;
            const bRef = !ref ? null : tm ? solved(nearest(ref.t, t)) : bracket(ref, t);
            const nMap = run.maps ? run.maps.nR * run.maps.nZ : 0;
            const on = new Set(layers || []);
            const nL = run.n_lcfs;

            if (tab === "pulse" && eqBase) {
                const m = run.maps;
                const data = eqBase.data.map(tr => {
                    const meta = tr.meta;
                    if (meta === "psi") {
                        // The theme's contour colour; neutral lines when a blue fill is underneath.
                        const filled = fill && fill !== "none";
                        const color = !filled ? tr.line.color : (isDark() ? "rgba(244,243,239,0.55)" : "rgba(11,11,11,0.55)");
                        return {...tr, visible: on.has("contours"), z: rows(blend(d.psiN, b, nMap), 0, m.nR, m.nZ, false),
                                line: {...tr.line, color: color}};
                    }
                    if (typeof meta === "string" && meta.startsWith("fill:")) {
                        const name = meta.slice(5);
                        if (fill !== name || !fillData || fillData.name !== name) return {...tr, visible: false};
                        const map = cached(fillData.uid, () => f32(fillData.map));
                        return {...tr, visible: true, z: rows(blend(map, b, nMap), 0, m.nR, m.nZ, name === "j_phi")};
                    }
                    if (meta === "wall") return {...tr, visible: on.has("wall")};
                    if (meta === "ghost") return {...tr, visible: on.has("history"),
                                                  x: d.lcfs_r.subarray(0, i * nL), y: d.lcfs_z.subarray(0, i * nL)};
                    if (meta === "lcfs") return {...tr, visible: on.has("lcfs"), x: blend(d.lcfs_r, b, nL), y: blend(d.lcfs_z, b, nL)};
                    if (meta === "ref_lcfs") {
                        if (!ref) return {...tr, visible: false};
                        return {...tr, visible: true, x: blend(dr.lcfs_r, bRef, ref.n_lcfs), y: blend(dr.lcfs_z, bRef, ref.n_lcfs)};
                    }
                    if (meta === "xpt" || meta === "xtg" || meta === "stg" || meta === "sep") {
                        const n = run.points[meta].n;
                        return {...tr, visible: on.has(meta === "sep" ? "lcfs" : meta === "xpt" ? "xpoints" : "targets"),
                                x: slice(d.points[meta].r, i, n), y: slice(d.points[meta].z, i, n)};
                    }
                    if (meta === "axis") return {...tr, x: [blendAt(run.axis_r, b, 0, 0)], y: [blendAt(run.axis_z, b, 0, 0)]};
                    if (meta === "coilbar") return {...tr, visible: on.has("coils")};
                    if (typeof meta === "string" && meta.startsWith("coil")) {
                        const k = Number(meta.slice(4));
                        const v = blendAt(d.current, b, run.nt, k);
                        return {...tr, visible: on.has("coils"), fillcolor: coilColor(v, run.coils.clim),
                                text: `${run.coils.names[k]}: ${fmt(v, 2)} ${run.coils.unit}`};
                    }
                    return tr;
                });
                const title = `t = ${t.toFixed(2)} s` +
                              (run.failed[nearest(run.t, t)] ? "  ·  G-S solve failed here, blended across" : "") +
                              (ref ? "   (ref blended likewise)" : "");
                out[0] = {...eqBase, data: data, layout: {...eqBase.layout, title: {...eqBase.layout.title, text: title}}};
                out[1] = moveCursor("traces", trBase, t, DRAWN);
                if (prBase && profData) {
                    const dp = decodeProfiles(profData);
                    const layout = {...prBase.layout};
                    for (const [name, x] of Object.entries(LEGEND_X.profiles || {})) {
                        if (layout[name]) layout[name] = {...layout[name], x: x};
                    }
                    out[2] = {...prBase, layout: layout, data: prBase.data.map(tr => {
                        const [key, k, source] = tr.meta;
                        const s = (dp[source][key] || [])[k];
                        if (!s) return tr;
                        const k_t = nearest(s.t, t);
                        return s.x ? {...tr, x: slice(s.x, k_t, s.n), y: slice(s.y, k_t, s.n)} : {...tr, y: slice(s.y, k_t, s.n)};
                    })};
                }
                hook("traces");
                hookLegends("traces");
                hookLegends("profiles");
            }
            if (tab === "evolution") {
                out[3] = moveCursor("evo-map", evoBase, t, DRAWN);
                if (lcfsBase) {
                    out[4] = {...lcfsBase, data: lcfsBase.data.map(tr =>
                        tr.meta === "lcfs" ? {...tr, x: blend(d.lcfs_r, b, nL), y: blend(d.lcfs_z, b, nL)} : tr)};
                }
            }
            if (tab === "coils") {
                if (cbBase) {
                    const v = run.coils.names.map((_, k) => blendAt(d.current, b, run.nt, k));
                    out[5] = {...cbBase, data: cbBase.data.map(tr => tr.meta === "coilbars"
                        ? {...tr, y: v, marker: {...tr.marker, color: v.map(c => coilColor(c, run.coils.clim))}} : tr)};
                }
                out[6] = moveCursor("coil-traces", ctBase, t, DRAWN);
                hook("coil-traces");
                hookLegends("coil-traces");
            }

            // Fixed widths (the status font is monospaced), so nothing shifts while playing.
            const width = String(run.nt - 1).length;
            const eq = tm ? `equilibrium ${String(i).padStart(width)}/${run.nt - 1}`
                          : `equilibria ${String(b.i0).padStart(width)}–${String(b.i1).padStart(width)}` +
                            ` (${String(Math.round(100 * b.w)).padStart(3)}% to 2nd)`;
            const parts = [`t = ${t.toFixed(2).padStart(String(Math.round(run.tp[run.tp.length - 1])).length + 3)} s`, eq];
            for (const s of run.status) parts.push(`${s.label} ${fmt(s.v[p], s.digits)}${s.unit ? " " + s.unit : ""}`);
            let status = parts.join("   ");
            if (run.failed[nearest(run.t, t)]) status += "   ⚠ G-S SOLVE FAILED";
            return [...out, status];
        },

        step: function (nTick, click, coilClick, evoClick, nPrev, nNext, p, run, speed, timescale) {
            if (!run) return window.dash_clientside.no_update;
            const trig = (window.dash_clientside.callback_context.triggered[0] || {}).prop_id || "";
            p = p || 0;
            if (trig.endsWith(".clickData")) {
                // A click lands on the nearest equilibrium slice
                const c = trig.startsWith("traces") ? click : trig.startsWith("coil-traces") ? coilClick : evoClick;
                if (!c || !c.points.length) return window.dash_clientside.no_update;
                return run.p_tm[nearest(run.t, c.points[0].x)];
            }
            if (trig.startsWith("prev")) return stepSlice(run, p, -1);
            if (trig.startsWith("next")) return stepSlice(run, p, 1);
            if (trig.startsWith("tick")) {
                // The clock runs in play-time (or slice) units, so the pace stays even however the
                // steps are spaced; 1x plays the whole pulse in PLAY_S seconds.
                const n = run.tp.length;
                const frames = PLAY_S * 1000 / TICK_MS / (speed || 1);
                if (timescale === "tm") {
                    // Slice by slice, at least 0.1 s on each
                    const i = nearest(run.t, run.tp[p]);
                    const s1 = (PLAY.p === p ? PLAY.t : i) + Math.min(TICK_MS / 100 * (speed || 1), run.nt / frames);
                    const k = Math.floor(s1 + 1e-9) >= run.nt ? 0 : Math.floor(s1 + 1e-9);
                    Object.assign(PLAY, {p: k === i ? p : run.p_tm[k], t: k === 0 && i > 0 ? 0 : s1});
                    return k === i ? window.dash_clientside.no_update : run.p_tm[k];
                }
                const t1 = (PLAY.p === p ? PLAY.t : run.tp[p]) + (run.tp[n - 1] - run.tp[0]) / frames;
                let q = p;
                while (q < n && run.tp[q] < t1) q++;
                if (q >= n) q = 0;
                Object.assign(PLAY, {p: q, t: q === 0 ? run.tp[0] : t1});
                return q === p ? window.dash_clientside.no_update : q;
            }
            return window.dash_clientside.no_update;
        },

        theme: function (choice) {
            // "system" follows the OS setting, live; the page's colours follow data-theme.
            const media = window.matchMedia("(prefers-color-scheme: dark)");
            if (!window._ttThemeWatch) {
                window._ttThemeWatch = true;
                media.addEventListener("change", () => {
                    if (window._ttThemeChoice === "system") {
                        const t = media.matches ? "dark" : "light";
                        document.documentElement.dataset.theme = t;
                        window.dash_clientside.set_props("theme", {data: t});
                    }
                });
            }
            window._ttThemeChoice = choice;
            const resolved = choice === "system" || !choice ? (media.matches ? "dark" : "light") : choice;
            document.documentElement.dataset.theme = resolved;
            return resolved;
        },

        play: function (n, disabled) {
            return [!disabled, disabled ? "❚❚ Pause" : "▶ Play"];
        },

        pages: function (tab) {
            for (const id in DRAWN) delete DRAWN[id];  // plots on the newly shown page get redrawn whole
            // Plots that were hidden need to measure their container again once shown.
            setTimeout(() => window.dispatchEvent(new Event("resize")), 30);
            return ["pulse", "evolution", "coils", "file"].map(p => (p === tab ? {} : {display: "none"}));
        },
    },
});
