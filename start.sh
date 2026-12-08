#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

if [ ! -d "$ROOT/node_modules" ]; then
  echo "[提示] 未检测到 node_modules，请先运行 ./setup.sh"
  exit 1
fi

if [ ! -f "$ROOT/web/.next/BUILD_ID" ]; then
  npm run build
fi

echo "正在启动 SciFig 科研画廊 -> http://localhost:3000"
npm run start
