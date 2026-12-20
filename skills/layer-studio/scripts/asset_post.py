"""Deterministic post-processing for chroma-key extraction: key -> threshold -> recolor -> trim -> resize.
Usage: python asset_post.py source.png out_trim.png [--resize W H] [--tol 60] [--soft 90] [--thresh 140] [--recolor R G B] [--key HEX]
--resize is the TARGET TRIM (visible content) size, applied after tight crop.
Reports final output PNG alpha metrics (aligned with pack_layers.py) plus pre-threshold and post-threshold canvas metrics.
"""
import argparse
import json
import os
import sys
import tempfile
from pathlib import Path
from PIL import Image

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from chroma_key import key_out


def alpha_stats(image):
    alpha = image.getchannel("A")
    hist = alpha.histogram()
    low, high = alpha.getextrema()
    total = image.size[0] * image.size[1]
    return {
        "alpha_min": low,
        "alpha_max": high,
        "transparent_fraction": round(sum(hist[:255]) / total, 4),
        "fully_transparent_fraction": round(hist[0] / total, 4),
        "semi_transparent_fraction": round(sum(hist[1:255]) / total, 4),
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("source")
    ap.add_argument("out")
    ap.add_argument("--resize", nargs=2, type=int, default=None)
    ap.add_argument("--tol", type=int, default=60)
    ap.add_argument("--soft", type=int, default=90)
    ap.add_argument("--thresh", type=int, default=140)
    ap.add_argument("--recolor", nargs=3, type=int, default=None)
    ap.add_argument("--key", default=None)
    a = ap.parse_args()

    out_path = Path(a.out)
    hexc = a.key
    if not hexc:
        with Image.open(a.source) as opened:
            c = opened.convert("RGB").getpixel((3, 3))
        hexc = "#%02X%02X%02X" % c

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir) / "keyed.png"
        rep = key_out(a.source, tmp, hexc, a.tol, a.soft, False)
        with Image.open(tmp) as opened:
            k = opened.convert("RGBA")

    if a.thresh > 0:
        k.putalpha(k.getchannel("A").point(lambda v: 0 if v < a.thresh else v))
    if a.recolor:
        px = k.load()
        rr, gg, bb = a.recolor
        hv = hexc.lstrip("#")
        kr, kg, kb = (int(hv[i:i + 2], 16) for i in (0, 2, 4))
        green_key = kg > kr and kg > kb
        for y in range(k.height):
            for x in range(k.width):
                r, g, b, al = px[x, y]
                if al <= 0:
                    continue
                hit = (g > r + 30 and g > b + 30) if green_key else (b > g + 30 and r > g + 30)
                if hit:
                    px[x, y] = (rr, gg, bb, al)
    post_thresh_stats = alpha_stats(k)
    bbox = k.getchannel("A").point(lambda v: 255 if v > 8 else 0).getbbox()
    if bbox is None:
        raise ValueError("No visible foreground pixels left after keying/thresholding; adjust --tol, --soft, --thresh or --key")
    t = k.crop(bbox)
    if a.resize:
        t = t.resize(tuple(a.resize), Image.Resampling.LANCZOS)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    t.save(out_path)

    final_stats = alpha_stats(t)
    payload = {
        "out": str(out_path.resolve()),
        "key": hexc,
        "trim_size": list(t.size),
        **final_stats,
        "post_threshold_canvas": post_thresh_stats,
        "pre_threshold": {
            "transparent_fraction": round(rep["transparent_fraction"], 4),
            "fully_transparent_fraction": round(rep["fully_transparent_fraction"], 4),
            "semi_transparent_fraction": round(rep["semi_transparent_fraction"], 4),
        },
    }
    print(json.dumps(payload, ensure_ascii=False))


if __name__ == "__main__":
    main()
