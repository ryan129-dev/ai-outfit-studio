#!/bin/bash
set -eu
umask 077
project="$(cd "$(dirname "$0")" && pwd -P)"
export PATH="$PATH:/opt/homebrew/bin:/usr/local/bin"
for python in python3.14 python3.13 python3.12 python3.11 python3.10 python3; do
  if command -v "$python" >/dev/null && "$python" -c 'import sys; sys.exit(sys.version_info<(3,10))'; then
    "$python" -B "$project/start.py" --background "$@" >&2
    printf '8765\n'
    exit 0
  fi
done
echo '请先安装 Python 3.10 或更新版本。' >&2
exit 1
