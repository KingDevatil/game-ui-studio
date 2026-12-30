"""Local Game UI Studio packager. Python 3.9+, standard library only."""
from __future__ import annotations
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parent
APP = 'game-ui-studio'
OLD = 'game-ui-workbench'
CORES = ('layer-studio', 'interactive-prototype-studio', 'ui-reference-regression')
DEPRECATED = (OLD, 'game-ui-pipeline', 'codex-layer-studio', 'doubao-layer-studio')
HOSTS = {'codex': ('.codex/plugins', APP),
         'antigravity': ('.gemini/config/plugins', APP)}
EXCLUDE = {'.git', '.svn', 'node_modules', '.venv', '__pycache__', '.pytest_cache',
           '.mypy_cache', '.ruff_cache', '.DS_Store', 'Thumbs.db', '.idea', '.vscode'}
MANIFEST = 'plugin.json'
COMPAT = '.codex-plugin/plugin.json'


def require(condition, message):
    if not condition:
        raise ValueError(message)


def encode(data):
    return (json.dumps(data, ensure_ascii=False, indent=2) + '\n').encode()


def read_json(data):
    return json.loads(data.decode('utf-8-sig'))


def check_path(path):
    if path.is_symlink() or (path.exists() and
            getattr(path.lstat(), 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
        raise ValueError(f'不支持链接或重解析点，请改用实际目录 {path}')


def snapshot(root, source=False):
    """Read before writing. For installed trees preserve unrelated files."""
    check_path(root)
    require(root.is_dir(), f'找不到目录 {root}')
    files = {}
    def visit(folder):
        for item in sorted(folder.iterdir()):
            if source and (item.name in EXCLUDE or item.suffix.lower() in
                           {'.pyc', '.pyo', '.zip', '.bak', '.tmp', '.log'}):
                continue
            check_path(item)
            if item.is_dir():
                visit(item)
            else:
                require(item.is_file(), f'不支持的文件 {item}')
                if source:
                    require(not item.name.startswith('.env') and item.suffix.lower() not in
                            {'.key', '.pfx', '.pem'}, f'请先移出私有文件 {item}')
                files[item.relative_to(root).as_posix()] = item.read_bytes()
    visit(root)
    return files


def write_tree(root, files):
    root.mkdir(parents=True, exist_ok=False)
    for rel, data in files.items():
        dest = root / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)


def digest(files):
    hashes = {name: hashlib.sha256(files[name]).hexdigest() for name in sorted(files)}
    return hashlib.sha256(encode(hashes)).hexdigest()


def version(number):
    require(isinstance(number, str) and re.fullmatch(r'\d+\.\d+\.\d+', number),
            f'不支持的插件版本 {number!r}')
    return tuple(map(int, number.split('.')))


def skills(source):
    result = {}
    for name in CORES:
        content = snapshot(source / name, source=True)
        require('SKILL.md' in content, f'源技能缺少入口 {name}')
        result.update({f'skills/{name}/{key}': value for key, value in content.items()})
        print(f'  {name}  {len(content)} 个文件  {digest(content)[:12]}')
    return result


def validate(root, host, core):
    files = snapshot(root)
    require(all(files.get(k) == v for k, v in core.items()), '源技能内容不一致')
    manifest = read_json(files[MANIFEST])
    require(manifest['name'] == APP, '插件名不符')
    version(manifest['version'])
    if host == 'codex':
        compat = read_json(files[COMPAT])
        require(compat['name'] == APP and compat['version'] == manifest['version']
                and compat['skills'] == './skills', 'Codex 双清单名称、版本或技能目录不一致')
        interface = manifest['extensions']['com.openai']['interface']
        require(interface == compat['interface'], 'Codex 两份界面配置不一致')
        require(interface['logo'].removeprefix('./') in files, 'Codex 缺少图标')
    else:
        require(manifest['logo'] in files and 'rules/AGENTS.md' in files, '缺少原生图标或规则')
    entry = HOSTS[host][1]
    for name in (*CORES, entry):
        path = f'skills/{name}/SKILL.md'
        text = files[path].decode('utf-8-sig').replace('\r\n', '\n')
        header = re.match(r'\A---\n(.*?)\n---(?:\n|$)', text, re.S)
        require(header and re.search(rf"""(?m)^name:[ \t]*['"]?{re.escape(name)}['"]?[ \t]*$""",
                                     header[1]) and re.search(r'(?m)^description:[ \t]*\S', header[1]),
                f'技能元数据错误 {path}')
    deprecated_prefixes = tuple(f'skills/{name}/' for name in DEPRECATED)
    for path in files:
        require(not path.startswith(deprecated_prefixes), f'存在废弃技能目录 {path}')
    links = 0
    for path, data in files.items():
        if not path.endswith('.md'):
            continue
        text = data.decode('utf-8-sig')
        if path.startswith((f'skills/{entry}/', 'rules/')) or path == 'README.md':
            require(not any(old in text for old in DEPRECATED),
                    f'旧技能引用 {path}')
        for label in re.findall(r'\]\(([^)\n]+)\)', text):
            ref = label.split('#')[0].strip()
            if not ref or re.match(r'^[a-z]+:', ref, re.I):
                continue
            dest = ((root / path).parent / ref).resolve()
            require(dest.is_relative_to(root.resolve()) and dest.exists(), f'断链 {path} → {ref}')
            links += 1
    print(f'  校验 {len(files)} 个文件、{links} 个本地链接及插件清单')


def agy_cli():
    if sys.platform == 'win32':
        local = os.environ.get('LOCALAPPDATA')
        if local:
            exe = Path(local) / 'agy' / 'bin' / 'agy.exe'
            if exe.is_absolute() and exe.is_file():
                return str(exe)
        return shutil.which('agy')
    found = shutil.which('agy')
    if found:
        return found
    home = Path.home()
    candidates = [
        home / '.local' / 'bin' / 'agy',
        home / '.gemini' / 'antigravity-cli' / 'bin' / 'agy',
        home / '.antigravity' / 'antigravity' / 'bin' / 'agy',
        Path('/opt/homebrew/bin/agy'),
        Path('/usr/local/bin/agy'),
    ]
    if sys.platform == 'darwin':
        candidates.append(Path('/Applications/Antigravity.app/Contents/Resources/app/bin/agy'))
    for candidate in candidates:
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    return None


def agy_validate(root):
    exe = agy_cli()
    if not exe:
        print('  未找到 agy，已执行本地结构校验，未执行宿主校验')
        return
    run = subprocess.run([exe, 'plugin', 'validate', str(root), '--strict', '--json'],
                         capture_output=True, timeout=60, encoding='utf-8', errors='replace')
    require(run.returncode == 0, f'Antigravity 严格校验失败 {run.stdout} {run.stderr}')
    data = json.loads(run.stdout)
    require(data['name'] == APP and not data['agentPluginsSpec']
            and data['components']['skills'] >= 4 and data['components']['rules'] >= 1,
            'Antigravity 未识别原生插件、规则或完整技能')
    print(f"  agy 严格校验通过，提示 {len(data['findings'])} 条")


def locate(home, host):
    parent = home / HOSTS[host][0]
    target, legacy = parent / APP, parent / OLD
    for p in (parent, target, legacy):
        check_path(p)
    require(not (target.exists() and legacy.exists()), f'新旧插件并存，请先确认应保留哪份 {parent}')
    current = legacy if legacy.exists() else target
    if not current.exists():
        return target, None, {}
    before = snapshot(current)
    require(MANIFEST in before and read_json(before[MANIFEST])['name'] == current.name,
            f'目录与清单不符，拒绝覆盖 {current}')
    require(not any(p.startswith(('.git/', '.svn/')) for p in before),
            f'目标是版本库，拒绝整体替换 {current}')
    return target, current, before


def compose(host, before, core):
    skeleton = snapshot(ROOT / 'templates' / host, source=True)
    entry = HOSTS[host][1]
    shared = snapshot(ROOT / 'templates/shared', source=True)
    skeleton[f'skills/{entry}/SKILL.md'] = shared['entry.md'].replace(b'{{entry}}', entry.encode())
    skeleton[f'skills/{entry}/references/handoff.md'] = shared['handoff.md']
    managed = (*CORES, 'game-ui-pipeline', 'codex-layer-studio', 'doubao-layer-studio')
    drop = tuple(f'skills/{name}/' for name in managed)
    out = {}
    for path, data in before.items():
        if path.startswith(drop):
            continue
        if path.startswith(f'skills/{OLD}/'):
            path = path.replace(f'skills/{OLD}/', f'skills/{entry}/', 1)
        require(path not in out, f'旧入口与新入口文件冲突 {path}')
        out[path] = data
    out.update(core)
    for path, data in skeleton.items():
        if path.startswith('assets/') or path.endswith('/agents/openai.yaml'):
            out.setdefault(path, data)
        elif path not in (MANIFEST, COMPAT):
            out[path] = data
    manifests = (MANIFEST, COMPAT) if host == 'codex' else (MANIFEST,)
    base = read_json(skeleton[MANIFEST])['version']
    old = read_json(before[MANIFEST])['version'] if before else None
    for path in manifests:
        default = read_json(skeleton[path])
        data = read_json(before[path]) if path in before else default
        require(data['name'] in (APP, OLD), f'不能迁移无关清单 {path}')
        if old:
            require(data['version'] == old, '原插件两份清单的版本不一致')
        data['name'] = APP
        if old and version(old) < version(base):
            data['description'] = default['description']
            if host == 'antigravity':
                data['suggestedPrompts'] = default['suggestedPrompts']
            else:
                # Refresh the bundled prompts without replacing local icons or other settings.
                interface = data if path == COMPAT else data['extensions']['com.openai']
                template = default if path == COMPAT else default['extensions']['com.openai']
                interface['interface']['defaultPrompt'] = template['interface']['defaultPrompt']
        data['version'] = old or base
        out[path] = encode(data)
    new = base
    if old and version(old) >= version(base):
        major, minor, patch = version(old)
        new = f'{major}.{minor}.{patch+1}' if out != before else old
    for path in manifests:
        data = read_json(out[path])
        data['version'] = new
        out[path] = encode(data)
    return out, new


def export(files, archive):
    archive.parent.mkdir(parents=True, exist_ok=True)
    # Archive only the generated plugin, never sibling backups or global skills.
    with ZipFile(archive, 'x', compression=ZIP_DEFLATED) as bundle:
        for name, data in sorted(files.items()):
            require(not any(part in EXCLUDE or part.startswith('.env') for part in Path(name).parts)
                    and Path(name).suffix.lower() not in {'.pem', '.key', '.pfx'},
                    f'不打包私有文件或缓存 {name}')
            bundle.writestr(name, data)
    with ZipFile(archive) as bundle:
        require({name: bundle.read(name) for name in bundle.namelist()} == files, 'ZIP 校验失败')
