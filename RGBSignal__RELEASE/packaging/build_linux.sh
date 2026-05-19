#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT_DIR"

echo "[1/4] 清理旧构建目录"
rm -rf build dist

echo "[2/4] 安装构建依赖"
python3 -m pip install -U pip
python3 -m pip install -r requirements.txt
python3 -m pip install -r requirements-build.txt

echo "[3/4] 执行 PyInstaller"
pyinstaller --noconfirm --clean packaging/rgb_signal.spec

echo "[4/4] 生成分发包"
mkdir -p dist/release
cp -r dist/RGBSignalViz dist/release/
cp README.md dist/release/
cp config.json.example dist/release/config.json

echo "构建完成: $ROOT_DIR/dist/release"
echo "请把 dist/release 整个目录发给用户，用户直接运行 RGBSignalViz 即可。"
