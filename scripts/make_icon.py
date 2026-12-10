"""Draw the app icon, the OFT sun inside the TORAX torus on black, into toktox_gui/assets/icon.png
and favicon.ico.

The torus is cut from the TORAX logo (torax/docs/images/torax_logo_cropped.png) and moved from its
grey background onto black. The sun is redrawn in the OFT logo's style and colours, since in that
logo the toolbox hides its lower half. The outputs are committed, so only rerun this to change the
icon:  uv run python scripts/make_icon.py
"""
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

TORAX_LOGO = Path("~/github/torax/docs/images/torax_logo_cropped.png").expanduser()
ASSETS = Path(__file__).resolve().parents[1] / "toktox_gui/assets"
SIZE = 2048  # drawn at twice the final size, then downsampled for smooth edges
BACKGROUND = (0, 0, 0)
TORAX_GREY = np.array([55.0, 61.0, 63.0])  # the TORAX logo's background
# OFT logo colours, sampled from oft_logo-notxt.png
SUN, SUN_SHADE, RAYS, OUTLINE = (251, 201, 93), (238, 186, 74), (242, 162, 61), (0, 0, 0)

# Torus: the glow sits on grey, so map grey -> black and white -> white, keeping the hue.
logo = np.asarray(Image.open(TORAX_LOGO).convert("RGB"), dtype=float)[:236]  # above the lettering
glow = np.clip((logo - TORAX_GREY) / (255.0 - TORAX_GREY) * 255.0, 0, 255).astype(np.uint8)
torus = Image.fromarray(glow)
scale = 0.84 * SIZE / torus.width
torus = torus.resize((round(torus.width * scale), round(torus.height * scale)), Image.LANCZOS)
torus_xy = ((SIZE - torus.width) // 2, (SIZE - torus.height) // 2 + 40)
hole = (torus_xy[0] + round(183 * scale), torus_xy[1] + round(122 * scale))  # centre of the torus hole

# Sun: a scalloped ring of rays behind a disk, both outlined in black, as in the OFT logo
R_disk, R_rays, n_rays, line = 175, 250, 13, 24
cx, cy = hole[0], hole[1] - 45  # risen a little out of the hole
sun = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
draw = ImageDraw.Draw(sun)
theta = np.linspace(0, 2 * np.pi, 2000, endpoint=False)
r = R_disk + 25 + (R_rays - R_disk - 25) * np.abs(np.cos(n_rays * theta / 2)) ** 2.5
ring = list(zip(cx + r * np.sin(theta), cy - r * np.cos(theta)))
draw.polygon(ring, fill=RAYS)
draw.line(ring + ring[:1], fill=OUTLINE, width=line, joint="curve")
draw.ellipse([cx - R_disk, cy - R_disk, cx + R_disk, cy + R_disk], fill=SUN_SHADE)
# Lit side: the disk minus a circle offset to the lower left
lit = Image.new("L", (SIZE, SIZE), 0)
ImageDraw.Draw(lit).ellipse([cx - R_disk, cy - R_disk, cx + R_disk, cy + R_disk], fill=255)
ImageDraw.Draw(lit).ellipse([cx - 1.55 * R_disk, cy - 0.45 * R_disk, cx + 0.45 * R_disk, cy + 1.55 * R_disk], fill=0)
sun.paste(SUN, (0, 0), lit)
draw.ellipse([cx - R_disk, cy - R_disk, cx + R_disk, cy + R_disk], outline=OUTLINE, width=line)

# Layers: torus, sun, then the near side of the torus again over the sun's lower half, with the
# glow's brightness as its opacity, so the sun sits inside the ring.
img = Image.new("RGB", (SIZE, SIZE), BACKGROUND)
img.paste(torus, torus_xy)
img.paste(sun, (0, 0), sun)
near = Image.new("RGB", (SIZE, SIZE), BACKGROUND)
near.paste(torus, torus_xy)
alpha = near.convert("L").point(lambda v: min(255, max(0, int((v - 40) * 3))))
ramp = Image.linear_gradient("L").resize((SIZE, SIZE))  # 0 at the top, 255 at the bottom
ramp = ramp.point(lambda v: 255 if v / 255 * SIZE > hole[1] + 60 else 0).filter(ImageFilter.GaussianBlur(25))
img.paste(near, (0, 0), ImageChops.multiply(alpha, ramp))

# macOS icon grid: an 824/1024 rounded square
mask = Image.new("L", (SIZE, SIZE), 0)
ImageDraw.Draw(mask).rounded_rectangle([200, 200, SIZE - 200, SIZE - 200], radius=370, fill=255)
icon = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
icon.paste(img, (0, 0), mask)
icon = icon.resize((SIZE // 2, SIZE // 2), Image.LANCZOS)
icon.save(ASSETS / "icon.png")
icon.crop((100, 100, 924, 924)).save(ASSETS / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print("wrote", ASSETS / "icon.png", "and favicon.ico")
