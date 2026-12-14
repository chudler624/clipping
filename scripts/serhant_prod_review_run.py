"""Advisory independent review (qwen3.5:9b, the frozen reviewer prompt) of the production batch's cuts, then the recalibrated policy.
The reviewer is NOT a veto here: its answers become review flags. Writes runs/v35/prod/reviews.json and runs/v35/prod/recalibration_prod.json.

    C:/dev/clipsmith/.venv/Scripts/python.exe scripts/serhant_prod_review_run.py      # needs Ollama; run when no render is running
"""
from __future__ import annotations
import json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import serhant_run as SR  # noqa: E402
import engine_run as ER  # noqa: E402
import engine_v31 as V31  # noqa: E402
from clipcore import story_plan as S  # noqa: E402
from clipcore import review_policy as P  # noqa: E402
from clipcore import editorial as E  # noqa: E402
from clipcore import editorial_pass as EP  # noqa: E402
from clipcore.llm import unload  # noqa: E402

PROD = ROOT / "runs" / "v35" / "prod"


def jl(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def main() -> None:
    SR.bind()
    spec, aliases, words, sents, legacy, rules3 = SR.setup()
    man = jl(PROD / "manifest.json")
    call = EP.make_ollama_editor(V31.REVIEWER_MODEL, num_ctx=8192, think=False)
    reviews = {}
    for c in man["clips"]:
        reviews[c["prod_id"]] = S.run_reviewer(call, V31.SPACK, sents, c["plan"], c["headline"])
        print(c["prod_id"], reviews[c["prod_id"]]["ok"], {k: v for k, v in reviews[c["prod_id"]]["answer"].items() if k in ("headline_delivered", "cold_open_clear", "ending_complete", "unrelated_tail")}, flush=True)
    unload(V31.REVIEWER_MODEL)
    ER.jdump(PROD / "reviews.json", reviews)
    ex = {re.search(r"(P\d\d|S\d)", k).group(1): v for k, v in jl(PROD / "export_check.json").items()}
    cards = {(x.get("diag_id") or x["prod_id"]): x for x in jl(PROD / "cards_all.json")}
    out = {}
    for c in man["clips"]:
        pid, p = c["prod_id"], c["plan"]
        text = " ".join(sents[k]["text"] for k in range(p["start_k"], p["end_k"] + 1))
        rv = reviews[pid]
        rv = {**rv, "reason": rv["answer"].get("summary", "")}
        card = cards[pid]
        out[pid] = P.assess(rv, first_line=p["first_line"], last_line=p["last_line"], export_problems=[q["check"] for q in ex[pid]["problems"]],
                            gate_ok=bool(card["file_gate"]["ok"]), headline_problems=E.ground(c["headline"], text, aliases),
                            watermark_ok=bool(card["watermark_presence"]["ok"]), authorized_source=True)
        out[pid]["reviewer_on_this_cut"] = {k: rv["answer"].get(k) for k in ("headline_delivered", "cold_open_clear", "unclear_phrase", "ending_complete", "still_waiting_for", "unrelated_tail")}
        print(pid, out[pid]["recommendation"], [m["code"] for m in out[pid]["mandatory"]], [f["code"] for f in out[pid]["flags"]])
    ER.jdump(PROD / "recalibration_prod.json", out)


if __name__ == "__main__":
    main()
