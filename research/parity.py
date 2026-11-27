#!/usr/bin/env python3
"""Check that the quantized ONNX + C++ helper matches the FP32 PyTorch reference."""
from __future__ import annotations

import argparse
import json
import subprocess
import tempfile
from pathlib import Path

APP_SUPPORT = Path.home() / "Library/Application Support/GolosYaka"
AUDIO = APP_SUPPORT / "Audio"
WORD_RE = __import__("re").compile(r"[a-zA-Zа-яА-ЯёЁ0-9]+")


def toks(text: str) -> list[str]:
    return WORD_RE.findall((text or "").lower().replace("ё", "е"))


def lev(a: list[str], b: list[str]) -> int:
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y)))
        prev = cur
    return prev[-1]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", default="bench/v4_results.jsonl")
    ap.add_argument("--cli", default="/tmp/gigaam4-cli")
    ap.add_argument("--dir", default="runtime_assets")
    ap.add_argument("--limit", type=int, default=40)
    ap.add_argument("--head", default="e2e")
    ap.add_argument("--max-seconds", type=float, default=0)
    args = ap.parse_args()

    rows = [json.loads(l) for l in Path(args.results).read_text().splitlines() if l.strip()]
    rows = [r for r in rows if r.get("ok") and r["v4"].get(args.head, {}).get("text")]
    if args.max_seconds:
        rows = [r for r in rows if (r["v4"][args.head].get("words") or [{"end": 999}])[-1]["end"] <= args.max_seconds]
    rows = rows[: args.limit]
    dists = []
    with tempfile.TemporaryDirectory() as tmp:
        for r in rows:
            nid = r["id"]
            src = AUDIO / f"{nid}.m4a"
            if not src.exists():
                src = AUDIO / f"{nid}.wav"
            if not src.exists():
                continue
            wav = Path(tmp) / f"{nid}.wav"
            subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-i", str(src),
                            "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", str(wav)], check=True)
            out = subprocess.run([args.cli, "-m", args.dir, "--head", args.head, "--json", str(wav)],
                                 capture_output=True, text=True, check=True)
            got = json.loads(out.stdout)["text"]
            ref = r["v4"][args.head]["text"]
            a, b = toks(got), toks(ref)
            d = lev(a, b) / max(len(a), len(b), 1)
            dists.append(d)
            flag = "OK " if d == 0 else f"{d:.3f}"
            print(f"{nid} {flag} int8={got[:70]!r}")
    print(json.dumps({
        "items": len(dists),
        "identical": sum(1 for d in dists if d == 0),
        "identical_share": round(sum(1 for d in dists if d == 0) / max(len(dists), 1), 4),
        "mean_distance": round(sum(dists) / max(len(dists), 1), 4),
        "max_distance": round(max(dists) if dists else 0, 4),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
