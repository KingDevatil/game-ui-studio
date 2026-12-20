"""Split a true-alpha multi-element sheet into controls via connected components, then split_assets.
Usage: python sheet_split.py sheet.png name1,name2,... out_dir [--minpx 200] [--pad 4] [--slots slots.json]
Names may be Chinese; auto-generated region IDs are ASCII s0, s1, ... in reading order (top-to-bottom rows, left-to-right).
When passing --slots, slot IDs must match those auto-generated IDs (s0, s1, ...).
--minpx is measured on the 1/2-scale alpha mask (approximately 1/4 of full-resolution area).
Alpha stats match pack_layers.py: transparent_fraction (<255), fully_transparent_fraction (==0), semi_transparent_fraction (1..254).
"""
import argparse
import json
import os
import sys
import tempfile
from collections import deque
from pathlib import Path
from PIL import Image

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from split_assets import split


def order_components(comps):
    n = len(comps)
    if n <= 1:
        return list(comps)
    parent = list(range(n))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    for i in range(n):
        _, ay0, _, ay1 = comps[i]
        ha = ay1 - ay0
        for j in range(i + 1, n):
            _, by0, _, by1 = comps[j]
            hb = by1 - by0
            overlap = min(ay1, by1) - max(ay0, by0)
            if overlap > 0.15 * min(ha, hb):
                union(i, j)

    groups = {}
    for i in range(n):
        groups.setdefault(find(i), []).append(comps[i])

    rows = []
    for row in groups.values():
        for i in range(len(row)):
            for j in range(i + 1, len(row)):
                if min(row[i][3], row[j][3]) <= max(row[i][1], row[j][1]):
                    raise SystemExit(
                        "Ambiguous row layout (staggered or tall spanning elements); "
                        "write explicit regions.json and run split_assets.py instead"
                    )
        row.sort(key=lambda c: (c[0], c[1]))
        for i in range(len(row) - 1):
            a, b = row[i], row[i + 1]
            h_overlap = min(a[2], b[2]) - max(a[0], b[0])
            if h_overlap > 0.5 * min(a[2] - a[0], b[2] - b[0]):
                raise SystemExit(
                    "Ambiguous horizontal order inside a row; "
                    "write explicit regions.json and run split_assets.py instead"
                )
        rows.append(row)

    rows.sort(key=lambda r: min(c[1] for c in r))
    return [c for row in rows for c in row]


def pad_boxes(comps, width, height, pad):
    padded = []
    for i, (x0, y0, x1, y1) in enumerate(comps):
        left = max(0, x0 - pad)
        top = max(0, y0 - pad)
        right = min(width, x1 + pad)
        bottom = min(height, y1 + pad)
        for j, (ox0, oy0, ox1, oy1) in enumerate(comps):
            if i == j:
                continue
            otop, obot = max(0, oy0 - pad), min(height, oy1 + pad)
            oleft, oright = max(0, ox0 - pad), min(width, ox1 + pad)
            if min(bottom, obot) > max(top, otop):
                if x1 <= ox0:
                    right = min(right, x1 + (ox0 - x1) // 2)
                elif ox1 <= x0:
                    left = max(left, x0 - (x0 - ox1) // 2)
            if min(right, oright) > max(left, oleft):
                if y1 <= oy0:
                    bottom = min(bottom, y1 + (oy0 - y1) // 2)
                elif oy1 <= y0:
                    top = max(top, y0 - (y0 - oy1) // 2)
        padded.append([left, top, right, bottom])
    return padded


def components(alpha, minpx):
    W, H = alpha.size
    sw, sh = max(1, W // 2), max(1, H // 2)
    small = alpha.resize((sw, sh), Image.Resampling.BOX).point(lambda v: 255 if v > 8 else 0)
    mask = small.load()
    seen = bytearray(sw * sh)
    comps = []
    for y in range(sh):
        for x in range(sw):
            i = y * sw + x
            if mask[x, y] and not seen[i]:
                q = deque([i])
                seen[i] = 1
                x0 = x1 = x
                y0 = y1 = y
                n = 0
                while q:
                    j = q.popleft()
                    cx, cy = j % sw, j // sw
                    n += 1
                    x0 = min(x0, cx)
                    x1 = max(x1, cx)
                    y0 = min(y0, cy)
                    y1 = max(y1, cy)
                    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                        nx, ny = cx + dx, cy + dy
                        if 0 <= nx < sw and 0 <= ny < sh:
                            nj = ny * sw + nx
                            if mask[nx, ny] and not seen[nj]:
                                seen[nj] = 1
                                q.append(nj)
                if n > minpx:
                    rx0 = (x0 * W) // sw
                    ry0 = (y0 * H) // sh
                    rx1 = min(W, ((x1 + 1) * W + sw - 1) // sw)
                    ry1 = min(H, ((y1 + 1) * H + sh - 1) // sh)
                    comps.append((rx0, ry0, rx1, ry1))
    return order_components(comps)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("source")
    ap.add_argument("names", help="Comma-separated layer names in reading order (mapped to IDs s0, s1, ...)")
    ap.add_argument("out")
    ap.add_argument("--minpx", type=int, default=200, help="Min component pixels on 1/2-scale mask (default: 200)")
    ap.add_argument("--pad", type=int, default=4, help="Max soft-edge margin around each component (default: 4)")
    ap.add_argument("--slots", default=None, help="Optional slots.json (must use auto-generated IDs s0, s1, ...)")
    a = ap.parse_args()

    out_path = Path(a.out)
    if out_path.exists() and (not out_path.is_dir() or any(out_path.iterdir())):
        raise ValueError("Use new or empty output directory")
    reg = Path(a.out + ".regions.json")
    if reg.exists():
        raise ValueError(f"Regions file already exists: {reg}")

    names = [nm.strip() for nm in a.names.split(",")]
    ids = [f"s{i}" for i in range(len(names))]
    with Image.open(a.source) as opened:
        im = opened.convert("RGBA")
    W, H = im.size
    alpha = im.getchannel("A")
    hist = alpha.histogram()
    tot = W * H
    comps = components(alpha, a.minpx)
    if len(comps) != len(names):
        raise SystemExit("component count %d != names %d; adjust --minpx or names" % (len(comps), len(names)))

    boxes = pad_boxes(comps, W, H, max(0, a.pad))
    regions = [dict(id=sid, name=nm, box=box) for box, nm, sid in zip(boxes, names, ids)]
    regions_json = json.dumps({"regions": regions}, ensure_ascii=False, indent=2)

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_reg = Path(tmpdir) / "regions.json"
        tmp_reg.write_text(regions_json, encoding="utf-8")
        res = split(a.source, str(tmp_reg), a.out, a.slots)

    reg.parent.mkdir(parents=True, exist_ok=True)
    with reg.open("x", encoding="utf-8") as fh:
        fh.write(regions_json)

    sizes = {}
    for nm, sid in zip(names, ids):
        with Image.open(out_path / "trim" / f"{sid}.png") as trimmed:
            sizes[nm] = list(trimmed.size)
    print(json.dumps({
        "source_canvas": [W, H],
        "ids": dict(zip(ids, names)),
        "transparent_fraction": round(sum(hist[:255]) / tot, 4),
        "fully_transparent_fraction": round(hist[0] / tot, 4),
        "semi_transparent_fraction": round(sum(hist[1:255]) / tot, 4),
        "trim_sizes": sizes,
        **res,
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
