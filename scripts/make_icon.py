"""Draw the app icon, the TokaMaker doughnut inside the TORAX torus on black, into
toktox_gui/assets/icon.png and favicon.ico.

The torus is cut from the TORAX logo (torax/docs/images/torax_logo_cropped.png) and moved from its
grey background onto black; the doughnut is cut from OFT's logos/tokamaker_logo.png. The outputs
are committed, so only rerun this to change the icon:  uv run python scripts/make_icon.py
"""
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

TORAX_LOGO = Path("~/github/torax/docs/images/torax_logo_cropped.png").expanduser()
TOKAMAKER_LOGO = Path("~/github/OpenFUSIONToolkit/logos/tokamaker_logo.png").expanduser()
ASSETS = Path(__file__).resolve().parents[1] / "toktox_gui/assets"
SIZE = 2048  # drawn at twice the final size, then downsampled for smooth edges
BACKGROUND = (0, 0, 0)
TORAX_GREY = np.array([55.0, 61.0, 63.0])  # the TORAX logo's background

# Torus: the glow sits on grey, so map grey -> black and white -> white, keeping the hue.
logo = np.asarray(Image.open(TORAX_LOGO).convert("RGB"), dtype=float)[:236]  # above the lettering
glow = np.clip((logo - TORAX_GREY) / (255.0 - TORAX_GREY) * 255.0, 0, 255).astype(np.uint8)
torus = Image.fromarray(glow)
scale = 0.84 * SIZE / torus.width
torus = torus.resize((round(torus.width * scale), round(torus.height * scale)), Image.LANCZOS)
torus_xy = ((SIZE - torus.width) // 2, (SIZE - torus.height) // 2 + 40)
hole = (torus_xy[0] + round(183 * scale), torus_xy[1] + round(122 * scale))  # centre of the torus hole

# Doughnut: the TokaMaker logo above its lettering, centred a little above the torus hole
donut = np.asarray(Image.open(TOKAMAKER_LOGO).convert("RGBA").crop((20, 15, 335, 242))).copy()
donut[donut[..., 3] < 255, :3] = 0  # its anti-aliased edges are white; make them outline black
donut = Image.fromarray(donut)
d_scale = 760 / donut.width
donut = donut.resize((round(donut.width * d_scale), round(donut.height * d_scale)), Image.LANCZOS)
donut_xy = (hole[0] - donut.width // 2, hole[1] - donut.height // 2 - 50)

# Layers: torus, doughnut, then the near side of the torus again on top, so the doughnut sits
# inside the ring. The near side is opaque wherever the glow is bright (all of the white rim)
# and fades out only in the dim outer glow.
img = Image.new("RGB", (SIZE, SIZE), BACKGROUND)
img.paste(torus, torus_xy)
img.paste(donut, donut_xy, donut)
near = Image.new("RGB", (SIZE, SIZE), BACKGROUND)
near.paste(torus, torus_xy)
glow_alpha = np.clip((np.asarray(near.convert("L"), dtype=float) - 15) * 6, 0, 255)
# Not the hole itself: the inner wall seen through it is behind the doughnut. The hole is the
# region around its centre inside the white rim.
hole_region = Image.fromarray(((np.asarray(near.convert("L")) > 170) * 255).astype(np.uint8)).copy()  # writable
ImageDraw.floodfill(hole_region, hole, 128)
in_hole = np.asarray(hole_region) == 128
# Near side: the ring below the upper part of the hole, so its left and right sides block the
# doughnut too, and only the far arc of the ring is behind it
rows = np.flatnonzero(in_hole.any(axis=1))
b = (rows[-1] - rows[0]) / 2  # the hole's half-height
y = np.arange(SIZE)[:, None]
near_side = np.clip((y - (hole[1] - 0.6 * b)) / 30 + 0.5, 0, 1)
mask = Image.fromarray((glow_alpha * near_side * ~in_hole).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.5))
img.paste(near, (0, 0), mask)

# macOS icon grid: an 824/1024 rounded square
mask = Image.new("L", (SIZE, SIZE), 0)
ImageDraw.Draw(mask).rounded_rectangle([200, 200, SIZE - 200, SIZE - 200], radius=370, fill=255)
icon = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
icon.paste(img, (0, 0), mask)
icon = icon.resize((SIZE // 2, SIZE // 2), Image.LANCZOS)
icon.save(ASSETS / "icon.png")
icon.crop((100, 100, 924, 924)).save(ASSETS / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print("wrote", ASSETS / "icon.png", "and favicon.ico")
