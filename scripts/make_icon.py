"""Draw the app icon, the TokaMaker doughnut inside the TORAX torus on black, into
toktox_gui/assets/icon.png and favicon.ico, and the same logo on a transparent background into
logo.png (512 px) and logo_128.png (a Slack emoji).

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

# Layers: the torus, then the doughnut minus what the near side of the torus covers, so the
# doughnut sits inside the ring. The near side covers it completely, out to the faintest
# visible glow.
near = Image.new("RGB", (SIZE, SIZE), BACKGROUND)
near.paste(torus, torus_xy)
in_torus = np.asarray(near).max(axis=2) >= 16  # any visible glow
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
near_side = y > hole[1] - 0.6 * b
cover = Image.fromarray((in_torus & near_side & ~in_hole).astype(np.uint8) * 255).filter(ImageFilter.GaussianBlur(1.5))

# Built on a transparent layer, so the same drawing serves the icon and the logo. The glow is
# light on black, so its opacity is its brightest channel and its colour that divided out:
# laid over black it is the TORAX glow again.
rgb = np.asarray(near, dtype=float)
opacity = rgb.max(axis=2)
opacity[opacity < 16] = 0  # noise in the TORAX logo's grey, invisible on black but not on white
colour = np.where(opacity[..., None] > 0, rgb / np.maximum(opacity, 1)[..., None] * 255, 0)
torus_layer = Image.fromarray(np.dstack([colour, opacity]).astype(np.uint8), "RGBA")
donut_layer = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
donut_layer.paste(donut, donut_xy, donut)
# Where the near side covers the doughnut, erase the doughnut so the torus shows there as it does
# everywhere else, on any background
donut_rgba = np.asarray(donut_layer).copy()
donut_rgba[..., 3] = (donut_rgba[..., 3] * (1 - np.asarray(cover) / 255)).astype(np.uint8)
layer = Image.alpha_composite(torus_layer, Image.fromarray(donut_rgba, "RGBA"))

# Centre and size by the visible drawing, not its faint outer glow
alpha = np.asarray(layer)[..., 3]
ys, xs = np.nonzero(alpha > 30)
centre = ((xs.min() + xs.max()) / 2, (ys.min() + ys.max()) / 2)
extent = max(xs.max() - xs.min(), ys.max() - ys.min())

# Icon: macOS grid, an 824/1024 rounded square, with the drawing across 88% of it
inner = SIZE - 400
f = 0.88 * inner / extent
scaled = layer.resize((round(SIZE * f), round(SIZE * f)), Image.LANCZOS)
img = Image.new("RGBA", (SIZE, SIZE), BACKGROUND + (255,))
img.paste(scaled, (round(SIZE / 2 - centre[0] * f), round(SIZE / 2 - centre[1] * f)), scaled)
mask = Image.new("L", (SIZE, SIZE), 0)
ImageDraw.Draw(mask).rounded_rectangle([200, 200, SIZE - 200, SIZE - 200], radius=370, fill=255)
icon = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
icon.paste(img.convert("RGB"), (0, 0), mask)
icon = icon.resize((SIZE // 2, SIZE // 2), Image.LANCZOS)
icon.save(ASSETS / "icon.png")
icon.crop((100, 100, 924, 924)).save(ASSETS / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])

# Logo: a square around the drawing's centre, the drawing across 96% of it
half = extent / 0.96 / 2
logo = layer.crop((round(centre[0] - half), round(centre[1] - half), round(centre[0] + half), round(centre[1] + half)))
logo.resize((512, 512), Image.LANCZOS).save(ASSETS / "logo.png")
logo.resize((128, 128), Image.LANCZOS).save(ASSETS / "logo_128.png")  # Slack's emoji size
print("wrote icon.png, favicon.ico, logo.png and logo_128.png in", ASSETS)
