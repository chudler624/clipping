"""Targeted re-transcription experiment for factual verification (run in the Clipsmith venv).

For each clip window it transcribes the same audio three ways with the same decoder settings Clipsmith uses
(large-v3-turbo fp16, beam 5, VAD, no conditioning): plain, with a vocabulary ``initial_prompt``, and with
``hotwords``. It records the proper-name candidates each variant produces, so the effect of vocabulary biasing on
mishearings (Hicksville/Apple Lavin/...) can be compared with the shared baseline transcript. It never edits a
transcript: its output is evidence for entity verification, nothing more.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from clipcore import entities as N  # noqa: E402

AUDIO = ROOT / "runs" / "explore-hf" / "hf20vc" / "prepared" / "audio.wav"
VOCAB = ["Higgsfield", "AppLovin", "20VC", "Harry Stebbings", "Alex Mashrabov", "OpenAI", "Anthropic", "Cursor"]


def decode(start: float, end: float):
    import numpy as np
    pcm = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{start:.2f}", "-t", f"{end - start:.2f}", "-i", str(AUDIO),
                          "-f", "f32le", "-ac", "1", "-ar", "16000", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(pcm, dtype=np.float32)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--windows", required=True, help="json: [{label, start, end}]")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    from tools import clipper as CL
    CL.prepare_environment()
    from faster_whisper import WhisperModel
    model = WhisperModel("large-v3-turbo", device="cuda", compute_type="float16")
    variants = {"plain": {}, "initial_prompt": {"initial_prompt": "Glossary: " + ", ".join(VOCAB) + "."},
                "hotwords": {"hotwords": " ".join(VOCAB)}}
    out, t_total = [], time.perf_counter()
    for w in json.loads(Path(a.windows).read_text(encoding="utf-8")):
        audio = decode(w["start"] - 0.5, w["end"] + 0.5)
        row = {"label": w["label"], "start": w["start"], "end": w["end"], "variants": {}}
        for name, kw in variants.items():
            t0 = time.perf_counter()
            segs, _ = model.transcribe(audio, language="en", word_timestamps=True, vad_filter=True,
                                       vad_parameters={"min_silence_duration_ms": 500}, beam_size=5,
                                       condition_on_previous_text=False, **kw)
            words = [{"word": x.word.strip(), "p": round(x.probability, 3)} for s in segs for x in (s.words or [])]
            text = " ".join(x["word"] for x in words)
            row["variants"][name] = {"text": text, "entities": [e["text"] for e in N.extract(text)],
                                     "low_confidence": [x["word"] for x in N.low_confidence(words, 0.6)],
                                     "seconds": round(time.perf_counter() - t0, 1)}
        out.append(row)
        print(w["label"], {k: v["entities"] for k, v in row["variants"].items()}, flush=True)
    Path(a.out).write_text(json.dumps({"total_seconds": round(time.perf_counter() - t_total, 1), "vocab": VOCAB,
                                       "rows": out}, indent=1, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
