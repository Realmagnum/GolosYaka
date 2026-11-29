#!/bin/bash
# Общие шаги сборки GolosYaka. Подключается через `source` из build-dev.sh и build-release.sh.
# Требования: macOS, Command Line Tools (swiftc), rsync, python3.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

GOLOSYAKA_MIN_OS="${GOLOSYAKA_MIN_OS:-13.0}"
GOLOSYAKA_BUNDLE_ID="${GOLOSYAKA_BUNDLE_ID:-com.realmagnum.GolosYaka}"
GOLOSYAKA_EXECUTABLE="GolosYaka"
# Откуда берутся реальные ресурсы (ffmpeg, whisper-cli, transcribe-cli, модель GigaAM).
# Можно переопределить: GOLOSYAKA_RESOURCES_DIR=/path/to/Resources ./build-release.sh
# Иначе ищем установленное приложение: сначала новое имя, затем старое (Golosok) — ресурсы
# у форка те же, а старая установка ещё может быть на месте.
if [[ -n "${GOLOSYAKA_RESOURCES_DIR:-}" ]]; then
    GOLOSYAKA_RESOURCES_SRC="$GOLOSYAKA_RESOURCES_DIR"
elif [[ -d "/Applications/GolosYaka.app/Contents/Resources" ]]; then
    GOLOSYAKA_RESOURCES_SRC="/Applications/GolosYaka.app/Contents/Resources"
else
    GOLOSYAKA_RESOURCES_SRC="/Applications/Golosok.app/Contents/Resources"
fi

read_version() {
    local version
    version="$(head -n 1 "$ROOT/VERSION" | tr -d '[:space:]')"
    if [[ -z "$version" ]]; then
        echo "❌ Файл VERSION пуст" >&2
        return 1
    fi
    printf '%s\n' "$version"
}

read_build_number() {
    local number
    number="$(git -C "$ROOT" rev-list --count HEAD 2>/dev/null || echo 1)"
    printf '%s\n' "$number"
}

verify_invariants() {
    echo "==> Проверка архитектурных инвариантов и локализации..."
    python3 "$ROOT/scripts/verify_project_invariants.py"
}

# compile_binary <arm64|x86_64|universal> <output-path>
compile_binary() {
    local archs="$1"
    local output="$2"
    local sdk
    sdk="$(xcrun --show-sdk-path)"
    local -a inputs=("$ROOT"/GolosYaka/*.swift)
    local tmp_dir
    tmp_dir="$(mktemp -d)"
    trap 'rm -rf "$tmp_dir"' RETURN

    local -a targets=()
    case "$archs" in
        universal) targets=("arm64-apple-macos${GOLOSYAKA_MIN_OS}" "x86_64-apple-macos${GOLOSYAKA_MIN_OS}") ;;
        arm64) targets=("arm64-apple-macos${GOLOSYAKA_MIN_OS}") ;;
        x86_64) targets=("x86_64-apple-macos${GOLOSYAKA_MIN_OS}") ;;
        *) echo "❌ Неизвестная архитектура: $archs" >&2; return 1 ;;
    esac

    local -a slices=()
    local target
    for target in "${targets[@]}"; do
        local slice="$tmp_dir/${target%%-*}"
        echo "==> Компиляция ($target)..."
        swiftc -parse-as-library -target "$target" -O -sdk "$sdk" "${inputs[@]}" -o "$slice"
        slices+=("$slice")
    done

    mkdir -p "$(dirname "$output")"
    if [[ ${#slices[@]} -eq 1 ]]; then
        cp "${slices[0]}" "$output"
    else
        lipo -create "${slices[@]}" -output "$output"
    fi
    chmod +x "$output"
    echo "==> Бинарник: $(file -b "$output")"
}

# stage_gigaam4 <resources-dir>
# Собирает gigaam4-cli (arm64) и кладёт модель GigaAM v4 в Resources/gigaam4.
# Пропускается, если исходники, ассеты или ONNX Runtime недоступны, — приложение
# тогда работает на GigaAM v3.
stage_gigaam4() {
    local resources="$1"
    local src="$ROOT/GolosYaka/gigaam4-src"
    local assets="${GOLOSYAKA_GIGAAM4_ASSETS:-$ROOT/GolosYaka/gigaam4}"
    local ort="${GOLOSYAKA_ONNXRUNTIME_DIR:-/opt/homebrew}"
    local ort_lib="${GOLOSYAKA_ONNXRUNTIME_LIB:-$ROOT/third_party/onnxruntime/libonnxruntime.1.dylib}"

    if [[ ! -f "$src/gigaam4.cpp" || ! -f "$assets/encoder.onnx" || ! -f "$ort/include/onnxruntime/onnxruntime_cxx_api.h" || ! -f "$ort_lib" ]]; then
        echo "⚠️  GigaAM v4: ассеты или ONNX Runtime не найдены — helper не собран."
        echo "    Ожидались: $assets/encoder.onnx и $ort/include/onnxruntime."
        return 0
    fi

    local asset
    for asset in encoder.onnx vad.onnx weights_e2e.bin weights_e2e.txt tokens_e2e.txt weights_raw.bin weights_raw.txt tokens_raw.txt mel_fb.bin hann.bin meta.json; do
        if [[ ! -s "$assets/$asset" ]]; then
            echo "❌ Неполный комплект GigaAM v4: $assets/$asset" >&2
            return 1
        fi
    done

    local sdk
    sdk="$(xcrun --show-sdk-path)"
    echo "==> Сборка gigaam4-cli (arm64, ONNX Runtime из $ort)..."
    clang++ -std=c++17 -O2 -arch arm64 -mmacosx-version-min=14.0 \
        -isysroot "$sdk" -isystem "$sdk/usr/include/c++/v1" \
        -I"$ort/include/onnxruntime" -I"$ort/include" \
        "$src/gigaam4.cpp" "$src/gigaam4_cli.cpp" \
        -o "$resources/gigaam4-cli" \
        "$ort_lib" -framework Accelerate \
        -Wl,-rpath,@executable_path
    local ort_id
    ort_id="$(otool -D "$ort_lib" | tail -n 1)"
    if [[ "$ort_id" != "@rpath/libonnxruntime.1.dylib" ]]; then
        install_name_tool -change "$ort_id" "@rpath/libonnxruntime.1.dylib" "$resources/gigaam4-cli" || true
    fi

    echo "==> Копирование модели GigaAM v4..."
    mkdir -p "$resources/gigaam4"
    rsync -a --exclude '.DS_Store' "$assets"/ "$resources/gigaam4"/
    cp "$ort_lib" "$resources/libonnxruntime.1.dylib"
}

# enforce_no_symlinks <bundle-path>
enforce_no_symlinks() {
    local bundle="$1"
    local offenders
    offenders="$(find "$bundle" -type l -print)"
    if [[ -n "$offenders" ]]; then
        echo "❌ В бандле остались симлинки (бандл невалиден для распространения):" >&2
        echo "$offenders" >&2
        return 1
    fi
}

# stage_bundle <bundle-path> <binary> <version> <build-number>
stage_bundle() {
    local bundle="$1"
    local binary="$2"
    local version="$3"
    local build_number="$4"
    local contents="$bundle/Contents"
    local resources="$contents/Resources"

    # Проверяем источник до удаления предыдущей рабочей сборки.
    if [[ ! -d "$GOLOSYAKA_RESOURCES_SRC" ]]; then
        echo "❌ Не найдены исходные ресурсы: $GOLOSYAKA_RESOURCES_SRC" >&2
        echo "   Укажите каталог: GOLOSYAKA_RESOURCES_DIR=/path/to/Resources" >&2
        return 1
    fi
    local source_real target_real
    source_real="$(python3 -c 'import os,sys; print(os.path.realpath(sys.argv[1]))' "$GOLOSYAKA_RESOURCES_SRC")"
    target_real="$(python3 -c 'import os,sys; print(os.path.realpath(sys.argv[1]))' "$bundle")"
    if [[ "$source_real" == "$target_real" || "$source_real" == "$target_real/"* ]]; then
        echo "❌ Источник ресурсов находится внутри пересобираемого бандла: $source_real" >&2
        return 1
    fi
    local required
    for required in ffmpeg whisper-cli transcribe-cli; do
        if [[ ! -s "$GOLOSYAKA_RESOURCES_SRC/$required" ]]; then
            echo "❌ Отсутствует обязательный ресурс: $GOLOSYAKA_RESOURCES_SRC/$required" >&2
            return 1
        fi
    done

    echo "==> Сборка бандла: $bundle"
    rm -rf "$bundle"
    mkdir -p "$contents/MacOS" "$resources"
    printf 'APPL????' > "$contents/PkgInfo"

    cp "$binary" "$contents/MacOS/$GOLOSYAKA_EXECUTABLE"

    if [[ ! -d "$GOLOSYAKA_RESOURCES_SRC" ]]; then
        echo "❌ Не найдены исходные ресурсы: $GOLOSYAKA_RESOURCES_SRC" >&2
        echo "   Укажите каталог: GOLOSYAKA_RESOURCES_DIR=/path/to/Resources" >&2
        return 1
    fi

    echo "==> Копирование ресурсов реальными файлами (без симлинков): $GOLOSYAKA_RESOURCES_SRC"
    # --copy-links разворачивает симлинки старого dev-бандла, --exclude .lproj —
    # локализации генерируются из String Catalog ниже.
    # GigaAM v3 (~261 МБ) не входит в релиз: она скачивается при выборе модели.
    # Для офлайн-разработки можно вернуть её в бандл: GOLOSYAKA_BUNDLE_V3=1.
    local -a exclude=(--exclude '*.lproj' --exclude '.DS_Store' --exclude 'README.md')
    if [[ "${GOLOSYAKA_BUNDLE_V3:-0}" != "1" ]]; then
        exclude+=(--exclude 'gigaam.gguf')
    fi
    rsync -a --copy-links "${exclude[@]}" \
        "$GOLOSYAKA_RESOURCES_SRC"/ "$resources"/

    # Генерируем актуальную иконку AppIcon.icns и AppLogo.png из репозитория,
    # чтобы не тянуть старую иконку из унаследованного Assets.car / AppIcon.icns.
    local icon_src="$ROOT/GolosYaka/Assets.xcassets/AppIcon.appiconset/icon_idle.png"
    if [[ -f "$icon_src" ]]; then
        local iconset_tmp
        iconset_tmp="$(mktemp -d)/AppIcon.iconset"
        mkdir -p "$iconset_tmp"
        sips -z 16 16     "$icon_src" --out "$iconset_tmp/icon_16x16.png"      >/dev/null
        sips -z 32 32     "$icon_src" --out "$iconset_tmp/icon_16x16@2x.png"   >/dev/null
        sips -z 32 32     "$icon_src" --out "$iconset_tmp/icon_32x32.png"      >/dev/null
        sips -z 64 64     "$icon_src" --out "$iconset_tmp/icon_32x32@2x.png"   >/dev/null
        sips -z 128 128   "$icon_src" --out "$iconset_tmp/icon_128x128.png"    >/dev/null
        sips -z 256 256   "$icon_src" --out "$iconset_tmp/icon_128x128@2x.png" >/dev/null
        sips -z 256 256   "$icon_src" --out "$iconset_tmp/icon_256x256.png"    >/dev/null
        sips -z 512 512   "$icon_src" --out "$iconset_tmp/icon_256x256@2x.png" >/dev/null
        sips -z 512 512   "$icon_src" --out "$iconset_tmp/icon_512x512.png"    >/dev/null
        cp "$icon_src" "$iconset_tmp/icon_512x512@2x.png"
        iconutil -c icns "$iconset_tmp" -o "$resources/AppIcon.icns"
        rm -rf "$(dirname "$iconset_tmp")"
        cp "$icon_src" "$resources/AppLogo.png"
        rm -f "$resources/Assets.car"
    fi

    stage_gigaam4 "$resources"

    python3 "$ROOT/scripts/generate_localizations.py" \
        --xcstrings "$ROOT/GolosYaka/Localizable.xcstrings" \
        --resources-dir "$resources"

    # Юридические тексты обязаны ехать внутри бандла, а не только в репозитории.
    cp "$ROOT/LICENSE" "$resources/LICENSE.md"
    cp "$ROOT/THIRD-PARTY-NOTICES.md" "$resources/THIRD-PARTY-NOTICES.md"

    python3 "$ROOT/scripts/generate_info_plist.py" \
        --template "$ROOT/Info.plist" \
        --output "$contents/Info.plist" \
        --marketing-version "$version" \
        --build-number "$build_number" \
        --min-os "$GOLOSYAKA_MIN_OS" \
        --bundle-id "$GOLOSYAKA_BUNDLE_ID" \
        --executable "$GOLOSYAKA_EXECUTABLE"

    enforce_no_symlinks "$bundle"
}

# sign_bundle <bundle-path> <identity|-> [hardened]
sign_bundle() {
    local bundle="$1"
    local identity="$2"
    local hardened="${3:-}"

    xattr -cr "$bundle"
    local -a args=(--force --deep --timestamp --options runtime --entitlements "$ROOT/GolosYaka.entitlements")
    if [[ "$hardened" != "hardened" ]]; then
        args=(--force --deep)
    fi

    echo "==> Подпись ($identity${hardened:+, hardened runtime})..."
    codesign "${args[@]}" --sign "$identity" "$bundle"

    echo "==> Проверка подписи..."
    codesign --verify --strict --deep --verbose=2 "$bundle"
}

print_banner() {
    echo "╭──────────────────────────────────────────────╮"
    printf "│ GolosYaka %-36s│\n" "$1"
    echo "╰──────────────────────────────────────────────╯"
}
