#!/usr/bin/env python3
"""Export the native GigaAM VAD (5-layer Conformer, 64-mel) to ONNX.

Input:  audio_signal [B, 64, T] (same log-mel as ASR), length [B]
Output: logits [B, T/4]  (apply sigmoid -> speech probability per 40 ms step)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import torch
from transformers import AutoModel

ROOT = Path(__file__).resolve().parents[2]
MODEL = str(ROOT / "research/models/gigaam-v4")
OUT = ROOT / "research/onnx_vad"


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    model = AutoModel.from_pretrained(MODEL, revision="rnnt", trust_remote_code=True).eval()
    mod = sys.modules[type(model).__module__]
    vad = mod._load_vad_from_assets(
        f"{MODEL}/vad.safetensors", f"{MODEL}/vad_config.json", device="cpu"
    ).eval()

    features = torch.randn(1, 64, 1000)
    lengths = torch.tensor([1000])
    out = vad(features, lengths)
    print("torch output", tuple(out.shape))

    torch.onnx.export(
        vad,
        (features, lengths),
        str(OUT / "vad.onnx"),
        input_names=["audio_signal", "length"],
        output_names=["logits"],
        dynamic_axes={
            "audio_signal": {0: "batch", 2: "frames"},
            "length": {0: "batch"},
            "logits": {0: "batch", 1: "steps"},
        },
        opset_version=17,
        do_constant_folding=True,
        dynamo=False,
    )
    print("saved", OUT / "vad.onnx")

    import onnxruntime as ort
    session = ort.InferenceSession(str(OUT / "vad.onnx"), providers=["CPUExecutionProvider"])
    got = session.run(None, {"audio_signal": features.numpy(), "length": lengths.numpy()})[0]
    print("onnx output", got.shape, "maxdiff", float(np.abs(got - out.detach().numpy()).max()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
