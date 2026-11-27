#!/usr/bin/env python3
"""Refined term-level analysis with word-boundary matching."""
from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path

APP = Path.home() / "Library/Application Support/GolosYaka"
TERMS = APP / "terms_dictionary.json"
LAT = re.compile(r"[a-zA-Zа-яА-ЯёЁ0-9]")


def boundary_regex(pattern: str) -> re.Pattern:
    p = re.escape(pattern).replace(r"\ ", r"\s+")
    if pattern[:1].isascii() and pattern[:1].isalnum():
        left = r"(?<![A-Za-z0-9])"
    else:
        left = r"(?<![А-Яа-яЁёA-Za-z0-9])"
    if pattern[-1:].isascii() and pattern[-1:].isalnum():
        right = r"(?![A-Za-z0-9])"
    else:
        right = r"(?![А-Яа-яЁёA-Za-z0-9])"
    return re.compile(left + p + right, re.IGNORECASE)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", default="bench/v4_results.jsonl")
    ap.add_argument("--head", default="e2e")
    ap.add_argument("--out", default="bench/term_analysis_e2e.json")
    ap.add_argument("--max-seconds", type=float, default=0)
    ap.add_argument("--examples", type=int, default=30)
    args = ap.parse_args()

    terms = json.loads(TERMS.read_text())
    compiled = []
    for t in terms:
        c = t.get("canonical", "")
        pats = [p for p in t.get("patterns", []) if len(p.strip()) >= 3]
        if not c:
            continue
        compiled.append((c, boundary_regex(c), [(p, boundary_regex(p)) for p in pats]))

    rows = [json.loads(l) for l in Path(args.results).read_text().splitlines() if l.strip()]
    rows = [r for r in rows if r.get("ok") and r["v4"].get(args.head, {}).get("text")]
    if args.max_seconds:
        rows = [r for r in rows if (r["v4"][args.head].get("words") or [{"end": 999}])[-1]["end"] <= args.max_seconds]

    stats = {}
    fixed, regressed = [], []
    for r in rows:
        v3, v4 = r.get("v3_raw") or "", r["v4"][args.head]["text"]
        for canonical, cre, pats in compiled:
            h3 = len(cre.findall(v3))
            h4 = len(cre.findall(v4))
            b3 = sum(len(pre.findall(v3)) for _, pre in pats)
            b4 = sum(len(pre.findall(v4)) for _, pre in pats)
            if not (h3 or h4 or b3 or b4):
                continue
            s = stats.setdefault(canonical, {"items": 0, "v3": 0, "v4": 0, "bad_v3": 0, "bad_v4": 0,
                                             "items_v3_bad": 0, "items_v4_bad": 0})
            s["items"] += 1
            s["v3"] += h3
            s["v4"] += h4
            s["bad_v3"] += b3
            s["bad_v4"] += b4
            if b3:
                s["items_v3_bad"] += 1
            if b4:
                s["items_v4_bad"] += 1
            if b3 and h4:
                fixed.append({"id": r["id"], "term": canonical, "v3": v3, "v4": v4})
            if h3 and b4:
                regressed.append({"id": r["id"], "term": canonical, "v3": v3, "v4": v4})

    total = {
        "items": len(rows),
        "canonical_v3": sum(s["v3"] for s in stats.values()),
        "canonical_v4": sum(s["v4"] for s in stats.values()),
        "bad_v3": sum(s["bad_v3"] for s in stats.values()),
        "bad_v4": sum(s["bad_v4"] for s in stats.values()),
        "items_with_bad_v3": sum(s["items_v3_bad"] for s in stats.values()),
        "items_with_bad_v4": sum(s["items_v4_bad"] for s in stats.values()),
        "fixed_events": len(fixed),
        "regressed_events": len(regressed),
    }
    per_term = sorted(
        ({"term": k, **v, "delta": v["v4"] - v["v3"], "bad_delta": v["bad_v3"] - v["bad_v4"]}
         for k, v in stats.items()),
        key=lambda x: (x["bad_delta"], x["delta"]), reverse=True,
    )
    out = {"total": total, "per_term": per_term,
           "fixed_examples": fixed[: args.examples],
           "regressed_examples": regressed[: args.examples]}
    Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=2))
    print(json.dumps(total, ensure_ascii=False, indent=2))
    print("\nTop wins:")
    for x in per_term[:12]:
        print(f"  {x['term']:16} v3={x['v3']:3} v4={x['v4']:3}  bad {x['bad_v3']:3}->{x['bad_v4']:3}")
    print("\nTop regressions:")
    for x in per_term[-12:][::-1]:
        print(f"  {x['term']:16} v3={x['v3']:3} v4={x['v4']:3}  bad {x['bad_v3']:3}->{x['bad_v4']:3}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
