"""Black-box tests for the optional prototype helpers."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'


class Tools(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def put(self, name, text):
        path = self.root / name
        path.write_text(text, encoding='utf-8')
        return path

    def invoke(self, name, *args, code=0):
        cmd = ['node'] if name.endswith('.mjs') else [sys.executable, '-B', '-X', 'utf8']
        result = subprocess.run([*cmd, SCRIPTS / name, *map(str, args)], timeout=50,
                                text=True, encoding='utf-8', errors='replace', capture_output=True)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result.stdout

    def test_alpha(self):
        from PIL import Image
        image = Image.new('RGBA', (50, 30))
        path = self.root / '透明.png'
        image.save(path)
        self.assertIsNone(json.loads(self.invoke('inspect_assets.py', path, code=1))['visible'])
        image.paste((10, 20, 70, 255), (4, 6, 24, 18))
        image.putpixel((1, 1), (10, 20, 70, 1))
        image.save(path)
        info = json.loads(self.invoke('inspect_assets.py', path, '--alpha', 16))
        self.assertEqual(info['visible'], [1, 1, 23, 17])
        self.assertEqual(info['threshold_box'], [4, 6, 20, 12])

    def test_package(self):
        page = self.put('index.html', '<link rel="stylesheet" href="ui.css"><img src="a%20b.png?v=2">')
        self.put('ui.css', 'div{background:url("a b.png")}')
        self.put('a b.png', 'path check only')
        self.invoke('check_delivery.py', self.root)
        self.put('ui.css', 'div{background:url(missing.png)}')
        page.write_text('<img id="a" src="../asset"><p id="a"></p><img src="https://example.invalid/a">',encoding='utf-8')
        report = json.loads(self.invoke('check_delivery.py', self.root, code=1))
        self.assertEqual({x[1] for x in report['issues']}, {'duplicate-id','outside-package','missing'})
        self.assertEqual(report['review'][0][1], 'external')

    def test_asset_review(self):
        self.put('index.html', '<img src="data:image/png;base64,ABC"><svg><linearGradient/></svg>'
                 '<div style="background:conic-gradient(red,blue)"></div>')
        self.put('art.svg', '<svg><radialGradient id="light"/></svg>')
        self.put('ui.css', '/* radial-gradient(red,blue) */ div{background:linear-gradient(red,blue)}')
        report = json.loads(self.invoke('check_delivery.py', self.root, code=3))
        self.assertEqual(report['pages'], 1)
        self.assertEqual(sorted(row[1] for row in report['review']), ['gradient'] * 4 + ['inline-image'])
        self.assertNotIn('ABC', str(report))

    def test_css_import(self):
        self.put('index.html', '<link rel="stylesheet" href="a.css">')
        self.put('a.css', """@import url("b.css"); @import url(c.css);
                            @import '中文 样式.css' screen; /* url(fake.png) */""")
        for name in ('b.css', 'c.css', '中文 样式.css'):
            self.put(name, '')
        self.invoke('check_delivery.py', self.root)
        self.put('a.css', """@import url('缺失.css'); @import url(d.css);""")
        text = self.invoke('check_delivery.py', self.root, code=1)
        self.assertEqual([item[2] for item in json.loads(text)['issues']], ['缺失.css', 'd.css'])
        self.assertIn('缺失.css', text)

    def test_resource_classification(self):
        self.put('index.html', r'<img src="\\server\share\a.png"><img src="C:rel\a.png">')
        report = json.loads(self.invoke('check_delivery.py', self.root, code=1))
        self.assertEqual([i[1] for i in report['issues']], ['machine-path'] * 2)
        self.put('index.html', '<a href="https://example.invalid/">link</a><img src="//example.invalid/b"><img src="/a">')
        report = json.loads(self.invoke('check_delivery.py', self.root, code=3))
        self.assertFalse(report['issues'])
        self.assertEqual([i[1] for i in report['review']], ['external', 'external', 'root-relative'])

    def test_decimal_boundary(self):
        ref = self.put('ref.json', '{"按钮":[100.1,2.0,100,40]}')
        actual = self.put('actual.json', '{"按钮":[100.3,2.0,100,40]}')
        args = ['compare_layout.py', ref, actual, '--tolerance', '0.2']
        text = self.invoke(*args)
        self.assertEqual(json.loads(text)['elements'][0]['delta'][0], 0.2)
        self.assertIn('按钮', text)
        self.put('actual.json', '{"按钮":[100.3000000001,2,100,40]}')
        self.invoke(*args, code=1)
        self.invoke(*args[:-1], 'NaN', code=2)

    def test_layout(self):
        ref = self.put('ref.json', '{"图":[5,4,50,20]}')
        actual = self.put('actual.json', '{"图":[3,5,50,20]}')
        args = ['compare_layout.py',ref,actual,'--tolerance']
        self.invoke(*args, 2)
        report = json.loads(self.invoke(*args, 1, code=1))
        self.assertEqual(report['elements'][0]['delta'], [-2,1,0,0])
        self.put('actual.json', '{"new":[0,0,2,2]}')
        report = json.loads(self.invoke(*args, 2, code=1))
        self.assertEqual({r['status'] for r in report['elements']}, {'missing','extra'})
        self.put('actual.json', '{}')
        self.invoke(*args, 2, code=2)

    @unittest.skipUnless(os.getenv('RUN_BROWSER_TESTS') == '1', 'requires Playwright')
    def test_browser(self):
        page = self.put('index.html', '<meta charset="utf-8"><title>原型</title><button>确认</button>')
        def check(folder, code):
            out = self.root / folder
            self.invoke('check_prototype.mjs', page, out, 480, 320, code=code)
            self.assertTrue((out/'screenshot.png').is_file())
            return json.loads((out/'report.json').read_text(encoding='utf-8'))
        clean = check('clean', 0)
        self.assertEqual((clean['title'], clean['controls'], clean['issues']), ('原型',1,[]))
        self.put('index.html', '<form id="x"><input name="id"></form><img id="x" src="missing.png"><script>throw Error("fault")</script>')
        bad = check('bad', 1)
        self.assertEqual(bad['duplicateIds'], ['x'])
        self.assertEqual(bad['brokenImages'], 1)
        self.assertTrue(any('fault' in issue for issue in bad['issues']))

    @unittest.skipUnless(os.getenv('RUN_BROWSER_TESTS') == '1', 'requires Playwright')
    def test_browser_launch_error(self):
        page = self.put('index.html', '<title>test</title>')
        out = self.root / 'failed'
        with patch.dict(os.environ, BROWSER_PATH=str(self.root / 'missing-browser')):
            self.invoke('check_prototype.mjs', page, out, 480, 320, code=2)
        self.assertFalse(out.exists())

    @unittest.skipUnless(os.getenv('RUN_BROWSER_TESTS') == '1', 'requires Playwright')
    def test_loopback_nested_evidence(self):
        self.put('index.html', '<link rel="icon" href="data:,"><title>local</title>')
        handler = partial(SimpleHTTPRequestHandler, directory=str(self.root))
        out = self.root / 'evidence' / 'run01'
        with ThreadingHTTPServer(('127.0.0.1', 0), handler) as server:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                args = ['check_prototype.mjs', f'http://127.0.0.1:{server.server_port}/', out, 480, 320]
                self.invoke(*args)
                evidence = out / 'report.json'
                self.assertEqual(json.loads(evidence.read_text(encoding='utf-8'))['title'], 'local')
                stamp = evidence.stat().st_mtime_ns
                self.invoke(*args, code=2)
                self.assertEqual(evidence.stat().st_mtime_ns, stamp)
            finally:
                server.shutdown()
                thread.join()


if __name__ == '__main__':
    unittest.main(verbosity=2)
