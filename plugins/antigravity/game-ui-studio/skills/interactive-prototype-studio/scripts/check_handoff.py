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
    result = []
    for screen in state["screens"]:
        manifest, preview = screen["manifest"], screen["preview"]
        spec = json.loads(local(manifest).read_text(encoding="utf-8-sig"))
        size = (spec["width"], spec["height"])
        require(list(size) == screen["canvas"] and spec["layers"], "画幅不一致或图层为空")
        ids = set()
        paths = {manifest, preview}
        images = {preview}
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
                path = (Path(manifest).parent / src).as_posix()
                paths.add(path)
                if kind == "image":
                    images.add(path)
        require(paths == set(screen["sha256"]), "文件清单与当前配置不一致")
        for name in sorted(paths):
            path = local(name)
            require(hashlib.sha256(path.read_bytes()).hexdigest() == screen["sha256"][name],
                    f"文件版本不匹配 {name}")
            if name in images:
                with Image.open(path) as image:
                    require(image.size == size, f"画幅不匹配 {name}")
                    image.verify()
        result.append(dict(revision=screen["revision"], preview=preview, canvas=size,
                           layers=len(ids), baseline=screen["baseline"]["status"]))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(validate(args.directory), ensure_ascii=False, indent=2))
    except (OSError, ValueError, KeyError, AttributeError, TypeError, SyntaxError) as exc:
        parser.error(str(exc))
