#!/usr/bin/env python3
"""A/B: GigaAM-v4 with GolosYaka's pause-aware 25 s chunker vs native VAD longform.

Both paths use the same audio and the same model. The only intended difference
is segmentation (and the fact that the app additionally clamps silences; this
script does not, to isolate segmentation).

Outputs research/bench/chunker_ab.json with per-file texts and aggregate stats.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import statistics as st
import subprocess
import tempfile
import time
from pathlib import Path

import numpy as np
import soundfile as sf
import torch
from transformers import AutoModel

APP = Path.home() / "Library/Application Support/GolosYaka"
AUDIO = APP / "Audio"
SR = 16000
CHUNK_SECONDS = 25.0
OVERLAP_SECONDS = 0.75
SEARCH_RADIUS = 1.5
WORD_RE = re.compile(r"[A-Za-zА-Яа-яЁё0-9]+")


def toks(text: str) -> list[str]:
    return WORD_RE.findall((text or "").lower().replace("ё", "е"))


def read_wav(path: Path) -> np.ndarray:
    data, sr = sf.read(path, dtype="float32", always_2d=False)
    if data.ndim > 1:
        data = data.mean(axis=1)
    if sr != SR:
        raise SystemExit(f"expected {SR} Hz, got {sr}")
    return data


def write_wav(path: Path, data: np.ndarray) -> None:
    sf.write(path, data, SR, subtype="PCM_16")


def pause_aware_end(audio: np.ndarray, start: int, nominal: int, maximum: int) -> int:
    """Python port of AudioCapture.pauseAwareChunkEnd (80 ms window, 20 ms hop)."""
    total = len(audio)
    if nominal >= total:
        return nominal
    lower = max(start + 10 * SR, nominal - int(SEARCH_RADIUS * SR))
    upper = min(maximum, total - int(1.5 * SR), nominal + int(SEARCH_RADIUS * SR))
    if upper <= lower:
        return nominal
    win = max(1, int(0.08 * SR))
    hop = max(1, int(0.02 * SR))
    best_frame, best_energy = nominal, float("inf")
    cursor = lower
    while cursor + win <= upper:
        frame = audio[cursor:cursor + win]
        energy = float(np.mean(frame.astype(np.float64) ** 2))
        center = cursor + win // 2
        if energy < best_energy and abs(center - nominal) <= SEARCH_RADIUS * SR:
            best_energy, best_frame = energy, center
        cursor += hop
    return min(max(best_frame, start + 10 * SR), maximum)


def remove_boundary_duplicate(previous: str, current: str, max_words: int = 12) -> str:
    left = previous.split()
    right = current.split()
    limit = min(max_words, len(left), len(right))
    if limit < 2:
        return current
    for count in range(limit, 1, -1):
        a = [w.lower().strip(".,!?;:—–-\"'()") for w in left[-count:]]
        b = [w.lower().strip(".,!?;:—–-\"'()") for w in right[:count]]
        if a == b:
            return " ".join(right[count:])
    return current


def chunked_text(cli: str, model_dir: str, audio: np.ndarray, tmp: Path) -> tuple[str, float, int]:
    covered, index, texts = 0, 0, []
    started = time.time()
    total = len(audio)
    while covered < total:
        start = max(0, covered - int(OVERLAP_SECONDS * SR))
        new_frames = int((CHUNK_SECONDS - OVERLAP_SECONDS) * SR)
        maximum = min(total, covered + new_frames)
        nominal = min(maximum, covered + int(CHUNK_SECONDS * SR))
        end = pause_aware_end(audio, start, nominal, maximum)
        path = tmp / f"chunk_{index}.wav"
        write_wav(path, audio[start:end])
        out = subprocess.run([cli, "-m", model_dir, "--json", str(path)],
                             capture_output=True, text=True, check=True).stdout
        text = json.loads(out)["text"]
        cleaned = remove_boundary_duplicate(" ".join(texts), text)
        if cleaned.strip():
            texts.append(cleaned.strip())
        covered = end
        index += 1
    return " ".join(texts), time.time() - started, index


def fmt_stats(text: str) -> dict:
    words = len(WORD_RE.findall(text))
    return {
        "words": words,
        "sentences_per_100w": round(len(re.findall(r"[.!?]", text)) / max(words, 1) * 100, 2),
        "commas_per_100w": round(text.count(",") / max(words, 1) * 100, 2),
        "midcaps_per_100w": round(len(re.findall(r"[а-яa-z]\s+[А-ЯA-Z]", text)) / max(words, 1) * 100, 2),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=20)
    ap.add_argument("--min-seconds", type=float, default=60)
    ap.add_argument("--max-seconds", type=float, default=300)
    ap.add_argument("--cli", default="/Users/rm/Documents/!Projects/GolosYaka-Build/gigaam4/GolosYaka-Dev.app/Contents/Resources/gigaam4-cli")
    ap.add_argument("--model-dir", default="/Users/rm/Documents/!Projects/GolosYaka-Build/gigaam4/GolosYaka-Dev.app/Contents/Resources/gigaam4")
    ap.add_argument("--pytorch-model", default="research/models/gigaam-v4")
    ap.add_argument("--out", default="research/bench/chunker_ab.json")
    ap.add_argument("--tuned-merge-gap", type=float, default=2.0)
    ap.add_argument("--tuned-pad", type=float, default=0.3)
    ap.add_argument("--tuned-min-silence", type=float, default=0.5)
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
    print(f"files: {len(picked)}")

    model = AutoModel.from_pretrained(args.pytorch_model, revision="rnnt",
                                      trust_remote_code=True, device="mps").eval()
    results = []
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        for n, (row, dur) in enumerate(picked, 1):
            nid = row["id"]
            src = AUDIO / f"{nid}.m4a"
            if not src.exists():
                src = AUDIO / f"{nid}.wav"
            if not src.exists():
                continue
            wav = tmp / f"{nid}.wav"
            subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-i", str(src),
                            "-ar", str(SR), "-ac", "1", "-c:a", "pcm_s16le", str(wav)], check=True)
            audio = read_wav(wav)

            c_text, c_time, chunks = chunked_text(args.cli, args.model_dir, audio, tmp)

            started = time.time()
            with torch.inference_mode():
                native = model.transcribe_longform(str(wav), word_timestamps=False)
            n_time = time.time() - started
            n_text = native["e2e"].text if hasattr(native, "keys") else native.text

            started = time.time()
            with torch.inference_mode():
                tuned = model.transcribe_longform(
                    str(wav), word_timestamps=False,
                    merge_gap=args.tuned_merge_gap,
                    pad=args.tuned_pad,
                    min_silence_duration=args.tuned_min_silence,
                )
            t_time = time.time() - started
            t_text = tuned["e2e"].text if hasattr(tuned, "keys") else tuned.text

            results.append({
                "id": nid,
                "duration": round(dur, 1),
                "chunks": chunks,
                "chunked": {"text": c_text, "seconds": round(c_time, 1), **fmt_stats(c_text)},
                "native": {"text": n_text, "seconds": round(n_time, 1), **fmt_stats(n_text)},
                "native_tuned": {"text": t_text, "seconds": round(t_time, 1), **fmt_stats(t_text)},
                "distance": round(lev(toks(c_text), toks(n_text)) / max(len(toks(c_text)), len(toks(n_text)), 1), 4),
            })
            print(f"[{n}/{len(picked)}] {nid} {dur:.0f}s chunks={chunks} "
                  f"dist={results[-1]['distance']:.3f} "
                  f"pts/100w {results[-1]['chunked']['sentences_per_100w']} vs "
                  f"{results[-1]['native']['sentences_per_100w']} / {results[-1]['native_tuned']['sentences_per_100w']}",
                  flush=True)

    def agg(key, field):
        return round(st.mean([r[key][field] for r in results]), 2)

    out = {
        "files": len(results),
        "total_minutes": round(sum(r["duration"] for r in results) / 60, 1),
        "chunked": {
            "sentences_per_100w": agg("chunked", "sentences_per_100w"),
            "commas_per_100w": agg("chunked", "commas_per_100w"),
            "midcaps_per_100w": agg("chunked", "midcaps_per_100w"),
            "seconds_total": round(sum(r["chunked"]["seconds"] for r in results), 1),
        },
        "native": {
            "sentences_per_100w": agg("native", "sentences_per_100w"),
            "commas_per_100w": agg("native", "commas_per_100w"),
            "midcaps_per_100w": agg("native", "midcaps_per_100w"),
            "seconds_total": round(sum(r["native"]["seconds"] for r in results), 1),
        },
        "native_tuned": {
            "params": {"merge_gap": args.tuned_merge_gap, "pad": args.tuned_pad,
                       "min_silence_duration": args.tuned_min_silence},
            "sentences_per_100w": agg("native_tuned", "sentences_per_100w"),
            "commas_per_100w": agg("native_tuned", "commas_per_100w"),
            "midcaps_per_100w": agg("native_tuned", "midcaps_per_100w"),
            "seconds_total": round(sum(r["native_tuned"]["seconds"] for r in results), 1),
        },
        "mean_word_distance": round(st.mean([r["distance"] for r in results]), 4),
        "pairs": results,
    }
    Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=2))
    print(json.dumps({k: v for k, v in out.items() if k != "pairs"}, ensure_ascii=False, indent=2))
    return 0


def lev(a: list[str], b: list[str]) -> int:
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y)))
        prev = cur
    return prev[-1]


if __name__ == "__main__":
    raise SystemExit(main())
