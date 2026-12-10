"""What the Pulse tab plots by default. Edit this file to change what every new view starts with;
the plot editor in the app changes it per user (kept in the browser) and "↺ defaults" comes back here.

Each plot is {"left": [channels], "right": [channels]}, drawn as one row, with "right" on a second
y axis. A channel is a group key from reader.TRACE_TABLE / PROFILE_TABLE, which shows every series
of the group, or "key|series name" for one series, e.g. "ne|line avg". Raw file variables are
"raw:<ids>:<DD path>". "coils:*" spreads into one plot per coil family. Channels the file lacks
are skipped, and a plot left with nothing is not drawn.

Trace groups: Ip, Vloop, q95, q0, betaN, betap, li, Q, P (Powers), ne (Densities), fGW,
T (Temperatures), H98, tauE, pax, psi (Poloidal flux), flux (Flux consumed), Wmhd, Efus,
shape (Shaping), geo (Geometry), Z (Vertical position), volume, B0, cost (Coupling cost).
Profile groups: q, T, n, j, p, dp, ffp, f, psi, rhotor, invR, invR2, shape, Rio, chi, D, eta.
"""

TRACE_PLOTS = [
    {"left": ["Ip"]},
    {"left": ["P"]},
    {"left": ["q95"], "right": ["li"]},
    {"left": ["psi"], "right": ["flux"]},
    {"left": ["coils:*"]},
]

PROFILE_PLOTS = [
    {"left": ["q"]},
    {"left": ["T"], "right": ["n"]},
    {"left": ["j"]},
    {"left": ["p"]},
]
