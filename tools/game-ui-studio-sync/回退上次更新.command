#!/bin/sh
set -u

SCRIPT_DIR="$(CDPATH= cd -- "$(dirname "$0")" >/dev/null && pwd)" || exit 1

if command -v python3 >/dev/null 2>&1; then
    PYTHON_BIN="python3"
elif command -v python >/dev/null 2>&1; then
    PYTHON_BIN="python"
else
    echo "未找到 python3，请先安装 Python 3.9 或更高版本。" >&2
    exit 1
fi

"$PYTHON_BIN" -B -X utf8 "$SCRIPT_DIR/sync.py" --restore --dry-run
code=$?
if [ "$code" -ne 0 ]; then
    if [ -z "${STUDIO_NO_PAUSE:-}" ] && [ -t 0 ]; then
        printf "按回车键关闭..."
        read -r _ || true
    fi
    exit 1
fi

printf "确认恢复上述目标到上次更新前？[y/N] "
read -r answer || answer=""
case "$answer" in
    y|Y)
        exec /bin/sh "$SCRIPT_DIR/一键更新.command" --restore
        ;;
    *)
        echo "已取消。"
        exit 0
        ;;
esac
