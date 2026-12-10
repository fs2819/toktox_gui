from pathlib import Path

import pytest

SUPER = Path(__file__).resolve().parents[1] / "v3a_baseline_super.nc"  # the main sample (391 slices)
DRIVE = Path("~/github/toktox_imas").expanduser()
# The three example files: the newest schema (2-D maps, wall, coil geometry) and two older ones.
TRIAL_30 = DRIVE / "trial_30_remake_nc_output.nc"
ARC_V4C = Path("~/github/Scenarios-Control/ARC/ARC_TMTX/arc_v4c_from_toktox_975s_2026-08-18_134337/"
               "arc_v4c_from_toktox_975s.nc").expanduser()
V3A = DRIVE / "v3a_open_rampup_50s.nc"
# The current schema: core_profiles occurrence 1 (full TORAX resolution), tmtx group, code info.
# 10 s of v3a, 5 equilibria and 41 TORAX times (written by toktox_imas.save_toktox_imas).
FINE = Path(__file__).resolve().parents[1] / "v3a_short_fine.nc"
ALL_FILES = [SUPER, TRIAL_30, ARC_V4C, V3A, FINE]


@pytest.fixture(params=ALL_FILES, ids=lambda p: p.stem)
def any_file(request):
    if not request.param.exists():
        pytest.skip(f"{request.param} not found")
    return request.param
