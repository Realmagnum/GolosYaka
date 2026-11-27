#!/usr/bin/env python3
"""Minimal ONNX Runtime runner mirroring the planned C++ gigaam4 helper.

Supports int8 CPU and fp16 CoreML encoder graphs. The RNNT greedy loop is
executed by the exported `*_advance.onnx` graph (4 steps per call), which is
exactly what the packaged CLI will do.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import onnxruntime as ort
import torch
import torchaudio
from transformers import AutoModel

PROVIDERS = {
    "cpu": ["CPUExecutionProvider"],
    "coreml": ["CoreMLExecutionProvider", "CPUExecutionProvider"],
}

MEL_KWARGS = dict(
    sample_rate=16000, n_fft=320, win_length=320, hop_length=160, n_mels=64,
    f_min=0.0, f_max=8000.0, mel_scale="htk", norm=None, center=False,
    power=2.0,
)


class Preprocessor:
    def __init__(self) -> None:
        self.mel = torchaudio.transforms.MelSpectrogram(**MEL_KWARGS)

    def __call__(self, audio: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        wav = torch.from_numpy(audio).float().unsqueeze(0)
        spec = self.mel(wav)
        spec = torch.log(spec.clamp_(1e-09, 1e9))
        # audio_signal is [B, mel, T]
        return spec.numpy().astype(np.float32), np.array([spec.shape[2]], dtype=np.int64)


def load_audio(path: Path) -> np.ndarray:
    import subprocess
    out = subprocess.run(
        ["ffmpeg", "-nostdin", "-loglevel", "error", "-i", str(path), "-f", "f32le",
         "-ac", "1", "-ar", "16000", "-"],
        check=True, capture_output=True,
    ).stdout
    return np.frombuffer(out, dtype=np.float32).copy()


def session(path: Path, provider: str) -> ort.InferenceSession:
    so = ort.SessionOptions()
    so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    so.intra_op_num_threads = 6
    so.inter_op_num_threads = 1
    so.log_severity_level = 3
    return ort.InferenceSession(str(path), sess_options=so, providers=PROVIDERS[provider])


def fp16_cast(a: np.ndarray) -> np.ndarray:
    return a.astype(np.float16)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("audio", type=Path)
    ap.add_argument("--dir", default="onnx_v4_fc_int8")
    ap.add_argument("--provider", default="cpu", choices=list(PROVIDERS))
    ap.add_argument("--model", default="models/gigaam-v4")
    ap.add_argument("--repeat", type=int, default=3)
    args = ap.parse_args()

    enc = session(Path(args.dir) / "rnnt_encoder.onnx", args.provider)
    adv = session(Path(args.dir) / "rnnt_advance.onnx", "cpu")
    m = AutoModel.from_pretrained(args.model, revision="rnnt", trust_remote_code=True).eval()
    tok_e2e = m.model.decodings["e2e"].tokenizer
    tok_raw = m.model.decodings["raw"].tokenizer

    audio = load_audio(args.audio)
    prep = Preprocessor()
    feats, lengths = prep(audio)
    if enc.get_inputs()[0].type == "tensor(float16)":
        feats_in = feats.astype(np.float16)
    else:
        feats_in = feats
    dur = len(audio) / 16000

    times = []
    for i in range(args.repeat):
        t = time.time()
        out = enc.run(None, {enc.get_inputs()[0].name: feats_in, enc.get_inputs()[1].name: lengths})
        enc_len, heads = out
        if heads.dtype == np.float16:
            heads = heads.astype(np.float32)
        (tokens,) = adv.run(None, {adv.get_inputs()[0].name: heads, adv.get_inputs()[1].name: enc_len})
        times.append(time.time() - t)
    rows = tokens.transpose(1, 2, 0)  # [heads, B, steps]
    names = list(m.model.heads)
    texts = {}
    for name, row in zip(names, rows):
        ids = [int(x) for x in row[0] if x >= 0]
        tok = tok_e2e if name == "e2e" else tok_raw
        texts[name] = tok.model.decode(ids)
    print(json.dumps({
        "provider": args.provider,
        "dir": args.dir,
        "duration": round(dur, 3),
        "runtime_s": round(min(times), 3),
        "rtf": round(min(times) / dur, 4),
        "single_run_s": [round(x, 3) for x in times],
        "text": texts.get("e2e"),
        "raw": texts.get("raw"),
        "enc_frames": int(enc_len[0]),
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
