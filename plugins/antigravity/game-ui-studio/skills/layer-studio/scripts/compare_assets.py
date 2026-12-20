"""Side-by-side reference-vs-asset comparison sheet.
Usage: python compare_assets.py pairs.json out.png [--height 120] [--bg light|dark|checker] [--font path]
pairs.json: [{"name": "...", "ref": "path.png", "new": "path.png"}, ...]
--font optional; auto-detects a usable CJK/Latin font per platform when omitted.
"""
import argparse
import json
import os
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

FONT_CANDIDATES = [
    "C:/Windows/Fonts/msyh.ttc",
    "C:/Windows/Fonts/arial.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/System/Library/Fonts/PingFang.ttc",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
]


def pick_font(explicit):
    if explicit:
        return explicit
    for cand in FONT_CANDIDATES:
        if os.path.exists(cand):
            return cand
    raise SystemExit("No usable font found; pass --font <path>")


def resolve_asset(raw_path, pairs_dir):
    p = Path(raw_path)
    if p.is_absolute():
        return p
    rel = (pairs_dir / p).resolve()
    if rel.exists():
        return rel
    return p.resolve()


def make_backdrop(size, bg_mode):
    w, h = size
    if bg_mode == "dark":
        return Image.new("RGBA", size, (24, 26, 30, 255))
    if bg_mode == "checker":
        tile = 10
        bg = Image.new("RGBA", size, (220, 220, 220, 255))
        draw = ImageDraw.Draw(bg)
        for y in range(0, h, tile):
            for x in range(0, w, tile):
                if ((x // tile) + (y // tile)) % 2:
                    draw.rectangle((x, y, min(w, x + tile) - 1, min(h, y + tile) - 1), fill=(175, 175, 175, 255))
        return bg
    return Image.new("RGBA", size, (255, 255, 255, 255))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("pairs")
    ap.add_argument("out")
    ap.add_argument("--height", type=int, default=120)
    ap.add_argument("--bg", choices=("light", "dark", "checker"), default="light",
                    help="Backdrop behind transparent assets (default: light)")
    ap.add_argument("--font", default=None)
    a = ap.parse_args()

    pairs_path = Path(a.pairs).resolve()
    pairs = json.loads(pairs_path.read_text(encoding="utf-8-sig"))
    if not isinstance(pairs, list) or not pairs:
        raise ValueError("pairs.json must be a non-empty array")

    font = ImageFont.truetype(pick_font(a.font), 22)
    rows = []
    label_w = 120
    ref_w = 240
    new_w = 240
    for p in pairs:
        name = str(p["name"])
        lb = font.getbbox(name)
        label_w = max(label_w, (lb[2] - lb[0]) + 30)
        scaled = {}
        for key in ("ref", "new"):
            with Image.open(resolve_asset(p[key], pairs_path.parent)) as opened:
                img = opened.convert("RGBA")
            s = a.height / img.height
            img = img.resize((max(1, round(img.width * s)), a.height), Image.Resampling.LANCZOS)
            scaled[key] = img
        ref_w = max(ref_w, scaled["ref"].width)
        new_w = max(new_w, scaled["new"].width)
        rows.append((name, scaled["ref"], scaled["new"]))

    pad_x = 20
    gap = 40
    x_ref = pad_x + label_w
    x_new = x_ref + ref_w + gap
    canvas_w = x_new + new_w + pad_x
    row_h = a.height + 30
    header_h = 44
    canvas_bg = (36, 39, 44) if a.bg == "dark" else (245, 245, 245)
    text_color = (230, 232, 236) if a.bg == "dark" else (60, 60, 60)

    canvas = Image.new("RGB", (canvas_w, row_h * len(rows) + header_h), canvas_bg)
    dr = ImageDraw.Draw(canvas)
    dr.text((x_ref, 10), "参考图裁切", font=font, fill=text_color)
    dr.text((x_new, 10), "生成/提取素材", font=font, fill=text_color)

    for i, (name, ref_im, new_im) in enumerate(rows):
        y = header_h + i * row_h
        dr.text((pad_x, y + a.height // 2 - 10), name, font=font, fill=text_color)
        for im, x in ((ref_im, x_ref), (new_im, x_new)):
            bg = make_backdrop(im.size, a.bg)
            bg.alpha_composite(im)
            canvas.paste(bg.convert("RGB"), (x, y + 10))

    out_path = Path(a.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path)
    print(json.dumps({
        "out": str(out_path.resolve()),
        "rows": len(rows),
        "canvas": list(canvas.size),
        "bg": a.bg,
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
