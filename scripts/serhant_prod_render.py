"""Serhant production-corrected renders (preset serhant-v4: reserved headline band, no spurious overlay avoidance).

Same renderer, same cuts' decisions, same captions/watermark/export checks as the diagnostic exports; only the composition changed.
    python scripts/serhant_prod_render.py test D05 D12       # render existing diagnostic cuts with the corrected composition (before/after)
    python scripts/serhant_prod_render.py batch              # render runs/v35/prod/manifest.json (resumable)
"""
from __future__ import annotations
import argparse, json, shutil, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import serhant_run as SR  # noqa: E402
import engine_run as ER  # noqa: E402
import engine_v3 as V3  # noqa: E402
import serhant_diag_render as DR  # noqa: E402

WM_Y_CENTER = 0.72        # production layout: watermark below the lower caption position (frozen runtime spec uses 0.69; the frozen file is not edited)
PRESET = ROOT / "config" / "clipsmith" / "campaign-serhant-v4.yaml"
OUT = ROOT / "runs" / "v35" / "prod"


def render_one(cid: str, dec: dict, words, aliases, spec, sents, out_root: Path, force: bool = False) -> dict:
    out = out_root / "render" / cid
    if (out / "DONE").exists() and not force:
        return json.loads((out / "cards.json").read_text(encoding="utf-8"))[0]
    if out.exists():
        shutil.rmtree(out)
    V3.YAML_V3 = PRESET
    cards = SR.render_pass(out, [dec], words, aliases, spec, sents)
    card = cards[0]
    card["prod_id"] = card["diag_id"] = cid
    # unique file names (two cuts of one story share a headline, and the verification files are keyed by file name)
    old = Path(card["path"])
    new = old.with_name(f"{cid}_{old.name}")
    if old.exists() and not new.exists():
        old.rename(new)
    card["file"], card["path"] = new.name, str(new)
    card["preset"] = PRESET.name
    card["platform_files"] = {"Instagram": {"path": card["path"], "watermark": "Instagram", "watermark_box": card["watermark_box"],
                                            "gate_ok": card["file_gate"]["ok"], "gate_problems": [p["check"] for p in card["file_gate"]["problems"]],
                                            "watermark_present": f"{card['watermark_presence']['present_frames']}/{card['watermark_presence']['frames']}",
                                            "watermark_ok": card["watermark_presence"]["ok"]}}
    ER.jdump(out / "cards.json", [card])
    SR._venv("visual_check.py", "--cards", out / "cards.json", "--spec", SR.RUNTIME_SPEC, "--out", out / "visual.json")
    (out / "DONE").write_text("ok", encoding="utf-8")
    return card


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["test", "batch", "fixnames"])
    ap.add_argument("ids", nargs="*")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    if a.cmd == "fixnames":        # one-off for renders made before names were made unique
        for c in json.loads((OUT / "manifest.json").read_text(encoding="utf-8"))["clips"]:
            cid = c["prod_id"]
            cj = OUT / "render" / cid / "cards.json"
            card = json.loads(cj.read_text(encoding="utf-8"))[0]
            if not card["file"].startswith(cid + "_"):
                old = Path(card["path"])
                new = old.with_name(f"{cid}_{old.name}")
                old.rename(new)
                card["file"], card["path"] = new.name, str(new)
                card["platform_files"]["Instagram"]["path"] = str(new)
                ER.jdump(cj, [card])
            SR._venv("visual_check.py", "--cards", cj, "--spec", SR.RUNTIME_SPEC, "--out", OUT / "render" / cid / "visual.json")
            print("renamed", cid, card["file"])
        return
    SR.bind()
    spec, aliases, words, sents, legacy, rules3 = SR.setup()
    spec["watermark"]["y_center_frac"] = WM_Y_CENTER
    t0 = time.perf_counter()
    if a.cmd == "test":
        m = json.loads((ROOT / "runs/v34/diag/manifest.json").read_text(encoding="utf-8"))
        by = {c["diag_id"]: c for c in m["clips"]}
        for cid in a.ids:
            dec = DR.decision_of(by[cid], sents, aliases, rules3)
            c = render_one(cid, dec, words, aliases, spec, sents, ROOT / "runs/v35/test", a.force)
            print(cid, c["duration_render_s"], c["file_gate"]["ok"], c["reframe_note"], flush=True)
    else:
        mf = json.loads((OUT / "manifest.json").read_text(encoding="utf-8"))
        for c in mf["clips"]:
            if a.ids and c["prod_id"] not in a.ids:
                continue
            dec = DR.decision_of({**c, "diag_id": c["prod_id"], "render_key": c["prod_id"]}, sents, aliases, rules3)
            card = render_one(c["prod_id"], dec, words, aliases, spec, sents, OUT, a.force)
            print(c["prod_id"], card["duration_render_s"], card["file_gate"]["ok"], card["reframe_note"], flush=True)
    print("wall", round(time.perf_counter() - t0, 1))


if __name__ == "__main__":
    main()
