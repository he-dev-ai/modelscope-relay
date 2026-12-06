#!/usr/bin/env bash
# 魔搭实例上一键部署接力 runner：在本文件所在目录执行 bash install.sh
set -e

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

echo "== 安装 runner =="
mkdir -p ~/modelscope-relay
cp "$(dirname "$0")/runner.py" ~/modelscope-relay/runner.py
echo "runner.py 已拷到 ~/modelscope-relay/"

echo "== 配置环境变量 =="
echo "请先设置仓库地址和 PAT（令牌只粘贴到本终端，不要发到任何聊天里）："
echo "  export RELAY_REPO=https://github.com/he-dev-ai/ai-workspace.git"
echo "  export RELAY_TOKEN=<你的 PAT>"
if [ -z "${RELAY_REPO:-}" ] || [ -z "${RELAY_TOKEN:-}" ]; then
  echo "检测到 RELAY_REPO / RELAY_TOKEN 尚未设置。"
  echo "设置好后重新运行本脚本，或手动执行下面的启动命令。"
  exit 0
fi

echo "== 启动 runner =="
cd ~/modelscope-relay
nohup python3 runner.py > ~/modelscope-relay/runner.log 2>&1 &
echo "runner 已后台启动，PID: $!"
echo "日志文件： ~/modelscope-relay/runner.log"
echo "查看日志： tail -f ~/modelscope-relay/runner.log"
