"""Interactive console for the same commands used by the standalone launchers."""
from collections import deque
from datetime import datetime
import os
from pathlib import Path
import subprocess
import sys

from remote import repository
from studio import APP, ROOT, HOSTS, read_json
from sync import latest, user_paths, verify_backup

PYTHON = [sys.executable, '-B', '-X', 'utf8', '-u']
HISTORY = deque(maxlen=10)


def choose(title, options, back='返回上级'):
    print(f'\n── {title} ──')
    for i, option in enumerate(options, 1):
        print(f'  {i}  {option}')
    print(f'  0  {back}')
    while True:
        key = input('请选择 > ').strip()
        if key in {str(i) for i in range(len(options)+1)}:
            return int(key)
        print('请输入菜单中列出的数字。')


def confirm(label):
    return input(f'{label}，确认执行？[y/N] ').strip().lower() == 'y'


def run(label, command):
    print(f'\n▶ {label}', flush=True)
    lines = deque(maxlen=500)
    try:
        with subprocess.Popen(command, cwd=ROOT, env=dict(os.environ, STUDIO_NO_PAUSE='1'),
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, encoding='utf8', errors='replace') as child:
            for line in child.stdout:
                print(line, end='', flush=True)
                lines.append(line)
            code = child.wait()
    except OSError as exc:
        lines.append(str(exc))
        print(exc)
        code = 1
    status = '成功' if code == 0 else f'失败，退出码 {code}'
    summary = f'{datetime.now():%H:%M:%S}  {label}  [{status}]'
    print('\n' + summary)
    HISTORY.appendleft((summary, ''.join(lines)))
    return code == 0


def execute(label, args):
    return run(label, [*PYTHON, 'sync.py', *args])


def settings():
    return read_json((ROOT/'settings.json').read_bytes())


def updates(github):
    title = 'GitHub 更新' if github else '本地同步'
    scopes = (['双端插件和各自三项技能', 'Codex 插件和三项技能', 'Antigravity 插件和三项技能',
               '仅两端独立技能（三项）'] if github else
              ['双端插件和各自三项技能', 'Codex 插件和三项技能', 'Antigravity 插件和三项技能',
               '仅两端独立技能（三项）', '独立技能（Antigravity 全量 / Codex 三项）'])
    source = settings()['github' if github else 'source']
    while True:
        print(f'\n当前来源  {source}')
        scope = choose(title, [*scopes, '切换本次来源'])
        if not scope:
            return
        if scope > len(scopes):
            value = input('输入仓库 HTTPS 地址 > ' if github else '输入技能目录路径 > ').strip().strip('"')
            if value:
                if github:
                    repository(value)
                else:
                    value = str(Path(value).expanduser().resolve())
                    if not Path(value).is_dir():
                        print('目录不存在，保留原来源。')
                        continue
                source = value
            continue
        target = ('all', 'codex', 'antigravity', 'skills', 'skills')[scope-1]
        args = ['--github' if github else '--source', source, '--target', target]
        if scope == 5:
            args.append('--all-skills')
        label = title + ' / ' + scopes[scope-1]
        external = False
        while True:
            print(f'\n来源  {source}')
            actions = ['预览差异', '执行更新']
            if target in ('antigravity','all'):
                actions.append('宿主验收方式  ' + ('外部验收，切回自动' if external else '自动，切换至外部验收'))
            action = choose(label, actions)
            if not action:
                break
            if action == 3:
                external = not external
                continue
            flags = ['--external-agy-check'] if external else []
            if action == 1:
                execute('预览 / ' + label, args + flags + ['--dry-run'])
            elif confirm('将按最新来源更新所选目录，同名内容可能被覆盖'):
                execute(label, args + flags)
            else:
                print('已取消。')


def backups():
    while True:
        key = choose('备份与回退', ['查看备份记录', '预览回退', '回退上次更新'])
        if not key:
            return
        if key == 1:
            work = user_paths(settings()['source'])[1]
            print('备份目录', work/'backups')
            current = latest(work)
            for folder in sorted((work/'backups').glob('*/record.json'), reverse=True):
                print(folder.parent.name, '最近一批' if folder.parent == current else '')
            if current:
                record = verify_backup(current)
                print('最近操作', record['operation'], '涉及', '、'.join(record['plugins']))
            else:
                print('没有可用备份。')
        elif execute('预览回退', ['--restore', '--dry-run']) and key == 3:
            if confirm('将恢复上述目标到上次更新前'):
                execute('回退上次更新', ['--restore'])
            else:
                print('已取消。')


def status():
    config = settings()
    home, work, source = user_paths(config['source'])
    for host, (base, _) in HOSTS.items():
        path = home/base/APP/'plugin.json'
        print(host, read_json(path.read_bytes())['version'] if path.exists() else '未安装', path.parent)
    print('技能来源', source)
    print('GitHub', config['github'])
    print('备份保留批次', config.get('keep_backups', 1))
    print('离线包', work/'dist')
    for path in sorted((work/'dist').glob('*.zip')):
        print('  ', path.name)


def shortcut_command(mode=None):
    args = [mode] if mode else []
    if sys.platform == 'win32':
        return ['cmd.exe', '/d', '/c', r'.\创建桌面快捷方式.cmd', *args]
    return ['/bin/sh', str(ROOT / '创建桌面快捷方式.command'), *args]


def utilities():
    while True:
        key = choose('工具与检查', ['查看版本、配置与离线包', '运行维护工具自测（隔离目录）',
                                  '创建桌面菜单快捷方式', '创建桌面一键更新快捷方式', '阅读使用说明'])
        if not key:
            return
        if key == 1:
            status()
        elif key == 2:
            run('维护工具自测', [*PYTHON, '-m', 'unittest', '-b', '-v', 'test_sync', 'test_remote', 'test_menu'])
        elif key in (3,4):
            run('创建桌面快捷方式', shortcut_command('menu' if key == 3 else None))
        else:
            print((ROOT/'使用说明.md').read_text(encoding='utf-8-sig'))


def history():
    if not HISTORY:
        print('本次会话尚未执行命令。')
        return
    key = choose('本次执行记录 · 最近 10 次', [label for label, _ in HISTORY])
    if key:
        label, output = HISTORY[key-1]
        print(label, output, sep='\n')


def main():
    while True:
        try:
            key = choose('Game UI Studio  /  维护中心',
                         ['本地同步', 'GitHub 更新', '备份与回退', '工具与检查', '查看本次执行记录'], '退出')
            if not key:
                return
            (lambda: updates(False), lambda: updates(True), backups, utilities, history)[key-1]()
        except (OSError, ValueError, KeyError, TypeError, RuntimeError) as exc:
            print('未完成，请检查配置或目录。', exc)


if __name__ == '__main__':
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print('\n已退出维护菜单。')
