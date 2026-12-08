#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

if [ ! -d "$ROOT/node_modules" ]; then
  echo "[提示] 未检测到 node_modules，请先运行 ./setup.sh"
  exit 1
fi

if [ ! -f "$ROOT/web/.next/BUILD_ID" ] || [ -f "$ROOT/.scifig-needs-build" ]; then
  if [ -f "$ROOT/.scifig-needs-build" ]; then
    echo "检测到新版本更新，正在自动重新构建生产包..."
  fi
  npm run build
  rm -f "$ROOT/.scifig-needs-build"
fi

echo "正在启动 SciFig 科研画廊 -> http://localhost:3000"
npm run start
