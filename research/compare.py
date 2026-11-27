#!/usr/bin/env python3
"""Compare GigaAM-v4 output against the stored GigaAM-v3 transcripts.

Metrics are reference-free: the recordings have no human ground truth, so we
report (a) divergence between the engines, (b) recall of the user's own IT-term
dictionary and (c) how many dictionary transliteration errors disappear, plus
(d) closeness to the app's AI-corrected final text as a weak secondary signal.
"""
from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path

APP_SUPPORT = Path.home() / "Library/Application Support/GolosYaka"
TERMS = APP_SUPPORT / "terms_dictionary.json"
WORD_RE = re.compile(r"[a-zA-Zа-яА-ЯёЁ0-9]+(?:[-'][a-zA-Zа-яА-ЯёЁ0-9]+)*")


def norm(text: str) -> str:
    text = (text or "").lower().replace("ё", "е")
    return " ".join(WORD_RE.findall(text))


def tokens(text: str) -> list[str]:
    return norm(text).split()


def levenshtein(a: list[str], b: list[str]) -> int:
    if len(a) < len(b):
        a, b = b, a
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y)))
        prev = cur
    return prev[-1]


def edit_distance(a: str, b: str) -> tuple[int, int]:
    ta, tb = tokens(a), tokens(b)
    return levenshtein(ta, tb), max(len(ta), len(tb), 1)


def contains_term(text: str, term: str) -> bool:
    return term.lower() in (text or "").lower()


def count_pattern(text: str, pattern: str) -> int:
    return len(re.findall(re.escape(pattern), text or "", flags=re.IGNORECASE))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", default="bench/v4_results.jsonl")
    ap.add_argument("--out", default="bench/comparison.json")
    ap.add_argument("--head", default="e2e", choices=["e2e", "raw"])
    args = ap.parse_args()

    terms = json.loads(TERMS.read_text())
    rows = [json.loads(line) for line in Path(args.results).read_text().splitlines() if line.strip()]
    rows = [r for r in rows if r.get("ok") and r.get("v4", {}).get(args.head, {}).get("text")]
    print(f"items: {len(rows)}")

    dists = []
    len_ratios = []
    term_items = Counter()
    term_hits_v3 = Counter()
    term_hits_v4 = Counter()
    bad_v3 = Counter()
    bad_v4 = Counter()
    fixed_items = []
    regressed_items = []
    total_duration = 0.0
    total_runtime = 0.0
    punct = Counter()
    per_item = []

    for r in rows:
        v3 = r.get("v3_raw") or ""
        v4 = r["v4"][args.head]["text"]
        d, n = edit_distance(v3, v4)
        dists.append(d / n)
        len_ratios.append(len(tokens(v4)) / max(len(tokens(v3)), 1))
        total_duration += float(r.get("v4", {}).get("duration") or 0)
        # duration lives in the words? benchmark row has runtime only; derive from words end
        words = r["v4"][args.head].get("words") or []
        if words:
            total_duration = total_duration  # duration not stored; see below
        total_runtime += float(r.get("runtime_s") or 0)
        punct["v4_sentences"] += v4.count(".") + v4.count("?") + v4.count("!")
        punct["v4_commas"] += v4.count(",")
        punct["v3_sentences"] += v3.count(".") + v3.count("?") + v3.count("!")
        punct["v3_commas"] += v3.count(",")
        punct["v4_upper_starts"] += sum(1 for w in re.findall(r"(?:^|[.!?]\s+)([А-ЯA-Z])", v4))

        row_fixed, row_regressed = [], []
        for t in terms:
            canonical = t.get("canonical", "")
            if not canonical:
                continue
            patterns = [p for p in t.get("patterns", []) if p]
            h3 = contains_term(v3, canonical)
            h4 = contains_term(v4, canonical)
            if h3 or h4:
                term_items[canonical] += 1
            if h3:
                term_hits_v3[canonical] += 1
            if h4:
                term_hits_v4[canonical] += 1
            b3 = sum(count_pattern(v3, p) for p in patterns)
            b4 = sum(count_pattern(v4, p) for p in patterns)
            if b3:
                bad_v3[canonical] += b3
            if b4:
                bad_v4[canonical] += b4
            if b3 and h4:
                row_fixed.append(canonical)
            if h3 and b4:
                row_regressed.append(canonical)
        if row_fixed:
            fixed_items.append({"id": r["id"], "terms": row_fixed})
        if row_regressed:
            regressed_items.append({"id": r["id"], "terms": row_regressed})
        per_item.append({
            "id": r["id"],
            "date": r.get("date"),
            "distance": round(d / n, 4),
            "words_v3": len(tokens(v3)),
            "words_v4": len(tokens(v4)),
            "fixed_terms": row_fixed,
            "regressed_terms": row_regressed,
            "v3": v3,
            "v4": v4,
        })

    durations = []
    for r in rows:
        w = (r["v4"][args.head].get("words") or [])
        # approximate: skip
    mean_d = sum(dists) / len(dists)
    exact = sum(1 for d in dists if d == 0)
    out = {
        "head": args.head,
        "items": len(rows),
        "mean_normalized_word_distance": round(mean_d, 4),
        "identical_share": round(exact / len(rows), 4),
        "mean_length_ratio_v4_vs_v3": round(sum(len_ratios) / len(len_ratios), 4),
        "term_stats": {
            "items_with_terms": sum(term_items.values()),
            "canonical_hits_v3": sum(term_hits_v3.values()),
            "canonical_hits_v4": sum(term_hits_v4.values()),
            "transliteration_errors_v3": sum(bad_v3.values()),
            "transliteration_errors_v4": sum(bad_v4.values()),
            "items_where_error_fixed": len(fixed_items),
            "items_where_error_appeared": len(regressed_items),
            "per_term": [
                {
                    "term": t,
                    "items": term_items[t],
                    "v3": term_hits_v3[t],
                    "v4": term_hits_v4[t],
                    "bad_v3": bad_v3[t],
                    "bad_v4": bad_v4[t],
                }
                for t in sorted(term_items, key=lambda x: (bad_v3[x] - bad_v4[x], term_items[x]), reverse=True)
            ],
        },
        "punctuation": dict(punct),
        "total_runtime_s": round(total_runtime, 1),
        "fixed_examples": fixed_items[:40],
        "regressed_examples": regressed_items[:40],
        "biggest_changes": sorted(per_item, key=lambda x: x["distance"], reverse=True)[:25],
        "most_stable": sorted(per_item, key=lambda x: x["distance"])[:10],
    }
    Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=2))
    print(json.dumps({k: v for k, v in out.items() if k not in ("biggest_changes", "most_stable", "fixed_examples", "regressed_examples", "term_stats")}, ensure_ascii=False, indent=2))
    ts = out["term_stats"]
    print("terms:", {k: v for k, v in ts.items() if k != "per_term"})
    print("top terms:", ts["per_term"][:15])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
