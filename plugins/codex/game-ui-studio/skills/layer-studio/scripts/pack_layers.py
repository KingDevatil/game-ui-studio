"""Package image_gen assets. Requires existing Pillow; no inference or network."""
import argparse
import base64
import copy
import hashlib
import io
import json
import math
import os
import shutil
import xml.etree.ElementTree as ET
import uuid
import zipfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


def png(image):
    buf = io.BytesIO()
    image.save(buf, format="PNG")
    return buf.getvalue()


def composite_scaled_image(raster, image, x, y, scale):
    if scale == 1:
        raster.alpha_composite(image, (x, y))
        return
    width = max(1, round(image.width * scale))
    height = max(1, round(image.height * scale))
    left, top = max(0, -x), max(0, -y)
    right, bottom = min(width, raster.width - x), min(height, raster.height - y)
    if left >= right or top >= bottom:
        return
    # Sample only the visible part of the scaled image.
    source_box = (
        left / width * image.width, top / height * image.height,
        right / width * image.width, bottom / height * image.height,
    )
    clipped = image.resize((right - left, bottom - top), Image.Resampling.LANCZOS, box=source_box)
    raster.alpha_composite(clipped, (x + left, y + top))


def handoff_state(spec):
    screen = dict(page=spec.get("title", ""), state="", revision=None,
                  canvas=[spec["width"], spec["height"]], manifest="layout/manifest.json",
                  preview="layout/preview.png", sha256={},
                  baseline=dict(status="pending", background=None, evidence=None),
                  verification=dict(visual="UNVERIFIED", behavior="UNVERIFIED", reports=[]))
    return dict(schema=1, screens=[screen], confirmed=[], pending=[], delegated=[], simulated=[])


def write_package(out, spec):
    # Only called for a fresh build. Never copy an earlier preview from the input directory.
    state = handoff_state(spec)
    screen = state["screens"][0]
    screen["revision"] = str(uuid.uuid4())
    sources = {screen["manifest"]: out / "manifest.json", screen["preview"]: out / "composite.png"}
    sources.update({"layout/assets/" + f.name: f for f in sorted((out / "assets").iterdir())})
    package = out / "prototype.zip"
    with zipfile.ZipFile(package, "x") as archive:
        for name, src in sources.items():
            data = src.read_bytes()
            screen["sha256"][name] = hashlib.sha256(data).hexdigest()
            archive.writestr(name, data)
        archive.writestr("project-state.json", json.dumps(state, indent=2, ensure_ascii=False))
    return str(package)


def prepare(spec, asset_root, validate_only=False):
    w, h = spec["width"], spec["height"]
    if not isinstance(w, int) or not isinstance(h, int) or not (0 < w <= 16384 and 0 < h <= 16384):
        raise ValueError("Invalid canvas dimensions")
    if not spec.get("layers"):
        raise ValueError("At least one layer required")
    ids = set()
    for index, layer in enumerate(spec["layers"]):
        if layer["id"] in ids or layer["id"] == "__selection_box__":
            raise ValueError("Duplicate layer id")
        ids.add(layer["id"])
        opacity = float(layer.get("opacity", 1))
        if not 0 <= opacity <= 1:
            raise ValueError("Opacity must be 0..1")
        x, y = int(layer.get("x", 0)), int(layer.get("y", 0))
        scale = float(layer.get("scale", 1))
        if not math.isfinite(scale) or scale <= 0:
            raise ValueError("Scale must be finite and > 0")
        item = {"id": layer["id"], "name": layer["name"], "type": layer["type"]}
        if layer["type"] == "image":
            src = (asset_root / layer["src"]).resolve()
            with Image.open(src) as original:
                im = original.convert("RGBA")
            if list(im.size) != layer.get("source_size", [w, h]):
                raise ValueError(f"{src.name}: {im.size} != {(w, h)}; no silent resizing")
            if validate_only and not layer.get("require_alpha"):
                continue
            alpha = im.getchannel("A")
            hist = alpha.histogram()
            low, high = alpha.getextrema()
            pixel_count = im.width * im.height
            item.update(
                alpha_min=low,
                alpha_max=high,
                transparent_fraction=sum(hist[:255]) / pixel_count,
                fully_transparent_fraction=hist[0] / pixel_count,
                semi_transparent_fraction=sum(hist[1:255]) / pixel_count,
            )
            if layer.get("require_alpha") and (low == 255 or high == 0):
                raise ValueError(f"{layer['id']}: expected nonempty subject with transparent pixels")
            if validate_only:
                continue
            raster = Image.new("RGBA", (w, h))
            composite_scaled_image(raster, im, x, y, scale)
            asset = png(im)
            font_file = None
        elif layer["type"] in ("rect", "ellipse", "line"):
            if validate_only:
                continue
            raster = Image.new("RGBA", (w, h))
            draw = ImageDraw.Draw(raster)
            fill = layer.get("fill", "#ffffff")
            fill = None if fill == "none" else fill
            stroke = layer.get("stroke")
            stroke_width = max(1, round(int(layer.get("stroke_width", 1)) * scale))
            box = (x, y, x + layer.get("width", 0) * scale, y + layer.get("height", 0) * scale)
            if layer["type"] == "rect":
                draw.rounded_rectangle(box, radius=layer.get("radius", 0) * scale, fill=fill, outline=stroke, width=stroke_width)
            elif layer["type"] == "ellipse":
                draw.ellipse(box, fill=fill, outline=stroke, width=stroke_width)
            else:
                draw.line(box, fill=stroke or fill, width=stroke_width)
            asset = None
            font_file = None
        elif layer["type"] == "text":
            if "\n" in layer["text"]:
                raise ValueError("Use one text layer per line")
            font_file = (asset_root / layer["font_path"]).resolve()
            font = ImageFont.truetype(str(font_file), max(1, round(int(layer["font_size"]) * scale)))
            if validate_only:
                continue
            raster = Image.new("RGBA", (w, h))
            ImageDraw.Draw(raster).text((x, y), layer["text"], font=font, fill=layer.get("fill", "#111111"), anchor="ls", stroke_width=round(int(layer.get("stroke_width", 1)) * scale) if layer.get("stroke") else 0, stroke_fill=layer.get("stroke"))
            asset = None
        else:
            raise ValueError("Unsupported layer type")
        yield layer, raster, asset, font_file, item


def write_launchers(out):
    shutil.copyfile(Path(__file__).with_name("preview_server.py"), out / "preview_server.py")
    (out / "open-preview.cmd").write_text(
        '@echo off\npython -B "%~dp0preview_server.py"\nif errorlevel 1 pause\n',
        encoding="ascii",
    )
    launcher = out / "open-preview.command"
    with launcher.open("w", encoding="utf-8", newline="\n") as script:
        script.write(
            '#!/bin/sh\n'
            'set -eu\n'
            'SCRIPT_DIR="$(CDPATH= cd -- "$(dirname "$0")" >/dev/null && pwd)" || exit 1\n'
            'exec python3 -B "$SCRIPT_DIR/preview_server.py"\n'
        )
    if os.name == "posix":
        launcher.chmod(0o755)


def build(manifest_path, out, base_dir=None, prototype=False):
    manifest_path = Path(manifest_path).resolve()
    asset_root = Path(base_dir).resolve() if base_dir else manifest_path.parent
    spec = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
    if "pages" in spec:
        from shared_project import build_project
        return build_project(spec, asset_root, Path(out).resolve(), prototype)
    w, h = spec["width"], spec["height"]
    out = Path(out).resolve()
    if out.exists() and any(out.iterdir()):
        raise ValueError("Use a new or empty output directory")
    prepared, report = [], []
    for layer, raster, asset, font_file, item in prepare(spec, asset_root):
        prepared.append((layer, raster, asset, font_file))
        report.append(item)

    out.mkdir(parents=True, exist_ok=True)
    (out / "assets").mkdir(exist_ok=True)
    (out / "layers").mkdir(exist_ok=True)
    export_spec = copy.deepcopy(spec)
    combined = Image.new("RGBA", (w, h))
    svg = ET.Element("svg", {"xmlns": "http://www.w3.org/2000/svg", "width": str(w), "height": str(h), "viewBox": f"0 0 {w} {h}"})
    stackroot = ET.Element("image", {"w": str(w), "h": str(h), "name": spec.get("title", "Layered design"), "version": "0.0.3"})
    stack = ET.SubElement(stackroot, "stack")
    ora_layers = []
    fonts, images = {}, {}
    for index, (layer, raster, asset, font_file) in enumerate(prepared):
        opacity = float(layer.get("opacity", 1))
        visible = layer.get("visible", True)
        x, y = int(layer.get("x", 0)), int(layer.get("y", 0))
        scale = float(layer.get("scale", 1))
        tf = f"translate({x} {y})" if scale == 1 else f"translate({x} {y}) scale({scale})"
        group = ET.SubElement(svg, "g", {"id": layer["id"], "opacity": str(opacity), "transform": tf, "visibility": "visible" if visible else "hidden"})
        ET.SubElement(group, "title").text = layer["name"]
        if asset is not None:
            key = hashlib.sha256(asset).digest()
            if key not in images:
                images[key] = f"assets/{index:02d}.png"
                (out / images[key]).write_bytes(asset)
            asset_name = images[key]
            export_spec["layers"][index]["src"] = asset_name
            iw, ih = layer.get("source_size", (w, h))
            ET.SubElement(group, "image", {"width": str(iw), "height": str(ih), "href": "data:image/png;base64," + base64.b64encode(asset).decode()})
        elif layer["type"] == "text":
            if font_file not in fonts:
                fonts[font_file] = f"assets/font-{len(fonts):02d}{font_file.suffix}"
                shutil.copyfile(font_file, out / fonts[font_file])
            font_name = fonts[font_file]
            export_spec["layers"][index]["font_path"] = font_name
            node = ET.SubElement(group, "text", {"x": "0", "y": "0", "font-size": str(layer["font_size"]), "font-family": layer.get("font_family", "sans-serif"), "fill": layer.get("fill", "#111111"), "xml:space": "preserve"})
            node.text = layer["text"]
            if layer.get("stroke"):
                node.set("stroke",layer["stroke"])
                node.set("stroke-width",str(layer.get("stroke_width",1)*2))
                node.set("paint-order","stroke fill")
        else:
            attrs = {"fill": layer.get("fill", "#ffffff")}
            if layer.get("stroke"):
                attrs.update(stroke=layer["stroke"], **{"stroke-width": str(layer.get("stroke_width", 1))})
            if layer["type"] == "rect":
                attrs.update(x="0", y="0", width=str(layer["width"]), height=str(layer["height"]), rx=str(layer.get("radius", 0)))
            elif layer["type"] == "ellipse":
                attrs.update(cx=str(layer["width"]/2), cy=str(layer["height"]/2), rx=str(layer["width"]/2), ry=str(layer["height"]/2))
            else:
                attrs.update(x1="0", y1="0", x2=str(layer["width"]), y2=str(layer["height"]))
                attrs.setdefault("stroke", layer.get("fill", "#000000"))
                attrs.setdefault("stroke-width", str(layer.get("stroke_width", 1)))
            ET.SubElement(group, layer["type"], attrs)
        if visible:
            compositing = raster.copy()
            compositing.putalpha(compositing.getchannel("A").point(lambda value: round(value * opacity)))
            combined = Image.alpha_composite(combined, compositing)
        ora_layers.append((f"data/layer{index:03d}.png", png(raster), layer))
        (out / "layers" / f"{index:03d}.png").write_bytes(png(raster))
        report[index]["png"] = f"layers/{index:03d}.png"
    for path, data, layer in reversed(ora_layers):
        ET.SubElement(stack, "layer", {"name": layer["name"], "src": path, "x": "0", "y": "0", "opacity": str(layer.get("opacity", 1)), "visibility": "visible" if layer.get("visible", True) else "hidden", "composite-op": "svg:src-over"})
    combined.save(out / "composite.png")
    with zipfile.ZipFile(out / "design.ora", "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("mimetype", "image/openraster", compress_type=zipfile.ZIP_STORED)
        archive.writestr("stack.xml", ET.tostring(stackroot, encoding="utf-8", xml_declaration=True))
        archive.writestr("mergedimage.png", png(combined))
        thumb = combined.copy()
        thumb.thumbnail((256, 256))
        archive.writestr("Thumbnails/thumbnail.png", png(thumb))
        for path, data, layer in ora_layers:
            archive.writestr(path, data)
    svg_text = ET.tostring(svg, encoding="unicode")
    (out / "design.svg").write_text(svg_text, encoding="utf-8")
    manifest_text = json.dumps(export_spec, ensure_ascii=False, indent=2)
    for name in ("manifest.json", "manifest-default.json"):
        (out / name).write_text(manifest_text, encoding="utf-8")
    (out / "report.json").write_text(json.dumps({"canvas": [w, h], "layers": report, "notes": spec.get("notes", []), "ora": "all layers rasterized", "svg": "native editable text and shapes, embedded raster assets; font substitution possible"}, ensure_ascii=False, indent=2), encoding="utf-8")
    template = Path(__file__).with_name("preview.html").read_text(encoding="utf-8")
    # Escape '<' in JSON so user text cannot close the script element.
    payload = json.dumps(export_spec, ensure_ascii=False).replace("<", "\\u003c")
    # SVG is constructed by ElementTree, so all user text and attribute values are escaped.
    exporter = Path(__file__).with_name("prototype_export.js").read_text(encoding="utf-8")
    state = json.dumps(handoff_state(export_spec)).replace("<", "\\u003c")
    exporter = exporter.replace("__HANDOFF_STATE__", state)
    font_assets = {name: base64.b64encode((out / name).read_bytes()).decode("ascii")
                   for name in fonts.values()}
    exporter = exporter.replace("__FONT_ASSETS__", json.dumps(font_assets).replace("<", "\\u003c"))
    # Insert data only after splitting the template, never rewrite tokens in user text.
    head, tail = template.split("__DESIGN_SVG__")
    middle, end = tail.split("__MANIFEST_JSON__")
    template = head + svg_text + middle + payload + end.replace("__PROTOTYPE_EXPORT__", exporter)
    (out / "preview.html").write_text(template, encoding="utf-8")
    write_launchers(out)
    result = {"output": str(out), "layers": len(prepared), "canvas": [w, h]}
    if prototype:
        result["prototype"] = write_package(out, export_spec)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest")
    parser.add_argument("--out", required=True)
    parser.add_argument("--base-dir", default=None, help="Optional directory used to resolve relative src and font_path")
    parser.add_argument("--prototype", action="store_true", help="Include prototype.zip for this fresh build")
    args = parser.parse_args()
    print(json.dumps(build(args.manifest, args.out, args.base_dir, args.prototype), ensure_ascii=False))
