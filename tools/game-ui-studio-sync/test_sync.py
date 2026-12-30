"""Exercise changes and rollbacks in an isolated home, never the installed plugins."""
import io
import json
import os
from contextlib import redirect_stdout
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile
import studio
import sync


class Local(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / '中文 测试'
        self.work = self.root / 'work'
        self.work.mkdir(parents=True)
        self.source = self.root / 'skills'
        for name in studio.CORES:
            here = self.source / name
            here.mkdir(parents=True)
            (here / 'SKILL.md').write_text(f'---\nname: {name}\ndescription: 说明\n---\n',encoding='utf8')
        for rel in ('layer-studio/references/slot-placement.md','layer-studio/references/game-ui.md',
                    'interactive-prototype-studio/references/verification.md',
                    'interactive-prototype-studio/references/handoff.md',
                    'interactive-prototype-studio/references/work-record.md'):
            item = self.source / rel
            item.parent.mkdir(parents=True, exist_ok=True)
            item.write_bytes(b'test fixture')
        self.codex = self.root / '.codex/plugins' / studio.APP
        self.legacy = self.codex.with_name(studio.OLD)
        self.agy = self.root / '.gemini/config/plugins' / studio.APP
        for host, dest in [('codex',self.legacy), ('antigravity',self.agy)]:
            shutil.copytree(studio.ROOT / 'templates' / host, dest)
            for file in dest.rglob('plugin.json'):
                meta = json.loads(file.read_text(encoding='utf8'))
                meta.update(name=dest.name,version='0.1.1' if host == 'codex' else '1.0.0')
                file.write_bytes(studio.encode(meta))
            for name in ('codex-layer-studio', 'interactive-prototype-studio'):
                d = dest / 'skills' / name
                d.mkdir(parents=True)
                (d / 'stale').write_bytes(b'obsolete')
            (dest / 'private-note.md').write_text('retained',encoding='utf8')
        old_entry = self.agy / 'skills' / 'game-ui-pipeline'
        old_entry.mkdir(parents=True)
        (old_entry / 'SKILL.md').write_text('---\nname: game-ui-pipeline\ndescription: Old\n---\n', encoding='utf8')
        (self.legacy / 'skills' / studio.APP).rename(self.legacy / 'skills' / studio.OLD)

    def apply(self, restore=False, dry=False, hosts=('codex','antigravity'), keep=1, all_skills=False):
        with tempfile.TemporaryDirectory(dir=self.work) as tmp, redirect_stdout(io.StringIO()), \
             patch.object(sync,'agy_validate'):
            if restore:
                sync.restore(self.root,self.work,Path(tmp),dry,keep=keep)
            else:
                sync.sync(self.root,self.work,Path(tmp),self.source,hosts,dry,keep=keep,all_skills=all_skills)

    def test_upgrade_codex_prompts(self):
        for path in (studio.MANIFEST, studio.COMPAT):
            source = self.legacy / path
            data = studio.read_json(source.read_bytes())
            data['description'] = 'old'
            owner = data if path == studio.COMPAT else data['extensions']['com.openai']
            owner['interface'].update(defaultPrompt=['old'], displayName='local')
            source.write_bytes(studio.encode(data))
        self.apply(hosts=('codex',))
        for path in (studio.MANIFEST, studio.COMPAT):
            data = studio.read_json((self.codex / path).read_bytes())
            default = studio.read_json((studio.ROOT / 'templates' / 'codex' / path).read_bytes())
            self.assertEqual(data['description'], default['description'])
            owner = data if path == studio.COMPAT else data['extensions']['com.openai']
            expected = default if path == studio.COMPAT else default['extensions']['com.openai']
            self.assertEqual(owner['interface']['defaultPrompt'], expected['interface']['defaultPrompt'])
            self.assertEqual(owner['interface']['displayName'], 'local')

    def test_independent_skills_and_restore(self):
        dest = self.root / sync.SKILL_ROOT
        dest.mkdir(parents=True)
        (dest/'local.zip').write_bytes(b'untouched')
        extra = self.source/'extra-demo'
        extra.mkdir()
        (extra/'SKILL.md').write_text('---\nname: extra-demo\ndescription: Extra\n---\n', encoding='utf8')
        (extra/'test.zip').write_bytes(b'skip')
        (self.source/'.system').mkdir()
        (self.source/'.system/SKILL.md').write_bytes(b'bad')
        self.apply()
        self.assertEqual({p.name for p in dest.iterdir() if p.is_dir()}, set(studio.CORES))
        old = studio.snapshot(self.agy)
        self.apply(hosts=(),all_skills=True,dry=True)
        self.assertFalse((dest/'extra-demo').exists())
        self.apply(hosts=(),all_skills=True)
        self.assertEqual(set(studio.snapshot(dest/'extra-demo')),{'SKILL.md'})
        self.assertEqual(studio.snapshot(self.agy),old)
        self.apply(restore=True)
        self.assertFalse((dest/'extra-demo').exists())
        self.assertEqual((dest/'local.zip').read_bytes(),b'untouched')

    def test_mirror_existing_skill(self):
        dest = self.root / sync.SKILL_ROOT / 'layer-studio'
        shutil.copytree(self.source/'layer-studio',dest)
        (dest/'obsolete').write_bytes(b'old')
        old = studio.snapshot(dest)
        self.apply(hosts=('codex',))
        self.assertEqual(studio.snapshot(dest),old)
        self.apply(hosts=())
        self.assertEqual(studio.snapshot(dest),studio.snapshot(self.source/'layer-studio'))
        self.apply(restore=True)
        self.assertEqual(studio.snapshot(dest),old)

    def test_skill_failure_restores_both_plugins(self):
        orig = sync.move
        dest = self.root / sync.SKILL_ROOT
        before = [studio.snapshot(d) for d in (self.legacy,self.agy)]
        def fail(src,dst):
            if dst == dest/'ui-reference-regression':
                raise OSError('skill error')
            orig(src,dst)
        with patch.object(sync,'move',side_effect=fail), self.assertRaises(OSError):
            self.apply()
        self.assertEqual([studio.snapshot(d) for d in (self.legacy,self.agy)],before)
        self.assertFalse(list(dest.iterdir()))

    def test_keep_one_and_restore(self):
        self.apply()
        first = sync.latest(self.work)
        before = studio.snapshot(self.codex)
        (self.source/'layer-studio/new.md').write_bytes(b'new')
        self.apply()
        second = sync.latest(self.work)
        self.assertFalse(first.exists())
        self.assertEqual([second], list(second.parent.iterdir()))
        self.apply(restore=True)
        self.assertFalse(second.exists())
        self.assertEqual(studio.snapshot(self.codex), before)
        self.assertEqual(len(list(second.parent.iterdir())), 1)

    def test_keep_two_no_cleanup_on_failure_noop_preview(self):
        for n in range(3):
            (self.source/'layer-studio/file.md').write_text(str(n),encoding='utf8')
            self.apply(keep=2)
        prior = sorted((self.work/'backups').iterdir())
        self.assertEqual(len(prior), 2)
        self.apply()
        self.apply(dry=True)
        with self.assertRaises(ValueError):
            self.apply(keep=0)
        (self.source/'layer-studio/SKILL.md').write_bytes(b'bad')
        with self.assertRaises(ValueError):
            self.apply()
        self.assertEqual(sorted((self.work/'backups').iterdir()),prior)

    def test_protect_changed_and_foreign_backups(self):
        self.apply()
        first = sync.latest(self.work)
        item = first/'codex/private-note.md'
        item.write_bytes(b'edited')
        foreign = first.parent/'20000101-000000-000001'
        foreign.mkdir()
        (foreign/'complete').touch()
        (foreign/'record.json').write_bytes(b'{}')
        (self.source/'layer-studio/new.md').write_bytes(b'new')
        self.apply()
        self.assertEqual(item.read_bytes(),b'edited')
        self.assertTrue(foreign.is_dir())
        self.assertNotEqual(sync.latest(self.work),first)

    def test_cli_two_accounts(self):
        repo_skills = (studio.ROOT / '../../skills').resolve()
        expected = {name: studio.snapshot(repo_skills / name, source=True) for name in studio.CORES}
        for name in ('林 小雨', 'Alice 02'):
            home = self.root / name
            env = dict(os.environ, HOME=str(home), USERPROFILE=str(home))
            result = subprocess.run([sys.executable,'-B','-X','utf8',str(studio.ROOT/'sync.py'),
                                     '--external-agy-check'], cwd=self.work,env=env,encoding='utf8',
                                    capture_output=True,timeout=40)
            self.assertEqual(result.returncode,0,result.stdout + result.stderr)
            self.assertIn(name,result.stdout)
            self.assertIn(str(repo_skills),result.stdout)
            for base,_ in studio.HOSTS.values():
                self.assertTrue((home/base/studio.APP/'plugin.json').is_file())
            for skill_root in (home/'.codex/skills', home/sync.SKILL_ROOT):
                for core_name, files in expected.items():
                    self.assertEqual(studio.snapshot(skill_root/core_name), files)
            data = home/'Tools/game-ui-studio-sync'
            self.assertTrue(sync.latest(data))
            self.assertEqual(len(list((data/'dist').glob('*.zip'))),2)

    def test_migrate_noop_restore(self):
        before = [studio.snapshot(d) for d in (self.legacy,self.agy)]
        self.apply(dry=True)
        self.assertFalse(self.codex.exists())
        self.assertFalse((self.work/'dist').exists())
        self.apply()
        self.assertFalse(self.legacy.exists())
        last = sync.latest(self.work)
        for d in [self.codex,self.agy]:
            self.assertFalse(list(d.rglob('stale')))
            self.assertFalse((d/'skills/game-ui-pipeline').exists())
            self.assertTrue((d/'skills/game-ui-studio/SKILL.md').is_file())
            self.assertTrue((d/'private-note.md').exists())
            self.assertEqual(studio.read_json((d/'plugin.json').read_bytes())['name'],studio.APP)
        for path in (self.work/'dist').glob('*.zip'):
            with ZipFile(path) as bundle:
                self.assertIn('plugin.json',bundle.namelist())
                self.assertIn('skills/layer-studio/SKILL.md',bundle.namelist())
        self.apply()
        self.assertEqual(sync.latest(self.work),last)
        self.apply(restore=True)
        self.assertEqual([studio.snapshot(d) for d in (self.legacy,self.agy)],before)
        self.assertFalse(self.codex.exists())

    def test_change_only_one_and_prune(self):
        self.apply()
        old = studio.snapshot(self.agy)
        major, minor, patch = studio.version(studio.read_json(old[studio.MANIFEST])['version'])
        path = self.source / 'layer-studio'
        (path/'new.md').write_bytes(b'file')
        (path/'test.zip').write_bytes(b'skip')
        self.apply(hosts=('codex',))
        self.assertEqual(studio.snapshot(self.agy),old)
        self.assertFalse((self.codex/'skills/layer-studio/test.zip').exists())
        self.assertEqual(studio.read_json((self.codex/studio.COMPAT).read_bytes())['version'],f'{major}.{minor}.{patch+1}')
        (path/'new.md').unlink()
        self.apply()
        self.assertFalse((self.codex/'skills/layer-studio/new.md').exists())

        for file in (self.codex/studio.COMPAT, self.codex/studio.MANIFEST, self.agy/studio.MANIFEST):
            self.assertEqual(studio.read_json(file.read_bytes())['version'], f'{major}.{minor}.{patch+2}')
        last = sync.latest(self.work)
        self.apply()
        self.assertEqual(sync.latest(self.work), last)

    def test_no_change_on_invalid_source(self):
        (self.source/'layer-studio/SKILL.md').write_bytes(b'wrong')
        with self.assertRaises(ValueError):
            self.apply()
        self.assertTrue(self.legacy.exists())
        self.assertFalse(self.codex.exists())

    def test_broken_reference(self):
        (self.source/'layer-studio/links.md').write_bytes(b'[link](absent.md)')
        with self.assertRaisesRegex(ValueError,'断链'):
            self.apply()

    def test_duplicate_directories(self):
        self.codex.mkdir()
        with self.assertRaisesRegex(ValueError,'并存'):
            self.apply()

    def test_rollback_second_host_failure(self):
        orig = sync.move
        before = [studio.snapshot(d) for d in (self.legacy,self.agy)]
        def fail(src,dst):
            if dst == self.agy and src.name == studio.APP:
                raise OSError('second host')
            orig(src,dst)
        with patch.object(sync,'move',side_effect=fail), self.assertRaises(OSError):
            self.apply()
        self.assertEqual([studio.snapshot(d) for d in (self.legacy,self.agy)],before)
        self.assertFalse(self.codex.exists())

    def test_restore_protects_edits(self):
        self.apply()
        (self.agy/'note').write_bytes(b'modified')
        with self.assertRaisesRegex(ValueError,'本地改动'):
            self.apply(restore=True)
        self.assertTrue(self.codex.is_dir())

    def test_agy_cli_windows(self):
        exe = self.root / 'LocalApp' / 'agy' / 'bin' / 'agy.exe'
        exe.parent.mkdir(parents=True)
        exe.write_bytes(b'fake')
        with patch.object(studio.sys, 'platform', 'win32'), \
             patch.dict(os.environ, {'LOCALAPPDATA': str(self.root / 'LocalApp')}, clear=False), \
             patch.object(studio.shutil, 'which', return_value=None):
            self.assertEqual(studio.agy_cli(), str(exe))

    def test_agy_cli_macos_fallback_and_which(self):
        fake_home = self.root / 'mac-home'
        agy = fake_home / '.local' / 'bin' / 'agy'
        agy.parent.mkdir(parents=True)
        agy.write_text('#!/bin/sh\n', encoding='utf8')
        agy.chmod(0o755)
        with patch.object(studio.sys, 'platform', 'darwin'), \
             patch.object(studio.shutil, 'which', return_value='/opt/custom/agy'):
            self.assertEqual(studio.agy_cli(), '/opt/custom/agy')
        with patch.object(studio.sys, 'platform', 'darwin'), \
             patch.object(studio.shutil, 'which', return_value=None), \
             patch.object(studio.Path, 'home', return_value=fake_home), \
             patch.object(studio.os, 'access', side_effect=lambda p, m: Path(p) == agy):
            self.assertEqual(studio.agy_cli(), str(agy))

    def test_cli_home_only_on_posix(self):
        if os.name == 'nt':
            self.skipTest('POSIX HOME-only test')
        home = self.root / '仅 HOME 用户'
        env = dict(os.environ, HOME=str(home))
        env.pop('USERPROFILE', None)
        env.pop('LOCALAPPDATA', None)
        result = subprocess.run([sys.executable, '-B', '-X', 'utf8', str(studio.ROOT / 'sync.py'),
                                 '--dry-run', '--external-agy-check'],
                                cwd=self.work, env=env, encoding='utf8',
                                capture_output=True, timeout=40)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn(str(home), result.stdout)


if __name__ == '__main__':
    unittest.main(verbosity=2)
