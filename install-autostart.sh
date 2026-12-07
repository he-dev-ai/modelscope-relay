#!/usr/bin/env bash
# 尽力给 runner 装上自启钩子（魔搭实例重启后自动拉起）：
#   1) cron @reboot（若实例里有 crontab 且 cron 守护进程会随实例启动）
#   2) ~/.bashrc 守卫（每次打开终端时由 start.sh 幂等拉起）
# 平台启动流程是否触发这些钩子未经官方确认，装不上也不算失败；
# 都不生效时，手动执行 bash start.sh 即可。
set -u
DIR="$(cd "$(dirname "$0")" && pwd)"
START="$DIR/start.sh"
chmod +x "$START" 2>/dev/null || true

installed=""

# 1) cron @reboot
if command -v crontab >/dev/null 2>&1; then
  if crontab -l 2>/dev/null | grep -Fq "$START"; then
    installed="$installed cron@reboot(已有)"
  elif ( crontab -l 2>/dev/null; echo "@reboot /bin/bash $START >> $DIR/autostart.log 2>&1" ) | crontab - 2>/dev/null; then
    installed="$installed cron@reboot"
  fi
fi

# 2) ~/.bashrc 守卫
MARK="# modelscope-relay autostart"
if grep -Fq "$MARK" ~/.bashrc 2>/dev/null; then
  installed="$installed bashrc(已有)"
else
  {
    echo ""
    echo "$MARK"
    echo "[ -f \"$START\" ] && /bin/bash \"$START\" >/dev/null 2>&1 || true"
  } >> ~/.bashrc
  installed="$installed bashrc"
fi

echo "自启钩子安装结果:${installed:- 无可用钩子}"
echo "提示：实例重启后先看 runner.log 确认是否自动拉起；没有的话手动 bash $START"
