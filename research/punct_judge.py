#!/usr/bin/env python3
"""LLM judge for punctuation quality across segmentation variants.

Reads research/bench/segment_eval.json, asks a local OpenAI-compatible model to
score punctuation (not words) on a 1-5 scale plus error counts, and aggregates.

The rubric encodes the user's rule: a 1-3 s thinking pause must not become a
period if the sentence continues; periods should follow syntax, not pauses.
"""
from __future__ import annotations

import argparse
import json
import random
import re
import statistics as st
import time
import urllib.request
from collections import Counter
from pathlib import Path

ENDPOINT = "http://100.64.0.6:9292/v1/chat/completions"
MODEL = "QNF-Strata-UD-Q3-XXS-DFlash2-256k-1slot-UNC"
VARIANTS = ["chunked", "hybrid", "native_tuned", "native_default"]
SYSTEM = (
    "Ты оцениваешь ТОЛЬКО пунктуацию русских расшифровок речи. "
    "Ошибки распознавания слов игнорируй. "
    "Пауза на раздумье (1-3 секунды) не должна становиться точкой, если предложение "
    "синтаксически продолжается. Точка внутри синтаксической группы — false_break. "
    "Два независимых предложения без точки — missed_break. Очень длинная цепочка "
    "без знаков — runon. Шкала 1-5: 5 — пунктуация верна, 1 — много ошибок. "
    "Отвечай только валидным JSON."
)


def call(prompt: str) -> str:
    body = json.dumps({
        "model": MODEL,
        "messages": [{"role": "system", "content": SYSTEM},
                     {"role": "user", "content": prompt}],
        "max_tokens": 900,
        "temperature": 0,
        "chat_template_kwargs": {"enable_thinking": False},
    }).encode()
    req = urllib.request.Request(ENDPOINT, data=body,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=180) as resp:
        payload = json.load(resp)
    return payload["choices"][0]["message"]["content"] or ""


def parse_json(text: str) -> dict:
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    start, end = text.find("{"), text.rfind("}")
    return json.loads(text[start:end + 1])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--eval", default="research/bench/segment_eval.json")
    ap.add_argument("--limit", type=int, default=30)
    ap.add_argument("--out", default="research/bench/punct_judge.json")
    ap.add_argument("--seed", type=int, default=17)
    args = ap.parse_args()

    data = json.load(open(args.eval))
    pairs = data["pairs"]
    if len(pairs) > args.limit:
        step = len(pairs) / args.limit
        pairs = [pairs[int(i * step)] for i in range(args.limit)]

    rng = random.Random(args.seed)
    results = []
    for n, row in enumerate(pairs, 1):
        labels = VARIANTS[:]
        rng.shuffle(labels)
        blocks = []
        for label, name in zip("ABCD", labels):
            blocks.append(f"{label}: «{row[name]['text']}»")
        prompt = (
            "Четыре варианта одной и той же записи. Оцени пунктуацию каждого. "
            "Игнорируй ошибки распознавания слов. Верни JSON вида "
            '{"A":{"score":N,"false_breaks":N,"missed_breaks":N,"runons":N}, ...}.\n\n'
            + "\n".join(blocks)
        )
        scores = None
        for attempt in range(2):
            try:
                scores = parse_json(call(prompt))
                break
            except Exception as exc:
                print(f"  retry {n} ({attempt}): {exc}", flush=True)
                time.sleep(2)
        if not scores:
            continue
        by_name = {}
        for label, name in zip("ABCD", labels):
            s = scores.get(label) or {}
            by_name[name] = {
                "score": int(s.get("score", 0)),
                "false_breaks": int(s.get("false_breaks", 0)),
                "missed_breaks": int(s.get("missed_breaks", 0)),
                "runons": int(s.get("runons", 0)),
            }
        results.append({"id": row["id"], "duration": row["duration"], "scores": by_name})
        print(f"[{n}/{len(pairs)}] {row['id']} " +
              " ".join(f"{k}={v['score']}" for k, v in by_name.items()), flush=True)

    agg = {}
    for name in VARIANTS:
        rows = [r["scores"][name] for r in results]
        agg[name] = {
            "mean_score": round(st.mean([r["score"] for r in rows]), 2),
            "total_false_breaks": sum(r["false_breaks"] for r in rows),
            "total_missed_breaks": sum(r["missed_breaks"] for r in rows),
            "total_runons": sum(r["runons"] for r in rows),
            "wins": sum(1 for r in results
                        if r["scores"][name]["score"] == max(x["score"] for x in r["scores"].values())),
        }
    # pairwise: chunked vs tuned, hybrid vs tuned
    pairwise = {}
    for a, b in (("chunked", "native_tuned"), ("hybrid", "native_tuned"),
                 ("chunked", "hybrid")):
        wins = losses = ties = 0
        for r in results:
            sa, sb = r["scores"][a]["score"], r["scores"][b]["score"]
            if sa > sb:
                wins += 1
            elif sa < sb:
                losses += 1
            else:
                ties += 1
        pairwise[f"{a}_vs_{b}"] = {"wins": wins, "losses": losses, "ties": ties}

    out = {
        "files": len(results),
        "model": MODEL,
        "variants": agg,
        "pairwise": pairwise,
        "per_file": results,
    }
    Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=2))
    print(json.dumps({k: v for k, v in out.items() if k != "per_file"},
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
