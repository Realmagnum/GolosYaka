#!/bin/bash
# Download the ONNX Runtime dylib used by gigaam4-cli into third_party/.
#
# We take the macOS arm64 wheel from PyPI (the Homebrew bottle is built for
# macOS 26 and would raise the helper's minimum OS). Headers are still needed
# at compile time; install them with `brew install onnxruntime` or point
# GOLOSYAKA_ONNXRUNTIME_DIR at a directory containing include/onnxruntime.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DEST="$ROOT/third_party/onnxruntime"
VERSION="${ONNXRUNTIME_VERSION:-1.32.0}"
mkdir -p "$DEST"

URL="${ONNXRUNTIME_WHEEL_URL:-}"
if [[ -z "$URL" ]]; then
    URL="$(curl -fsSL --retry 3 --retry-delay 2 "https://pypi.org/pypi/onnxruntime/$VERSION/json" \
      | jq -r '.urls[].url | select(test("macosx") and test("arm64|universal2"))' \
      | head -n 1)"
fi
if [[ -z "$URL" ]]; then
    echo "❌ Не найден macOS arm64 wheel onnxruntime $VERSION." >&2
    echo "   Задайте URL вручную: ONNXRUNTIME_WHEEL_URL=https://.../onnxruntime-*.whl $0" >&2
    echo "   Либо скопируйте dylib из установленного Python-пакета:" >&2
    echo "     cp \$(python -c 'import onnxruntime,pathlib;print(pathlib.Path(onnxruntime.__file__).parent/\"capi/libonnxruntime.1.32.0.dylib\")') \\" >&2
    echo "        third_party/onnxruntime/libonnxruntime.1.dylib" >&2
    exit 1
fi

echo "==> ONNX Runtime $VERSION: $URL"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
curl -L --fail --silent --show-error -o "$TMP/ort.whl" "$URL"
unzip -q "$TMP/ort.whl" -d "$TMP/whl"
cp "$TMP"/whl/onnxruntime/capi/libonnxruntime.*.dylib "$DEST/libonnxruntime.1.dylib"
echo "==> Готово: $DEST/libonnxruntime.1.dylib"
if [[ ! -f "${GOLOSYAKA_ONNXRUNTIME_DIR:-/opt/homebrew}/include/onnxruntime/onnxruntime_cxx_api.h" ]]; then
    echo "⚠️  Заголовки ONNX Runtime не найдены. Установите: brew install onnxruntime"
fi
