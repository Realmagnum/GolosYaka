#!/usr/bin/env python3
"""Probe why the chunked path showed fewer words on a noisy file.

Runs four variants on one file:
  - chunked without silence clamping (what the A/B did)
  - chunked with the app's clampSilences (what the app actually does)
  - native VAD default
  - native VAD tuned
and prints texts + word counts, so hallucinations vs real losses are visible.
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import torch
from transformers import AutoModel

sys.path.insert(0, str(Path(__file__).parent))
from chunker_ab import read_wav, write_wav, fmt_stats, chunked_text  # noqa: E402

AUDIO = Path.home() / "Library/Application Support/GolosYaka/Audio"
CLI = "/Users/rm/Documents/!Projects/GolosYaka-Build/gigaam4/GolosYaka-Dev.app/Contents/Resources/gigaam4-cli"
MODEL_DIR = "/Users/rm/Documents/!Projects/GolosYaka-Build/gigaam4/GolosYaka-Dev.app/Contents/Resources/gigaam4"
PY_MODEL = "research/models/gigaam-v4"


def clamp_silences(audio: np.ndarray, max_silence: float = 0.5, clamped: float = 0.35) -> np.ndarray:
    """Port of AudioCapture.clampSilences (20 ms RMS frames)."""
    frame = int(0.02 * 16000)
    n = len(audio) // frame
    if n == 0:
        return audio
    energies = np.array([
        float(np.sqrt(np.mean(audio[i * frame:(i + 1) * frame].astype(np.float64) ** 2)))
        for i in range(n)
    ])
    sorted_e = np.sort(energies)
    noise = sorted_e[len(sorted_e) // 10]
    peak = sorted_e[int(len(sorted_e) * 0.95)]
    threshold = max(noise * 1.5, min(peak * 0.08, 0.025))
    keep_frames = max(1, int(clamped / 0.02))
    trigger = max(1, int(max_silence / 0.02))
    out = []
    i = 0
    while i < n:
        if energies[i] < threshold:
            j = i
            while j < n and energies[j] < threshold:
                j += 1
            run = j - i
            start = i * frame
            end = min(len(audio), j * frame)
            if run > trigger:
                out.append(audio[start:start + min(end - start, keep_frames * frame)])
            else:
                out.append(audio[start:end])
            i = j
        else:
            start = i * frame
            end = min(len(audio), (i + 1) * frame)
            out.append(audio[start:end])
            i += 1
    return np.concatenate(out) if out else audio


def chunked_clamped(cli: str, model_dir: str, audio: np.ndarray, tmp: Path) -> tuple[str, int]:
    covered, index, texts = 0, 0, []
    total = len(audio)
    from chunker_ab import CHUNK_SECONDS, OVERLAP_SECONDS, SR, pause_aware_end, remove_boundary_duplicate
    while covered < total:
        start = max(0, covered - int(OVERLAP_SECONDS * SR))
        maximum = min(total, covered + int((CHUNK_SECONDS - OVERLAP_SECONDS) * SR))
        nominal = min(maximum, covered + int(CHUNK_SECONDS * SR))
        end = pause_aware_end(audio, start, nominal, maximum)
        raw = audio[start:end]
        clamped = clamp_silences(raw)
        path = tmp / f"c_{index}.wav"
        write_wav(path, clamped)
        out = subprocess.run([cli, "-m", model_dir, "--json", str(path)],
                             capture_output=True, text=True, check=True).stdout
        text = json.loads(out)["text"]
        cleaned = remove_boundary_duplicate(" ".join(texts), text)
        if cleaned.strip():
            texts.append(cleaned.strip())
        covered = end
        index += 1
    return " ".join(texts), index


def main() -> int:
    ids = sys.argv[1:] or ["CD53613F-8F73-4D4F-A3EA-6E1CA8AE5750"]
    model = AutoModel.from_pretrained(PY_MODEL, revision="rnnt", trust_remote_code=True, device="mps").eval()
    report = []
    for nid in ids:
        src = AUDIO / f"{nid}.m4a"
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            wav = tmp / "full.wav"
            subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-i", str(src),
                            "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", str(wav)], check=True)
            audio = read_wav(wav)
            no_clamp, _, chunks = chunked_text(CLI, MODEL_DIR, audio, tmp)
            clamped, chunks2 = chunked_clamped(CLI, MODEL_DIR, audio, tmp)
            with torch.inference_mode():
                native = model.transcribe_longform(str(wav), word_timestamps=False)["e2e"].text
                tuned = model.transcribe_longform(str(wav), word_timestamps=False,
                                                  merge_gap=2.0, pad=0.3, min_silence_duration=0.5)["e2e"].text
            print("=" * 100)
            print(nid, "chunks", chunks, chunks2)
            row = {"id": nid, "chunks": chunks, "chunks_clamped": chunks2}
            for key, text in (("chunked_no_clamp", no_clamp), ("chunked_clamped", clamped),
                              ("native_default", native), ("native_tuned", tuned)):
                row[key] = {"stats": fmt_stats(text), "text": text}
                print(f"\n{key}: {fmt_stats(text)}")
                print(text)
            report.append(row)
    Path("research/bench/noisy_probe.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
