#!/usr/bin/env python3
"""Reference GigaAM-v4 / Multilingual-v2 runner for research & benchmarking.

Outputs JSON compatible with GolosYaka's TimedWord model:
{"text": ..., "e2e": ..., "raw": ..., "words": [...], "duration": ..., "rtf": ...}
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

import numpy as np
import soundfile as sf
import torch
from transformers import AutoModel


def pick_device(requested: str) -> str:
    if requested != "auto":
        return requested
    if torch.backends.mps.is_available():
        return "mps"
    return "cpu"


def audio_duration(path: Path) -> float:
    info = sf.info(str(path))
    return info.frames / info.samplerate


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("audio", type=Path)
    ap.add_argument("--model", default="models/gigaam-v4")
    ap.add_argument("--revision", default="rnnt")
    ap.add_argument("--device", default="auto")
    ap.add_argument("--language", default=None)
    ap.add_argument("--longform", action="store_true", help="use VAD longform pipeline")
    ap.add_argument("--words", action="store_true")
    ap.add_argument("--head", default="e2e", choices=["e2e", "raw"])
    ap.add_argument("--repeat", type=int, default=1)
    args = ap.parse_args()

    device = pick_device(args.device)
    t0 = time.time()
    kwargs = dict(revision=args.revision, trust_remote_code=True, device=device)
    if args.language:
        kwargs["language"] = args.language
    model = AutoModel.from_pretrained(args.model, **kwargs).eval()
    load_s = time.time() - t0

    duration = audio_duration(args.audio)
    runtimes = []
    result = None
    with torch.inference_mode():
        for _ in range(args.repeat):
            t = time.time()
            if args.longform:
                result = model.transcribe_longform(
                    str(args.audio), word_timestamps=args.words, language=args.language
                )
            else:
                result = model.transcribe(
                    str(args.audio), word_timestamps=args.words, language=args.language
                )
            runtimes.append(time.time() - t)

    heads = {name: (r.text, getattr(r, "words", None)) for name, r in result.items()}
    chosen_text, chosen_words = heads[args.head]
    words = None
    if chosen_words:
        words = [{"text": w.text, "start": round(w.start, 3), "end": round(w.end, 3)} for w in chosen_words]
    out = {
        "audio": str(args.audio),
        "model": str(args.model),
        "device": device,
        "duration": round(duration, 3),
        "load_s": round(load_s, 3),
        "runtime_s": round(min(runtimes), 3),
        "rtf": round(min(runtimes) / duration, 4) if duration else None,
        "text": chosen_text,
        "e2e": heads["e2e"][0],
        "raw": heads["raw"][0] if "raw" in heads else None,
        "words": words,
    }
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
