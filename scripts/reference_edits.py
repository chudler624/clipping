"""Measure the brand's official reference edits against the source episode (evidence for the editorial rules).

    C:/dev/clipsmith/.venv/Scripts/python.exe scripts/reference_edits.py --campaign campaigns/higgsfield-20vc \
        --transcript runs/explore-hf/hf20vc/prepared/transcript.json --out runs/reference-edits/higgsfield-20vc

For each example: transcribe it locally (faster-whisper, word timestamps), align its words to the source transcript,
and record where in the source it starts and ends, whether it contains internal cuts (non-contiguous source spans),
what the first spoken line is, and how the boundaries relate to sentences and questions. Writes analysis.json.
Read-only on the examples; the source is never re-encoded.
"""
from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from clipcore import editorial as E  # noqa: E402


def transcribe(path: Path, model) -> list[dict]:
    import subprocess
    import numpy as np  # the venv's PyAV is too old for faster-whisper's own decoder: decode with ffmpeg
    pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "f32le", "-ac", "1", "-ar", "16000", "-"],
                         capture_output=True, check=True).stdout
    audio = np.frombuffer(pcm, dtype=np.float32)
    segs, _ = model.transcribe(audio, language="en", word_timestamps=True, vad_filter=True, beam_size=5)
    return [{"start": w.start, "end": w.end, "word": w.word.strip()} for s in segs for w in (s.words or [])]


def align(ex_words: list[dict], src_words: list[dict]) -> list[dict]:
    """Contiguous source spans covered by the example, in example order."""
    a = [E.norm(w["word"]) for w in ex_words]
    b = [E.norm(w["word"]) for w in src_words]
    # Find the source region: the best match of the example's first 12 tokens.
    probe = a[:12]
    best, best_i = 0.0, 0
    for i in range(0, max(1, len(b) - len(probe))):
        r = difflib.SequenceMatcher(a=probe, b=b[i:i + len(probe) + 4], autojunk=False).ratio()
        if r > best:
            best, best_i = r, i
    lo = max(0, best_i - 50)
    hi = min(len(b), best_i + len(a) * 3 + 200)
    sm = difflib.SequenceMatcher(a=a, b=b[lo:hi], autojunk=False)
    spans = []
    for blk in sm.get_matching_blocks():
        if blk.size < 3:
            continue
        s, e = lo + blk.b, lo + blk.b + blk.size - 1
        spans.append({"ex_start": ex_words[blk.a]["start"], "ex_end": ex_words[blk.a + blk.size - 1]["end"],
                      "src_start": src_words[s]["start"], "src_end": src_words[e]["end"], "src_i0": s, "src_i1": e,
                      "words": blk.size})
    merged = []
    for sp in spans:  # join spans that are contiguous in the source (ASR word differences, not edits)
        if merged and 0 <= sp["src_start"] - merged[-1]["src_end"] < 1.2 and sp["src_i0"] > merged[-1]["src_i1"]:
            m = merged[-1]
            m.update(ex_end=sp["ex_end"], src_end=sp["src_end"], src_i1=sp["src_i1"], words=m["words"] + sp["words"])
        else:
            merged.append(dict(sp))
    return merged


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--campaign", required=True)
    ap.add_argument("--transcript", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    from tools import clipper as CL  # puts the pinned CUDA runtime wheels on the DLL path
    CL.prepare_environment()
    from faster_whisper import WhisperModel
    model = WhisperModel("large-v3-turbo", device="cuda", compute_type="float16")
    src = json.loads(Path(args.transcript).read_text(encoding="utf-8"))
    src_words = E.words_from_transcript(src)
    sents = E.sentences(src_words)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for ex in sorted(Path(args.campaign, "examples").glob("*.mp4")):
        words = transcribe(ex, model)
        spans = align(words, src_words)
        dur = E.media_duration(ex)
        first_line = E.first_sentence_text(words)
        row = {"file": ex.name, "duration_s": round(dur, 2), "first_word_s": round(words[0]["start"], 2) if words else None,
               "first_spoken_line": first_line, "words": len(words), "spans": spans,
               "internal_cuts": max(0, len(spans) - 1),
               "words_per_second": round(len(words) / max(1e-6, (words[-1]["end"] - words[0]["start"])), 2) if words else None}
        if spans:
            s0, s1 = spans[0], spans[-1]
            row["src_start"], row["src_end"] = s0["src_start"], s1["src_end"]
            row["starts_at_sentence_start"] = E.at_sentence_start(sents, s0["src_i0"])
            row["ends_at_sentence_end"] = E.at_sentence_end(sents, s1["src_i1"])
            row["opening_is_question"] = first_line.rstrip().endswith("?")
            prev = E.sentence_before(sents, s0["src_i0"])
            row["sentence_before_start"] = prev["text"] if prev else None
            row["covered_share"] = round(sum(s["words"] for s in spans) / max(1, len(words)), 2)
        rows.append(row)
        print(json.dumps({k: row.get(k) for k in ("file", "duration_s", "first_spoken_line", "internal_cuts",
                                                   "starts_at_sentence_start", "ends_at_sentence_end",
                                                   "covered_share")}, ensure_ascii=False))
        (out / f"{ex.stem}.words.json").write_text(json.dumps(words, ensure_ascii=False), encoding="utf-8")
    (out / "analysis.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
