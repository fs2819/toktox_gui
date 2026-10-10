from pathlib import Path

import pytest

SUPER = Path(__file__).resolve().parents[1] / "v3a_baseline_super.nc"  # the main sample (391 slices)
DRIVE = Path("~/fsheehan_drive/02_areas/Columbia/02_Columbia_areas/TokaMaker_TORAX/tmtx_to_imas").expanduser()
# The three example files: the newest schema (2-D maps, wall, coil geometry) and two older ones.
TRIAL_30 = DRIVE / "trial_30_remake_nc_output.nc"
ARC_V4C = Path("~/github/Scenarios-Control/ARC/ARC_TMTX/arc_v4c_from_toktox_975s_2026-08-18_134337/"
               "arc_v4c_from_toktox_975s.nc").expanduser()
V3A = DRIVE / "v3a_open_rampup_50s.nc"
ALL_FILES = [SUPER, TRIAL_30, ARC_V4C, V3A]


@pytest.fixture(params=ALL_FILES, ids=lambda p: p.stem)
def any_file(request):
    if not request.param.exists():
        pytest.skip(f"{request.param} not found")
    return request.param
