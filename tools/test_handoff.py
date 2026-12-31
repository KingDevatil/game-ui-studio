"""Browser integration test. Requires NumPy, Pillow and Playwright for Node."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
for skill in ("interactive-prototype-studio", "layer-studio"):
    sys.path.insert(0, str(ROOT / "skills" / skill / "scripts"))
from check_handoff import validate
from pack_layers import build


class Handoff(unittest.TestCase):
    def test_long_notes_keep_layer_list_usable(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            layers = [dict(id=f"layer{i}", name=f"图层 {i}", type="rect",
                           width=16, height=12, fill="#123456") for i in range(194)]
            spec = dict(width=160, height=120, layers=layers,
                        notes=["旧版逐层记录" * 50] * 194 + ["项目备注末尾"])
            source = base / "manifest.json"
            source.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
            build(source, base / "preview")
            subprocess.run(["node", ROOT / "tools/test_prototype_export.cjs",
                            "notes", base / "preview/preview.html"], check=True, timeout=45)

    def test_unsaved_export(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            im = Image.new("RGBA", (160, 120))
            im.paste((255, 0, 0, 255), (30, 20, 50, 40))
            # Asymmetric detail gives the matcher an anchor despite alpha rounding.
            im.paste((255, 255, 255, 255), (41, 23, 46, 35))
            im.paste((255, 255, 255, 255), (36, 31, 46, 35))
            im.save(base / "original.png")
            spec = dict(width=160, height=120, title="背包",
                        layers=[dict(id="a", name="按钮", type="image", src="original.png"),
                                dict(id="b", name="隐藏", type="rect", width=150, height=110, visible=False)])
            source = base / "manifest.json"
            source.write_text(json.dumps(spec), encoding="utf-8")
            build(source, base / "initial")
            package = base / "export.zip"
            subprocess.run(["node", ROOT / "tools/test_prototype_export.cjs",
                            "export", base / "initial/preview.html", package], check=True, timeout=45)
            with zipfile.ZipFile(package) as archive:
                self.assertIsNone(archive.testzip())
                archive.extractall(base / "received")
            root = base / "received"
            self.assertEqual(validate(root)[0]["baseline"], "pending")
            layout = root / "layout"
            build(layout / "manifest.json", base / "rebuilt", prototype=True)
            with zipfile.ZipFile(base / "rebuilt/prototype.zip") as archive:
                archive.extractall(base / "legacy")
            self.assertEqual(validate(base / "legacy")[0]["baseline"], "pending")
            for path in [layout / "preview.png", base / "rebuilt/composite.png"]:
                with Image.open(path) as preview:
                    self.assertEqual(preview.getchannel("A").point(lambda a: 255 if a>63 else 0).getbbox(),
                                     (56, 26, 86, 56))
                    self.assertAlmostEqual(preview.getpixel((65, 35))[3], 128, delta=1)
            self.verify_prototype(root)
            manifest = layout / "manifest.json"
            manifest.write_bytes(manifest.read_bytes()+b" ")
            with self.assertRaisesRegex(ValueError, "版本不匹配"):
                validate(root)

    def verify_prototype(self, root):
        state_file = root / "project-state.json"
        state = json.loads(state_file.read_text(encoding="utf-8"))
        screen = state["screens"][0]
        screen["baseline"].update(status="confirmed", evidence="fixture approval", background="#ffffff")
        state_file.write_text(json.dumps(state), encoding="utf-8")
        layer = json.loads((root/screen["manifest"]).read_text(encoding="utf-8"))["layers"][0]
        x, y, scale = layer["x"], layer["y"], layer["scale"]
        html = root / "index.html"
        # Clip transformed transparent margins to the logical canvas, without browser scrollbars.
        html.write_text(f"""<title>ready</title><style>html,body{{margin:0;overflow:hidden}}</style>
            <img src="layout/{layer['src']}" style="position:absolute;left:{x}px;top:{y}px;
            transform-origin:0 0;transform:scale({scale});opacity:{layer['opacity']}">
            <button onclick="document.title='clicked'" style="position:absolute;opacity:0;
            left:{x+scale*30}px;top:{y+scale*20}px;width:{scale*20}px;height:{scale*20}px">OK</button>""",
                        encoding="utf-8")
        shot = root / "shot.png"
        subprocess.run(["node", ROOT / "tools/test_prototype_export.cjs", "prototype", html, shot],
                       check=True, timeout=45)
        with Image.open(shot) as rendered:
            ink = rendered.getchannel("G").point(lambda g: 255 if g < 192 else 0)
            self.assertEqual(ink.getbbox(), (56, 26, 86, 56))
        spec = root / "spec.json"
        spec.write_text(json.dumps({"elements":[{"name":"button","box":[56,26,30,30],
                                                  "colors":[{"at":[65,35],"strict":True}]}]}))
        tool = ROOT / "skills/ui-reference-regression/scripts/ref_compare.py"
        subprocess.run([sys.executable, "-B", tool, "compare", "--spec", spec, "--shot", shot,
                        "--ref", root/screen["preview"], "--project-state", state_file,
                        "--background", "#ffffff", "--out", root/"run"], check=True)
        report = json.loads((root/"run/report.json").read_text(encoding="utf-8"))
        self.assertEqual(report["revision"], screen["revision"])
        self.assertEqual(report["overall"], "PASS")


if __name__ == "__main__":
    unittest.main()
