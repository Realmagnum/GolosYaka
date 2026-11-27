#!/usr/bin/env python3
"""Run GigaAM-v4 over the user's GolosYaka recordings and store per-item JSONL.

Resumable: existing ids in the output file are skipped.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import torch
from transformers import AutoModel

APP_SUPPORT = Path.home() / "Library/Application Support/GolosYaka"
AUDIO = APP_SUPPORT / "Audio"
HISTORY = APP_SUPPORT / "history.json"
LONGFORM_SECONDS = 30.0


def decode_to_wav(src: Path, dst: Path) -> None:
    subprocess.run(
        [
            "ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-i", str(src),
            "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", str(dst),
        ],
        check=True,
    )


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="models/gigaam-v4")
    ap.add_argument("--language", default=None)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--ids", nargs="*", default=None)
    ap.add_argument("--min-duration", type=float, default=0.0)
    ap.add_argument("--out", default="bench/v4_results.jsonl")
    ap.add_argument("--device", default="mps")
    ap.add_argument("--words", action="store_true", default=True)
    args = ap.parse_args()

    history = json.loads(HISTORY.read_text())
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    done: set[str] = set()
    if out_path.exists():
        for line in out_path.read_text().splitlines():
            try:
                done.add(json.loads(line)["id"])
            except Exception:
                pass

    items = []
    for item in history:
        nid = item.get("id")
        if not nid or nid in done:
            continue
        if args.ids and nid not in args.ids:
            continue
        audio = AUDIO / f"{nid}.m4a"
        if not audio.exists():
            audio = AUDIO / f"{nid}.wav"
        if not audio.exists():
            continue
        if not (item.get("rawText") or "").strip():
            continue
        items.append((item, audio))
    if args.min_duration:
        items = [
            (i, a) for i, a in items
            if float(i.get("durationSeconds") or 0) >= args.min_duration
        ]
    if args.limit:
        items = items[: args.limit]

    print(f"todo={len(items)} done={len(done)}", file=sys.stderr)
    if not items:
        return 0

    device = args.device if args.device != "auto" else ("mps" if torch.backends.mps.is_available() else "cpu")
    kwargs = dict(revision="rnnt", trust_remote_code=True, device=device)
    if args.language:
        kwargs["language"] = args.language
    t = time.time()
    model = AutoModel.from_pretrained(args.model, **kwargs).eval()
    print(f"model loaded in {time.time()-t:.1f}s on {device}", file=sys.stderr)

    with out_path.open("a") as fh, tempfile.TemporaryDirectory() as tmp:
        for n, (item, audio) in enumerate(items, 1):
            nid = item["id"]
            wav = Path(tmp) / f"{nid}.wav"
            row = {
                "id": nid,
                "duration_label": item.get("duration"),
                "date": item.get("date"),
                "v3_raw": item.get("rawText"),
                "v3_terms": item.get("termsText"),
                "v3_final": item.get("text"),
            }
            try:
                decode_to_wav(audio, wav)
                t = time.time()
                with torch.inference_mode():
                    if wav.stat().st_size > LONGFORM_SECONDS * 32000:
                        res = model.transcribe_longform(
                            str(wav), word_timestamps=True, language=args.language
                        )
                        heads = {}
                        for name, r in res.items():
                            heads[name] = {
                                "text": r.text,
                                "words": [
                                    {"text": w.text, "start": w.start, "end": w.end}
                                    for w in r.words
                                ],
                                "segments": [
                                    {"text": s.text, "start": s.start, "end": s.end}
                                    for s in r.segments
                                ],
                            }
                        longform = True
                    else:
                        res = model.transcribe(
                            str(wav), word_timestamps=True, language=args.language
                        )
                        heads = {
                            name: {
                                "text": r.text,
                                "words": [
                                    {"text": w.text, "start": round(w.start, 3), "end": round(w.end, 3)}
                                    for w in (r.words or [])
                                ],
                            }
                            for name, r in res.items()
                        }
                        longform = False
                row["runtime_s"] = round(time.time() - t, 3)
                row["longform"] = longform
                row["v4"] = heads
                row["ok"] = True
            except Exception as exc:  # keep going; record the failure
                row["ok"] = False
                row["error"] = f"{type(exc).__name__}: {exc}"
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
            fh.flush()
            wav.unlink(missing_ok=True)
            if n % 10 == 0 or n == len(items):
                print(f"[{n}/{len(items)}] {nid} {row.get('runtime_s')}s", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
