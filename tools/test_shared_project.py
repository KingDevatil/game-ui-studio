"""Multi-page export, dependency tracking and optional local browser checks."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from PIL import Image, ImageFont

ROOT = Path(__file__).resolve().parents[1]
for name in ("layer-studio", "interactive-prototype-studio", "ui-reference-regression"):
    sys.path.insert(0, str(ROOT/"skills"/name/"scripts"))
from check_handoff import validate, changed_pages
from pack_layers import build
from ref_compare import confirmed_revision


class SharedProject(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = root = Path(tmp.name)
        self.out = root/"project"
        Image.new("RGBA", (24, 16), "red").save(root/"button.png")
        shutil.copyfile(root/"button.png", root/"duplicate.png")
        Image.new("RGBA", (24, 16), "green").save(root/"other.png")
        Image.new("RGBA", (24, 16), "blue").save(root/"replace.png")
        pages = []
        for i, name in enumerate(["bag", "shop", "detail"]):
            layer = dict(id="button", name="按钮", type="image", x=i*30, y=20,
                         src=["button.png", "duplicate.png", "other.png"][i])
            layers = [layer]
            if not i:
                layers.append(dict(layer, id="second", x=80, opacity=0.5))
            path = root/(name+".json")
            path.write_text(json.dumps(dict(width=120+i*20, height=100, layers=layers)))
            pages.append(dict(id=name, page=name, state="默认", manifest=path.name))
        self.source = root/"input.json"
        self.source.write_text(json.dumps(dict(pages=pages)))

    def unpack(self, path, name, count):
        output = self.root/name
        with zipfile.ZipFile(path) as z:
            self.assertEqual(z.testzip(), None)
            self.assertEqual(len(z.namelist()), len(set(z.namelist())))
            z.extractall(output)
        self.assertEqual(len(validate(output)), count)
        return output

    def test_pool(self):
        result = build(self.source, self.out, prototype=True)
        self.assertEqual((result["assets"], result["references"]), (2, 4))
        self.assertEqual(result["saved_asset_bytes"], (self.root/"button.png").stat().st_size*2)
        self.assertEqual(len(list(self.out.rglob("*.png"))), 2)
        self.assertNotIn("data:image/png;base64,", (self.out/"preview.html").read_text())
        self.assertFalse(list(self.out.rglob("*.ora")))
        old = self.unpack(result["prototype"], "old", 3)
        self.assertEqual(len(list((old/"assets").iterdir())), 2)
        with Image.open(old/"pages/shop/preview.png") as im:
            self.assertEqual(im.getbbox(), (30,20,54,36))
        build(old/"pages/bag/manifest.json", self.root/"single", prototype=True)
        single = self.unpack(self.root/"single/prototype.zip", "legacy", 1)
        self.assertEqual(len(list((single/"layout/assets").iterdir())), 1)
        # Changes to one dependency affect its two users, not the third page.
        shutil.copyfile(self.root/"replace.png", self.out/"assets/image-0001.png")
        updated = build(self.out/"project.json", self.root/"rebuilt", prototype=True)
        new = self.unpack(updated["prototype"], "new", 3)
        self.assertEqual(set(changed_pages(new,old)), {"pages/bag/manifest.json","pages/shop/manifest.json"})
        state = old/"project-state.json"
        item = json.loads(state.read_text())
        for screen in item["screens"]:
            screen["baseline"].update(status="confirmed", evidence="test", background="#ffffff")
        state.write_text(json.dumps(item))
        shutil.copyfile(self.root/"replace.png", old/"assets/image-0001.png")
        with self.assertRaisesRegex(ValueError,"改变"):
            confirmed_revision(state, old/"pages/shop/preview.png", "#ffffff")
        self.assertTrue(confirmed_revision(state, old/"pages/detail/preview.png", "#ffffff"))
        with self.assertRaisesRegex(ValueError,"版本不匹配"):
            validate(old)

    def system_font(self):
        for family in ("Arial.ttf", "DejaVuSans.ttf", "arial.ttf"):
            try:
                font = Path(ImageFont.truetype(family, 12).path)
                break
            except OSError:
                continue
        else:
            self.skipTest("no system TTF")
        return font

    def test_text_stroke_default(self):
        font = self.system_font()
        label = dict(id="label", type="text", name="label", x=10, y=40,
                     font_path=str(font), font_size=24, text="Test", stroke="#ff0000")
        def render(name, **changes):
            path = self.root / (name + ".json")
            path.write_text(json.dumps(dict(width=120, height=60, layers=[dict(label, **changes)])))
            out = self.root / name
            build(path, out)
            with Image.open(out / "composite.png") as image:
                return image.tobytes()
        default = render("default")
        self.assertEqual(default, render("one", stroke_width=1))
        disabled = render("zero", stroke_width=0)
        self.assertNotEqual(default, disabled)
        self.assertEqual(disabled, render("plain", stroke=None, stroke_width=1))

    def test_shared_font(self):
        font = self.system_font()
        for page in ("bag", "shop"):
            path = self.root/(page+".json")
            layout = json.loads(path.read_text())
            layout["layers"].append(dict(id="name", type="text", name="label", x=12, y=80,
                                         text=page, font_path=str(font), font_size=14))
            path.write_text(json.dumps(layout))
        result = build(self.source, self.out, prototype=True)
        self.assertEqual((result["assets"], result["references"]), (3, 6))
        handoff = self.unpack(result["prototype"], "fonts", 3)
        self.assertEqual(len(list((handoff/"assets").glob("*.ttf"))), 1)

    def test_invalid_id(self):
        self.source.write_text(json.dumps(dict(pages=[dict(id="../bad",manifest="bag.json")])))
        with self.assertRaisesRegex(ValueError, "ID"):
            build(self.source,self.out)

    @unittest.skipUnless(os.getenv("RUN_BROWSER_TESTS") == "1", "requires browser")
    def test_browser(self):
        build(self.source, self.out)
        with subprocess.Popen([sys.executable,"-B",self.out/"preview_server.py","--no-browser"],
                              text=True, stdout=subprocess.PIPE) as server:
            try:
                url = server.stdout.readline().strip()
                self.assertTrue(url.startswith("http://127.0.0.1:"))
                subprocess.run(["node", ROOT/"tools/test_shared_project.cjs", url, self.root],
                               check=True, timeout=50)
            finally:
                server.terminate()
        current = self.unpack(self.root/"current.zip","current",1)
        self.assertEqual(len(list((current/"assets").iterdir())),1)
        self.unpack(self.root/"selected.zip","selected",2)
        before = self.unpack(self.root/"all.zip","all",3)
        after = self.unpack(self.root/"after.zip","after",3)
        self.assertEqual(set(changed_pages(after,before)), {"pages/bag/manifest.json","pages/shop/manifest.json"})
        with Image.open(after/"pages/bag/preview.png") as im:
            self.assertEqual(im.getpixel((19,25)),(0,0,255,255))
            self.assertEqual(im.getpixel((1,25))[3],0)
        self.assertEqual(json.loads((self.out/"pages/shop/manifest.json").read_text())["layers"][0]["x"],45)


if __name__ == "__main__":
    unittest.main()
