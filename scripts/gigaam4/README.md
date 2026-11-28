# GigaAM v4 runtime assets

The app ships a quantized ONNX encoder plus a tiny set of text/binary assets that
`gigaam4-cli` reads at runtime. Large files are not committed; generate them with
the scripts below.

## Prerequisites

- macOS on Apple Silicon, Python 3.13, `uv`, `ffmpeg`
- ~4 GB free disk for the FP32 export and the HF snapshot

```bash
cd research
uv venv --python 3.13 .venv
uv pip install --python .venv/bin/python torch torchaudio onnx onnxruntime \
  "transformers<5" hydra-core omegaconf sentencepiece soundfile numpy \
  huggingface_hub tqdm onnxconverter-common
```

## 1. Download the model

```bash
.venv/bin/python - <<'PY'
from huggingface_hub import snapshot_download
snapshot_download("ai-sage/GigaAM-v4", local_dir="models/gigaam-v4")
PY
```

## 2. Export + quantize

From the repository root (the venv lives in `research/.venv`):

```bash
cd research
.venv/bin/python ../scripts/gigaam4/export_onnx.py \
  --model models/gigaam-v4 --out onnx_v4_fc

mkdir -p onnx_v4_fc_int8
cp onnx_v4_fc/rnnt_encoder_int8.onnx onnx_v4_fc_int8/rnnt_encoder.onnx
cp onnx_v4_fc/rnnt_advance.onnx onnx_v4_fc_int8/
cp onnx_v4_fc/rnnt.yaml onnx_v4_fc/*.model onnx_v4_fc_int8/
```

## 3. Runtime assets

```bash
.venv/bin/python ../scripts/gigaam4/export_assets.py \
  --model models/gigaam-v4 \
  --encoder onnx_v4_fc_int8/rnnt_encoder.onnx \
  --out runtime_assets
mkdir -p ../GolosYaka/gigaam4
rsync -a runtime_assets/ ../GolosYaka/gigaam4/
```

## 4. VAD

```bash
.venv/bin/python ../scripts/gigaam4/export_vad.py
cp onnx_vad/vad.onnx ../GolosYaka/gigaam4/vad.onnx
```

`GolosYaka/gigaam4/` then contains `encoder.onnx` (242 MB), `vad.onnx` (7.7 MB), `weights_e2e.bin`,
`weights_raw.bin`, token pieces, `mel_fb.bin`, `hann.bin` and `meta.json`.

## 4. ONNX Runtime

`scripts/build_common.sh` looks for headers in `/opt/homebrew/include/onnxruntime`
and for the runtime in `third_party/onnxruntime/libonnxruntime.1.dylib`
(override with `GOLOSYAKA_ONNXRUNTIME_DIR` / `GOLOSYAKA_ONNXRUNTIME_LIB`).

The dylib can be copied from any ONNX Runtime 1.32 installation, e.g.

```bash
cp "$(python -c 'import onnxruntime, pathlib; print(pathlib.Path(onnxruntime.__file__).parent/"capi/libonnxruntime.1.32.0.dylib")')" \
  third_party/onnxruntime/libonnxruntime.1.dylib
```

Headers: `brew install onnxruntime` (1.32.0) or download a matching release.
The wheel dylib is built for macOS 14+, which is why the helper targets 14.0
while the app itself still targets 13.0.
