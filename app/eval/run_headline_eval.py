"""Headline evaluation on the existing authorised Serhant clips (read-only: the owner database is only read, no file under runs/ is touched).

For each clip: the existing headline next to three new options from each local model, with the deterministic check results. This is a qualitative
sample for the owner to judge. It is NOT a prediction of views or performance.

    python eval/run_headline_eval.py --models qwen3.5:9b gpt-oss:20b --out eval/headline-eval.json
"""
from __future__ import annotations
import argparse, json, sqlite3, sys, time
from pathlib import Path
APP = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(APP), str(APP.parent)]
from backend import headlines as H, ollama as O                      # noqa: E402


def load(db: Path):
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    sents = [dict(zip(("k", "start", "end", "speaker", "text"), r)) for r in con.execute("select k,start,end,speaker,text from transcript_line where source_id='src_serhant' order by k")]
    clips = con.execute("select c.code, v.headline, v.spec_json, v.duration_s from clip c join clip_version v on v.clip_id=c.id where v.number=1 order by c.code").fetchall()
    return sents, clips


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=str(APP / "data" / "clipops.sqlite3"))
    ap.add_argument("--models", nargs="+", default=["qwen3.5:9b"])
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--out", default=str(APP / "eval" / "headline-eval.json"))
    a = ap.parse_args()
    sents, clips = load(Path(a.db))
    out = {"note": "qualitative sample; local models only; $0; not a prediction of performance", "results": []}
    for code, headline, spec_json, dur in clips:
        if a.only and code not in a.only:
            continue
        spec = json.loads(spec_json)
        ctx = H.build_context(sents, spec["start_k"], spec["end_k"], spec.get("payoff_k"))
        row = {"clip": code, "duration_s": dur, "existing": headline, "models": {}}
        for m in a.models:
            t = time.perf_counter()
            r = H.generate(lambda s, u, **k: O.chat_json(k["model"], s, u, k["schema"], num_ctx=8192, num_predict=1100, temperature=k["temperature"], timeout=300),
                           ctx, current=headline, aliases={}, model=m)
            r["wall_s"] = round(time.perf_counter() - t, 1)
            row["models"][m] = r
            print(code, m, r["status"], r["wall_s"], "s", [o["text"] for o in r["options"]], flush=True)
        out["results"].append(row)
        Path(a.out).write_text(json.dumps(out, indent=1), encoding="utf-8")
if __name__ == "__main__":
    main()
