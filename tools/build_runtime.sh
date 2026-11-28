#!/usr/bin/env bash
# 在 Linux 上重建 Windows 运行环境 runtime.zip（不需要 Windows 机器）。
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p deps build
PY=3.12.8
[ -f deps/python-$PY-embed-amd64.zip ] || curl -sL -o deps/python-$PY-embed-amd64.zip \
  https://www.python.org/ftp/python/$PY/python-$PY-embed-amd64.zip
pip download --only-binary=:all: --platform win_amd64 --python-version 3.12 --implementation cp \
  --no-deps -d deps -r tools/requirements-windows.txt
rm -rf build/python && mkdir -p build/python/Lib/site-packages
(cd build/python && unzip -q ../../deps/python-$PY-embed-amd64.zip)
for w in deps/*.whl; do
  case "$w" in
    *msvc_runtime*) unzip -q -j -o "$w" 'msvc_runtime-*.data/data/*.dll' -x '*/Scripts/*' -d build/python ;;
    *) unzip -q -o "$w" -d build/python/Lib/site-packages ;;
  esac
done
printf 'python312.zip\n.\nLib\\site-packages\n..\\..\\app\nimport site\n' > build/python/python312._pth
(cd build && rm -f ../runtime.zip && zip -q -r -9 ../runtime.zip python)
echo "runtime.zip ready"
