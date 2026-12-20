import io
import unittest
from contextlib import redirect_stdout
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

    def test_shortcut_targets(self):
        with patch.object(menu,'run') as call:
            self.drive('4','3','4','0','0')
            self.assertEqual(call.call_args_list[0].args[1][-1], 'menu')
            self.assertEqual(call.call_args_list[1].args[1][-1], r'.\创建桌面快捷方式.cmd')
