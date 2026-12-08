#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

echo "============================================================"
echo "  SciFig 科研画廊 — 一键环境配置脚本 (macOS / Linux)"
echo "============================================================"

if ! command -v node >/dev/null 2>&1; then
  echo "[错误] 未检测到 Node.js，请先安装 Node.js 20+: https://nodejs.org/"
  exit 1
fi
echo "[1/4] Node.js: $(node --version)"

PY_BIN=""
for cand in "${PYTHON_EXECUTABLE:-}" python3 python; do
  if [ -n "$cand" ] && command -v "$cand" >/dev/null 2>&1; then
    if "$cand" -c "import sys; assert sys.version_info >= (3, 10)" >/dev/null 2>&1; then
      PY_BIN="$cand"
      break
    fi
  fi
done

if [ -z "$PY_BIN" ]; then
  echo "[错误] 未检测到 Python 3.10+，请先安装 Python 3.10+"
  exit 1
fi
echo "[2/4] Python: $("$PY_BIN" --version) -> 创建 .venv 并安装依赖..."

if [ ! -x "$ROOT/.venv/bin/python" ]; then
  "$PY_BIN" -m venv "$ROOT/.venv"
fi
"$ROOT/.venv/bin/python" -m pip install -r "$ROOT/pipeline/requirements.txt"

echo "[3/4] 安装 Node.js 依赖 (npm install)..."
npm install

echo "[4/4] 检查本地种子图库 (web/public/seed)..."
SEED_DIR="$ROOT/web/public/seed"
SEED_ZIP_URL="${SEED_ZIP_URL:-https://github.com/XM-xm56/scifig-gallery/releases/download/v1.0.0/scifig-seed-images.zip}"
if [ ! -d "$SEED_DIR/topconf" ] || [ ! -d "$SEED_DIR/images" ]; then
  FOUND_ZIP=""
  for z in "$ROOT/scifig-seed-images.zip" "$ROOT/dist/scifig-seed-images.zip"; do
    if [ -f "$z" ]; then
      FOUND_ZIP="$z"
      break
    fi
  done
  if [ -z "$FOUND_ZIP" ] && command -v curl >/dev/null 2>&1; then
    echo "  正在从 GitHub Releases 下载 10,000 幅种子图库包 (约 877 MB)..."
    if curl -fL --progress-bar -o "$ROOT/scifig-seed-images.zip" "$SEED_ZIP_URL"; then
      FOUND_ZIP="$ROOT/scifig-seed-images.zip"
    else
      rm -f "$ROOT/scifig-seed-images.zip"
      echo "[提示] 自动下载未成功，请手动下载 $SEED_ZIP_URL 放到项目根目录后重新运行 ./setup.sh"
    fi
  fi
  if [ -n "$FOUND_ZIP" ]; then
    echo "  正在解压 $FOUND_ZIP -> $SEED_DIR ..."
    "$ROOT/.venv/bin/python" -c "import zipfile, sys; z = zipfile.ZipFile(sys.argv[1]); z.extractall(sys.argv[2]); z.close()" "$FOUND_ZIP" "$SEED_DIR"
  fi
fi

if [ ! -d "$SEED_DIR/topconf" ]; then
  echo "[提示] 未检测到完整图库文件夹，请从 GitHub Releases 下载 scifig-seed-images.zip"
  echo "      放到项目根目录后重新运行 ./setup.sh（或解压到 web/public/seed/）。"
fi

npm run build
echo ""
echo "配置完成！运行 ./start.sh 即可启动 http://localhost:3000"
