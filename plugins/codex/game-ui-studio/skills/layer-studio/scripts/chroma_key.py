"""Deterministic chroma-key matte for solid-color fallback extraction.

Keys out a flat pure-color background (auto-detected from border pixels or
given via --color) into real RGBA alpha, with a soft tolerance ramp and
optional edge despill. No model, no network. Requires existing Pillow.

Alpha statistics match pack_layers.py:
- transparent_fraction: pixels with alpha < 255 (fully + semi transparent)
- fully_transparent_fraction: pixels with alpha == 0
- semi_transparent_fraction: pixels with 0 < alpha < 255
"""
import argparse
import json
from collections import Counter
from pathlib import Path

from PIL import Image, ImageChops


def detect_key(image):
    w, h = image.size
    rgb = image.convert("RGB")
    border = (
        [rgb.getpixel((x, 0)) for x in range(w)]
        + [rgb.getpixel((x, h - 1)) for x in range(w)]
        + [rgb.getpixel((0, y)) for y in range(h)]
        + [rgb.getpixel((w - 1, y)) for y in range(h)]
    )
    color, count = Counter(border).most_common(1)[0]
    if count / len(border) < 0.6:
        raise ValueError("Border is not a dominant flat color; specify --color explicitly")
    if max(color) - min(color) < 80:
        raise ValueError(f"Detected border color {color} is not saturated enough for keying; specify --color")
    return color


def despill(rgb, key, alpha):
    r, g, b = rgb.split()
    channels = [r, g, b]
    dominant = key.index(max(key))
    others = ImageChops.lighter(channels[(dominant + 1) % 3], channels[(dominant + 2) % 3])
    clamped = ImageChops.darker(channels[dominant], others)
    edge_mask = alpha.point(lambda a: 255 if a < 255 else 0)
    channels[dominant] = Image.composite(clamped, channels[dominant], edge_mask)
    return Image.merge("RGB", channels)


def key_out(source, out, color=None, tol=40, soft=90, no_despill=False):
    if not 0 <= tol < soft <= 255:
        raise ValueError("Require 0 <= tol < soft <= 255")
    with Image.open(source) as opened:
        image = opened.convert("RGBA")
    rgb = image.convert("RGB")
    if color:
        hexval = color.lstrip("#")
        if len(hexval) != 6:
            raise ValueError("Invalid key color; use #RRGGBB")
        key = tuple(int(hexval[i:i + 2], 16) for i in (0, 2, 4))
    else:
        key = detect_key(image)
    solid = Image.new("RGB", image.size, key)
    dr, dg, db = ImageChops.difference(rgb, solid).split()
    dist = ImageChops.lighter(ImageChops.lighter(dr, dg), db)
    alpha = dist.point(lambda d: 0 if d <= tol else 255 if d >= soft else round(255 * (d - tol) / (soft - tol)))
    if not no_despill:
        rgb = despill(rgb, key, alpha)
    result = rgb.convert("RGBA")
    result.putalpha(alpha)
    low, high = alpha.getextrema()
    if low == 255:
        raise ValueError("No background matched the key color; wrong --color or not a flat background")
    if high == 0:
        raise ValueError("Everything matched the key color; subject contains the key color")
    hist = alpha.histogram()
    total = image.size[0] * image.size[1]
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    result.save(out)
    fully_transparent = hist[0] / total
    semi = sum(hist[1:255]) / total
    transparent = sum(hist[:255]) / total
    return {
        "output": str(out.resolve()),
        "canvas": list(image.size),
        "key_color": "#%02x%02x%02x" % key,
        "alpha_min": low,
        "alpha_max": high,
        "transparent_fraction": transparent,
        "fully_transparent_fraction": fully_transparent,
        "semi_transparent_fraction": semi,
        "warning": "Subject colors close to key color; matte unreliable" if semi > 0.15 else None,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source")
    parser.add_argument("--out", required=True)
    parser.add_argument("--color", help='Key color like "#00FF00"; auto-detected from borders when omitted')
    parser.add_argument("--tol", type=int, default=40, help="Distance fully transparent (default 40)")
    parser.add_argument("--soft", type=int, default=90, help="Distance fully opaque (default 90)")
    parser.add_argument("--no-despill", action="store_true")
    args = parser.parse_args()
    print(json.dumps(key_out(args.source, args.out, args.color, args.tol, args.soft, args.no_despill), ensure_ascii=False))
