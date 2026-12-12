"""Seeded-defect evaluator experiments with local models.  usage:
   python scripts/run_evaluators.py text   --candidates runs/long/k30/candidates.json --out runs/eval
   python scripts/run_evaluators.py vision --manifest runs/eval/vision/manifest.json  --out runs/eval
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from clipcore import evaluators as E, gates  # noqa: E402
from clipcore import selection as S  # noqa: E402
from clipcore.llm import ollama_chat, ollama_ps, unload  # noqa: E402
from clipcore.resources import ResourceMonitor  # noqa: E402

TEXT_MODELS = [("gpt-oss:20b", "low"), ("qwen3.5:9b", False)]


def make_call(model, think, num_ctx=8192):
    def call(system, user, schema=None, images=None):
        return ollama_chat(model, system, user, num_ctx=num_ctx, temperature=0.0, seed=1, think=think, schema=schema,
                           max_output=2000, images=images, keep_alive="10m")
    return call


def text(a):
    if a.bases:   # hand-screened clean passages (JSON list of strings)
        bases = json.loads(Path(a.bases).read_text(encoding="utf-8"))
    else:
        pool, meta = S.load_pool(Path(a.candidates))
        bases = [c.text for c in pool if gates.eligible(c, meta["min_seconds"], meta["max_seconds"]) and len(c.text.split()) >= 50][:a.n]
    items = E.build_text_items(bases, seed=1)
    print(f"{len(bases)} clean bases -> {len(items)} items", flush=True)
    for model, think in TEXT_MODELS:
        with ResourceMonitor(1.0) as mon:
            res = E.run_text_eval(model, items, make_call(model, think), Path(a.out) / f"text_{model.replace(':', '_')}.json")
        res["resources"], res["ollama_ps"] = mon.summary(), ollama_ps()
        Path(a.out, f"text_{model.replace(':', '_')}.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
        s = res["scores"]
        print(model, "validity", round(s["validity"], 2), "false_reject", s["false_reject_rate"], "detect",
              {k: round(v, 2) for k, v in s["detect"].items()}, "code_match", {k: round(v, 2) for k, v in s["code_match"].items()},
              "mean_s", res["mean_seconds"], "peakVRAM", res["resources"]["peak_vram_mib"], flush=True)
        unload(model)


def vision(a):
    man = json.loads(Path(a.manifest).read_text())
    items = [E.VisionItem(m["id"], m["defect"], m["path"], m["truth"]) for m in man]
    model = "qwen3.5:9b"
    with ResourceMonitor(1.0) as mon:
        res = E.run_vision_eval(model, items, make_call(model, False, num_ctx=8192), Path(a.out) / "vision_qwen3.5_9b.json")
    res["resources"], res["ollama_ps"] = mon.summary(), ollama_ps()
    Path(a.out, "vision_qwen3.5_9b.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    s = res["scores"]
    print(model, "valid", s["n_valid"], "/", s["n"], "accuracy", {k: round(v, 2) for k, v in s["accuracy"].items()},
          "defect_recall", {k: round(v, 2) for k, v in s["defect_recall"].items()}, "mean_s", res["mean_seconds"],
          "prompt_tokens(first)", res["rows"][0]["prompt_tokens"], flush=True)
    unload(model)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("text"); t.add_argument("--candidates"); t.add_argument("--bases"); t.add_argument("--out", required=True); t.add_argument("--n", type=int, default=10)
    v = sub.add_parser("vision"); v.add_argument("--manifest", required=True); v.add_argument("--out", required=True)
    a = ap.parse_args()
    {"text": text, "vision": vision}[a.cmd](a)
