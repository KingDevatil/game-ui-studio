"""Check local static resource references and duplicate HTML IDs in a package."""
import argparse
from collections import Counter
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
from urllib.parse import unquote, urlsplit


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = Counter()
        self.urls = []
        self.styles = []
        self.style = False
        self.gradients = set()

    def handle_starttag(self, tag, attrs):
        self.style = tag == "style"
        if tag in ("lineargradient", "radialgradient"):
            self.gradients.add(tag)
        attrs = dict(attrs)
        if attrs.get("id"):
            self.ids[attrs["id"]] += 1
        if attrs.get("style"):
            self.styles.append(attrs["style"])
        for key in ("src", "poster", "href", "xlink:href", "data"):
            if key == "data" and tag != "object":
                continue
            if attrs.get(key):
                self.urls.append(attrs[key])

    def handle_endtag(self, tag):
        if tag == "style":
            self.style = False

    def handle_data(self, data):
        if self.style:
            self.styles.append(data)


def css_urls(style):
    style = re.sub(r"/\*.*?\*/", "", style, flags=re.S)
    # Only consume a bare @import when it is followed by a quoted string.
    # The url(...) branch handles both regular declarations and imports.
    for match in re.finditer(r"""(?:\burl\(\s*|@import\s*(?=['"]))(?:"([^"]*)"|'([^']*)'|([^'"\s)]+))""", style, re.I):
        yield next(x for x in match.groups() if x is not None)


def classify(root, page, url):
    url = url.strip()
    if url.startswith("\\\\") or re.match(r"^[A-Za-z]:", url):
        return "machine-path"
    url = url.replace("\\", "/")
    if url.startswith("#") or not url:
        return None
    parsed = urlsplit(url)
    if parsed.scheme in ("data", "mailto", "tel", "javascript", "blob"):
        return None
    if parsed.scheme == "file":
        return "machine-path"
    if parsed.netloc or parsed.scheme:
        return "external"
    path = unquote(parsed.path)
    if path.startswith("\\") or re.match(r"^[A-Za-z]:", path):
        return "machine-path"
    if not path:
        return None
    if path.startswith("/"):
        return "root-relative"
    dest = (page.parent / path).resolve()
    if not dest.is_relative_to(root):
        return "outside-package"
    if not dest.is_file() and not (dest / "index.html").is_file():
        return "missing"
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    root = args.directory.resolve()
    issues, review = [], []
    pages = 0
    if not root.is_dir():
        parser.error("Expected a directory")
    for file in sorted(root.rglob("*")):
        if file.suffix.lower() not in (".html", ".htm", ".css", ".svg") or not file.is_file():
            continue
        name = file.relative_to(root).as_posix()
        if not file.resolve().is_relative_to(root):
            issues.append([name, "outside-package"])
            continue
        try:
            text = file.read_text(encoding="utf-8-sig")
            page = Page()
            if file.suffix.lower() == ".css":
                page.styles.append(text)
            else:
                pages += int(file.suffix.lower() != ".svg")
                page.feed(text)
                page.close()
                issues.extend([name, "duplicate-id", k] for k, n in page.ids.items() if n > 1)
            for style in page.styles:
                page.urls.extend(css_urls(style))
                css = re.sub(r"/\*.*?\*/", "", style, flags=re.S)
                page.gradients.update(re.findall(r"\b(?:repeating-)?(?:linear|radial|conic)-gradient\s*(?=\()", css.lower()))
            for gradient in sorted(page.gradients):
                review.append([name, "gradient", gradient.strip()])
            # Never include inline image payloads in the report.
            if any(url.lstrip().lower().startswith("data:image/") for url in page.urls):
                review.append([name, "inline-image", "verify generated source"])
            for url in page.urls:
                reason = classify(root, file, url)
                if reason:
                    target = review if reason in ("external", "root-relative") else issues
                    target.append([name, reason, url.split("?")[0][:200]])
        except (OSError, ValueError, RuntimeError) as exc:
            issues.append([name, "unreadable", str(exc)])
    if not pages:
        issues.append([".", "no-html"])
    print(json.dumps(dict(pages=pages, issues=issues, review=review), indent=2, ensure_ascii=False))
    if issues:
        return 1
    return 3 if review else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
