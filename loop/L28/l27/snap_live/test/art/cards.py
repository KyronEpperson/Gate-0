#!/usr/bin/env python3
"""Plain test cards for the Gate 0 image slots (test only; no scenery, no people, no places).

Every card carries: its set and slot name, its pixel size, a busy pattern, corner tags (TL TR BL BR), a
circle (it turns into an ellipse when stretched) and a green "subject box" in the centre: SUBJECT_FRAC of
the width and of the height. The audit measures how much of that box stays visible on screen.

Sets (all slots get one card per set):
  bright  1200x1600  light, high-contrast pattern (worst case for light text)
  dark    1200x1600  dark pattern (worst case for dark text)
  white   1200x1600  flat white  } measurement only: rendered white vs black gives how much of the picture
  black   1200x1600  flat black  } reaches the screen at each pixel (the dark layer's strength)
  wide    1800x600   3:1   bright pattern
  tall    600x1800   1:3   bright pattern
  small   200x200    bright pattern
  large   3000x4000  bright pattern (JPEG)
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

SLOTS = ["terminal", "ride-train", "ride-ferry", "ride-comet", "ride-liner", "ride-mist", "ride-elevator",
         "card-back", "wormhole", "arrival", "home"]
SUBJECT_FRAC = 0.30          # subject box: centred, 30% of the width x 30% of the height
SETS = {
    "bright": (1200, 1600, "bright", "png"),
    "dark": (1200, 1600, "dark", "png"),
    "white": (1200, 1600, "white", "png"),
    "black": (1200, 1600, "black", "png"),
    "wide": (1800, 600, "bright", "png"),
    "tall": (600, 1800, "bright", "png"),
    "small": (200, 200, "bright", "png"),
    "large": (3000, 4000, "bright", "jpg"),
}
GREEN = (0, 200, 60)


def _font(px):
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
              "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"):
        try:
            return ImageFont.truetype(p, max(8, int(px)))
        except OSError:
            continue
    return ImageFont.load_default()


def subject_box(w, h):
    sw, sh = w * SUBJECT_FRAC, h * SUBJECT_FRAC
    return ((w - sw) / 2, (h - sh) / 2, sw, sh)


def make(w, h, style, label):
    if style == "white":
        return Image.new("RGB", (w, h), (255, 255, 255))
    if style == "black":
        return Image.new("RGB", (w, h), (0, 0, 0))
    bright = style == "bright"
    a, b = ((255, 255, 255), (255, 240, 160)) if bright else ((16, 16, 24), (36, 36, 54))
    line, ink = ((0, 0, 0), (0, 0, 0)) if bright else ((70, 70, 88), (110, 110, 130))
    im = Image.new("RGB", (w, h), a)
    d = ImageDraw.Draw(im)
    m = min(w, h)
    s = max(8, m // 16)
    for y in range(0, h, s):
        for x in range(0, w, s):
            if (x // s + y // s) % 2:
                d.rectangle([x, y, x + s - 1, y + s - 1], fill=b)
    lw = max(1, m // 300)
    step = max(10, m // 10)
    for k in range(-h, w, step):                      # thin diagonal lines
        d.line([(k, 0), (k + h, h)], fill=line, width=lw)
    f = _font(m / 22)
    for tag, (x, y) in {"TL": (0.04, 0.03), "TR": (0.84, 0.03), "BL": (0.04, 0.93), "BR": (0.84, 0.93)}.items():
        d.text((w * x, h * y), tag, fill=ink, font=f)
    sx, sy, sw, sh = subject_box(w, h)
    t = max(2, int(m * 0.015))
    d.rectangle([sx, sy, sx + sw, sy + sh], outline=GREEN, width=t)
    d.line([(w / 2, sy), (w / 2, sy + sh)], fill=GREEN, width=max(1, t // 2))
    d.line([(sx, h / 2), (sx + sw, h / 2)], fill=GREEN, width=max(1, t // 2))
    r = min(sw, sh) * 0.35
    d.ellipse([w / 2 - r, h / 2 - r, w / 2 + r, h / 2 + r], outline=GREEN, width=t)
    d.text((sx + t * 2, sy + t * 2), "SUBJECT", fill=GREEN, font=_font(m / 28))
    d.text((w * 0.04, h * 0.12), f"TEST CARD {label}", fill=ink, font=_font(m / 26))
    d.text((w * 0.04, h * 0.12 + m / 20), f"{w}x{h}", fill=ink, font=_font(m / 30))
    return im


def generate(out_dir):
    """Write every set into out_dir/<set>/<slot>.<ext>; returns {set: {slot: (relpath, w, h)}}."""
    out_dir = Path(out_dir)
    info = {}
    for name, (w, h, style, ext) in SETS.items():
        d = out_dir / name
        d.mkdir(parents=True, exist_ok=True)
        info[name] = {}
        for slot in SLOTS:
            p = d / f"{slot}.{ext}"
            if not p.is_file():
                im = make(w, h, style, f"{name} / {slot}")
                if ext == "jpg":
                    im.save(p, quality=85)
                else:
                    im.save(p, optimize=style in ("white", "black"))
            info[name][slot] = (f"{name}/{slot}.{ext}", w, h)
    return info


if __name__ == "__main__":
    import sys
    print(generate(sys.argv[1] if len(sys.argv) > 1 else "loop/L22/www/art"))
