"""Loopback-only preview for a generated multi-page project."""
import hashlib
import io
import json
import math
import os
import re
import secrets
import tempfile
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def fingerprint(data):
    return hashlib.sha256(data).hexdigest()


def replace(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        name = f.name
        f.write(data)
    try:
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def check_layout(layout, defaults):
    if (layout["width"], layout["height"]) != (defaults["width"], defaults["height"]):
        raise ValueError("画幅不一致")
    if len(layout["layers"]) != len(defaults["layers"]):
        raise ValueError("图层数量不一致")
    for layer, base in zip(layout["layers"], defaults["layers"]):
        if any(layer.get(k) != base.get(k) for k in ("id", "type", "src", "font_path", "source_size")):
            raise ValueError("图层与页面不匹配")
        if (not all(math.isfinite(layer.get(k, 0)) for k in ("x", "y", "scale", "opacity"))
                or not 0 <= layer.get("opacity", 1) <= 1 or layer.get("scale", 1) <= 0):
            raise ValueError("变换参数错误")


def serve_project(root, open_browser=True):
    root = root.resolve()
    index = read(root / "project.json")
    template = (root / "preview.html").read_text(encoding="utf-8")
    route = "/" + secrets.token_urlsafe(24) + "/"
    lock = threading.Lock()
    pages, assets = {}, {}
    for page in index["pages"]:
        key = page["id"]
        if not re.fullmatch(r"[\w-]{1,80}", key) or key in pages:
            raise ValueError("无效页面")
        folder = (root / "pages" / key).resolve()
        if not folder.is_relative_to(root):
            raise ValueError("页面路径越界")
        defaults = read(folder / "manifest-default.json")
        pages[key] = (folder / "manifest.json", defaults)
        for layer in defaults["layers"]:
            field = {"image":"src", "text":"font_path"}.get(layer["type"])
            if not field:
                continue
            name = layer[field].removeprefix("../../")
            if not re.fullmatch(r"assets/(image|text)-\d+\.(png|ttf|otf|ttc)", name):
                raise ValueError("素材路径异常")
            path = root / name
            if not path.resolve().is_relative_to(root):
                raise ValueError("素材路径越界")
            if name not in assets:
                data = path.read_bytes()
                assets[name] = dict(bytes=len(data), hash=fingerprint(data), uses=[])
            assets[name]["uses"].append(dict(id=key, name=layer["name"]))
    first = next(iter(pages))

    class Handler(BaseHTTPRequestHandler):
        def reply(self, status, body=b"", mime="text/plain; charset=utf-8"):
            self.send_response(status)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def request_name(self):
            path = urlsplit(self.path).path
            if self.headers.get("Host") == authority and path.startswith(route):
                return path[len(route):]
            return None

        def do_GET(self):
            name = self.request_name()
            if name in assets:
                return self.reply(200, (root/name).read_bytes(),
                                  "image/png" if name.endswith(".png") else "application/octet-stream")
            key = parse_qs(urlsplit(self.path).query).get("page", [first])[0]
            if name != "preview.html" or key not in pages:
                return self.reply(404)
            try:
                with lock:
                    layouts = {}
                    for pid, (path, default) in pages.items():
                        layouts[pid] = read(path)
                        check_layout(layouts[pid], default)
                    config = dict(index=index, assets=assets, layouts=layouts, key=key,
                                  layout=layouts[key], defaults=pages[key][1], url=route+"save/"+key)
                    data = json.dumps(config, ensure_ascii=True, allow_nan=False).replace("<", "\\u003c")
                html = template.replace("/*PROJECT_CONFIG*/null", data, 1)
                self.reply(200, html.encode(), "text/html; charset=utf-8")
            except (ValueError, TypeError, OSError, KeyError) as exc:
                self.reply(400, str(exc).encode())

        def do_PUT(self):
            name = self.request_name()
            if not name or self.headers.get("Origin") != origin:
                return self.reply(403)
            try:
                length = int(self.headers["Content-Length"])
                if not 0 < length <= 64*1024*1024:
                    return self.reply(413)
                data = self.rfile.read(length)
                with lock:
                    if name.startswith("save/") and name[5:] in pages:
                        path, defaults = pages[name[5:]]
                        layout = json.loads(data)
                        check_layout(layout, defaults)
                        replace(path, json.dumps(layout, ensure_ascii=False, allow_nan=False, indent=2).encode())
                    elif name in assets:
                        self.replace_asset(name, data)
                    else:
                        return self.reply(404)
                self.reply(204)
            except (ValueError, OSError, TypeError, KeyError, SyntaxError, ImportError) as exc:
                self.reply(400, str(exc).encode())

        def replace_asset(self, name, data):
            from PIL import Image, ImageFont
            path = root / name
            if (self.headers.get("If-Match") != assets[name]["hash"]
                    or fingerprint(path.read_bytes()) != assets[name]["hash"]):
                raise ValueError("素材已变化，请刷新项目")
            if name.endswith(".png"):
                with Image.open(io.BytesIO(data)) as new, Image.open(path) as old:
                    if new.format != "PNG" or new.size != old.size:
                        raise ValueError(f"请使用同尺寸 PNG（{old.width}×{old.height}）")
                    new.verify()
            else:
                ImageFont.truetype(io.BytesIO(data), 16)
            sha = fingerprint(data)
            if any(a["hash"] == sha for a in assets.values()):
                raise ValueError("素材库已有相同文件，请修改源引用后重建工程")
            replace(path, data)
            assets[name].update(hash=sha, bytes=len(data))

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        authority = f"127.0.0.1:{server.server_port}"
        origin = f"http://{authority}"
        url = origin + route + "preview.html"
        print(url, flush=True)
        if open_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
