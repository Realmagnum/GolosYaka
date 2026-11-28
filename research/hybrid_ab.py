#!/usr/bin/env python3
"""Hybrid: native GigaAM VAD boundaries packed into <=24.25 s windows.

Why: default VAD longform over-segments (each segment is formatted as its own
sentence), while our fixed 25 s chunker sometimes runs sentences together. The
hybrid uses VAD to find speech boundaries but keeps the app's window size,
0.75 s overlap and text dedup.

Compares against the existing chunker_ab.json results (same 20 files).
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

import numpy as np
import torch
from transformers import AutoModel

sys.path.insert(0, str(Path(__file__).parent))
from chunker_ab import (  # noqa: E402
    AUDIO, SR, WORD_RE, fmt_stats, read_wav, remove_boundary_duplicate, write_wav,
)

CLI = "/Users/rm/Documents/!Projects/GolosYaka-Build/gigaam4/GolosYaka-Dev.app/Contents/Resources/gigaam4-cli"
MODEL_DIR = "/Users/rm/Documents/!Projects/GolosYaka-Build/gigaam4/GolosYaka-Dev.app/Contents/Resources/gigaam4"
PY_MODEL = "research/models/gigaam-v4"
MAX_WINDOW = 24.25
OVERLAP = 0.75


def lev(a: list[str], b: list[str]) -> int:
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y)))
        prev = cur
    return prev[-1]


def toks(text: str) -> list[str]:
    return WORD_RE.findall((text or "").lower().replace("ё", "е"))


def build_windows(boundaries: list[tuple[float, float]], total: float) -> list[tuple[float, float]]:
    windows = []
    i = 0
    while i < len(boundaries):
        start = max(0.0, boundaries[i][0] - OVERLAP)
        end = boundaries[i][1]
        j = i
        while j + 1 < len(boundaries) and boundaries[j + 1][1] - start <= MAX_WINDOW:
            j += 1
            end = boundaries[j][1]
        if end - start > MAX_WINDOW:
            end = start + MAX_WINDOW
        windows.append((start, min(end, total)))
        i = j + 1
    return windows


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=20)
    ap.add_argument("--min-seconds", type=float, default=55)
    ap.add_argument("--max-seconds", type=float, default=300)
    ap.add_argument("--chunker-results", default="research/bench/chunker_ab.json")
    ap.add_argument("--out", default="research/bench/hybrid_ab.json")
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

    reference = {p["id"]: p for p in json.load(open(args.chunker_results))["pairs"]}
    print(f"files: {len(picked)}", flush=True)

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
                out = subprocess.run([CLI, "-m", MODEL_DIR, "--json", str(path)],
                                     capture_output=True, text=True, check=True).stdout
                text = json.loads(out)["text"]
                cleaned = remove_boundary_duplicate(" ".join(texts), text)
                if cleaned.strip():
                    texts.append(cleaned.strip())
            text = " ".join(texts)
            elapsed = time.time() - started

            ref = reference.get(nid)
            row_out = {
                "id": nid,
                "duration": round(dur, 1),
                "windows": len(windows),
                "seconds": round(elapsed, 1),
                "text": text,
                **fmt_stats(text),
            }
            if ref:
                row_out["distance_vs_chunked"] = round(
                    lev(toks(text), toks(ref["chunked"]["text"]))
                    / max(len(toks(text)), len(toks(ref["chunked"]["text"])), 1), 4)
                row_out["distance_vs_native_tuned"] = round(
                    lev(toks(text), toks(ref["native_tuned"]["text"]))
                    / max(len(toks(text)), len(toks(ref["native_tuned"]["text"])), 1), 4)
                row_out["chunked_pts"] = ref["chunked"]["sentences_per_100w"]
                row_out["native_tuned_pts"] = ref["native_tuned"]["sentences_per_100w"]
            results.append(row_out)
            print(f"[{n}/{len(picked)}] {nid} {dur:.0f}s windows={len(windows)} "
                  f"pts={row_out['sentences_per_100w']} "
                  f"(chunked {row_out.get('chunked_pts')}, tuned {row_out.get('native_tuned_pts')})",
                  flush=True)

    out = {
        "files": len(results),
        "total_minutes": round(sum(r["duration"] for r in results) / 60, 1),
        "hybrid": {
            "sentences_per_100w": round(st.mean([r["sentences_per_100w"] for r in results]), 2),
            "commas_per_100w": round(st.mean([r["commas_per_100w"] for r in results]), 2),
            "midcaps_per_100w": round(st.mean([r["midcaps_per_100w"] for r in results]), 2),
            "seconds_total": round(sum(r["seconds"] for r in results), 1),
        },
        "chunked": {
            "sentences_per_100w": round(st.mean([r["chunked_pts"] for r in results if "chunked_pts" in r]), 2),
        },
        "native_tuned": {
            "sentences_per_100w": round(st.mean([r["native_tuned_pts"] for r in results if "native_tuned_pts" in r]), 2),
        },
        "mean_distance_vs_chunked": round(st.mean([r["distance_vs_chunked"] for r in results if "distance_vs_chunked" in r]), 4),
        "mean_distance_vs_native_tuned": round(st.mean([r["distance_vs_native_tuned"] for r in results if "distance_vs_native_tuned" in r]), 4),
        "pairs": results,
    }
    Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=2))
    print(json.dumps({k: v for k, v in out.items() if k != "pairs"}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
