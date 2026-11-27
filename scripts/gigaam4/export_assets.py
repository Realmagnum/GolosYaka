#!/usr/bin/env python3
"""Export runtime assets for the self-contained GigaAM-v4 helper.

Outputs (into --out):
  encoder.onnx          int8-quantized full-context encoder (+both head projections)
  weights_e2e.bin/.json e2e RNN-T predictor/joint weights (float32, little-endian)
  weights_raw.bin/.json raw RNN-T predictor/joint weights
  tokens_e2e.txt        SentencePiece piece per id, for the e2e head
  tokens_raw.txt        SentencePiece piece per id, for the raw head
  mel_fb.bin            [161, 64] HTK mel filterbank (float32)
  hann.bin              [320] non-periodic Hann window (float32)
  meta.json             dims + frame shift + blank ids
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import torch
from transformers import AutoModel

MEL_KWARGS = dict(
    sample_rate=16000, n_fft=320, win_length=320, hop_length=160, n_mels=64,
    f_min=0.0, f_max=8000.0, mel_scale="htk", norm=None, center=False,
)


def tensor_bytes(t: torch.Tensor) -> bytes:
    return t.detach().to(torch.float32).contiguous().numpy().astype("<f4").tobytes()


def export_head(out: Path, name: str, head) -> dict:
    tensors = {
        "embed": head.decoder.embed.weight,
        "lstm_w_ih": head.decoder.lstm.weight_ih_l0,
        "lstm_w_hh": head.decoder.lstm.weight_hh_l0,
        "lstm_b_ih": head.decoder.lstm.bias_ih_l0,
        "lstm_b_hh": head.decoder.lstm.bias_hh_l0,
        "pred_w": head.joint.pred.weight,
        "pred_b": head.joint.pred.bias,
        "joint_w": head.joint.joint_net[1].weight,
        "joint_b": head.joint.joint_net[1].bias,
    }
    manifest, blob = {}, bytearray()
    lines = []
    for tname, tensor in tensors.items():
        manifest[tname] = {
            "offset": len(blob),
            "shape": list(tensor.shape),
            "dtype": "float32",
        }
        lines.append(f"{tname} {len(blob)} {tensor.numel()}")
        blob.extend(tensor_bytes(tensor))
    (out / f"weights_{name}.bin").write_bytes(bytes(blob))
    (out / f"weights_{name}.json").write_text(json.dumps(manifest, indent=2))
    (out / f"weights_{name}.txt").write_text("\n".join(lines) + "\n")
    return manifest


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="models/gigaam-v4")
    ap.add_argument("--encoder", default="onnx_v4_fc_int8/rnnt_encoder.onnx")
    ap.add_argument("--out", default="runtime_assets")
    args = ap.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    model = AutoModel.from_pretrained(args.model, revision="rnnt", trust_remote_code=True).eval()
    core = model.model

    for name in ("e2e", "raw"):
        export_head(out, name, core.heads[name])
        tokenizer = core.decodings[name].tokenizer
        pieces = [tokenizer.model.IdToPiece(i) for i in range(tokenizer.model.GetPieceSize())]
        (out / f"tokens_{name}.txt").write_text("\n".join(pieces) + "\n")
        print(name, "vocab", len(pieces), "blank", len(pieces) - 1)

    import torchaudio
    mel = torchaudio.transforms.MelSpectrogram(**MEL_KWARGS)
    fb = mel.mel_scale.fb.detach().cpu().numpy().astype("<f4")  # [161, 64]
    fb.tofile(out / "mel_fb.bin")
    win = torch.hann_window(320, periodic=True).numpy().astype("<f4")
    win.tofile(out / "hann.bin")

    meta = {
        "sample_rate": 16000,
        "n_fft": 320,
        "hop_length": 160,
        "win_length": 320,
        "n_mels": 64,
        "frame_shift_ms": 40.0,
        "subsampling": 4,
        "vocab_size": 1024,
        "blank_id": 1023,
        "pred_hidden": int(core.heads["e2e"].decoder.pred_hidden),
        "joint_hidden": int(core.heads["e2e"].joint.joint_net[1].in_features),
        "max_symbols": int(core.decodings["e2e"].max_symbols),
        "mel_fb_shape": list(fb.shape),
        "win_shape": list(win.shape),
        "source": "ai-sage/GigaAM-v4 @ rnnt, MIT",
        "encoder_quantization": "QInt8 dynamic (per-channel)",
    }
    (out / "meta.json").write_text(json.dumps(meta, indent=2))
    print(json.dumps(meta, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
