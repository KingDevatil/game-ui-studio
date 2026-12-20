"""Download one default-branch snapshot without checking out or executing repository code."""
import ntpath
import ntpath
from pathlib import PureWindowsPath
import re
import shutil
import stat
import subprocess
from zipfile import ZipFile

from studio import APP, CORES, HOSTS, require, write_tree


def repository(url):
    value = url.rstrip('/').removesuffix('.git')
    match = re.fullmatch(r'https://github\.com/([A-Za-z0-9-]+/[A-Za-z0-9_-][A-Za-z0-9_.-]*)', value)
    require(match, '请填写 https://github.com/所有者/仓库，勿在地址中包含凭据')
    return match[1]


def unpack(archive, dest):
    prefixes = tuple([f'skills/{name}/' for name in CORES] +
                     [f'plugins/{host}/{APP}/' for host in HOSTS])
    files = {}
    seen = set()
    total = 0
    with ZipFile(archive) as z:
        commit = z.comment.decode('ascii')
        require(re.fullmatch('[a-f0-9]{40}', commit), '缺少 GitHub 提交标识')
        print('GitHub 提交', commit)
        for item in z.infolist():
            root, _, rel = item.filename.partition('/')
            require(root.endswith(('-' + commit[:7], '-' + commit)), '异常的 GitHub 归档目录')
            if item.is_dir() or not rel.startswith(prefixes):
                continue
            parts = rel.split('/')
            require(all(re.fullmatch(r'[\w. -]+', p) and not p.endswith(('.', ' '))
                        and p.lower() not in ('.git', '.svn', '.hg')
                        and not (ntpath.isreserved(p) if hasattr(ntpath, 'isreserved')
                                 else PureWindowsPath(p).is_reserved()) for p in parts)
                    and rel.casefold() not in seen
                    and stat.S_IFMT(item.external_attr >> 16) in (0, stat.S_IFREG),
                    '远程包包含不安全或重复路径')
            total += item.file_size
            require(len(files) < 3000 and total <= 64 * 1024**2, '远程内容过大')
            seen.add(rel.casefold())
            files[rel] = z.read(item)
    write_tree(dest, files)


def fetch(url, stage):
    repo = repository(url)
    gh = shutil.which('gh')
    require(gh, '请安装 GitHub CLI 并运行 gh auth login')
    archive = stage / 'github.zip'
    print('读取 GitHub 默认分支', repo)
    with archive.open('xb') as out:
        result = subprocess.run([gh, 'api', '--hostname', 'github.com',
                                 f'repos/{repo}/zipball'], stdout=out, timeout=120)
    require(result.returncode == 0, '拉取失败，请检查网络、仓库地址及 gh 登录权限')
    dest = stage / 'github'
    unpack(archive, dest)
    return dest
