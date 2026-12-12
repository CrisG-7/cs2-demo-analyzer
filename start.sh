#!/bin/bash
# 一键启动：检查软件 → 安装锁定的依赖 → 升级数据库 → 同时启动后端、解析进程和前端。
# 支持 macOS。按一次 Ctrl+C 停止。
# 加 --lan 时同一局域网的设备也能打开（没有登录保护，只用于验收）。

cd "$(dirname "$0")" || exit 1
BACKEND_PORT=8000
FRONTEND_PORT=5173
FRONTEND_HOST=127.0.0.1
LAN_IPS=
BACKEND_PID=
WORKER_PID=
FRONTEND_PID=

fail() {
  printf '\n启动失败：%s\n' "$1" >&2
  exit 1
}

check_tools() {
  local missing=0
  if ! command -v uv >/dev/null 2>&1; then
    missing=1
    printf '\n缺少 uv（管理 Python 和后端依赖）。安装命令：\n  curl -LsSf https://astral.sh/uv/install.sh | sh\n' >&2
  fi
  if ! command -v node >/dev/null 2>&1 || ! command -v npm >/dev/null 2>&1; then
    missing=1
    printf '\n缺少 Node.js（运行前端）。请安装 26 或更新的版本：\n  https://nodejs.org/\n' >&2
  elif ! node -e 'const [a] = process.versions.node.split(".").map(Number); process.exit(a >= 26 ? 0 : 1)'; then
    missing=1
    printf '\nNode.js 版本太旧（当前 %s），需要 26 或更新的版本：\n  https://nodejs.org/\n' "$(node -v)" >&2
  fi
  if [ "$missing" = 1 ]; then
    printf '\n装好后重新打开终端，再运行 ./start.sh。\n' >&2
    exit 1
  fi
}

check_port() {
  if nc -z 127.0.0.1 "$1" >/dev/null 2>&1; then
    fail "端口 $1 已被占用（$2要用这个端口）。请先关掉占用它的程序，再重新启动。
查看是谁占用：lsof -nP -iTCP:$1 -sTCP:LISTEN"
  fi
}

# 只有前端对局域网开放，接口由前端转发；后端始终只限本机。
use_lan() {
  local name
  FRONTEND_HOST=0.0.0.0
  for name in $(ipconfig getiflist); do
    LAN_IPS="$LAN_IPS $(ipconfig getifaddr "$name")"
  done
  [ -n "${LAN_IPS// /}" ] || fail '这台电脑没有连上局域网。请先连上 Wi-Fi 或网线，再运行 ./start.sh --lan。'
}

stop_all() {
  trap - INT TERM EXIT
  [ -n "$BACKEND_PID$WORKER_PID$FRONTEND_PID" ] || return 0
  printf '\n正在停止……\n'
  # shellcheck disable=SC2086
  kill $BACKEND_PID $WORKER_PID $FRONTEND_PID 2>/dev/null
  # shellcheck disable=SC2086
  wait $BACKEND_PID $WORKER_PID $FRONTEND_PID 2>/dev/null
  printf '已停止。\n'
}

all_running() {
  kill -0 "$BACKEND_PID" 2>/dev/null && kill -0 "$WORKER_PID" 2>/dev/null && kill -0 "$FRONTEND_PID" 2>/dev/null
}

case "$*" in
  '') ;;
  --lan) use_lan ;;
  *) fail '不认识这个选项。用法：./start.sh 或 ./start.sh --lan' ;;
esac

check_tools
check_port "$BACKEND_PORT" 后端
check_port "$FRONTEND_PORT" 前端

echo '1/3 安装锁定的依赖……'
(cd backend && uv sync --locked --quiet) || fail '后端依赖没有装好，原因见上面的提示。'
# 锁文件没变就不重装。
if ! cmp -s frontend/package-lock.json frontend/node_modules/.installed-lock.json; then
  (cd frontend && npm ci --no-fund --no-audit --loglevel=error) || fail '前端依赖没有装好，原因见上面的提示。'
  cp frontend/package-lock.json frontend/node_modules/.installed-lock.json
fi

echo '2/3 把数据库升级到最新……'
(cd backend && .venv/bin/alembic upgrade head) || fail '数据库升级失败，原因见上面的提示。'

echo '3/3 启动后端、解析进程和前端……'
trap 'stop_all; exit 0' INT TERM
trap stop_all EXIT
(cd backend && exec .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port "$BACKEND_PORT" --log-level warning --timeout-graceful-shutdown 3) &
BACKEND_PID=$!
(cd backend && exec .venv/bin/python -m worker) &
WORKER_PID=$!
(cd frontend && exec node node_modules/vite/bin/vite.js --host "$FRONTEND_HOST" --logLevel warn) &
FRONTEND_PID=$!

tries=0
until curl -fs -o /dev/null "http://127.0.0.1:$BACKEND_PORT/api/health" && curl -fs -o /dev/null "http://127.0.0.1:$FRONTEND_PORT/"; do
  all_running || fail '后端、解析进程或前端没有启动成功，原因见上面的提示。'
  tries=$((tries + 1))
  [ "$tries" -lt 60 ] || fail '等了 30 秒仍没有启动成功。'
  sleep 0.5
done

printf '\n网站已启动，用浏览器打开：\n  http://127.0.0.1:%s\n' "$FRONTEND_PORT"
if [ -n "$LAN_IPS" ]; then
  printf '\n同一局域网的其他设备打开：\n'
  # shellcheck disable=SC2086
  printf "  http://%s:$FRONTEND_PORT\n" $LAN_IPS
  printf '注意：这一版没有登录，同一网络里的人都能看到和上传。\n'
fi
printf '\n按 Ctrl+C 停止。\n'

while all_running; do sleep 1; done
fail '后端、解析进程或前端意外停止，原因见上面的提示。'
