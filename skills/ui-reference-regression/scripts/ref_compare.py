#!/usr/bin/env python3
"""参考图对照。规格与示例见 references/measurement.md。依赖 Pillow 和 NumPy。"""
import argparse
import hashlib
import json
import math
import os
import sys
from itertools import combinations
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

def load_font(size):
    for f in [r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simhei.ttf", "/System/Library/Fonts/PingFang.ttc"]:
        if os.path.exists(f):
            try:
                return ImageFont.truetype(f, size)
            except Exception:
                pass
    return ImageFont.load_default()

def confirmed_revision(state_path, reference, background):
    """Bind a measurement to an approved page snapshot, including its inputs."""
    state_path = Path(state_path).resolve()
    root = state_path.parent
    state = json.loads(state_path.read_text(encoding="utf-8-sig"))
    if state.get("schema") != 1:
        raise ValueError("不支持的交接记录版本")
    matches = [s for s in state["screens"] if (root / s["preview"]).resolve() == Path(reference).resolve()]
    if len(matches) != 1:
        raise ValueError("请指定交接记录中唯一对应此页面和状态的预览文件")
    screen = matches[0]
    baseline = screen["baseline"]
    if baseline["status"] != "confirmed" or not baseline.get("evidence"):
        raise ValueError("此版本的视觉基准尚未确认")
    if (baseline.get("background") or "").lower() != (background or "").lower():
        raise ValueError("合成背景与确认记录不符")
    hashes = screen["sha256"]
    if screen["preview"] not in hashes or screen["manifest"] not in hashes:
        raise ValueError("缺少预览或配置摘要")
    for name, digest in hashes.items():
        path = (root / name).resolve()
        if not path.is_relative_to(root) or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError(f"基准或素材已改变，需重新核对并确认 {name}")
    manifest = root / screen["manifest"]
    layout = json.loads(manifest.read_text(encoding="utf-8-sig"))
    for layer in layout["layers"]:
        field = {"image": "src", "text": "font_path"}.get(layer["type"])
        if field and (Path(layer[field]).is_absolute() or
                      (manifest.parent / layer[field]).resolve().relative_to(root).as_posix() not in hashes):
            raise ValueError("交接记录缺少素材摘要")
    if not screen["revision"]:
        raise ValueError("交接记录缺少版本")
    return screen["revision"]


def flatten(image, background):
    """Composite both inputs on the same matte. Preserve reference coverage separately."""
    if background is not None:
        if len(background) != 7 or not background.startswith("#") or any(
                c not in "0123456789abcdefABCDEF" for c in background[1:]):
            raise ValueError("--background 需指定 #RRGGBB")
    if "A" not in image.getbands() and "transparency" not in image.info:
        return image.convert("RGB"), None
    rgba = image.convert("RGBA")
    alpha = rgba.getchannel("A")
    if alpha.getextrema()[0] == 255:
        return rgba.convert("RGB"), None
    if background is None:
        raise ValueError("透明图片需用 --background '#RRGGBB' 指定与实测一致的背景")
    base = Image.new("RGBA", rgba.size, background)
    return Image.alpha_composite(base, rgba).convert("RGB"), np.asarray(alpha) > 0


# ---------------- grid ----------------
def cmd_grid(a):
    im, _ = flatten(Image.open(a.img), a.background)
    d = ImageDraw.Draw(im)
    font = load_font(max(12, a.step // 4))
    w, h = im.size
    for x in range(0, w, a.step):
        major = x % (a.step * 2) == 0
        d.line([(x, 0), (x, h)], fill=(0, 255, 255) if major else (0, 160, 160), width=1)
        if major:
            d.text((x + 2, 2), str(x), fill=(255, 255, 0), font=font, stroke_width=2, stroke_fill=(0, 0, 0))
    for y in range(0, h, a.step):
        major = y % (a.step * 2) == 0
        d.line([(0, y), (w, y)], fill=(255, 0, 255) if major else (160, 0, 160), width=1)
        if major:
            d.text((2, y + 2), str(y), fill=(255, 255, 0), font=font, stroke_width=2, stroke_fill=(0, 0, 0))
    if a.crop:
        x, y, cw, ch = [int(v) for v in a.crop.split(",")]
        if min(x, y) < 0 or min(cw, ch) <= 0 or x+cw > w or y+ch > h:
            raise ValueError("crop 越界或为空")
        im = im.crop((x, y, x + cw, y + ch))
        if a.zoom and a.zoom != 1:
            im = im.resize((max(1, int(im.width * a.zoom)), max(1, int(im.height * a.zoom))), Image.NEAREST)
    im.save(a.out)
    print("saved", a.out, im.size)

# ---------------- color ----------------
def srgb_to_lab(rgb):
    c = np.asarray(rgb, dtype=float) / 255.0
    c = np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)
    m = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]])
    xyz = m @ c / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.array([116 * f[1] - 16, 500 * (f[0] - f[1]), 200 * (f[1] - f[2])])

def sample(arr, x, y):
    h, w = arr.shape[:2]
    x0, x1 = max(0, int(x) - 1), min(w, int(x) + 2)
    y0, y1 = max(0, int(y) - 1), min(h, int(y) + 2)
    return arr[y0:y1, x0:x1, :3].reshape(-1, 3).mean(0)

def fg_color(arr, x, y, w, h, frac=0.12):
    """框内前景色：取与框内中位色差异最大的前 frac 像素的均值（用于文字/描边色）。"""
    H, W = arr.shape[:2]
    x0, y0 = max(0, int(x)), max(0, int(y))
    x1, y1 = min(W, int(x + w)), min(H, int(y + h))
    px = arr[y0:y1, x0:x1, :3].reshape(-1, 3).astype(float)
    if len(px) == 0:
        return np.zeros(3)
    med = np.median(px, 0)
    dist = np.linalg.norm(px - med, axis=1)
    k = max(1, int(len(px) * frac))
    return px[np.argsort(dist)[-k:]].mean(0)

def hexc(rgb):
    return "#%02x%02x%02x" % tuple(int(round(v)) for v in rgb)

# ---------------- matching ----------------
def gray(arr):
    return (arr[..., 0] * 0.299 + arr[..., 1] * 0.587 + arr[..., 2] * 0.114).astype(np.float32)

def ncc_search(img_g, tpl_g, cx, cy, radius, mask=None):
    """在 img_g 中以 (cx,cy) 为模板左上角期望位置，半径 radius 内做归一化互相关（FFT + 积分图）。"""
    th, tw = tpl_g.shape
    H, W = img_g.shape
    x0, y0 = max(0, cx - radius), max(0, cy - radius)
    x1, y1 = min(W - tw, cx + radius), min(H - th, cy + radius)
    if x1 < x0 or y1 < y0:
        return None
    win = img_g[y0:y1 + th, x0:x1 + tw].astype(np.float64)
    wh, ww = win.shape
    t = tpl_g.astype(np.float64)
    if mask is not None:
        if mask.sum() < 4:
            return None
        t = np.where(mask, t - t[mask].mean(), 0.)
    else:
        t -= t.mean()
    tn = math.sqrt(float((t*t).sum()))
    if tn <= 1e-6:
        return None
    fh = 1 << (wh - 1).bit_length()
    fw = 1 << (ww - 1).bit_length()
    def fft(arr):
        return np.fft.rfft2(arr, (fh, fw), axes=(0, 1))

    def correlate(a, b):
        return np.fft.irfft2(a*b, (fh, fw), axes=(0, 1))[th-1:wh, tw-1:ww]

    spectrum = fft(win)
    num = correlate(spectrum, fft(t[::-1, ::-1]))
    if mask is None:
        def areas(values):
            s = np.pad(values, ((1, 0), (1, 0))).cumsum(0).cumsum(1)
            return s[th:, tw:] - s[:-th, tw:] - s[th:, :-tw] + s[:-th, :-tw]
        sv, sv2, count = areas(win), areas(win*win), th*tw
    else:
        # Apply the same template mask at every candidate position.
        weights = fft(mask[::-1, ::-1])
        sv, sv2, count = correlate(spectrum, weights), correlate(fft(win*win), weights), mask.sum()
    var = np.maximum(0.0, sv2 - (sv * sv) / count)
    # 纯色窗口没有可定义的相关系数。避免浮点残差被近零分母放大。
    valid = var > 1e-6 * count
    if not valid.any():
        return None
    score = np.full_like(num, -np.inf)
    np.divide(num, np.sqrt(var) * tn, out=score, where=valid)
    np.minimum(score, 1., out=score)
    # 有多个等分候选时优先原位置，避免把重复图标都吸到最左上角。
    ys, xs = np.where(score >= score.max() - 1e-8)
    i = np.argmin((xs + x0 - cx)**2 + (ys + y0 - cy)**2)
    iy, ix = ys[i], xs[i]
    return x0 + int(ix), y0 + int(iy), max(-1., float(score[iy, ix]))


def match_element(ref_arr, shot_g, box, radius, scales, score_pass=.75, coverage=None):
    x, y, w, h = box
    tpl = Image.fromarray(ref_arr[y:y+h, x:x+w])
    mask = coverage[y:y+h, x:x+w] if coverage is not None else None
    mask_image = Image.fromarray(mask) if mask is not None and not mask.all() else None
    values = gray(np.asarray(tpl))
    if mask_image is not None:
        values = values[mask]
    if min(w, h) < 4 or values.size < 4 or values.std() < 1.0:
        return None
    ds = 2 if w * h > 6000 else 1

    def candidate(tw, th, center, rad, step):
        # Nearest sampling prevents excluded colors bleeding into scaled templates.
        method = Image.NEAREST if mask_image is not None else Image.BILINEAR
        tg = gray(np.asarray(tpl.resize((tw, th), method)))
        selected = (np.asarray(mask_image.resize((tw, th), Image.NEAREST))[::step, ::step]
                    if mask_image is not None else None)
        cx = round((center[0] - tw/2) / step)
        cy = round((center[1] - th/2) / step)
        res = ncc_search(shot_g[::step, ::step], tg[::step, ::step],
                         cx, cy, math.ceil(rad / step), selected)
        if res is None:
            return None
        mx, my, score = res
        return dict(x=mx*step, y=my*step, w=tw, h=th, score=score,
                    sx=tw/w, sy=th/h, scale=math.sqrt(tw*th/(w*h)))

    expected = (x+w/2, y+h/2)
    def search(sizes, center, rad, step):
        best = None
        for tw, th in dict.fromkeys(sizes):
            m = candidate(tw, th, center, rad, step)
            if m and (not best or m["score"] > best["score"] + 1e-8):
                best = m
                if m["score"] >= 1 - 1e-9:
                    break
        return best

    sizes = [(max(2, round(w*s)), max(2, round(h*s))) for s in scales]
    best = search(sizes, expected, radius, ds)
    if ds > 1:
        if best:
            best = search([(best["w"], best["h"])], midpoint(best), min(radius, 3), 1)
        if not best or best["score"] < score_pass:
            best = search(sizes, expected, radius, 1)
    if not best:
        return None
    # 小图标也尝试非等比搜索。使用真实整数尺寸，避免报告不存在的 2% 缩放。
    # 只在仍有改善空间时搜索变形。此增益仅用于搜索，不参与验收。
    min_gain = .015
    if best["score"] + min_gain < 1:
        tw, th = best["w"], best["h"]
        sizes = []
        # 单边固定时中心会移动尺寸差的一半。粗匹配可能把单轴变化误当成等比变化，
        # 同时从参考尺寸和粗匹配尺寸生成候选，避免漏掉未缩放的另一条轴。
        for bw, bh in dict.fromkeys([(w,h), (tw,th)]):
            for k in (.04, -.04, .06, -.06, .08, -.08, .10, -.10, .15, -.15, .20, -.20):
                sizes.extend([(max(2, round(bw*(1+k))), bh), (bw, max(2, round(bh*(1+k))))])
        refine = min(radius, max(6, math.ceil(.12*max(w, h, tw, th))))
        other = search(sizes, midpoint(best), refine, 1)
        if other and other["score"] > best["score"] + min_gain:
            best = other

    # 内部字形和抗锯齿的变化可能让缩小后的模板得分更高。
    # 用框外少量原始边缘比较等尺寸假设，防止把字形变化误当成容器变形。
    if (best["w"], best["h"]) != (w, h) and best["score"] < 1 - 1e-8:
        pad = 3
        H, W = shot_g.shape
        if (x >= pad and y >= pad and x+w+pad <= W and y+h+pad <= H and
                (coverage is None or coverage[y-pad:y+h+pad, x-pad:x+w+pad].all())):
            outer = Image.fromarray(ref_arr[y-pad:y+h+pad, x-pad:x+w+pad])

            def edge_match(m):
                tw, th = m["w"]+2*pad, m["h"]+2*pad
                template = gray(np.asarray(outer.resize((tw, th), Image.BILINEAR)))
                return ncc_search(shot_g, template, m["x"]-pad, m["y"]-pad, min(3, radius))

            original = candidate(w, h, expected, radius, 1)
            if original and original["score"] >= score_pass:
                same, resized = edge_match(original), edge_match(best)
                if (same and resized and same[2] > resized[2] + min_gain
                        and abs(same[0]+pad-x) <= radius and abs(same[1]+pad-y) <= radius):
                    fixed = candidate(w, h, (same[0]+pad+w/2, same[1]+pad+h/2), 0, 1)
                    if fixed and fixed["score"] >= score_pass:
                        best = fixed
    return best


def midpoint(m):
    return m["x"] + m["w"]/2, m["y"] + m["h"]/2


DEFAULTS = dict(pos_h_pass=.01, pos_el_pass=.08, pos_h_warn=.022, pos_el_warn=.16,
                scale_pass=.06, scale_warn=.15, aspect_pass=.03, aspect_warn=.07,
                deltaE_pass=12., deltaE_warn=22., score_pass=.75, score_warn=.55, search=60)


def validate(spec, width, height):
    def check_box(box, label):
        if not isinstance(box, list) or len(box) != 4 or not all(type(v) is int for v in box):
            raise ValueError(f"{label} 应为四个整数 [x,y,w,h]")
        x, y, w, h = box
        if min(x, y) < 0 or min(w, h) < 1 or x+w > width or y+h > height:
            raise ValueError(f"{label} 越界或为空")

    if not isinstance(spec, dict) or not isinstance(spec.get("tolerance", {}), dict):
        raise ValueError("规格与 tolerance 必须为 JSON 对象")
    tol = DEFAULTS.copy()
    for key, v in spec.get("tolerance", {}).items():
        if key not in tol or type(v) not in (int, float) or not math.isfinite(v) or v < 0:
            raise ValueError(f"无效阈值 {key}，支持 {', '.join(tol)}")
        tol[key] = v
    for key in ("pos_h", "pos_el", "scale", "aspect", "deltaE"):
        if tol[key+"_pass"] > tol[key+"_warn"]:
            raise ValueError(f"{key} 的 pass 上限不能超过 warn")
    if not 0 <= tol["score_warn"] <= tol["score_pass"] <= 1 or type(tol["search"]) is not int:
        raise ValueError("检查相似度阈值或搜索半径")
    if not isinstance(spec.get("exclude_boxes", []), list):
        raise ValueError("exclude_boxes 应为数组")
    for box in spec.get("exclude_boxes", []):
        check_box(box, "exclude_boxes")
    if "content_box" in spec:
        check_box(spec["content_box"], "content_box")
    if not isinstance(spec.get("elements", []), list):
        raise ValueError("elements 应为数组")
    for el in spec.get("elements", []):
        if not isinstance(el, dict) or not isinstance(el.get("note", ""), str):
            raise ValueError("元素必须为对象，note 应为字符串")
        name = el.get("name")
        if not isinstance(name, str) or not name.strip():
            raise ValueError("每个元素必须有名称")
        check_box(el.get("box"), name)
        radius = el.get("search", tol["search"])
        if type(radius) is not int or radius < 0:
            raise ValueError(f"{name} 搜索半径无效")
        for key in ("strict_score", "ignore_score", "required"):
            if key in el and type(el[key]) is not bool:
                raise ValueError(f"{name} {key} 应为布尔值")
        if el.get("ignore_score") and el.get("strict_score"):
            raise ValueError(f"{name} 不能同时忽略并严格要求相似度")
        if not isinstance(el.get("colors", []), list):
            raise ValueError(f"{name} colors 应为数组")
        for c in el.get("colors", []):
            if not isinstance(c, dict) or ("at" in c and not isinstance(c["at"], list)):
                raise ValueError(f"{name} 取色项应为对象，at 应为数组")
            if ("box" in c) == ("at" in c) or type(c.get("strict", False)) is not bool:
                raise ValueError(f"{name} 的取色项应指定 box 或 at，strict 应为布尔值")
            if "box" in c:
                check_box(c["box"], name)
            else:
                check_box([*c.get("at", []), 1, 1], name)
    return tol


def global_fit(points, frame_size=None):
    # 仅使用可信、分散的锚点。重复中心及不合理拟合回退到平移。
    if not points:
        return 1., 0., 0., "没有可信锚点，未做全局拟合"
    ref, actual = np.asarray(points, dtype=float).transpose(1, 0, 2)
    residual = actual - ref
    scale = 1.
    note = "独立锚点不足或拟合退化，仅使用平移"
    min_span = max(16., .15*min(frame_size)) if frame_size else 16.
    if len(np.unique(ref, axis=0)) >= 3 and np.ptp(ref, axis=0).max() >= min_span:
        rc, ac = ref-ref.mean(0), actual-actual.mean(0)
        denom = (rc*rc).sum()
        estimate = float((rc*ac).sum()/denom) if denom > 1e-6 else 0.
        if .8 <= estimate <= 1.2:
            scale = estimate
            residual = actual - scale*ref
            note = ""
    tx, ty = np.median(residual, axis=0).tolist()
    return scale, tx, ty, note


def conflicts(elements, matches):
    def overlap(a, b):
        x, y, w, h = a
        u, v, s, t = b
        area = max(0, min(x+w, u+s)-max(x, u))*max(0, min(y+h, v+t)-max(y, v))
        return area / (w*h+s*t-area), area / min(w*h, s*t)
    duplicate = set()
    for i, j in combinations(range(len(matches)), 2):
        if not matches[i] or not matches[j]:
            continue
        boxes = [[matches[k][p] for p in ("x", "y", "w", "h")] for k in (i, j)]
        iou, contained = overlap(*boxes)
        ref_iou, ref_contained = overlap(elements[i]["box"], elements[j]["box"])
        # 量框松紧可能不同，但小角标移入大面板不能视为同一个实例。
        areas = [w*h for _, _, w, h in boxes]
        similar_size = min(areas) >= .5*max(areas)
        if (iou >= .8 or (similar_size and contained >= .9)) and ref_iou < .5 and ref_contained < .8:
            duplicate.update([i, j])
    return duplicate


def cmd_compare(a):
    reference, actual = Path(a.ref), Path(a.shot)
    if reference.samefile(actual):
        raise ValueError("参考图和实测图不能是同一文件，请提供独立渲染的实测图")
    # Equal bytes can also come from a deterministic independent render.
    identical = (reference.stat().st_size == actual.stat().st_size and
                 hashlib.sha256(reference.read_bytes()).digest() == hashlib.sha256(actual.read_bytes()).digest())
    evidence_warning = ("两图文件内容完全相同。须核验独立渲染证据，缺证据时最终结论为 UNVERIFIED。"
                        if identical else None)
    os.makedirs(a.out, exist_ok=True)
    ref, coverage = flatten(Image.open(a.ref), a.background)
    shot = Image.open(a.shot)
    if a.shot_crop:
        x, y, w, h = [int(v) for v in a.shot_crop.split(",")]
        if min(x, y) < 0 or min(w, h) <= 0 or x+w > shot.width or y+h > shot.height:
            raise ValueError("shot-crop 越界")
        shot = shot.crop((x, y, x + w, y + h))
    shot, _ = flatten(shot, a.background)
    RW, RH = ref.size
    if a.fit == "height":
        k = RH / shot.height
        shot_s = shot.resize((max(1, round(shot.width * k)), RH), Image.LANCZOS)
    elif a.fit == "width":
        k = RW / shot.width
        shot_s = shot.resize((RW, max(1, round(shot.height * k))), Image.LANCZOS)
    else:
        shot_s = shot.resize((RW, RH), Image.LANCZOS)
    spec = json.loads(Path(a.spec).read_text(encoding="utf-8-sig")) if a.spec else {}
    tol = validate(spec, RW, RH)
    if coverage is None:
        coverage = np.ones((RH, RW), dtype=bool)
    for x, y, w, h in spec.get("exclude_boxes", []):
        coverage[y:y+h, x:x+w] = False
    excluded = int(coverage.size - coverage.sum())
    ref_a, sh_full = np.asarray(ref), np.asarray(shot_s)
    lo, hi = map(int, a.dx_range.split(","))
    if lo > hi:
        raise ValueError("dx-range 下限大于上限")
    best_dx, best_err = 0, None
    x, y, w, h = spec.get("content_box", [0, 0, RW, RH])
    rg, sg = gray(ref_a), gray(sh_full)
    candidates = range(lo, hi+1) if a.adaptive else [0]
    if not a.adaptive and a.dx:
        raise ValueError("仅 --adaptive 模式可指定非零 dx")
    if a.dx is not None:
        candidates = [a.dx]
    total = coverage[y:y+h, x:x+w].sum()
    stride = 4 if not excluded else 1
    for dx in sorted(candidates, key=abs):
        left, right = max(x, dx), min(x+w, shot_s.width+dx)
        bottom = min(y+h, shot_s.height)
        if right <= left or bottom <= y or not total:
            continue
        window = coverage[y:bottom, left:right]
        if (window.sum() if excluded else window.size) < .6*total:
            continue
        delta = np.abs(rg[y:bottom:stride, left:right:stride] -
                       sg[y:bottom:stride, left-dx:right-dx:stride])
        err = float(delta[window].mean() if excluded else delta.mean())
        if best_err is None or err < best_err:
            best_dx, best_err = dx, err
            if err == 0:
                break
    if best_err is None and a.dx is not None:
        raise ValueError("指定 dx 后有效区域不足 60%")
    issues = []
    if best_err is None:
        issues.append("对齐区域覆盖不足")
    if shot_s.size != ref.size or best_dx:
        issues.append("画幅不同或水平对齐引入裁切，请核对原图边缘与留白")
    if a.fit == "stretch" and shot.width*RH != shot.height*RW:
        issues.append("非等比预处理，不能据此判断原画变形")
    # 生成对齐后的截图（参考图坐标系）
    aligned = Image.new("RGB", (RW, RH), (0, 0, 0))
    aligned.paste(shot_s, (best_dx, 0))
    al = np.asarray(aligned)

    Image.blend(ref, aligned, 0.5).save(os.path.join(a.out, "overlay_50.png"))
    diff = np.abs(ref_a.astype(np.int16) - al.astype(np.int16)).sum(2)
    diff[~coverage] = 0
    heat = np.clip(diff * 2, 0, 255).astype(np.uint8)
    hm = np.zeros((RH, RW, 3), np.uint8)
    hm[..., 0] = heat
    hm[..., 1] = (gray(ref_a) * 0.35).astype(np.uint8)
    hm[..., 2] = (gray(ref_a) * 0.35).astype(np.uint8)
    Image.fromarray(hm).save(os.path.join(a.out, "diff_heat.png"))
    sbs = Image.new("RGB", (RW, RH * 2 + 10), (40, 40, 40))
    sbs.paste(ref, (0, 0)); sbs.paste(aligned, (0, RH + 10))
    sbs.save(os.path.join(a.out, "side_by_side.png"))

    scales = sorted([round(1+i*.02, 3) for i in range(-10, 11)], key=lambda s: abs(s-1))
    results, font = [], load_font(16)
    annot = aligned.copy()
    d = ImageDraw.Draw(annot)
    out = Path(a.out)
    dirs = [out / name for name in ("crops", "crops_matched", "crops_normalized")]
    for folder in dirs:
        folder.mkdir(exist_ok=True)
    els = spec.get("elements", [])
    shot_g = gray(al)
    matches, reasons = [], []
    for el in els:
        x, y, w, h = el["box"]
        reason = ""
        mask = coverage[y:y+h, x:x+w]
        if not mask.any():
            m, reason = None, "参考框内无可比较像素"
        elif np.array_equal(ref_a[y:y+h, x:x+w][mask], al[y:y+h, x:x+w][mask]):
            m = dict(x=x, y=y, w=w, h=h, sx=1., sy=1., scale=1., score=1., exact=True)
        else:
            m = match_element(ref_a, shot_g, el["box"], el.get("search", tol["search"]), scales, tol["score_pass"], coverage)
            if not m or m["score"] < tol["score_warn"]:
                reason = "纹理不足或无可靠匹配，检查是否缺失、错图或动态内容"
            elif m["score"] < tol["score_pass"]:
                reason = "相似度不足，候选位置需人工确认"
        if m and (m["x"] < best_dx or m["x"]+m["w"] > shot_s.width+best_dx
                  or m["y"]+m["h"] > shot_s.height):
            reason = "候选区域含画布补边"
        matches.append(m)
        reasons.append(reason)
    valid_matches = [None if reason else m for m, reason in zip(matches, reasons)]
    for i in conflicts(els, valid_matches):
        reasons[i] = "不同控件匹配到同一区域，核实数量和遮挡"
    pts = []
    for el, m, reason in zip(els, matches, reasons):
        x, y, w, h = el["box"]
        if not reason and not el.get("ignore_score") and rg[y:y+h, x:x+w][coverage[y:y+h, x:x+w]].std() >= 1:
            pts.append(((x+w/2, y+h/2), midpoint(m)))
    g, tx, ty, note = global_fit(pts, ref.size) if a.adaptive else (1., 0., 0., "")
    if note and not np.array_equal(ref_a[coverage], al[coverage]):
        issues.append(note)
    def valid_sample(left, top, right, bottom):
        return (max(0, best_dx) <= left < right <= min(RW, best_dx+shot_s.width)
                and 0 <= top < bottom <= min(RH, shot_s.height))

    for el, m, reason in zip(els, matches, reasons):
        name, box = el["name"], el["box"]
        x, y, w, h = box
        rec = {"name": name, "ref_box": box, "note": el.get("note", "")}
        fails, warns = [], []
        lim_xp = max(4.0, min(RH * tol["pos_h_pass"], w * tol["pos_el_pass"]))
        lim_yp = max(4.0, min(RH * tol["pos_h_pass"], h * tol["pos_el_pass"]))
        lim_xw = max(10.0, min(RH * tol["pos_h_warn"], w * tol["pos_el_warn"]))
        lim_yw = max(10.0, min(RH * tol["pos_h_warn"], h * tol["pos_el_warn"]))
        rec["pos_limits"] = {"pass": [round(lim_xp, 1), round(lim_yp, 1)], "warn": [round(lim_xw, 1), round(lim_yw, 1)]}
        rec.update(match=m, unverified=[reason] if reason else [])
        if reason:
            if el.get("strict_score") and coverage[y:y+h, x:x+w].any() and (not m or m["score"] < tol["score_warn"]):
                fails.append("严格相似度检查未通过，需核对原图")
        else:
            ecx, ecy = x+w/2, y+h/2
            acx, acy = midpoint(m)
            rec["raw_dx"] = round(acx-best_dx-ecx, 1)
            rec["raw_dy"] = round(acy-ecy, 1)
            rec["dx"], rec["dy"] = round(acx - (g * ecx + tx), 1), round(acy - (g * ecy + ty), 1)
            rec["scale_delta"] = round(m["scale"] / g - 1, 3)
            rec["aspect"] = round(m["sx"] / m["sy"] - 1, 3)
            if abs(rec["dx"]) > lim_xw or abs(rec["dy"]) > lim_yw:
                fails.append(f"位置超限 dx={rec['dx']}/{lim_xw:.1f} dy={rec['dy']}/{lim_yw:.1f}")
            elif abs(rec["dx"]) > lim_xp or abs(rec["dy"]) > lim_yp:
                warns.append(f"位置微偏 dx={rec['dx']}/{lim_xp:.1f} dy={rec['dy']}/{lim_yp:.1f}")
            if abs(rec["scale_delta"]) > tol["scale_warn"]:
                fails.append(f"缩放超限 {rec['scale_delta']:+.1%}")
            elif abs(rec["scale_delta"]) > tol["scale_pass"]:
                warns.append(f"缩放微偏 {rec['scale_delta']:+.1%}")
            if abs(rec["aspect"]) > tol["aspect_warn"]:
                fails.append(f"变形超限 横/纵={m['sx']:.3f}/{m['sy']:.3f}（{rec['aspect']:+.1%}）")
            elif abs(rec["aspect"]) > tol["aspect_pass"]:
                warns.append(f"轻微变形 横/纵={m['sx']:.3f}/{m['sy']:.3f}（{rec['aspect']:+.1%}）")
            if not m.get("exact") and min(w, h) < 16:
                rec["note"] = (rec["note"] + "；小图标对像素取整敏感，请复核轮廓").strip("；")
        d.rectangle([x, y, x + w - 1, y + h - 1], outline=(255, 255, 0), width=1)
        cols = []
        mx_, my_, sx_, sy_ = (m["x"], m["y"], m["sx"], m["sy"]) if m else (x, y, 1, 1)
        # 低置信度候选不可用于换算取色点。按参考原位提供颜色证据，保留几何待核实。
        source = "reference" if reason else "matched"
        ox, oy, kx, ky = (x,y,1,1) if reason else (mx_,my_,sx_,sy_)
        def project(px, py):
            return ox+(px-x)*kx, oy+(py-y)*ky

        for c in el.get("colors", []):
            if "box" in c:
                bx, by, bw, bh = c["box"]
                if not coverage[by:by+bh, bx:bx+bw].all():
                    rec["unverified"].append("取色框包含透明或排除区域")
                    continue
                left, top = project(bx, by)
                right, bottom = project(bx+bw, by+bh)
                if (not valid_sample(left, top, right, bottom)
                        or int(left) == int(right) or int(top) == int(bottom)):
                    rec["unverified"].append("取色框为空、越界或含画布补边")
                    continue
                rc = fg_color(ref_a, bx, by, bw, bh)
                ac = fg_color(al, int(left), int(top), int(right)-int(left), int(bottom)-int(top))
            else:
                px, py = c["at"]
                if not coverage[max(0,py-1):py+2, max(0,px-1):px+2].all():
                    rec["unverified"].append("取色点邻域包含透明或排除区域")
                    continue
                ax, ay = project(px, py)
                if not (0 <= ax < RW and 0 <= ay < RH and
                        valid_sample(max(0,int(ax)-1), max(0,int(ay)-1),
                                     min(RW,int(ax)+2), min(RH,int(ay)+2))):
                    rec["unverified"].append("取色点越界或邻域含画布补边")
                    continue
                rc = sample(ref_a, px, py)
                ac = sample(al, ax, ay)
            de = float(np.linalg.norm(srgb_to_lab(rc) - srgb_to_lab(ac)))
            cols.append({"name": c.get("name", ""), "ref": hexc(rc), "actual": hexc(ac),
                         "deltaE": round(de, 1), "source": source})
            if de > tol["deltaE_warn"]:
                msg = f"色差较大 {c.get('name','')} {hexc(rc)}→{hexc(ac)} ΔE={de:.1f}（需肉眼复核是否状态错色，渐变/描边采样偏移可忽略）"
                (fails if c.get("strict") else warns).append(msg)
            elif de > tol["deltaE_pass"]:
                warns.append(f"色差略偏 {c.get('name','')} {hexc(rc)}→{hexc(ac)} ΔE={de:.1f}")
        rec["colors"] = cols
        rec["required"] = el.get("required", True)
        rec["verdict"] = ("FAIL" if fails else "UNVERIFIED" if rec["unverified"]
                          else "WARN" if warns else "PASS")
        rec.update(fails=fails, warns=warns)
        if m:
            color = {"PASS":"lime", "FAIL":"red", "WARN":"orange", "UNVERIFIED":"cyan"}[rec["verdict"]]
            d.rectangle([m["x"], m["y"], m["x"]+m["w"]-1, m["y"]+m["h"]-1], outline=color, width=2)
        d.text((x, max(0, y-18)), name, fill="yellow", font=font, stroke_width=2, stroke_fill="black")
        safe = "".join(ch if ch.isalnum() else "_" for ch in name)[:60]
        filename = f"{len(results):02d}_{safe}.png"
        rec["crop"] = filename
        # 同坐标图应覆盖两个框的并集，避免把真实位移误看成控件裁切。
        region = (min(x, mx_)-12, min(y, my_)-12,
                  max(x+w, mx_+(m["w"] if m else w))+12,
                  max(y+h, my_+(m["h"] if m else h))+12)
        fixed_ref = ref.crop(region)
        fixed = aligned.crop(region)
        left = ref.crop((x-12, y-12, x+w+12, y+h+12))
        match = aligned.crop((mx_-12, my_-12, mx_+m["w"]+12, my_+m["h"]+12)) if m else fixed
        norm = aligned.crop((round(mx_-12*sx_), round(my_-12*sy_),
                             round(mx_+(w+12)*sx_), round(my_+(h+12)*sy_))).resize(left.size, Image.LANCZOS)
        for folder, source, right in zip(dirs, (fixed_ref, left, left), (fixed, match, norm)):
            pair = Image.new("RGB", (source.width+6+right.width, max(source.height, right.height)), "#303030")
            pair.paste(source, (0, 0))
            pair.paste(right, (source.width+6, 0))
            z = max(1, min(4, 360//pair.height))
            pair.resize((pair.width*z, pair.height*z), Image.NEAREST).save(folder / filename)
        results.append(rec)
    annot.save(out / "annotated.png")
    counts = {key: sum(r["verdict"] == key for r in results)
              for key in ("PASS", "WARN", "FAIL", "UNVERIFIED")}
    pending = sum(bool(r["unverified"]) and r["required"] for r in results)
    overall = ("NO-SPEC" if not results else "FAIL" if counts["FAIL"] else
               "UNVERIFIED" if issues or pending else
               "WARN" if counts["WARN"] or counts["UNVERIFIED"] else "PASS")
    mode = "adaptive" if a.adaptive else "absolute"
    fit = dict(scale=round(g, 4), tx=round(tx, 1), ty=round(ty, 1))
    report = dict(evidence_warning=evidence_warning, revision=a.revision, ref=a.ref, shot=a.shot, mode=mode, fit=a.fit, shot_crop=a.shot_crop,
                  background=a.background, excluded_pixels=excluded, exclude_boxes=spec.get("exclude_boxes", []),
                  global_fit=fit, dx_align=best_dx, align_err=best_err, issues=issues,
                  tolerance=tol, required_pending=pending, overall=overall, counts=counts, elements=results)
    (out/"report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False),
                                   encoding="utf-8")
    lines = ["# 参考图定量初检", "",
             *([f"> **证据警告** {evidence_warning}", ""] if evidence_warning else []),
             f"- **{overall}** 全屏待核实 {len(issues)} 项，必验待核实 {pending} 项，元素统计 " + " / ".join(f"{k}={v}" for k,v in counts.items()),
             f"- 模式 {mode}，预处理 {a.fit}，参考 {ref.size}，截图裁切后 {shot.size}，对齐 dx={best_dx}",
             f"- 基准版本 {a.revision or '未关联制作包'}，参考 {a.ref}",
             f"- 合成背景 {a.background or '无'}，排除 {excluded} 个参考像素（全透明区域及规格排除框）",
             f"- 全局拟合 {fit}。原偏移为画幅换算后、补偿前的像素值。叠图只应用水平对齐。",
             "- 本报告仅含自动检测。请核对原始画面、状态、遗漏项及下列待核实项。",
             *["- 待核实："+issue for issue in issues], "",
             "|#|元素|初判|参考框|候选框|原偏移|相对偏移|相对缩放|变形|匹配|取色|说明|",
             "|---"*12+"|"]
    for i, r in enumerate(results):
        m = r["match"]
        candidate = [m[k] for k in ("x","y","w","h")] if m else "-"
        score = ("像素一致" if m.get("exact") else f"{m['score']:.3f}") if m else "-"
        colors = "、".join(f"{'原位 ' if c['source']=='reference' else ''}{c['name']} {c['ref']}→{c['actual']} ΔE={c['deltaE']}" for c in r["colors"])
        notes = "；".join(r["fails"]+r["unverified"]+r["warns"]+[r["note"]]).strip("；")
        measured = "dx" in r
        row = [i, r["name"] + ("" if r["required"] else "（可选）"), r["verdict"], r["ref_box"], candidate,
               (r["raw_dx"], r["raw_dy"]) if measured else "-",
               (r["dx"], r["dy"]) if measured else "-",
               f"{r['scale_delta']:+.1%}" if measured else "-",
               f"{r['aspect']:+.1%}" if measured else "-", score, colors or "-", notes or "-"]
        lines.append("|"+"|".join(str(v).replace("|","&#124;").replace("\n"," ") for v in row)+"|")
    lines += ["", "crops 为同坐标，crops_matched 保留匹配尺寸，crops_normalized 仅看内容。"
              "annotated 中青色代表未核实。阈值与裁切文件名见 report.json。"]
    (out/"report.md").write_text("\n".join(lines)+"\n", encoding="utf-8")
    print("\n".join(lines))
    return {"PASS":0, "WARN":0, "FAIL":2, "NO-SPEC":3, "UNVERIFIED":3}[overall]


def main():
    p = argparse.ArgumentParser()
    sp = p.add_subparsers(dest="cmd", required=True)
    g = sp.add_parser("grid"); g.add_argument("--img", required=True); g.add_argument("--out", required=True)
    g.add_argument("--step", type=int, default=50); g.add_argument("--crop"); g.add_argument("--zoom", type=float, default=1)
    c = sp.add_parser("compare"); c.add_argument("--ref", required=True); c.add_argument("--shot", required=True)
    c.add_argument("--spec"); c.add_argument("--out", required=True); c.add_argument("--shot-crop")
    c.add_argument("--fit", default="height", choices=["height", "width", "stretch"])
    c.add_argument("--dx-range", default="-80,80"); c.add_argument("--dx", type=int)
    for command in (g, c):
        command.add_argument("--project-state", help="按交接记录核对视觉基准和版本")
        command.add_argument("--background", help="透明图合成背景，例如 '#ffffff'")
    mode = c.add_mutually_exclusive_group()
    mode.add_argument("--no-global", action="store_true", help="默认模式，禁止自动平移与拟合")
    mode.add_argument("--adaptive", action="store_true", help="允许自动水平对齐、整体等比缩放与平移拟合")
    a = p.parse_args()
    try:
        reference = a.img if a.cmd == "grid" else a.ref
        a.revision = None
        # A standard unpacked package must not silently become a loose reference.
        parent = Path(reference).resolve().parent
        if not a.project_state and (parent.name == "layout" or parent.parent.name == "pages"):
            root = parent.parent.parent if parent.parent.name == "pages" else parent.parent
            adjacent = root / "project-state.json"
            if adjacent.is_file():
                a.project_state = adjacent
        if a.project_state:
            try:
                a.revision = confirmed_revision(a.project_state, reference, a.background)
            except (TypeError, KeyError, AttributeError) as exc:
                raise ValueError("交接记录格式错误") from exc
        if a.cmd == "grid":
            if a.step <= 0 or not math.isfinite(a.zoom) or a.zoom <= 0:
                p.error("step 和 zoom 必须大于零")
            return cmd_grid(a)
        return cmd_compare(a)
    except (ValueError, OSError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    sys.exit(main())
