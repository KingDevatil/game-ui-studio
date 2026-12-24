import io
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile
import remote
import studio
import sync
import test_sync


class Remote(unittest.TestCase):
    setUp = test_sync.Local.setUp

    def test_url(self):
        self.assertEqual(remote.repository('https://github.com/a/b.git/'), 'a/b')
        for url in ('http://github.com/a/b', 'https://x@' + 'github.com/a/b', 'https://github.com/a/..',
                    'https://github.com/a/b?token=x', 'https://github.com.example/a/b'):
            with self.assertRaises(ValueError):
                remote.repository(url)

    def test_archive(self):
        for suffix in ('../bad', 'CON.txt', 'file:stream', '.git/config', 'SKILL.md'):
            data = io.BytesIO()
            with ZipFile(data, 'w') as z:
                z.comment = b'a'*40
                base = 'example-aaaaaaa/skills/layer-studio/'
                z.writestr(base + 'skill.md', b'ok')
                z.writestr(base + suffix, b'invalid')
            with self.assertRaises(ValueError):
                remote.unpack(data, self.root/'out')
            self.assertFalse((self.root/'out').exists())

    def install(self):
        with TemporaryDirectory(dir=self.work) as stage:
            sync.sync(self.root,self.work,Path(stage),self.source,list(studio.HOSTS),
                      external_agy=True,remote=self.root)

    def build(self):
        core = studio.skills(self.source)
        for host in studio.HOSTS:
            files,_ = studio.compose(host, {}, core)
            studio.write_tree(self.root/'plugins'/host/studio.APP,files)

    def test_round_trip(self):
        self.build()
        local = self.root/'.codex/skills'
        studio.write_tree(local/'layer-studio', {'SKILL.md':b'old'})
        self.assertTrue((self.agy/'skills/game-ui-pipeline/SKILL.md').is_file())
        self.install()
        self.assertFalse((self.agy/'skills/game-ui-pipeline').exists())
        self.assertTrue((self.agy/'skills/game-ui-studio/SKILL.md').is_file())
        for folder in (local, self.root/sync.SKILL_ROOT):
            self.assertEqual(studio.snapshot(folder),studio.snapshot(self.source))
        self.install()
        with TemporaryDirectory(dir=self.work) as stage:
            sync.restore(self.root,self.work,Path(stage),False)
        self.assertEqual(studio.snapshot(local),{'layer-studio/SKILL.md':b'old'})
        self.assertTrue((self.agy/'skills/game-ui-pipeline/SKILL.md').is_file())
        self.assertTrue(self.legacy.exists())
        self.assertFalse(self.codex.exists())

    def test_mismatched_versions(self):
        self.build()
        path = self.root/'plugins/antigravity'/studio.APP/studio.MANIFEST
        meta = studio.read_json(path.read_bytes())
        meta['version'] = '1.2.0'
        path.write_bytes(studio.encode(meta))
        with self.assertRaisesRegex(ValueError, '版本不一致'):
            self.install()
        self.assertTrue(self.legacy.exists())

    def test_inconsistent_bundle(self):
        self.build()
        (self.source/'layer-studio/SKILL.md').write_bytes(b'bad')
        with self.assertRaisesRegex(ValueError,'内置技能'):
            self.install()
        self.assertTrue(self.legacy.exists())
        self.assertFalse(self.codex.exists())


if __name__ == '__main__':
    unittest.main()
