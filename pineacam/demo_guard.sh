#!/usr/bin/env bash
# 路演防翻车守护脚本：演示前锁死 OTA，防止评委面前演示一半突然自动升级重启！
# 用法（在松果 SSH 中运行）：
#   bash demo_guard.sh lock     # 上台路演/拍视频前执行
#   bash demo_guard.sh unlock   # 演示结束后执行

set -euo pipefail
BUSY_FILE="/maixapp/modelbest/run/busy"
KEEPER_PID_FILE="/tmp/jarvis_demo_guard_keeper.pid"
mkdir -p "$(dirname "$BUSY_FILE")"

case "${1:-status}" in
  lock)
    # 优先写入正在运行的 O5 Harness 真实存活 PID；若未启动则起一个零占用常驻进程保活，确保 OTA 的 kill -0 检测持续有效
    LIVE_PID="$(pgrep -f 'map_omni_cam2' | head -n 1 || true)"
    if [ -z "$LIVE_PID" ]; then
      if [ -f "$KEEPER_PID_FILE" ] && kill -0 "$(cat "$KEEPER_PID_FILE")" 2>/dev/null; then
        LIVE_PID="$(cat "$KEEPER_PID_FILE")"
      else
        nohup sleep 86400 >/dev/null 2>&1 &
        LIVE_PID="$!"
        echo "$LIVE_PID" > "$KEEPER_PID_FILE"
      fi
    fi
    echo "$LIVE_PID" > "$BUSY_FILE"
    echo "🔒 已锁定 OTA ($BUSY_FILE -> 存活 PID $LIVE_PID)，路演期间不会触发自动更新！"
    ;;
  unlock)
    if [ -f "$KEEPER_PID_FILE" ]; then
      KPID="$(cat "$KEEPER_PID_FILE")"
      kill "$KPID" 2>/dev/null || true
      rm -f "$KEEPER_PID_FILE"
    fi
    rm -f "$BUSY_FILE"
    echo "🔓 已解除 OTA 锁定。"
    ;;
  *)
    if [ -f "$BUSY_FILE" ]; then
      BPID="$(cat "$BUSY_FILE")"
      if kill -0 "$BPID" 2>/dev/null; then
        echo "当前状态：已锁定（PID $BPID 存活）"
      else
        echo "当前状态：锁定文件存在但 PID $BPID 已退出，建议重新执行 bash demo_guard.sh lock"
      fi
    else
      echo "当前状态：未锁定"
    fi
    ;;
esac
