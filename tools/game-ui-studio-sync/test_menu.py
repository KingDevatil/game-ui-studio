import io
import os
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch
import menu


class Menu(unittest.TestCase):
    def setUp(self):
        menu.HISTORY.clear()
        self.addCleanup(menu.HISTORY.clear)
        self.out = io.StringIO()
        ctx = redirect_stdout(self.out)
        ctx.__enter__()
        self.addCleanup(ctx.__exit__, None, None, None)

    def drive(self, *keys):
        with patch('builtins.input', side_effect=keys):
            menu.main()

    def test_preview_and_cancel(self):
        with patch.object(menu,'execute') as call:
            self.drive('bad','1','5','1','2','','0','0','0')
            self.assertEqual(call.call_count,1)
            self.assertEqual(call.call_args.args[1][-4:], ['--target','skills','--all-skills','--dry-run'])

    def test_remote_source(self):
        with patch.object(menu,'execute') as call:
            self.drive('2','5','https://github.com/example/repo','2','2','y','0','0','0')
            self.assertEqual(call.call_args.args[1], ['--github','https://github.com/example/repo','--target','codex'])

    def test_restore_requires_preview(self):
        with patch.object(menu,'execute',side_effect=[False,True,True,True]) as call:
            self.drive('3','3','3','n','3','Y','0','0')
            self.assertEqual([c.args[1] for c in call.call_args_list],
                             [['--restore','--dry-run']]*3 + [['--restore']])

    def test_failed_command_history(self):
        self.assertFalse(menu.run('模拟错误', [*menu.PYTHON,'-c',"print('example');raise SystemExit(2)"]))
        self.drive('5','1','0')
        self.assertEqual(self.out.getvalue().count('example'),2)
        self.assertIn('退出码 2',self.out.getvalue())

    def test_shortcut_targets_windows(self):
        with patch.object(menu.sys, 'platform', 'win32'), patch.object(menu,'run') as call:
            self.drive('4','3','4','0','0')
            self.assertEqual(call.call_args_list[0].args[1], ['cmd.exe','/d','/c',r'.\创建桌面快捷方式.cmd','menu'])
            self.assertEqual(call.call_args_list[1].args[1], ['cmd.exe','/d','/c',r'.\创建桌面快捷方式.cmd'])

    def test_shortcut_targets_macos(self):
        script = str(menu.ROOT / '创建桌面快捷方式.command')
        with patch.object(menu.sys, 'platform', 'darwin'), patch.object(menu,'run') as call:
            self.drive('4','3','4','0','0')
            self.assertEqual(call.call_args_list[0].args[1], ['/bin/sh', script, 'menu'])
            self.assertEqual(call.call_args_list[1].args[1], ['/bin/sh', script])

    def test_macos_desktop_shortcut_script(self):
        if os.name == 'nt':
            self.skipTest('macOS/POSIX shell script test')
        script = menu.ROOT / '创建桌面快捷方式.command'
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / '中文 用户'
            desktop = home / 'Desktop'
            desktop.mkdir(parents=True)
            env = dict(os.environ, HOME=str(home), STUDIO_NO_PAUSE='1')
            res = subprocess.run(['/bin/sh', str(script)], env=env, capture_output=True,
                                 encoding='utf8', timeout=15)
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            default_link = desktop / '更新游戏 UI 工作台.command'
            self.assertTrue(default_link.is_file() and os.access(default_link, os.X_OK))
            self.assertIn('一键更新.command', default_link.read_text(encoding='utf8'))
            again = subprocess.run(['/bin/sh', str(script)], env=env, capture_output=True,
                                   encoding='utf8', timeout=15)
            self.assertEqual(again.returncode, 0, again.stdout + again.stderr)
            self.assertIn('已指向本工具', again.stdout)
            res_menu = subprocess.run(['/bin/sh', str(script), 'menu'], env=env, capture_output=True,
                                      encoding='utf8', timeout=15)
            self.assertEqual(res_menu.returncode, 0, res_menu.stdout + res_menu.stderr)
            menu_link = desktop / '游戏 UI 工作台维护菜单.command'
            self.assertTrue(menu_link.is_file() and os.access(menu_link, os.X_OK))
            self.assertIn('维护菜单.command', menu_link.read_text(encoding='utf8'))
            # Refuse to overwrite an unrelated file with the same name.
            default_link.write_text('#!/bin/sh\necho custom\n', encoding='utf8')
            conflict = subprocess.run(['/bin/sh', str(script)], env=env, capture_output=True,
                                      encoding='utf8', timeout=15)
            self.assertNotEqual(conflict.returncode, 0)
            self.assertIn('custom', default_link.read_text(encoding='utf8'))
            # Refuse to overwrite an unrelated file that merely contains the marker substring.
            tricky = '#!/bin/sh\n# note: # game-ui-studio-sync shortcut\necho keep-me\n'
            default_link.write_text(tricky, encoding='utf8')
            conflict2 = subprocess.run(['/bin/sh', str(script)], env=env, capture_output=True,
                                       encoding='utf8', timeout=15)
            self.assertNotEqual(conflict2.returncode, 0)
            self.assertEqual(default_link.read_text(encoding='utf8'), tricky)
            # Restore executable permission when an owned shortcut was changed to 0644.
            menu_link.chmod(0o644)
            self.assertFalse(os.access(menu_link, os.X_OK))
            restore_perm = subprocess.run(['/bin/sh', str(script), 'menu'], env=env,
                                          capture_output=True, encoding='utf8', timeout=15)
            self.assertEqual(restore_perm.returncode, 0, restore_perm.stdout + restore_perm.stderr)
            self.assertIn('已指向本工具', restore_perm.stdout)
            self.assertTrue(os.access(menu_link, os.X_OK))
            self.assertEqual(menu_link.stat().st_mode & 0o777, 0o755)
            # Migrate a valid owned shortcut pointing to an old directory path.
            old_owned = "#!/bin/sh\n# game-ui-studio-sync shortcut\nexec /bin/sh '/old/dir/一键更新.command' \"$@\"\n"
            default_link.write_text(old_owned, encoding='utf8')
            default_link.chmod(0o444)
            migrated = subprocess.run(['/bin/sh', str(script)], env=env,
                                      capture_output=True, encoding='utf8', timeout=15)
            self.assertEqual(migrated.returncode, 0, migrated.stdout + migrated.stderr)
            self.assertIn(str(menu.ROOT / '一键更新.command'), default_link.read_text(encoding='utf8'))
            self.assertEqual(default_link.stat().st_mode & 0o777, 0o755)
            # A hard link shares the same inode and must not be migrated in place.
            default_link.write_text(old_owned, encoding='utf8')
            alias = desktop / 'linked-shortcut.command'
            os.link(default_link, alias)
            shared = subprocess.run(['/bin/sh', str(script)], env=env,
                                    capture_output=True, encoding='utf8', timeout=15)
            self.assertNotEqual(shared.returncode, 0)
            self.assertEqual(alias.read_text(encoding='utf8'), old_owned)
            # Reject symlink without modifying target.
            victim = Path(tmp) / 'victim.sh'
            victim.write_text('#!/bin/sh\necho victim\n', encoding='utf8')
            default_link.unlink()
            default_link.symlink_to(victim)
            sym_res = subprocess.run(['/bin/sh', str(script)], env=env,
                                     capture_output=True, encoding='utf8', timeout=15)
            self.assertNotEqual(sym_res.returncode, 0)
            self.assertTrue(default_link.is_symlink())
            self.assertEqual(victim.read_text(encoding='utf8'), '#!/bin/sh\necho victim\n')

    def run_shortcut_writer(self, dest):
        script = menu.ROOT / '创建桌面快捷方式.command'
        source = script.read_text(encoding='utf8').split("<<'PY'\n", 1)[1].split('\nPY\n', 1)[0]
        argv = ['shortcut', str(dest), str(menu.ROOT / '一键更新.command'),
                '一键更新.command', '# game-ui-studio-sync shortcut']
        with patch.object(menu.sys, 'argv', argv), patch('signal.signal'), redirect_stderr(io.StringIO()):
            exec(compile(source, str(script), 'exec'), {'__name__': '__main__'})

    @unittest.skipIf(os.name == 'nt', 'macOS/POSIX shell script test')
    def test_macos_shortcut_first_create_preserves_concurrent_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            desktop = Path(tmp)
            dest = desktop / '更新游戏 UI 工作台.command'
            concurrent = b'#!/bin/sh\necho independently created\n'
            original_link = os.link

            def publish_after_competing_create(source, target):
                with dest.open('xb') as handle:
                    handle.write(concurrent)
                original_link(source, target)

            with patch('os.link', side_effect=publish_after_competing_create) as publish:
                with self.assertRaises(SystemExit) as failure:
                    self.run_shortcut_writer(dest)
            self.assertEqual(failure.exception.code, 1)
            publish.assert_called_once()
            self.assertEqual(dest.read_bytes(), concurrent)
            self.assertEqual(list(desktop.iterdir()), [dest])

    @unittest.skipIf(os.name == 'nt', 'macOS/POSIX shell script test')
    def test_macos_shortcut_migration_preserves_concurrent_replacement(self):
        with tempfile.TemporaryDirectory() as tmp:
            desktop = Path(tmp)
            dest = desktop / '更新游戏 UI 工作台.command'
            original = desktop / 'renamed-original.command'
            replacement = desktop / 'independent-save.command'
            previous = ("#!/bin/sh\n# game-ui-studio-sync shortcut\n"
                        "exec /bin/sh '/old/dir/一键更新.command' \"$@\"\n").encode('utf8')
            dest.write_bytes(previous)
            dest.chmod(0o644)
            replacement.write_bytes(b'#!/bin/sh\necho independently replaced\n')
            replacement.chmod(0o600)
            replacement_inode = replacement.stat().st_ino
            original_write = os.pwrite

            def write_after_competing_replace(fd, data, offset):
                if replacement.exists():
                    dest.rename(original)
                    replacement.replace(dest)
                return original_write(fd, data, offset)

            with patch('os.pwrite', side_effect=write_after_competing_replace):
                with self.assertRaises(SystemExit) as failure:
                    self.run_shortcut_writer(dest)
            self.assertEqual(failure.exception.code, 1)
            self.assertEqual(dest.read_bytes(), b'#!/bin/sh\necho independently replaced\n')
            self.assertEqual(dest.stat().st_ino, replacement_inode)
            self.assertEqual(dest.stat().st_mode & 0o777, 0o600)
            self.assertEqual(original.read_bytes(), previous)
            self.assertEqual(original.stat().st_mode & 0o777, 0o644)
            self.assertCountEqual(desktop.iterdir(), [dest, original])

    @unittest.skipIf(os.name == 'nt', 'macOS/POSIX shell script test')
    def test_macos_shortcut_restores_failed_migration(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / '更新游戏 UI 工作台.command'
            previous = ("#!/bin/sh\n# game-ui-studio-sync shortcut\n"
                        "exec /bin/sh '/old/dir/一键更新.command' \"$@\"\n").encode('utf8')
            dest.write_bytes(previous)
            dest.chmod(0o644)
            original_write = os.pwrite
            writes = 0

            def short_then_restore(fd, data, offset):
                nonlocal writes
                writes += 1
                return original_write(fd, data[:8] if writes == 1 else data, offset)

            with patch('os.pwrite', side_effect=short_then_restore):
                with self.assertRaises(SystemExit) as failure:
                    self.run_shortcut_writer(dest)
            self.assertEqual(failure.exception.code, 1)
            self.assertEqual(dest.read_bytes(), previous)
            self.assertEqual(dest.stat().st_mode & 0o777, 0o644)

    @unittest.skipIf(os.name == 'nt', 'macOS/POSIX shell script test')
    def test_macos_shortcut_permission_failure_keeps_destination(self):
        with tempfile.TemporaryDirectory() as tmp:
            desktop = Path(tmp)
            dest = desktop / '更新游戏 UI 工作台.command'
            for existing in (False, True):
                with self.subTest(existing=existing):
                    if existing:
                        self.run_shortcut_writer(dest)
                        dest.chmod(0o644)
                        before = dest.read_bytes()
                    with patch('os.fchmod', side_effect=PermissionError):
                        with self.assertRaises(SystemExit) as failure:
                            self.run_shortcut_writer(dest)
                    self.assertEqual(failure.exception.code, 1)
                    if existing:
                        self.assertEqual(dest.read_bytes(), before)
                        self.assertEqual(dest.stat().st_mode & 0o777, 0o644)
                    self.assertEqual(list(desktop.iterdir()), [dest] if existing else [])

    def test_macos_command_scripts_ignore_cdpath(self):
        if os.name == 'nt':
            self.skipTest('macOS/POSIX shell script test')
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / 'cdpath-home'
            desktop = home / 'Desktop'
            desktop.mkdir(parents=True)
            env = dict(os.environ, HOME=str(home), STUDIO_NO_PAUSE='1',
                       CDPATH=str(menu.ROOT.parent))
            res = subprocess.run(['/bin/sh', f'{menu.ROOT.name}/创建桌面快捷方式.command'],
                                 cwd=menu.ROOT.parent, env=env, capture_output=True,
                                 encoding='utf8', timeout=15)
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertEqual(res.stdout.strip(), str(desktop / '更新游戏 UI 工作台.command'))
            preview = subprocess.run(['/bin/sh', f'{menu.ROOT.name}/预览差异.command',
                                      '--external-agy-check'],
                                     cwd=menu.ROOT.parent, env=env, capture_output=True,
                                     encoding='utf8', timeout=30)
            self.assertEqual(preview.returncode, 0, preview.stdout + preview.stderr)
