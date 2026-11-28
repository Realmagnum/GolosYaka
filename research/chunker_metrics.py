#!/usr/bin/env python3
"""Aggregate quality metrics for the four segmentation variants on 20 long files."""
from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path

TERMS = Path.home() / "Library/Application Support/GolosYaka/terms_dictionary.json"
WORD_RE = re.compile(r"[A-Za-zА-Яа-яЁё0-9]+")


def boundary_regex(pattern: str) -> re.Pattern:
    p = re.escape(pattern).replace(r"\ ", r"\s+")
    left = r"(?<![A-Za-z0-9])" if pattern[:1].isascii() and pattern[:1].isalnum() else r"(?<![А-Яа-яЁёA-Za-z0-9])"
    right = r"(?![A-Za-z0-9])" if pattern[-1:].isascii() and pattern[-1:].isalnum() else r"(?![А-Яа-яЁёA-Za-z0-9])"
    return re.compile(left + p + right, re.IGNORECASE)


def main() -> int:
    terms = json.loads(TERMS.read_text())
    compiled = [
        (t["canonical"], boundary_regex(t["canonical"]),
         [(p, boundary_regex(p)) for p in t.get("patterns", []) if len(p.strip()) >= 3])
        for t in terms if t.get("canonical")
    ]
    base = json.load(open("research/bench/chunker_ab.json"))
    hybrid = {p["id"]: p for p in json.load(open("research/bench/hybrid_ab.json"))["pairs"]}

    agg = defaultdict(lambda: {"files": 0, "words": 0, "sentences": 0, "commas": 0,
                               "midcaps": 0, "canonical": 0, "bad": 0, "seconds": 0.0})
    for p in base["pairs"]:
        variants = {
            "chunked": (p["chunked"]["text"], p["chunked"]["seconds"]),
            "native_default": (p["native"]["text"], p["native"]["seconds"]),
            "native_tuned": (p["native_tuned"]["text"], p["native_tuned"]["seconds"]),
            "hybrid": (hybrid[p["id"]]["text"], hybrid[p["id"]]["seconds"]),
        }
        for name, (text, seconds) in variants.items():
            a = agg[name]
            a["files"] += 1
            a["words"] += len(WORD_RE.findall(text))
            a["sentences"] += len(re.findall(r"[.!?]", text))
            a["commas"] += text.count(",")
            a["midcaps"] += len(re.findall(r"[а-яa-z]\s+[А-ЯA-Z]", text))
            a["seconds"] += seconds
            for _, cre, pats in compiled:
                a["canonical"] += len(cre.findall(text))
                a["bad"] += sum(len(pre.findall(text)) for _, pre in pats)

    out = {}
    for name, a in agg.items():
        w = max(a["words"], 1)
        out[name] = {
            "files": a["files"],
            "words": a["words"],
            "sentences_per_100w": round(a["sentences"] / w * 100, 2),
            "commas_per_100w": round(a["commas"] / w * 100, 2),
            "midcaps_per_100w": round(a["midcaps"] / w * 100, 2),
            "canonical_per_1000w": round(a["canonical"] / w * 1000, 2),
            "bad_per_1000w": round(a["bad"] / w * 1000, 2),
            "seconds_total": round(a["seconds"], 1),
        }
    Path("docs/bench/chunker_metrics.json").write_text(json.dumps(out, ensure_ascii=False, indent=2))
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
