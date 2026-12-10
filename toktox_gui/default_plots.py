"""What the Pulse tab plots by default. Edit this file to change what every new view starts with;
the plot editor in the app ("✎ plots") changes it per browser, and "↺ defaults" comes back here.

Each plot is {"left": [channels], "right": [channels]}, drawn as one row, with "right" on a second
y axis. A channel is one series, "key|series name": the key from reader.TRACE_TABLE /
PROFILE_TABLE (or "coil:<name>", or "raw:<ids>:<DD path>" for any other variable in the file) and
the series' name as the legend shows it. Channels a file lacks are skipped, and a plot left with
nothing is not drawn.
"""

TRACE_PLOTS = [
    {"left": ["Ip|TM", "Ip|TX", "Ip|TX non-inductive", "Ip|TX bootstrap"]},
    {"left": ["P|alpha", "P|aux", "P|ohmic", "P|radiated", "P|P_LH Martin"]},
    {"left": ["T|T_e core", "T|T_i core"], "right": ["ne|line avg"]},
    {"left": ["q95|TM"], "right": ["li|TM"]},
    {"left": ["Q|TX"], "right": ["H98|TX"]},
    {"left": ["psi|TM LCFS", "psi|TX LCFS"], "right": ["flux|TM"]},
]

PROFILE_PLOTS = [
    {"left": ["q|TM", "q|TX"]},
    {"left": ["T|T_e", "T|T_i"], "right": ["n|n_e"]},
    {"left": ["j|total", "j|ohmic", "j|bootstrap", "j|non-inductive"]},
    {"left": ["p|TM", "p|TX thermal"]},
]
