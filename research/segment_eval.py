#!/usr/bin/env python3
"""Large segmentation evaluation: chunked vs hybrid vs native default/tuned.

Selects N files (default 100) in a duration band, runs all four variants on the
same audio and model, stores texts + stats for later punctuation judging.
"""
from __future__ import annotations

import argparse
import json
import re
import statistics as st
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import torch
from transformers import AutoModel

sys.path.insert(0, str(Path(__file__).parent))
from chunker_ab import (  # noqa: E402
    AUDIO, SR, WORD_RE, chunked_text, fmt_stats, read_wav, remove_boundary_duplicate, write_wav,
)
from hybrid_ab import build_windows  # noqa: E402

CLI = "/Users/rm/Documents/!Projects/GolosYaka-Build/gigaam4/GolosYaka-Dev.app/Contents/Resources/gigaam4-cli"
MODEL_DIR = "/Users/rm/Documents/!Projects/GolosYaka-Build/gigaam4/GolosYaka-Dev.app/Contents/Resources/gigaam4"
PY_MODEL = "research/models/gigaam-v4"


def hybrid_text(mod, model, vad, cli: str, model_dir: str, wav: Path,
                audio, tmp: Path) -> tuple[str, int, float]:
    started = time.time()
    _, boundaries = mod._segment_audio_file(
        str(wav), SR, merge_gap=0.7, pad=0.2, strict_limit_duration=24.0,
        device=model.model._device, vad=vad,
    )
    windows = build_windows(boundaries, len(audio) / SR)
    texts = []
    for idx, (s, e) in enumerate(windows):
        path = tmp / f"h_{idx}.wav"
        write_wav(path, audio[int(s * SR):int(e * SR)])
        out = subprocess.run([cli, "-m", model_dir, "--json", str(path)],
                             capture_output=True, text=True, check=True).stdout
        text = json.loads(out)["text"]
        cleaned = remove_boundary_duplicate(" ".join(texts), text)
        if cleaned.strip():
            texts.append(cleaned.strip())
    return " ".join(texts), len(windows), time.time() - started


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=100)
    ap.add_argument("--min-seconds", type=float, default=20)
    ap.add_argument("--max-seconds", type=float, default=150)
    ap.add_argument("--out", default="research/bench/segment_eval.json")
    args = ap.parse_args()

    rows = [json.loads(l) for l in open("research/bench/v4_results.jsonl") if l.strip()]
    picked = []
    for r in rows:
        words = r["v4"]["e2e"].get("words") or []
        dur = words[-1]["end"] if words else 0
        if args.min_seconds <= dur <= args.max_seconds and r.get("ok"):
            picked.append((r, dur))
    picked.sort(key=lambda x: x[1])
    if len(picked) > args.limit:
        step = len(picked) / args.limit
        picked = [picked[int(i * step)] for i in range(args.limit)]
    print(f"files: {len(picked)} minutes: {sum(d for _, d in picked)/60:.1f}", flush=True)

    model = AutoModel.from_pretrained(PY_MODEL, revision="rnnt", trust_remote_code=True, device="mps").eval()
    mod = sys.modules[type(model).__module__]
    vad = mod._load_vad_from_assets(*model._longform_vad_asset_paths, device=model.model._device)

    results = []
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        for n, (row, dur) in enumerate(picked, 1):
            nid = row["id"]
            src = AUDIO / f"{nid}.m4a"
            if not src.exists():
                src = AUDIO / f"{nid}.wav"
            wav = tmp / f"{nid}.wav"
            subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-i", str(src),
                            "-ar", str(SR), "-ac", "1", "-c:a", "pcm_s16le", str(wav)], check=True)
            audio = read_wav(wav)

            c_text, c_secs, chunks = chunked_text(CLI, MODEL_DIR, audio, tmp)
            h_text, windows, h_secs = hybrid_text(mod, model, vad, CLI, MODEL_DIR, wav, audio, tmp)

            started = time.time()
            with torch.inference_mode():
                native = model.transcribe_longform(str(wav), word_timestamps=False)["e2e"].text
            n_secs = time.time() - started
            started = time.time()
            with torch.inference_mode():
                tuned = model.transcribe_longform(
                    str(wav), word_timestamps=False,
                    merge_gap=2.0, pad=0.3, min_silence_duration=0.5)["e2e"].text
            t_secs = time.time() - started

            out = {
                "id": nid,
                "duration": round(dur, 1),
                "chunks": chunks,
                "windows": windows,
                "chunked": {"text": c_text, "seconds": round(c_secs, 1), **fmt_stats(c_text)},
                "hybrid": {"text": h_text, "seconds": round(h_secs, 1), **fmt_stats(h_text)},
                "native_default": {"text": native, "seconds": round(n_secs, 1), **fmt_stats(native)},
                "native_tuned": {"text": tuned, "seconds": round(t_secs, 1), **fmt_stats(tuned)},
            }
            results.append(out)
            print(f"[{n}/{len(picked)}] {nid} {dur:.0f}s "
                  f"pts c/h/t/d = {out['chunked']['sentences_per_100w']}/"
                  f"{out['hybrid']['sentences_per_100w']}/"
                  f"{out['native_tuned']['sentences_per_100w']}/"
                  f"{out['native_default']['sentences_per_100w']}", flush=True)

    agg = {}
    for key in ("chunked", "hybrid", "native_default", "native_tuned"):
        w = sum(r[key]["words"] for r in results)
        agg[key] = {
            "words": w,
            "sentences_per_100w": round(sum(r[key]["sentences_per_100w"] * r[key]["words"] for r in results) / w, 2),
            "commas_per_100w": round(sum(r[key]["commas_per_100w"] * r[key]["words"] for r in results) / w, 2),
            "seconds_total": round(sum(r[key]["seconds"] for r in results), 1),
        }
    payload = {
        "files": len(results),
        "total_minutes": round(sum(r["duration"] for r in results) / 60, 1),
        "aggregate": agg,
        "pairs": results,
    }
    Path(args.out).write_text(json.dumps(payload, ensure_ascii=False, indent=2))
    print(json.dumps({k: v for k, v in payload.items() if k != "pairs"}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
