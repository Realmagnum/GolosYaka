#!/usr/bin/env python3
"""Export GigaAM-v4 (RNN-T) to full-context ONNX and quantize the encoder.

Usage (from the repository root, inside a venv with torch/onnx/onnxruntime):
    python scripts/gigaam4/export_onnx.py \
        --model research/models/gigaam-v4 --out research/onnx_v4_fc

Outputs:
    <out>/rnnt_encoder.onnx        FP32 encoder + both head projections
    <out>/rnnt_advance.onnx        exported 4-step RNN-T advance graph
    <out>/rnnt_encoder_int8.onnx   dynamically quantized encoder (QInt8, per-channel)
    <out>/rnnt.yaml, tokenizers
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path

import torch
from transformers import AutoModel


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="research/models/gigaam-v4")
    ap.add_argument("--out", default="research/onnx_v4_fc")
    ap.add_argument("--skip-quantize", action="store_true")
    args = ap.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    model = AutoModel.from_pretrained(args.model, revision="rnnt", trust_remote_code=True).eval()
    model.to_onnx(str(out))
    print("exported:", sorted(p.name for p in out.iterdir()))

    if args.skip_quantize:
        return 0

    from onnxruntime.quantization import QuantType, quantize_dynamic

    src = out / "rnnt_encoder.onnx"
    dst = out / "rnnt_encoder_int8.onnx"
    quantize_dynamic(str(src), str(dst), weight_type=QuantType.QInt8, per_channel=True)
    print("quantized:", dst, f"{os.path.getsize(dst) / 1e6:.1f} MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
