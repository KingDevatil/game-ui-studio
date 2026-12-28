"""Check an extracted prototype package without changing it or approving a baseline."""
import argparse
import hashlib
import json
import math
from pathlib import Path

from PIL import Image


def require(condition, message):
    if not condition:
        raise ValueError(message)


def validate(root):
    root = root.resolve()

    def local(name):
        path = (root / name).resolve()
        require(not Path(name).is_absolute() and path.is_relative_to(root) and path.is_file(),
                f"缺失或越界的文件 {name}")
        return path

    state = json.loads(local("project-state.json").read_text(encoding="utf-8-sig"))
    require(state["schema"] == 1 and state["screens"], "不支持的交接记录")
    index = None
    if (root/"project.json").is_file():
        rows = json.loads(local("project.json").read_text(encoding="utf-8-sig"))["pages"]
        index = {row["id"]: row["manifest"] for row in rows}
        require(len(index) == len(rows) == len(state["screens"]), "页面索引数量不符")
    result = []
    checked = {}
    seen = set()
    for screen in state["screens"]:
        manifest, preview = screen["manifest"], screen["preview"]
        spec = json.loads(local(manifest).read_text(encoding="utf-8-sig"))
        if index is not None:
            require(index.get(screen["id"]) == manifest and spec.get("page_id") == screen["id"],
                    "页面索引与配置不一致")
        size = (spec["width"], spec["height"])
        require(list(size) == screen["canvas"] and spec["layers"], "画幅不一致或图层为空")
        ids = set()
        paths = {manifest, preview}
        images = {preview: size}
        require(manifest not in seen and preview not in seen and preview != manifest, "页面路径重复")
        seen.update((manifest, preview))
        for layer in spec["layers"]:
            key = layer["id"]
            require(key and key not in ids, f"图层 ID 重复或为空 {key}")
            ids.add(key)
            require(all(math.isfinite(layer.get(k, 0)) for k in ("x", "y", "scale", "opacity"))
                    and layer.get("scale", 1) > 0 and 0 <= layer.get("opacity", 1) <= 1
                    and isinstance(layer.get("visible", True), bool), f"图层参数错误 {key}")
            kind = layer["type"]
            require(kind in ("image", "text", "line", "rect", "ellipse"), f"未知图层 {key}")
            if kind in ("image", "text"):
                src = layer["src" if kind == "image" else "font_path"]
                require(not Path(src).is_absolute(), "素材必须使用相对路径")
                path = local(Path(manifest).parent / src).relative_to(root).as_posix()
                paths.add(path)
                if kind == "image":
                    shape = tuple(layer.get("source_size", size))
                    require(shape == images.setdefault(path, shape), f"素材尺寸冲突 {path}")
        require(paths == set(screen["sha256"]), "文件清单与当前配置不一致")
        for name in sorted(paths):
            path = local(name)
            if name not in checked:
                checksum = hashlib.sha256(path.read_bytes()).hexdigest()
                dimensions = None
                if name in images:
                    with Image.open(path) as image:
                        dimensions = image.size
                        image.verify()
                checked[name] = (checksum, dimensions)
            checksum, dimensions = checked[name]
            require(checksum == screen["sha256"][name],
                    f"文件版本不匹配 {name}")
            if name in images:
                require(dimensions == images[name], f"画幅不匹配 {name}")
        result.append(dict(page=screen.get("page"), state=screen.get("state"), revision=screen["revision"], preview=preview, canvas=size,
                           layers=len(ids), baseline=screen["baseline"]["status"]))
    return result


def changed_pages(root, previous):
    """Report impact only. Confirmation evidence belongs to the reviewed snapshot."""
    def screens(folder):
        record = json.loads((folder/"project-state.json").read_text(encoding="utf-8-sig"))
        return {s["manifest"]: s for s in record["screens"]}

    current, old = screens(root), screens(previous)
    result = {}
    for name in sorted(set(current) | set(old)):
        if name not in current or name not in old:
            result[name] = "新增" if name in current else "移除"
            continue
        before, after = old[name], current[name]
        a, b = before["sha256"], after["sha256"]
        changes = sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))
        if any(before.get(k) != after.get(k) for k in ("page", "state", "canvas")):
            changes.append("页面、状态或画幅变化")
        if changes:
            result[name] = changes
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--previous", type=Path, help="与上次解包目录对照，列出需要复核的页面")
    args = parser.parse_args()
    try:
        report = validate(args.directory)
        if args.previous:
            validate(args.previous)
            report = dict(screens=report, affected=changed_pages(args.directory, args.previous))
        print(json.dumps(report, ensure_ascii=False, indent=2))
    except (OSError, ValueError, KeyError, AttributeError, TypeError, SyntaxError) as exc:
        parser.error(str(exc))
