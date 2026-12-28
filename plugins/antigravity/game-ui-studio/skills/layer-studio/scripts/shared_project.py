"""Build a portable multi-page editor with one copy of each shared image/font."""
import hashlib
import json
import re
import shutil
import uuid
import zipfile
from pathlib import Path

from PIL import Image


def encode(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, indent=2).encode()


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def digest(data):
    return hashlib.sha256(data).hexdigest()


def dependencies(layout):
    for layer in layout["layers"]:
        field = {"image": "src", "text": "font_path"}.get(layer["type"])
        if field:
            yield layer, field


def bundle(root, index):
    from pack_layers import handoff_state, png, prepare

    state = handoff_state({"width": 0, "height": 0})
    state["screens"] = []
    included = {}
    target = root / "prototype.zip"
    with zipfile.ZipFile(target, "x") as archive:
        def store(name, data):
            archive.writestr(name, data)
            included[name] = digest(data)
            return included[name]

        archive.writestr("project.json", encode(index))
        for page in index["pages"]:
            manifest = root / page["manifest"]
            layout = read(manifest)
            screen = handoff_state(layout)["screens"][0]
            preview = f'pages/{page["id"]}/preview.png'
            screen.update(page, preview=preview, revision=str(uuid.uuid4()))
            hashes = screen["sha256"]
            hashes[page["manifest"]] = store(page["manifest"], manifest.read_bytes())
            for layer, field in dependencies(layout):
                name = layer[field].removeprefix("../../")
                if name not in included:
                    store(name, (root / name).read_bytes())
                hashes[name] = included[name]
            canvas = Image.new("RGBA", (layout["width"], layout["height"]))
            for layer, raster, _, _, _ in prepare(layout, manifest.parent):
                if layer.get("visible", True):
                    opacity = float(layer.get("opacity", 1))
                    raster.putalpha(raster.getchannel("A").point(lambda n: round(n * opacity)))
                    canvas.alpha_composite(raster)
            hashes[preview] = store(preview, png(canvas))
            state["screens"].append(screen)
        archive.writestr("project-state.json", encode(state))
    return str(target)


def build_project(spec, source, out, prototype=False):
    from pack_layers import handoff_state, prepare, write_launchers

    if not spec["pages"] or (out.exists() and any(out.iterdir())):
        raise ValueError("需要至少一个页面及新的空目录")
    index = dict(title=spec.get("title", "Layer Studio"), pages=[])
    seen, assets = set(), {}
    saved = refs = 0
    (out / "assets").mkdir(parents=True, exist_ok=True)
    for entry in spec["pages"]:
        key = entry["id"]
        if (not re.fullmatch(r"[\w-]{1,80}", key) or key == "__proto__" or key.casefold() in seen
                or re.fullmatch(r"CON|AUX|PRN|NUL|COM[1-9]|LPT[1-9]", key, re.I)):
            raise ValueError(f"页面 ID 重复或不合法 {key}")
        seen.add(key.casefold())
        path = (source / entry["manifest"]).resolve()
        layout = read(path)
        layout["page_id"] = key
        folder = out / "pages" / key
        folder.mkdir(parents=True)
        index["pages"].append(dict(id=key, page=entry.get("page") or layout.get("title") or key,
                                   state=entry.get("state", ""), manifest=f"pages/{key}/manifest.json"))
        for layer, field in dependencies(layout):
            original = (path.parent / layer[field]).resolve()
            data = original.read_bytes()
            kind = layer["type"]
            if kind == "image":
                with Image.open(original) as im:
                    if im.format != "PNG":
                        raise ValueError(f"共享图片请使用 PNG：{original}")
                    if layer.get("source_size", list(im.size)) != list(im.size):
                        raise ValueError(f"素材尺寸与记录不符：{original}")
                    layer["source_size"] = list(im.size)
                suffix = ".png"
            else:
                suffix = original.suffix.lower()
                if suffix not in (".ttf", ".ttc", ".otf"):
                    raise ValueError(f"不支持的字体：{original}")
            fingerprint = (kind, digest(data))
            refs += 1
            if fingerprint not in assets:
                dest = f"assets/{kind}-{len(assets)+1:04d}{suffix}"
                assets[fingerprint] = dest
                (out / dest).write_bytes(data)
            else:
                saved += len(data)
            layer[field] = "../../" + assets[fingerprint]
        # Validate shape and resource metadata, without retaining per-layer canvases.
        for _ in prepare(layout, folder, validate_only=True):
            pass
        for name in ("manifest.json", "manifest-default.json"):
            (folder / name).write_bytes(encode(layout))
    (out / "project.json").write_bytes(encode(index))
    scripts = Path(__file__).parent
    template = (scripts / "preview.html").read_text(encoding="utf-8")
    exporter = (scripts / "prototype_export.js").read_text(encoding="utf-8")
    state = handoff_state({"width": 0, "height": 0})
    exporter = exporter.replace("__FONT_ASSETS__", "{}").replace("__HANDOFF_STATE__", json.dumps(state))
    project_js = "\n".join((scripts / name).read_text(encoding="utf-8")
                           for name in ("page_nav.js", "project.js"))
    template = template.replace("__DESIGN_SVG__", "").replace("__MANIFEST_JSON__", "linkedProject.defaults")
    template = template.replace("/*SHARED_PROJECT*/", project_js)
    template = template.replace("__PROTOTYPE_EXPORT__", exporter + "\nsetupBook();")
    (out / "preview.html").write_text(template, encoding="utf-8")
    write_launchers(out)
    shutil.copyfile(scripts / "project_server.py", out / "project_server.py")
    result = dict(output=str(out), pages=len(seen), assets=len(assets), references=refs,
                  saved_asset_bytes=saved)
    if prototype:
        result["prototype"] = bundle(out, index)
    return result
