"""Split non-overlapping regions from an alpha sheet and optionally place them in slots."""

import argparse
import json
import re
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw


# Start, center, and end of the available space, in half-space units.
ANCHORS = {
    "center": (1, 1),
    "top-left": (0, 0),
    "top-center": (1, 0),
    "bottom-center": (1, 2),
    "left-center": (0, 1),
    "right-center": (2, 1),
}


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def read_id(item, seen, label):
    item_id = item.get("id") if isinstance(item, dict) else None
    if not isinstance(item_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", item_id):
        raise ValueError(f"{label} ids must be filename-safe ASCII names")
    if item_id in seen:
        raise ValueError(f"{label} id is repeated: {item_id}")
    return item_id


def read_box(box, bounds, label):
    if not isinstance(box, list) or len(box) != 4 or any(type(v) is not int for v in box):
        raise ValueError(f"{label}: expected four integer coordinates")
    x0, y0, x1, y1 = box
    left, top, right, bottom = bounds
    if not (left <= x0 < x1 <= right and top <= y0 < y1 <= bottom):
        raise ValueError(f"{label}: box must fit inside {bounds}")
    return x0, y0, x1, y1


def read_slots(slots_file, source_size):
    if slots_file is None:
        return source_size, {}

    spec = read_json(slots_file)
    canvas_size = source_size
    if isinstance(spec, dict):
        canvas_size = (spec.get("width"), spec.get("height"))
        if any(type(v) is not int or v <= 0 for v in canvas_size):
            raise ValueError("Slot canvas width and height must be positive integers")
        spec = spec.get("slots")
    if not isinstance(spec, list):
        raise ValueError("Expected a slots array or a slot canvas with a slots array")

    slots = {}
    for item in spec:
        item_id = read_id(item, slots, "Slot")
        box = read_box(item.get("box"), (0, 0, *canvas_size), f"{item_id}: slot box")
        anchor = item.get("anchor", "center")
        align = item.get("align", "fit")
        if not isinstance(anchor, str) or anchor not in ANCHORS:
            raise ValueError(f"{item_id}: unknown slot anchor {anchor!r}")
        if align not in ("fit", "exact"):
            raise ValueError(f"{item_id}: slot align must be fit or exact")
        slots[item_id] = (box, anchor, align)
    return canvas_size, slots


def alpha_bbox(image, item_id):
    # Keep even faint shadows and highlights. Refine the source box or
    # exclusions if stray visible pixels expand the trim.
    bbox = image.getchannel("A").getbbox()
    if bbox is None:
        raise ValueError(f"{item_id}: no visible content after placement")
    return bbox


def place_in_slot(crop, slot, item_id):
    box, anchor, align = slot
    x0, y0, x1, y1 = box
    crop = crop.crop(alpha_bbox(crop, item_id))
    width, height = crop.size
    slot_width, slot_height = x1 - x0, y1 - y0

    resampled = False
    if align == "exact":
        if width > slot_width or height > slot_height:
            raise ValueError(f"{item_id}: visible size {crop.size} does not fit the exact slot")
    else:
        scale = min(slot_width / width, slot_height / height)
        size = (max(1, round(width * scale)), max(1, round(height * scale)))
        resampled = size != crop.size
        if resampled:
            crop = crop.resize(size, Image.Resampling.LANCZOS)
            # A faint edge can round down to zero during resampling.
            crop = crop.crop(alpha_bbox(crop, item_id))

    width, height = crop.size
    horizontal, vertical = ANCHORS[anchor]
    left = x0 + (slot_width - width) * horizontal // 2
    top = y0 + (slot_height - height) * vertical // 2
    return crop, (left, top, left + width, top + height), resampled


def split(source, regions_file, out, slots_file=None):
    with Image.open(source) as source_image:
        image = source_image.convert("RGBA")
    regions_spec = read_json(regions_file)
    if not isinstance(regions_spec, dict) or not isinstance(regions_spec.get("regions"), list):
        raise ValueError("Expected a regions array in the regions file")
    canvas_size, slots = read_slots(slots_file, image.size)
    source_bounds = (0, 0, *image.size)
    target_bounds = (0, 0, *canvas_size)
    seen = set()
    boxes = []
    prepared = []
    occupied = Image.new("L", image.size)

    for region in regions_spec["regions"]:
        item_id = read_id(region, seen, "Region")
        seen.add(item_id)
        label = region.get("name")
        if not isinstance(label, str):
            raise ValueError(f"{item_id}: expected a region name")
        box = read_box(region.get("box"), source_bounds, f"{item_id}: source box")
        x0, y0, x1, y1 = box
        exclusions = region.get("exclude_boxes", [])
        if not isinstance(exclusions, list):
            raise ValueError(f"{item_id}: expected an array of exclusion boxes")
        for (a, b, c, d), has_exclusions in boxes:
            if not exclusions and not has_exclusions and max(x0, a) < min(x1, c) and max(y0, b) < min(y1, d):
                raise ValueError("Regions must not overlap")
        boxes.append((box, bool(exclusions)))

        crop = image.crop(box)
        alpha = crop.getchannel("A")
        draw = ImageDraw.Draw(alpha)
        for exclusion in exclusions:
            a, b, c, d = read_box(exclusion, box, f"{item_id}: exclusion")
            draw.rectangle((a - x0, b - y0, c - x0 - 1, d - y0 - 1), fill=0)
        crop.putalpha(alpha)
        coverage = Image.new("L", image.size)
        coverage.paste(alpha.point(lambda v: 255 if v > 8 else 0), (x0, y0))
        if ImageChops.multiply(occupied, coverage).getbbox():
            raise ValueError("Regions contain overlapping visible pixels")
        occupied = ImageChops.lighter(occupied, coverage)
        low, high = alpha.getextrema()
        if low == 255 or high == 0:
            raise ValueError(f"{item_id}: no transparent margin or no visible content")

        width, height = crop.size
        border = max(
            alpha.crop(edge).getextrema()[1]
            for edge in ((0, 0, width, 1), (0, height - 1, width, height),
                         (0, 0, 1, height), (width - 1, 0, width, height))
        )
        slot = slots.get(item_id)
        placement = {}
        if slot is not None:
            if "target_box" in region:
                raise ValueError(f"{item_id}: cannot use both a slot and target_box")
            crop, target, resampled = place_in_slot(crop, slot, item_id)
            slot_box, anchor, align = slot
            placement = dict(slot_box=slot_box, anchor=anchor, align=align)
        else:
            if "target_box" in region:
                target = read_box(region["target_box"], target_bounds, f"{item_id}: target box")
            elif canvas_size != image.size:
                raise ValueError(f"{item_id}: changing the canvas requires a slot or target_box")
            else:
                target = box
            a, b, c, d = target
            resampled = target != box
            if resampled:
                crop = crop.resize((c - a, d - b), Image.Resampling.LANCZOS)

        a, b, _, _ = target
        bbox = alpha_bbox(crop, item_id)
        left, top, right, bottom = bbox
        trim_src = f"trim/{item_id}.png"
        layer = dict(id=item_id, name=label, type="image", src=f"full/{item_id}.png", x=0, y=0, require_alpha=True)
        report = dict(
            id=item_id, source_box=box, target_box=target, resampled=resampled,
            exclude_boxes=exclusions, sprite_size=crop.size, content_bbox=bbox,
            canvas_bbox=(a + left, b + top, a + right, b + bottom),
            trim_src=trim_src, trim_size=(right - left, bottom - top), border_alpha_max=border,
            warning="Check clipped content at crop boundary" if border > 8 else None,
            **placement,
        )
        prepared.append((layer, report, crop))

    if slots.keys() - seen:
        unused_ids = ", ".join(sorted(slots.keys() - seen))
        raise ValueError(f"Slot ids must match region ids. Unused slots: {unused_ids}")

    out = Path(out)
    if out.exists() and any(out.iterdir()):
        raise ValueError("Use new or empty output directory")
    (out / "sprites").mkdir(parents=True, exist_ok=True)
    (out / "trim").mkdir()
    (out / "full").mkdir()
    layers = []
    reports = []
    for layer, report, crop in prepared:
        crop.save(out / "sprites" / f"{layer['id']}.png")
        crop.crop(report["content_bbox"]).save(out / report["trim_src"])
        full = Image.new("RGBA", canvas_size)
        full.paste(crop, report["target_box"][:2])
        full.save(out / layer["src"])
        layers.append(layer)
        reports.append(report)
    width, height = canvas_size
    (out / "layers.json").write_text(
        json.dumps(dict(width=width, height=height, layers=layers), ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (out / "sprites.json").write_text(json.dumps(reports, ensure_ascii=False, indent=2), encoding="utf-8")
    return dict(count=len(layers), canvas=list(canvas_size), output=str(out.resolve()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source")
    parser.add_argument("regions")
    parser.add_argument("--out", required=True)
    parser.add_argument("--slots", help="Optional slot geometry and target canvas JSON")
    args = parser.parse_args()
    print(json.dumps(split(args.source, args.regions, args.out, args.slots), ensure_ascii=False))
