#!/usr/bin/env bash
# 幂等启动 runner：已在运行就直接退出 0，没在跑才拉起。
# 令牌来源：环境变量 RELAY_TOKEN，或本目录的 .relay_token 文件（runner 自己会读）。
set -u
cd "$(dirname "$0")"

if pgrep -f "python3? .*runner\.py" >/dev/null 2>&1; then
  echo "runner 已在运行，跳过启动"
  exit 0
fi

if [ -z "${RELAY_TOKEN:-}" ] && [ ! -s .relay_token ]; then
  echo "缺少令牌：请先把 GitHub PAT 写入本目录的 .relay_token 文件并 chmod 600，或 export RELAY_TOKEN" >&2
  exit 1
fi

nohup python3 runner.py >> runner.log 2>&1 &
echo "runner 已启动，PID: $!"
echo "日志: $(pwd)/runner.log"
