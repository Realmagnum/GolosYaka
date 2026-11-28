# GigaAM v4 research scripts

These scripts produced the comparison in `docs/GIGAAM4-RESEARCH.md`. They need
Python 3.13, `ffmpeg` and a venv with torch/transformers/onnxruntime (see
`scripts/gigaam4/README.md`).

| Script | Purpose |
| :--- | :--- |
| `asr.py` | reference PyTorch runner for one file, both heads, word timestamps |
| `benchmark.py` | runs v4 over `history.json` + `Audio/*.m4a`, resumable JSONL |
| `compare.py` | divergence, punctuation, weak reference-free comparison with v3 |
| `term_analysis.py` | word-boundary IT-term recall / transliteration analysis |
| `parity.py` | quantized helper vs FP32 PyTorch |
| `quant_parity.py` | int8 helper vs FP32 ONNX helper (same decoder and features) |
| `codec_probe.py` | effect of AAC 24/64 kbps on word accuracy |
| `compare_models.py` | GigaAM v4 vs GigaAM Multilingual v2 on 40 clips |
| `vendor_comparison.py` | vendor WER deltas vs our per-1000 term rates, punctuation by length, weak-reference caveat |
| `chunker_ab.py` | app 25 s chunker vs native VAD default/tuned on the same v4 model |
| `hybrid_ab.py` | VAD boundaries packed into ≤24.25 s windows (hybrid) vs chunked/tuned |
| `chunker_metrics.py` | punctuation and term-rate aggregate for all segmentation variants |
| `probe_noisy.py` | word-count probe: chunked vs +clamp vs native default/tuned |
| `segment_eval.py` | 100-file unified run: chunked / hybrid / native default / native tuned |
| `punct_judge.py` | LLM punctuation judge (rubric: syntax, not pauses) over the 100-file set |
| `onnx_run.py` | minimal ONNX Runtime runner used while validating the C++ helper |
| `export_assets.py` | dumps RNN-T head weights, token pieces, mel filterbank |

Typical flow:

```bash
cd research
.venv/bin/python benchmark.py --out bench/v4_results.jsonl
.venv/bin/python compare.py --head e2e --out bench/comparison_e2e.json
.venv/bin/python term_analysis.py --head e2e --out bench/term_e2e.json
```

Generated directories (`models/`, `onnx_v4_fc*/`, `runtime_assets/`,
`bench/`, `samples/`, `.venv/`) are git-ignored.
