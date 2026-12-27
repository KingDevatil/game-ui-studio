#!/bin/sh
set -u

SCRIPT_DIR="$(CDPATH= cd -- "$(dirname "$0")" >/dev/null && pwd)" || exit 1
exec /bin/sh "$SCRIPT_DIR/一键更新.command" --target skills --all-skills "$@"
