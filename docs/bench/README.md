# Benchmark artefacts

These files back the numbers in [`docs/GIGAAM4-RESEARCH.md`](../GIGAAM4-RESEARCH.md).
They were produced on 27 Nov 2026 from the recordings in
`~/Library/Application Support/GolosYaka` (user-owned data, kept local).

| File | Contents |
| :--- | :--- |
| `summary.json` | headline numbers + 8 representative v3/v4 pairs |
| `term_e2e.json` | per-term canonical/transliteration counts, e2e head, 1455 items |
| `term_e2e_short.json` | same for recordings ≤26 s (1161 items) |
| `term_raw.json` | same for the raw head |
| `comparison_e2e.json` | divergence, length ratio, punctuation, per-item distances |
| `comparison_raw.json` | same for the raw head |
| `models_compare.json` | 40-clip GigaAM-v4 vs Multilingual-v2 comparison (full texts) |
| `vendor_comparison.json` | vendor WER deltas, term rates per 1000 words, short/long punctuation, weak-reference caveat |
| `chunker_ab.json` | 20-file A/B: app pause-aware chunker (int8) vs native VAD default vs tuned (texts + punctuation stats) |
| `chunker_ab_fp32.json` | same A/B with the FP32 chunker encoder, to rule out quantization |
| `hybrid_ab.json` | VAD-boundary hybrid packed into ≤24.25 s windows, same 20 files |
| `chunker_metrics.json` | aggregate punctuation + term rates per 1000 words for all four variants |
| `noisy_probe.json` | two noisy files: chunked / +clamp / native default / native tuned word counts and texts |
| `segment_eval.json` | 100 files (61 min): chunked / hybrid / native default / native tuned texts and stats |
| `punct_judge.json` | 30-file LLM punctuation judge: scores, false/missed breaks, run-ons, pairwise wins |

The per-item JSONL (`v4_results.jsonl`, ~1500 rows with full transcripts and word
timings) is intentionally not committed: it is the user's private dictation log.
Regenerate it with `research/benchmark.py`.

Method notes:

- The v3 baseline is the app's stored `rawText`, not a re-run, so it reflects
  exactly what the user saw at the time.
- There is no human ground truth for these recordings; metrics are reference-free
  (divergence + recall of the user's own 166-term IT dictionary).
- Term patterns shorter than 3 characters are ignored, and matches are
  word-boundary anchored. A few dictionary patterns are ordinary Russian words
  (`агент`), so `bad_*` counts are an upper bound.
