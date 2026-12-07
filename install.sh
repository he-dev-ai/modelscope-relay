#!/usr/bin/env bash
# 魔搭实例上一键部署接力 runner：在本文件所在目录执行 bash install.sh
# 前提：本目录的 .relay_token 文件里已写入 GitHub PAT（一行，权限 600）。
set -e
cd "$(dirname "$0")"

echo "== 检查依赖 =="
command -v git >/dev/null 2>&1 || { echo "缺少 git，请先安装"; exit 1; }
git --version
command -v python3 >/dev/null 2>&1 || { echo "缺少 python3，请先安装"; exit 1; }
python3 --version
if command -v ffmpeg >/dev/null 2>&1; then
  ffmpeg -version 2>/dev/null | head -n 1
else
  echo "提示：未找到 ffmpeg（视频类任务需要它，可用 apt/pip 自行安装）"
fi

echo "== 检查令牌文件 =="
if [ -z "${RELAY_TOKEN:-}" ] && [ ! -s .relay_token ]; then
  echo "未找到令牌。请先在本目录创建 .relay_token（只粘贴 PAT 本身，不要发到任何聊天里）："
  echo "  printf '%s' '<你的 PAT>' > .relay_token && chmod 600 .relay_token"
  echo "写好后重新运行本脚本。"
  exit 0
fi
[ -f .relay_token ] && chmod 600 .relay_token || true

echo "== 安装自启钩子 =="
bash install-autostart.sh || true

echo "== 启动 runner =="
bash start.sh
echo "查看日志: tail -f $(pwd)/runner.log"
