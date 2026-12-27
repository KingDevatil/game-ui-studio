#!/bin/sh
set -u

SCRIPT_DIR="$(CDPATH= cd -- "$(dirname "$0")" >/dev/null && pwd)" || exit 1
TARGET_NAME="一键更新.command"
LINK_NAME="更新游戏 UI 工作台.command"
if [ "${1:-}" = "menu" ]; then
    TARGET_NAME="维护菜单.command"
    LINK_NAME="游戏 UI 工作台维护菜单.command"
fi

TARGET="$SCRIPT_DIR/$TARGET_NAME"
if [ ! -f "$TARGET" ]; then
    echo "找不到目标脚本：$TARGET" >&2
    exit 1
fi

DESKTOP="${HOME}/Desktop"
if [ ! -d "$DESKTOP" ]; then
    echo "无法定位当前用户的桌面：$DESKTOP" >&2
    exit 1
fi

if command -v python3 >/dev/null 2>&1; then
    PYTHON_BIN="python3"
elif command -v python >/dev/null 2>&1; then
    PYTHON_BIN="python"
else
    echo "未找到 python3，请先安装 Python 3.9 或更高版本。" >&2
    exit 1
fi

FILE="$DESKTOP/$LINK_NAME"
MARKER="# game-ui-studio-sync shortcut"

"$PYTHON_BIN" - "$FILE" "$TARGET" "$TARGET_NAME" "$MARKER" <<'PY'
import errno
import fcntl
import os
import re
import shlex
import signal
import stat
import sys
import tempfile

dest, target, target_name, marker = sys.argv[1:5]
escaped = target.replace("'", "'\\''")
content = f"#!/bin/sh\n{marker}\nexec /bin/sh '{escaped}' \"$@\"\n".encode('utf-8')
open_flags = os.O_NOFOLLOW | os.O_NONBLOCK


def is_owned(raw_bytes):
    try:
        text = raw_bytes.decode('utf-8')
    except UnicodeDecodeError:
        return False
    if '\r' in text or not text.endswith('\n'):
        return False
    lines = text.split('\n')[:-1]
    if len(lines) != 3 or lines[0] != '#!/bin/sh' or lines[1] != marker:
        return False
    match = re.fullmatch(r"exec /bin/sh ('(?:[^']|'\\'')*') \"\$@\"", lines[2])
    if not match:
        return False
    try:
        parsed = shlex.split(match.group(1))
    except ValueError:
        return False
    return (
        len(parsed) == 1
        and os.path.isabs(parsed[0])
        and os.path.basename(parsed[0]) == target_name
    )


def file_state(info):
    return (info.st_dev, info.st_ino, info.st_mode, info.st_nlink,
            info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def read_contents(fd, size):
    return os.pread(fd, size + 1, 0)


def unchanged(fd, expected, data):
    current = os.fstat(fd)
    return (file_state(current) == file_state(expected)
            and read_contents(fd, current.st_size) == data
            and file_state(os.lstat(dest)) == file_state(expected))


def verify(fd, data):
    info = os.fstat(fd)
    if (stat.S_IMODE(info.st_mode) != 0o755 or not unchanged(fd, info, data)):
        raise OSError(f'快捷方式在操作期间发生变化或校验失败：{dest}')


def create_new():
    fd, temporary = tempfile.mkstemp(prefix='.game-ui-studio-sync.', dir=os.path.dirname(dest))
    try:
        with os.fdopen(fd, 'w+b') as handle:
            handle.write(content)
            handle.flush()
            os.fchmod(handle.fileno(), 0o755)
            os.fsync(handle.fileno())
            # The link publishes a complete file only if the destination is still absent.
            try:
                os.link(temporary, dest)
            except FileExistsError:
                raise OSError(f'同名快捷方式在创建期间已被占用，未覆盖：{dest}') from None
            verify(handle.fileno(), content)
    finally:
        os.unlink(temporary)


def write_contents(fd, data):
    if os.pwrite(fd, data, 0) != len(data):
        raise OSError('快捷方式写入不完整')
    os.ftruncate(fd, len(data))


def update_existing(fd):
    info = os.fstat(fd)
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise OSError(f'同名快捷方式不是独立的普通文件，未覆盖：{dest}')
    previous = read_contents(fd, info.st_size)
    if not is_owned(previous):
        raise OSError(f'同名快捷方式已指向其他程序，未覆盖：{dest}')
    if not unchanged(fd, info, previous):
        raise OSError(f'目标快捷方式在更新期间发生变化，未覆盖：{dest}')

    rewrite = previous != content
    previous_mode = stat.S_IMODE(info.st_mode)
    mode_changed = False
    writer = None
    wrote = False
    try:
        if previous_mode != 0o755:
            os.fchmod(fd, 0o755)
            mode_changed = True
        if rewrite:
            current = os.fstat(fd)
            writer = os.open(dest, os.O_WRONLY | open_flags)
            if (current.st_nlink != 1 or file_state(os.fstat(writer)) != file_state(current)
                    or not unchanged(fd, current, previous)):
                raise OSError(f'目标快捷方式在更新期间发生变化，未覆盖：{dest}')
            # Writes stay on the validated inode even if another process renames the path now.
            wrote = True
            write_contents(writer, content)
            os.fsync(writer)
        verify(fd, content)
    except (OSError, KeyboardInterrupt):
        try:
            if wrote:
                write_contents(writer, previous)
                os.fsync(writer)
        finally:
            if mode_changed:
                os.fchmod(fd, previous_mode)
        raise
    finally:
        if writer is not None:
            os.close(writer)
    print(dest if rewrite else '桌面快捷方式已指向本工具')


def install_shortcut():
    desktop_fd = os.open(os.path.dirname(dest), os.O_RDONLY | os.O_DIRECTORY)
    try:
        # Serialize this tool's operations without leaving a lock file on the desktop.
        fcntl.flock(desktop_fd, fcntl.LOCK_EX)
        try:
            fd = os.open(dest, os.O_RDONLY | open_flags)
        except FileNotFoundError:
            create_new()
            print(dest)
        except OSError as exc:
            if exc.errno == errno.ELOOP:
                raise OSError(f'同名快捷方式已指向其他程序，未覆盖：{dest}') from None
            raise
        else:
            try:
                update_existing(fd)
            finally:
                os.close(fd)
    finally:
        os.close(desktop_fd)


def interrupted(_signum, _frame):
    raise KeyboardInterrupt


signal.signal(signal.SIGHUP, interrupted)
signal.signal(signal.SIGTERM, interrupted)
try:
    install_shortcut()
except KeyboardInterrupt:
    print('创建桌面快捷方式已中断。', file=sys.stderr)
    sys.exit(1)
except OSError as exc:
    print(f'无法写入快捷方式：{exc}', file=sys.stderr)
    sys.exit(1)
PY
code=$?

if [ -z "${STUDIO_NO_PAUSE:-}" ] && [ -t 0 ]; then
    printf "按回车键关闭..."
    read -r _ || true
fi

exit "$code"
