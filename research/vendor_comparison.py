#!/usr/bin/env python3
"""Compare our measured GigaAM-v4/v3 deltas with the vendor test sets.

Outputs docs/bench/vendor_comparison.json:
  - vendor_deltas: official WER deltas recomputed from the model card
  - term_per_1000: dictionary error/canonical rates on our 1455 recordings
  - punctuation_by_length: short vs long e2e formatting
  - weak_reference: distance to the app's AI final text, with a bias warning
"""
from __future__ import annotations

import json
import re
import statistics as st
from pathlib import Path

APP = Path.home() / "Library/Application Support/GolosYaka"
WORD_RE = re.compile(r"[A-Za-zА-Яа-яЁё0-9]+")

VENDOR = {
    "Callcenter": (6.71, 11.04),
    "Synth IT Terms": (5.07, 15.27),
    "Natural Speech": (8.32, 10.37),
    "Golos Farfield": (3.62, 4.97),
    "Average": (5.99, 9.51),
}


def toks(text: str) -> list[str]:
    return [w.lower().replace("ё", "е") for w in WORD_RE.findall(text or "")]


def lev(a: list[str], b: list[str]) -> int:
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y)))
        prev = cur
    return prev[-1]


def main() -> int:
    rows = [json.loads(l) for l in open("research/bench/v4_results.jsonl") if l.strip()]
    rows = [r for r in rows if r.get("ok") and r["v4"]["e2e"].get("text")]

    def duration(row) -> float:
        words = row["v4"]["e2e"].get("words") or []
        return words[-1]["end"] if words else 0.0

    short = [r for r in rows if duration(r) <= 26]
    long = [r for r in rows if duration(r) > 30]

    def punct(subset):
        words = sentences = commas = midcaps = 0
        for r in subset:
            text = r["v4"]["e2e"]["text"]
            words += len(WORD_RE.findall(text))
            sentences += len(re.findall(r"[.!?]", text))
            commas += text.count(",")
            midcaps += len(re.findall(r"[а-яa-z]\s+[А-ЯA-Z]", text))
        return {
            "items": len(subset),
            "words": words,
            "sentence_marks_per_100w": round(sentences / words * 100, 2),
            "commas_per_100w": round(commas / words * 100, 2),
            "mid_sentence_caps_per_100w": round(midcaps / words * 100, 2),
        }

    def punct_v3(subset):
        words = sentences = commas = 0
        for r in subset:
            text = r.get("v3_raw") or ""
            words += len(WORD_RE.findall(text))
            sentences += len(re.findall(r"[.!?]", text))
            commas += text.count(",")
        return {
            "sentence_marks_per_100w": round(sentences / words * 100, 2),
            "commas_per_100w": round(commas / words * 100, 2),
        }

    term = json.load(open("docs/bench/summary.json"))["term_stats"]
    total_words = json.load(open("docs/bench/summary.json"))["words"]
    term_per_1000 = {
        "words": total_words,
        "canonical_v3": round(term["canonical_v3"] / total_words * 1000, 2),
        "canonical_v4": round(term["canonical_v4"] / total_words * 1000, 2),
        "bad_v3": round(term["bad_v3"] / total_words * 1000, 2),
        "bad_v4": round(term["bad_v4"] / total_words * 1000, 2),
        "canonical_delta_pct": round((term["canonical_v4"] / term["canonical_v3"] - 1) * 100, 1),
        "bad_delta_pct": round((term["bad_v4"] / term["bad_v3"] - 1) * 100, 1),
    }

    weak = {}
    for label, subset in (("all", rows), ("short", short)):
        v3_scores, v4_scores = [], []
        for r in subset:
            ref = toks(r.get("v3_final") or "")
            if not ref:
                continue
            v3_scores.append(lev(toks(r.get("v3_raw") or ""), ref) / len(ref))
            v4_scores.append(lev(toks(r["v4"]["e2e"]["text"]), ref) / len(ref))
        weak[label] = {
            "items": len(v3_scores),
            "v3_raw_vs_final": round(st.mean(v3_scores), 4),
            "v4_e2e_vs_final": round(st.mean(v4_scores), 4),
            "warning": "v3_final получен AI-редакцией из v3, поэтому метрика смещена в пользу v3",
        }

    out = {
        "vendor_deltas": {
            name: {
                "v4": v4,
                "v3": v3,
                "relative_pct": round((v4 / v3 - 1) * 100, 1),
            }
            for name, (v4, v3) in VENDOR.items()
        },
        "term_per_1000": term_per_1000,
        "punctuation_by_length": {
            "short_le_26s": {"v4": punct(short), "v3": punct_v3(short)},
            "long_gt_30s": {"v4": punct(long), "v3": punct_v3(long)},
        },
        "weak_reference": weak,
        "telephony": {
            "tested": False,
            "note": "в архиве нет call-center записей; −39% из карточки не воспроизводился",
        },
    }
    Path("docs/bench/vendor_comparison.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2)
    )
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
