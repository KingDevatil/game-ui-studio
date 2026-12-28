"""Open a Layer Studio export and save edits to its sibling manifest.json."""

import argparse
import json
import os
import secrets
import tempfile
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


def serve(directory, open_browser=True):
    if (directory / "project.json").is_file():
        from project_server import serve_project
        return serve_project(directory, open_browser)
    manifest_path = directory / "manifest.json"
    preview = (directory / "preview.html").read_text(encoding="utf-8")
    defaults = json.loads((directory / "manifest-default.json").read_text(encoding="utf-8"))
    route = "/" + secrets.token_urlsafe(24)
    preview_path = route + "/preview.html"
    config_path = route + "/manifest.json"
    directory_path = route + "/open-directory"
    open_directory = getattr(os, "startfile", None)
    marker = "const linkedProject=/*PROJECT_CONFIG*/null;"
    if marker not in preview:
        raise ValueError("Repackage this export to use local preview saving")

    def layer_keys(layout):
        return [
            (layer["id"], layer["type"], layer.get("src"), layer.get("font_path"))
            for layer in layout["layers"]
        ]

    expected_keys = layer_keys(defaults)

    def check_layout(layout):
        if ((layout["width"], layout["height"]) != (defaults["width"], defaults["height"])
                or layer_keys(layout) != expected_keys):
            raise ValueError("Manifest does not match this preview")

    class Handler(BaseHTTPRequestHandler):
        def reply(self, status, content=b"", content_type="text/plain; charset=utf-8"):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            self.wfile.write(content)

        def do_GET(self):
            if self.path != preview_path or self.headers.get("Host") != authority:
                self.reply(404)
                return
            try:
                layout = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
                check_layout(layout)
                project = {"url": config_path, "layout": layout}
                if open_directory is not None:
                    project["directoryUrl"] = directory_path
                linked = json.dumps(project, ensure_ascii=True, allow_nan=False)
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                self.reply(500, "无法读取当前配置 manifest.json".encode())
                return
            linked = linked.replace("<", "\\u003c")
            page = preview.replace(marker, f"const linkedProject={linked};", 1)
            self.reply(200, page.encode("utf-8"), "text/html; charset=utf-8")

        def do_POST(self):
            if self.path != directory_path or self.headers.get("Host") != authority or open_directory is None:
                self.reply(404)
                return
            if self.headers.get("Origin") != origin:
                self.reply(403)
                return
            try:
                open_directory(directory)
            except OSError:
                self.reply(500)
                return
            self.reply(204)

        def do_PUT(self):
            if self.path != config_path or self.headers.get("Host") != authority:
                self.reply(404)
                return
            if self.headers.get("Origin") != origin or self.headers.get_content_type() != "application/json":
                self.reply(403)
                return
            try:
                size = int(self.headers["Content-Length"])
                if not 0 < size <= 16 * 1024 * 1024:
                    raise ValueError("Invalid manifest length")
                layout = json.loads(self.rfile.read(size))
                check_layout(layout)
                content = json.dumps(layout, ensure_ascii=False, indent=2, allow_nan=False)
            except (ValueError, KeyError, TypeError, AttributeError):
                self.reply(400)
                return
            temporary = None
            try:
                with tempfile.NamedTemporaryFile(mode="w", dir=directory, encoding="utf-8", delete=False) as file:
                    temporary = Path(file.name)
                    file.write(content)
                temporary.replace(manifest_path)
            except OSError:
                self.reply(500)
                return
            finally:
                if temporary is not None:
                    temporary.unlink(missing_ok=True)
            self.reply(204)

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        authority = f"127.0.0.1:{server.server_port}"
        origin = f"http://{authority}"
        url = origin + preview_path
        print(url, flush=True)
        if open_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-browser", action="store_true", help="Print the URL without opening a browser")
    args = parser.parse_args()
    serve(Path(__file__).resolve().parent, open_browser=not args.no_browser)
