"""在技能根目录运行 python -B scripts/test_ref_compare.py。"""
import contextlib
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageFilter, ImageDraw, ImageFont

import ref_compare as rc


class Regression(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.p = Path(temp.name)
        self.rng = np.random.default_rng(42)
        self.ref = np.zeros((160, 240), dtype=np.uint8)
        self.icon = self.rng.integers(0, 256, (40, 40), dtype=np.uint8)
        self.ref[50:90, 80:120] = self.icon
        self.box = [80, 50, 40, 40]

    def compare(self, shot, *flags, boxes=None, extra=None, tolerance=None, exclude=None):
        if boxes is None:
            boxes = [self.box]
        els = [dict(name=f"控件{i}", box=box, **(extra or {})) for i, box in enumerate(boxes)]
        spec = dict(elements=els, tolerance=tolerance or {}, exclude_boxes=exclude or [])
        Image.fromarray(self.ref).save(self.p/"r.png")
        Image.fromarray(shot).save(self.p/"s.png")
        (self.p/"spec.json").write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8-sig")
        args = ["ref_compare.py", "compare", "--ref", str(self.p/"r.png"), "--shot", str(self.p/"s.png"),
                "--spec", str(self.p/"spec.json"), "--out", str(self.p), *flags]
        with patch.object(sys, "argv", args), contextlib.redirect_stdout(io.StringIO()):
            code = rc.main()
        data = json.loads((self.p/"report.json").read_text(encoding="utf-8"))
        self.assertEqual(code, {"PASS":0, "WARN":0, "FAIL":2, "UNVERIFIED":3, "NO-SPEC":3}[data["overall"]])
        return data

    def test_self_comparison(self):
        ref = self.p/"r.png"
        Image.fromarray(self.ref).save(ref)
        with self.assertRaisesRegex(ValueError, "同一文件"):
            rc.cmd_compare(rc.argparse.Namespace(ref=ref, shot=ref))
        self.assertIn("独立渲染", self.compare(self.ref)["evidence_warning"])
        self.assertIn("证据警告", (self.p/"report.md").read_text(encoding="utf-8"))
        self.assertIsNone(self.compare(np.roll(self.ref, 1, axis=1))["evidence_warning"])

    def test_baseline_gate(self):
        ref = self.p/"preview.png"
        manifest = self.p/"manifest.json"
        state = self.p/"project-state.json"
        Image.fromarray(self.ref).save(ref)
        manifest.write_bytes(b'{"layers":[{"type":"rect"}]}')
        screen = dict(revision="v2", preview=ref.name, manifest=manifest.name,
                      sha256={f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in [ref,manifest]},
                      baseline={"status":"pending"})
        def check(path=ref, bg=None):
            state.write_text(json.dumps({"schema":1, "screens":[screen]}), encoding="utf-8")
            return rc.confirmed_revision(state, path, bg)
        with self.assertRaisesRegex(ValueError, "未确认"):
            check()
        screen["baseline"] = dict(status="confirmed", evidence="确认 v2")
        self.assertEqual(check(), "v2")
        with self.assertRaisesRegex(ValueError, "背景"):
            check(bg="#ffffff")
        with self.assertRaisesRegex(ValueError, "唯一"):
            check(self.p/"original.png")
        manifest.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "改变"):
            check()

    def test_package_grid_cannot_skip_confirmation(self):
        folder = self.p/"layout"
        folder.mkdir()
        ref = folder/"preview.png"
        Image.fromarray(self.ref).save(ref)
        state = {"schema":1, "screens":[{"preview":"layout/preview.png","baseline":{"status":"pending"}}]}
        (self.p/"project-state.json").write_text(json.dumps(state), encoding="utf-8")
        args = ["ref_compare.py", "grid", "--img", str(ref), "--out", str(self.p/"grid.png")]
        with patch.object(sys, "argv", args), contextlib.redirect_stderr(io.StringIO()) as errors:
            with self.assertRaises(SystemExit):
                rc.main()
        self.assertIn("未确认", errors.getvalue())
        self.assertFalse((self.p/"grid.png").exists())

    def test_alpha_background(self):
        self.ref = np.full((160, 240, 4), [255, 0, 0, 128], dtype=np.uint8)
        shot = np.full((160, 240, 3), [255, 127, 127], dtype=np.uint8)
        with self.assertRaisesRegex(ValueError, "background"):
            rc.flatten(Image.fromarray(self.ref), None)
        report = self.compare(shot, "--background", "#ffffff",
                              extra={"colors": [{"at": [90, 60], "strict": True}]})
        self.assertEqual(report["overall"], "PASS")
        self.assertEqual(report["background"], "#ffffff")
        self.assertEqual(self.compare(shot, "--background", "#000000",
                         extra={"colors": [{"at": [90, 60], "strict": True}]})["overall"], "FAIL")

    def test_transparent_holes(self):
        shot = self.ref.copy()
        self.ref = np.dstack([self.ref]*3 + [np.full_like(self.ref, 255)])
        self.ref[50:60, 80:120, 3] = 0
        report = self.compare(shot, "--background", "#ffffff")
        self.assertEqual((report["overall"], report["excluded_pixels"]), ("PASS", 400))
        report = self.compare(shot, "--background", "#ffffff", extra={"colors": [{"at":[90,55]}]})
        self.assertEqual(report["overall"], "UNVERIFIED")
        report = self.compare(np.roll(shot, 14, axis=1), "--background", "#ffffff")
        self.assertEqual(report["elements"][0]["raw_dx"], 14)

    def test_excluded_dynamic_text(self):
        shot = self.ref.copy()
        shot[50:60, 80:120] = 255
        report = self.compare(shot, exclude=[[80, 50, 40, 10]])
        self.assertEqual(report["overall"], "PASS")
        self.assertEqual(report["align_err"], 0)
        with Image.open(self.p/"diff_heat.png") as heat:
            self.assertEqual(heat.getchannel("R").getextrema(), (0, 0))
        report = self.compare(shot, exclude=[self.box], extra={"strict_score": True})
        self.assertEqual(report["overall"], "UNVERIFIED")
        with self.assertRaises(ValueError):
            rc.validate({"exclude_boxes": [[10, 0, 500, 2]]}, 240, 160)

    def test_empty_coverage(self):
        self.ref = np.zeros((160, 240, 4), dtype=np.uint8)
        report = self.compare(self.ref, "--background", "#ffffff")
        self.assertEqual(report["overall"], "UNVERIFIED")

    def test_antialias_and_shift(self):
        shot = np.asarray(Image.fromarray(self.ref).filter(ImageFilter.GaussianBlur(.52)))
        for shift, expected in [(0, "PASS"), (7, "WARN"), (20, "FAIL")]:
            with self.subTest(shift=shift):
                e = self.compare(np.roll(shot, shift, axis=1))["elements"][0]
                self.assertTrue(.8 < e["match"]["score"] < .985, e)
                self.assertEqual(e["verdict"], expected)
        self.assertEqual(self.compare(shot, tolerance={"score_pass":.99})["overall"], "UNVERIFIED")

    def test_small_icon(self):
        shot = self.ref.copy()
        shot[55,85] ^= 16
        self.assertEqual(self.compare(shot, boxes=[[80,50,14,14]])["overall"], "PASS")

    def test_flat_strict_color(self):
        self.ref = np.zeros((160,240,3), dtype=np.uint8)
        self.ref[:] = [0,255,0]
        shot = self.ref[:,:, [1,0,2]]
        e = self.compare(shot, extra={"colors":[{"at":[90,70],"strict":True}]})["elements"][0]
        self.assertEqual(e["verdict"], "FAIL")
        self.assertEqual(e["colors"][0]["actual"], "#ff0000")
        self.assertEqual(e["colors"][0]["source"], "reference")
        self.assertTrue(e["unverified"])

    def test_dynamic_color(self):
        def numbers(value, color):
            image = Image.new("RGB", (240,160))
            ImageDraw.Draw(image).text((81,51), value, fill=color, font_size=30)
            return np.asarray(image)
        self.ref = numbers("99", "white")
        e = self.compare(numbers("12", "red"), extra={"ignore_score":True,
            "colors":[{"box":self.box, "strict":True}]})["elements"][0]
        self.assertEqual(e["verdict"], "FAIL")
        self.assertGreater(e["colors"][0]["deltaE"], 22)

    def test_noisy_missing_neighbor(self):
        shot = self.ref.copy()
        noise = self.rng.integers(0,256,(40,40))
        self.ref[50:90,130:170] = (.36*self.icon + .64*noise).astype(np.uint8)
        a,b = self.compare(shot, boxes=[self.box,[130,50,40,40]])["elements"]
        self.assertLess(b["match"]["score"], .55)
        self.assertEqual(b["match"]["x"], 80)
        self.assertEqual([a["verdict"], b["verdict"]], ["PASS","UNVERIFIED"])

    def test_duplicate_different_padding(self):
        shot = self.ref.copy()
        self.ref[50:90,130:170] = self.icon
        d = self.compare(shot, boxes=[self.box,[135,55,30,30]])
        self.assertEqual(d["counts"]["UNVERIFIED"], 2)

    def test_badge_moves_onto_panel(self):
        self.ref = self.rng.integers(0,256,(160,320),dtype=np.uint8)
        shot = self.ref.copy()
        shot[50:80,180:210] = self.ref[50:80,240:270]
        shot[50:80,240:270] = 0
        panel, badge = self.compare(shot, boxes=[[20,20,200,100], [240,50,30,30]])["elements"]
        self.assertEqual(panel["verdict"], "PASS")
        self.assertEqual(badge["verdict"], "FAIL")
        self.assertEqual(badge["dx"], -60)

    def test_anchored_stretch(self):
        canvas = Image.new("RGB", (300,160), "#192032")
        draw = ImageDraw.Draw(canvas)
        draw.rounded_rectangle((40,50,199,97),radius=12,fill="#26aa5c")
        for font_path in (
            r"C:\Windows\Fonts\msyh.ttc",
            r"C:\Windows\Fonts\simhei.ttf",
            "/System/Library/Fonts/PingFang.ttc",
            "/System/Library/Fonts/STHeiti Medium.ttc",
            "NotoSansCJK-Regular.ttc",
            "NotoSansCJKsc-Regular.otf",
        ):
            try:
                font = ImageFont.truetype(font_path, 20)
            except OSError:
                continue
            label = "确认"
            break
        else:
            font = ImageFont.load_default()
            label = "OK"
        draw.text((120,74), label, font=font, anchor="mm")
        self.ref = np.asarray(canvas)
        for x in (40,24):
            shot = canvas.copy()
            shot.paste(canvas.crop((40,50,200,98)).resize((176,48),Image.BILINEAR),(x,50))
            e = self.compare(np.asarray(shot),boxes=[[40,50,160,48]])["elements"][0]
            self.assertEqual(e["verdict"], "FAIL", e)
            self.assertEqual(e["match"]["w"], 176)
            self.assertEqual(e["dx"], x-40+8)
            self.assertAlmostEqual(e["aspect"], .1)

    def test_clustered(self):
        pts = [((100+i,100+i), (100+1.15*i,100+1.15*i)) for i in (0,5,10)]
        scale, _, _, note = rc.global_fit(pts)
        self.assertEqual(scale, 1)
        self.assertTrue(note)

    def test_padding_color(self):
        self.ref[:,155:] = 255
        for color in [{"at":[161,60]}, {"at":[159,60]}, {"box":[155,60,10,10]}]:
            with self.subTest(color=color):
                e = self.compare(self.ref[:,:160], extra={"colors":[dict(color,strict=True)]})["elements"][0]
                self.assertEqual(e["verdict"], "UNVERIFIED")
                self.assertFalse(e["colors"])

    def test_invalid_grid(self):
        Image.fromarray(self.ref).save(self.p/"grid.png")
        for crop in ["0,0,0,5","239,0,2,5","-1,0,10,10"]:
            args = ["rc","grid","--img",str(self.p/"grid.png"),"--out",str(self.p/"out.png"),"--crop",crop]
            with patch.object(sys,"argv",args), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                rc.main()

    def test_explicit_dx(self):
        for flags in ([], ["--no-global"]):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                self.compare(self.ref,*flags,"--dx","10")
        self.assertEqual(self.compare(self.ref,"--adaptive","--dx","10")["dx_align"],10)

    def test_invalid_spec_types(self):
        for bad in [None, [], {"tolerance":[]}, {"elements":[None]},
                    {"elements":[{"name":"A","box":self.box,"colors":[{"at":1}]}]}]:
            with self.assertRaises(ValueError):
                rc.validate(bad,240,160)

    def test_optional_pending(self):
        d = self.compare(self.ref*0, extra={"required":False})
        self.assertEqual(d["overall"], "WARN")
        self.assertEqual(d["counts"]["UNVERIFIED"], 1)
        self.assertEqual(d["required_pending"], 0)
        self.assertEqual(self.compare(self.ref*0)["required_pending"], 1)

    def test_frame_scaled_cluster(self):
        pts = [((x,200), (1.12*x,200)) for x in (100,120,140)]
        self.assertEqual(rc.global_fit(pts, (1920,1080))[0], 1.)

    def test_button_edge(self):
        def button(baseline):
            image = Image.new("RGB", (240,160), "#192032")
            draw = ImageDraw.Draw(image)
            draw.rounded_rectangle((40,50,199,97), radius=12, fill="#26aa5c")
            draw.text((100,58+baseline), "OK", font_size=20, fill="white")
            return image

        self.ref = np.asarray(button(0))
        box = [[40,50,160,48]]
        for im in [button(1), button(0).filter(ImageFilter.GaussianBlur(.8))]:
            e = self.compare(np.asarray(im), boxes=box)["elements"][0]
            self.assertEqual(e["verdict"], "PASS", e)
            self.assertEqual(e["aspect"], 0)
        stretched = Image.new("RGB", (240,160), "#192032")
        stretched.paste(button(0).crop((40,50,200,98)).resize((160,58), Image.BILINEAR), (40,50))
        e = self.compare(np.asarray(stretched), boxes=box)["elements"][0]
        self.assertEqual(e["verdict"], "FAIL", e)
        self.assertGreater(abs(e["aspect"]), .07)

    def test_identity(self):
        d = self.compare(self.ref, extra={"colors":[{"at":[90,60]}]})
        self.assertEqual(d["overall"], "PASS")
        self.assertEqual(d["elements"][0]["colors"][0]["deltaE"], 0)
        for name in ("report.md", "overlay_50.png", "annotated.png", "side_by_side.png", "diff_heat.png"):
            self.assertTrue((self.p/name).is_file())

    def test_no_texture(self):
        self.ref.fill(255)
        d = self.compare(self.ref, "--adaptive")
        self.assertEqual(d["dx_align"], 0)
        self.assertEqual(self.compare(self.ref)["overall"], "PASS")
        d = self.compare(self.ref*0)
        self.assertEqual(d["overall"], "UNVERIFIED")
        self.assertNotIn("scale_delta", d["elements"][0])

    def test_missing_button(self):
        blank = np.full_like(self.ref, 255)
        self.assertIsNone(rc.ncc_search(blank, self.icon, 80, 50, 60))
        self.assertEqual(self.compare(blank)["overall"], "UNVERIFIED")
        self.assertEqual(self.compare(blank, extra={"strict_score":True})["overall"], "FAIL")

    def test_ncc_bound(self):
        for _ in range(10):
            a = self.rng.random((64,64)).astype(np.float32)
            a[:45,:45] = 255
            value = rc.ncc_search(a, self.icon, 0, 0, 60)[2]
            self.assertTrue(-1 <= value <= 1)

    def test_nested(self):
        boxes = [self.box, [85,55,30,30], [90,60,20,20]]
        d = self.compare(self.ref, "--adaptive", boxes=boxes)
        self.assertEqual(d["global_fit"]["scale"], 1)
        self.assertEqual(d["counts"]["PASS"], 3)

    def test_absolute(self):
        shot = np.roll(self.ref, 30, axis=1)
        for flags in [[], ["--no-global"]]:
            d = self.compare(shot, *flags)
            self.assertEqual(d["overall"], "FAIL")
            self.assertEqual(d["elements"][0]["dx"], 30)
            self.assertEqual(d["dx_align"], 0)

    def test_adaptive(self):
        d = self.compare(np.roll(self.ref, 29, axis=1), "--adaptive")
        self.assertEqual(d["dx_align"], -29)
        self.assertEqual(d["elements"][0]["raw_dx"], 29)
        self.assertEqual(d["elements"][0]["dx"], 0)
        self.assertEqual(d["overall"], "UNVERIFIED")

    def test_wide(self):
        wide = np.pad(self.ref, ((0,0),(40,40)))
        d = self.compare(wide, "--adaptive")
        self.assertEqual(d["dx_align"], -40)
        self.assertEqual(d["elements"][0]["dx"], 0)
        self.assertTrue(d["issues"])
        self.assertEqual(self.compare(wide, "--shot-crop", "40,0,240,160")["overall"], "PASS")

    def test_individual_shift(self):
        self.ref[100:140,160:200] = np.flip(self.icon)
        shot = self.ref.copy()
        shot[50:90] = np.roll(shot[50:90], 7, axis=1)
        d = self.compare(shot, boxes=[self.box,[160,100,40,40]])
        self.assertEqual([e["verdict"] for e in d["elements"]], ["WARN","PASS"])

    def test_duplicate(self):
        shot = self.ref.copy()
        self.ref[50:90,130:170] = self.icon
        boxes = [self.box, [130,50,40,40]]
        self.assertEqual(self.compare(self.ref, boxes=boxes)["overall"], "PASS")
        d = self.compare(shot, boxes=boxes)
        self.assertEqual(d["counts"]["UNVERIFIED"], 2)

    def test_distorted_small(self):
        self.ref.fill(0)
        self.ref[50:80,80:110] = self.icon[:30,:30]
        shot = self.ref*0
        shot[50:80,80:116] = np.asarray(Image.fromarray(self.icon[:30,:30]).resize((36,30), Image.BILINEAR))
        d = self.compare(shot, boxes=[[80,50,30,30]])
        e = d["elements"][0]
        self.assertEqual(e["verdict"], "FAIL")
        self.assertGreater(e["aspect"], .07)
        sizes = []
        for folder in ("crops", "crops_matched", "crops_normalized"):
            with Image.open(self.p/folder/e["crop"]) as img:
                sizes.append(img.width)
        self.assertGreater(sizes[1], sizes[2])
        self.assertGreater(sizes[0], sizes[1])

    def test_shifted_crop_contains_both_boxes(self):
        d = self.compare(np.roll(self.ref, 30, axis=1))
        with Image.open(self.p/"crops"/d["elements"][0]["crop"]) as img:
            self.assertEqual(img.width, (2*(40+30+24)+6)*4)

    def test_global_fit(self):
        points = [((x,y), (1.1*x+15, 1.1*y-3)) for x,y in [(10,10),(50,100),(80,40)]]
        self.assertTrue(np.allclose(rc.global_fit(points)[:3], [1.1,15,-3]))
        self.assertEqual(rc.global_fit([((i,i),(50,50)) for i in range(3)])[0], 1.)

    def test_dynamic(self):
        shot = self.ref*0
        d = self.compare(shot, extra={"ignore_score":True})
        self.assertEqual(d["overall"], "UNVERIFIED")

    def test_bad_settings(self):
        for spec in [{"tolerance":{"pos":4}}, {"elements":[{"name":"x","box":[3,3,10,10]}]}]:
            with self.assertRaises(ValueError):
                rc.validate(spec, 8, 8)
        self.assertEqual(self.compare(self.ref, boxes=[])["overall"], "NO-SPEC")

    def test_color(self):
        shot = self.ref.copy()
        self.ref[65:75,95:105] = 60
        shot[65:75,95:105] = 140
        d = self.compare(shot, extra={"colors":[{"at":[100,70],"strict":True}]})
        self.assertEqual(d["overall"], "FAIL")
        self.assertGreater(d["elements"][0]["colors"][0]["deltaE"], 22)


if __name__ == "__main__":
    unittest.main(verbosity=2)
