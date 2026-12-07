#!/usr/bin/env bash
# 从 GitHub 拉最新版工具包文件覆盖本目录（用 .relay_token 认证，令牌不打印）。
# 首次升级（本目录还没有 update.sh 时）用 README 里的一行命令完成同样的事。
set -eu
DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"

TOKEN="$(cat .relay_token)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

git clone -q "https://x-access-token:${TOKEN}@github.com/he-dev-ai/modelscope-relay.git" "$TMP/repo"
for f in runner.py start.sh update.sh install-autostart.sh install.sh README.md; do
  cp "$TMP/repo/$f" "$DIR/$f"
done
chmod +x start.sh update.sh install-autostart.sh install.sh || true
echo "工具包已更新到最新版"
