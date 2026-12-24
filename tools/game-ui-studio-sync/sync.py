"""Update, verify or roll back the two local game-ui-studio plugins."""
from __future__ import annotations
import argparse
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
import re
import shutil
import sys
import tempfile
from zipfile import ZipFile

from remote import fetch
from studio import (version, APP, OLD, ROOT, CORES, HOSTS, check_path, require, read_json,
                    encode, digest, snapshot, write_tree, skills, validate, agy_validate,
                    locate, compose, export)


STAMP = re.compile(r'[0-9]{8}-[0-9]{6}-[0-9]{6}')
SKILL_ID = re.compile(r'[a-z0-9]+(?:-[a-z0-9]+)*')
SKILL_ROOT = '.gemini/config/skills'


def skill_name(key):
    if key in HOSTS:
        return None
    if key.startswith('codex-skill-'):
        name = key[len('codex-skill-'):]
        require(name in CORES, '未知 Codex 技能')
        return name
    name = key.removeprefix('skill-')
    require(key.startswith('skill-') and SKILL_ID.fullmatch(name), '无效的技能标识')
    return name


def validate_skill(name, files, root):
    require(SKILL_ID.fullmatch(name) and 'SKILL.md' in files, f'技能目录或入口不合法 {name}')
    text = files['SKILL.md'].decode('utf-8-sig').replace('\r\n', '\n')
    header = re.match(r'\A---\n(.*?)\n---(?:\n|$)', text, re.S)
    require(header and re.search(rf"""(?m)^name:[ \t]*['"]?{re.escape(name)}['"]?[ \t]*$""", header[1])
            and re.search(r"""(?m)^description:[ \t]*[^ \t#'"\n]|^description:[ \t]*['"][^'"\n]+""", header[1]),
            f'技能元数据异常 {name}')
    for path, data in files.items():
        if not path.endswith('.md'):
            continue
        for link in re.findall(r'\]\(([^)\n]+)\)', data.decode('utf-8-sig')):
            ref = link.split('#')[0].strip()
            if not ref or re.match(r'^[a-z]+:', ref, re.I):
                continue
            dest = ((root / path).parent / ref).resolve()
            require(dest.is_relative_to(root.resolve()) and dest.exists(),
                    f'独立技能断链 {name}/{path} → {ref}')


def standalone(home, source, stage, names, codex=False):
    dest = home / ('.codex/skills' if codex else SKILL_ROOT)
    label = 'Codex' if codex else 'Antigravity'
    check_path(dest)
    pending = []
    inputs = {}
    print(f'\n[{label} 独立 Skill] {dest}')
    for name in names:
        key = ('codex-skill-' if codex else 'skill-') + name
        skill_name(key)
        src = source / name
        target = dest / name
        check_path(target)
        content = snapshot(src, source=True)
        inputs[name] = content
        staged = stage / label / name
        write_tree(staged, content)
        validate_skill(name, content, staged)
        require(snapshot(staged) == content, f'独立技能构建不一致 {name}')
        live = target if target.exists() else None
        before = snapshot(target) if live else {}
        if before == content or src.resolve() == target.resolve():
            print(f'  {name}  已一致  {len(content)} 个文件')
            continue
        require(not source.is_relative_to(target.resolve()) and not target.resolve().is_relative_to(src.resolve()),
                f'源和目标目录重叠 {name}')
        require(not live or ('SKILL.md' in before and not (target/'.git').exists()),
                f'目标并非普通技能目录，已保护 {target}')
        print(f'  {name}  {"更新" if live else "新增"}')
        report_changes(before, content)
        pending.append(Change(key, live, before, target, content, staged))
    return pending, inputs


def check_keep(keep):
    require(type(keep) is int and keep >= 1, 'keep_backups 必须为正整数')


def user_paths(source):
    home = Path.home().resolve()
    # Keep each account's live files, lock and recovery data on its home volume.
    work = home / 'Tools' / 'game-ui-studio-sync'
    return home, work, (ROOT / Path(source).expanduser()).resolve()


def verify_backup(folder):
    """Only recognize completed batches whose contents still match our receipt."""
    check_path(folder)
    require(STAMP.fullmatch(folder.name) and folder.is_dir(), '不是工具备份')
    for child in folder.iterdir():
        check_path(child)
    marker = folder / 'complete'
    require(marker.is_file() and marker.stat().st_size == 0, '未正常完成')
    record = read_json((folder / 'record.json').read_bytes())
    require(record['operation'] in ('update', 'restore'), '未知操作')
    rows = record['plugins']
    require(isinstance(rows, dict) and rows, '未知宿主')
    expected = {'record.json', 'complete'}
    for host, row in rows.items():
        name = skill_name(host)
        allowed = (name, None) if name else (APP, OLD, None)
        require(row['original'] in allowed and row['installed'] in allowed
                and re.fullmatch('[0-9a-f]{64}', row['after']), '记录格式异常')
        if row['original']:
            expected.add(host)
            files = snapshot(folder / host)
            if name:
                require('SKILL.md' in files, '备份缺少技能入口')
            else:
                require(read_json(files['plugin.json'])['name'] == row['original'], '备份插件名称不符')
        else:
            files = {}
        require(digest(files) == row['before'], '备份文件已变动')
    require({p.name for p in folder.iterdir()} == expected, '含额外文件')
    return record


def prune(work, current, keep):
    """Prune only after a verified commit. Never remove interrupted or edited backups."""
    history = work / 'backups'
    check_path(history)
    check_keep(keep)
    require(current.parent == history and latest(work) == current, '最新备份时间异常')
    verify_backup(current)
    remaining = keep - 1
    for folder in sorted(history.iterdir(), reverse=True):
        if folder == current or not STAMP.fullmatch(folder.name):
            continue
        try:
            check_path(folder)
            require(folder.resolve().parent == history.resolve(), '目录越界')
            if not (folder / 'complete').is_file():
                continue
            verify_backup(folder)
            if remaining:
                remaining -= 1
                continue
            shutil.rmtree(folder)
            print('已清理更早的备份', folder.name)
        except (OSError, KeyError, TypeError, ValueError) as exc:
            print(f'未能完整清理 {folder.name}，请检查：{exc}')


@dataclass
class Change:
    host: str
    live: Path | None
    before: dict
    target: Path | None
    after: dict
    staged: Path


@contextmanager
def lock(work):
    # An OS lock is released automatically even when the process is interrupted.
    with (work / '.sync.lock').open('a+b') as fd:
        try:
            if sys.platform == 'win32':
                import msvcrt
                fd.seek(0)
                msvcrt.locking(fd.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as e:
            raise RuntimeError('已有更新任务在运行，请稍后再试') from e
        yield


def move(old, new):
    require(not new.exists() and not new.is_symlink(), f'拒绝覆盖已有目录 {new}')
    old.rename(new)


def transaction(changes, work, operation, keep):
    check_keep(keep)
    stamp = datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    backup = work / 'backups' / stamp
    backup.mkdir(parents=True)
    rows = {}
    for c in changes:
        rows[c.host] = dict(original=c.live.name if c.live else None,
                            installed=c.target.name if c.target else None,
                            before=digest(c.before), after=digest(c.after))
    record = backup / 'record.json'
    record.write_bytes(encode(dict(operation=operation, plugins=rows)))
    undo = []
    try:
        for c in changes:
            if c.live:
                require(snapshot(c.live) == c.before, f'运行期间目标已变化 {c.live}')
                move(c.live, backup / c.host)
                undo.append((backup / c.host, c.live))
            if c.target:
                c.target.parent.mkdir(parents=True, exist_ok=True)
                move(c.staged, c.target)
                undo.append((c.target, c.staged))
                require(snapshot(c.target) == c.after, f'写入核验失败 {c.target}')
        (backup / 'complete').touch(exist_ok=False)
    except BaseException as exc:
        errors = []
        for src, dst in reversed(undo):
            try:
                move(src, dst)
            except Exception as error:
                errors.append(str(error))
        if errors:
            raise RuntimeError(f'恢复未完成，请保留备份 {backup}，详情 {errors}') from exc
        (backup / 'reverted').touch()
        raise
    print('备份位置', backup)
    try:
        prune(work, backup, keep)
    except (OSError, KeyError, TypeError, ValueError) as exc:
        print(f'本次操作已完成，旧备份清理已暂停：{exc}')
    return backup


def latest(work):
    history = work / 'backups'
    check_path(history)
    if not history.exists():
        return None
    for folder in sorted(history.iterdir(), reverse=True):
        if not STAMP.fullmatch(folder.name):
            continue
        check_path(folder)
        if not folder.is_dir() or not (folder / 'record.json').exists():
            continue
        if (folder / 'reverted').exists():
            continue
        require((folder / 'complete').is_file(), f'发现上次中断的备份，请先检查 {folder}')
        return folder
    return None


def restore(home, work, stage, dry, keep=1):
    check_keep(keep)
    prev = latest(work)
    require(prev, '尚无可回退的更新')
    record = verify_backup(prev)
    require(record['operation'] == 'update', '最近一次更新已经回退')
    changes = []
    for host, row in record['plugins'].items():
        name = skill_name(host)
        require(row['installed'] == (name or APP), '备份记录无效')
        if name:
            folder = home / ('.codex/skills' if host.startswith('codex-skill-') else SKILL_ROOT)
            check_path(folder)
            live = folder / name
            before = snapshot(live)
        else:
            _, live, before = locate(home, host)
        require(live and live.name == (name or APP) and digest(before) == row['after'],
                f'{host} 更新后已有本地改动，取消回退')
        target = live.parent / row['original'] if row['original'] else None
        after = snapshot(prev / host) if target else {}
        require(digest(after) == row['before'], f'备份内容不一致 {prev}')
        staged = stage / host / APP
        if target:
            write_tree(staged, after)
        print(host, '恢复到', target or '安装前状态')
        changes.append(Change(host, live, before, target, after, staged))
    if not dry:
        transaction(changes, work, 'restore', keep)


def report_changes(before, after):
    plus = after.keys() - before.keys()
    minus = before.keys() - after.keys()
    diff = {path for path in before.keys() & after.keys() if before[path] != after[path]}
    print(f'  新增 {len(plus)}，更新 {len(diff)}，移出 {len(minus)}')
    for key in sorted({"/".join(k.split("/")[:2]) for k in plus | minus | diff}):
        print('   ·', key)


def sync(home, work, stage, source, hosts, dry=False, external_agy=False, keep=1, all_skills=False, remote=None):
    check_keep(keep)
    latest(work)
    print('源技能目录', source)
    core = skills(source) if hosts else {}
    changes = []
    packages = []
    builds = {}
    for host in hosts:
        target, current, before = locate(home, host)
        require(not (source.is_relative_to(target) or (current and source.is_relative_to(current))),
                '源目录不能位于要更新的插件内')
        if remote:
            out = snapshot(remote / 'plugins' / host / APP)
            embedded = {k:v for k,v in out.items() if k.startswith(tuple(f'skills/{n}/' for n in CORES))}
            require(embedded == core, f'{host} 内置技能与仓库独立技能不一致')
            ver = read_json(out['plugin.json'])['version']
            version(ver)
            require(not before or version(ver) >= version(read_json(before['plugin.json'])['version']),
                    '远程版本低于本机，已停止更新')
        else:
            out, ver = compose(host, before, core)
        builds[host] = (target, current, before, out, ver)

    versions = {build[-1] for build in builds.values()}
    require(not remote or len(versions) <= 1, '仓库两端插件版本不一致，已停止更新')
    for host, (target, current, before, out, ver) in builds.items():
        if len(versions) > 1:
            ver = max(versions, key=version)
            for path in ('plugin.json', '.codex-plugin/plugin.json') if host == 'codex' else ('plugin.json',):
                manifest = read_json(out[path])
                manifest['version'] = ver
                out[path] = encode(manifest)
        old = read_json(before['plugin.json'])['version'] if before else '未安装'
        print(f'\n[{host}] {old} → {ver}   {target}')
        if current and current != target:
            print('  迁移原目录', current)
        staged = stage / host / APP
        write_tree(staged, out)
        validate(staged, host, core)
        if host == 'antigravity':
            if external_agy:
                print('  已指定外部验收，Antigravity 宿主验证待独立执行')
            else:
                agy_validate(staged)
        if out != before or current != target:
            report_changes(before, out)
            changes.append(Change(host, current, before, target, out, staged))
        else:
            print('  已是最新，保持版本和插件目录不变')
        if not dry:
            path = stage / f'{APP}-{host}-{ver}.zip'
            export(out, path)
            packages.append((path, out))
    inputs = {}
    plugins = len(changes)
    if 'antigravity' in hosts or not hosts:
        names = CORES
        if all_skills:
            names = sorted(p.name for p in source.iterdir() if not p.name.startswith('.')
                           and p.is_dir() and (p/'SKILL.md').is_file())
            require(names, '未找到可同步的独立技能')
        pending, inputs = standalone(home, source, stage, names)
        changes.extend(pending)
    if 'codex' in hosts or not hosts:
        pending, codex_inputs = standalone(home, source, stage, CORES, codex=True)
        changes.extend(pending)
        inputs.update(codex_inputs)
    summary = f'{plugins} 个插件，{len(changes)-plugins} 项独立 Skill'
    if dry:
        print(f'\n预览完成，待更新 {summary}，未写入目标')
        return
    if (core and skills_changed(source, core)) or any(
            snapshot(source / name, source=True) != files for name, files in inputs.items()):
        raise RuntimeError('运行期间源技能发生变化，本次未安装，请重试')
    dest = work / 'dist'
    check_path(dest)
    if packages:
        dest.mkdir(exist_ok=True)
    for package, expected in packages:
        final = dest / package.name
        check_path(final)
        if final.exists():
            with ZipFile(final) as z:
                if {k:z.read(k) for k in z.namelist()} == expected:
                    continue
            # The same version can be rebuilt after a rollback. Keep both packages.
            final = dest / f'{package.stem}-{digest(expected)[:12]}.zip'
            check_path(final)
        package.replace(final)
    if changes:
        transaction(changes, work, 'update', keep)
    print(f'\n完成，更新 {summary}')
    if packages:
        print('插件离线包位于', dest)


def skills_changed(source, core):
    return any(snapshot(source / name, source=True) !=
               {k.split('/', 2)[2]: v for k,v in core.items() if k.startswith(f'skills/{name}/')}
               for name in CORES)


def main():
    parser = argparse.ArgumentParser(description='游戏 UI 工作台 · 双端同步')
    parser.add_argument('--github', nargs='?', const='', metavar='URL', help='从 GitHub 默认分支读取插件和三项技能')
    parser.add_argument('--source', type=Path, help='覆盖本次技能来源')
    parser.add_argument('--target', choices=['all', 'skills', *HOSTS], default='all')
    parser.add_argument('--all-skills', action='store_true', help='独立技能扩展至全部非系统 Skill')
    parser.add_argument('--dry-run', action='store_true', help='预览变化，不写入插件')
    parser.add_argument('--external-agy-check', action='store_true', help='本次由外部人员执行 Antigravity 宿主验收')
    parser.add_argument('--restore', action='store_true', help='回退最近一次更新的全部目标')
    args = parser.parse_args()
    require(not args.all_skills or (not args.restore and args.target != 'codex'), '全量同步参数冲突')
    require(args.github is None or not (args.restore or args.source or args.all_skills),
            'GitHub 更新不能与本地来源、全量同步或回退混用')
    settings = read_json((ROOT / 'settings.json').read_bytes())
    keep = settings.get('keep_backups', 1)
    check_keep(keep)
    home, work, source = user_paths(args.source or settings['source'])
    work.mkdir(parents=True, exist_ok=True)
    check_path(work)
    print(f'数据目录 {work}，保留最近 {keep} 批备份')
    with lock(work), tempfile.TemporaryDirectory(prefix='build-', dir=work) as tmp:
        if args.restore:
            require(not args.source and args.target == 'all', '回退按上次更新范围执行，不接受来源或单端参数')
            restore(home, work, Path(tmp), args.dry_run, keep)
        else:
            hosts = list(HOSTS) if args.target == 'all' else ([] if args.target == 'skills' else [args.target])
            remote = None
            if args.github is not None:
                remote = fetch(args.github or settings['github'], Path(tmp))
                source = remote / 'skills'
            sync(home, work, Path(tmp), source, hosts, args.dry_run, args.external_agy_check, keep,
                 args.all_skills, remote)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
    try:
        main()
    except Exception as err:
        print(f'\n未完成：{err}', file=sys.stderr)
        sys.exit(1)
