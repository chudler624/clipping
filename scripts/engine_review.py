"""Build the owner-facing review folder for engine v2.

    python scripts/engine_review.py --baseline runs/engine-v2/baseline --rerender runs/engine-v2/rerender \
        --holdout runs/engine-v2/holdout --out runs/engine-v2/REVIEW

Copies the final MP4s (never the baseline originals: those are linked in place), the visual-check sheets, and writes
index.html + review.json. Everything shown is read from the run records; nothing is typed in by hand.
"""
from __future__ import annotations

import argparse
import html
import json
import shutil
from pathlib import Path


def load(run: Path) -> tuple[list[dict], dict]:
    cards = json.loads((run / "cards.json").read_text(encoding="utf-8"))
    vis = json.loads((run / "visual.json").read_text(encoding="utf-8")) if (run / "visual.json").exists() else {}
    return cards, vis


def problems(card: dict, vis: dict) -> dict:
    v = vis.get(card["file"], {})
    kinds: dict = {}
    for p in v.get("problems", []):
        kinds[p["check"]] = kinds.get(p["check"], 0) + 1
    return {"file_gate": [p["check"] for p in card["file_gate"]["problems"]], "visual": kinds,
            "watermark_in_ui": v.get("watermark_in_ui_zone", []), "visual_examples": v.get("problems", [])[:4]}


def wmp(card: dict) -> str:
    w = card.get("windows_media_player") or {}
    return w.get("wmp_string") or "?"


def esc(x) -> str:
    return html.escape("" if x is None else str(x))


def row(card: dict, vis: dict, href: str) -> str:
    pr = problems(card, vis)
    gate = "pass" if not pr["file_gate"] else "FAIL: " + ", ".join(pr["file_gate"])
    v = ", ".join(f"{k} x{n}" for k, n in pr["visual"].items()) or "none"
    return (f"<tr><td><a href='{esc(href)}'>{esc(card['file'])}</a></td><td>{esc(wmp(card))}</td>"
            f"<td>{card['source_start']:.1f}-{card['source_end']:.1f}</td><td>{esc(card['first_spoken_line'][:120])}</td>"
            f"<td>{esc(card.get('time_to_payoff_s'))} s</td><td>{esc(card.get('payoff_reveal_s'))} s</td>"
            f"<td>{esc(card.get('headline'))}</td><td>{esc(card.get('headline_reveal_s'))}</td>"
            f"<td>{esc(', '.join(card.get('penalties') or {}) or 'none')}</td><td>{esc(gate)}</td><td>{esc(v)}</td></tr>")


HEAD = ("<tr><th>File</th><th>Windows Media Player length</th><th>Source s</th><th>First spoken line</th>"
        "<th>Payoff line starts</th><th>Key figure spoken</th><th>On-screen headline</th><th>Headline figure spoken (s)</th>"
        "<th>Editorial penalties</th><th>Final-file gate</th><th>Visual text problems</th></tr>")


def section(title: str, cards: list[dict], vis: dict, prefix: str, note: str = "") -> str:
    rows = "".join(row(c, vis, prefix + c["file"]) for c in cards)
    return f"<h2>{esc(title)}</h2><p>{esc(note)}</p><table>{HEAD}{rows}</table>"


def card_html(c: dict, vis: dict, href: str, sheet_href: str | None, base_href: str | None) -> str:
    pr = problems(c, vis)
    ex = "".join(f"<li>{esc(p['kind'])} @ {p['t']}s: {esc(p['problem'])}</li>" for p in pr["visual_examples"])
    base = f"<p>Baseline for the same selection: <a href='{esc(base_href)}'>{esc(Path(base_href).name)}</a></p>" if base_href else ""
    return (f"<div class='card'><h3>{esc(c['file'])}</h3><video controls preload='metadata' src='{esc(href)}'></video>"
            f"<div class='meta'><p><b>First spoken line:</b> {esc(c['first_spoken_line'])}</p>"
            f"<p><b>Payoff:</b> {esc(c.get('payoff_line'))} (starts {esc(c.get('time_to_payoff_s'))} s; key figure "
            f"{esc(c.get('payoff_reveal_s'))} s)</p><p><b>Last line:</b> {esc(c.get('last_line'))}</p>"
            f"<p><b>Why it starts/ends there:</b> {esc(c.get('start_reason'))}; {esc(c.get('end_reason'))}</p>"
            f"<p><b>Headline:</b> {esc(c.get('headline'))} &middot; <b>emphasis:</b> {esc(', '.join(c.get('emphasis') or []))}</p>"
            f"<p><b>Model's reason (checked against the transcript):</b> {esc(c.get('model_reason'))}</p>"
            f"<p><b>Model's own issue notes:</b> {esc('; '.join(c.get('model_issues') or []) or 'none')}</p>"
            f"<p><b>Framing:</b> {esc(c.get('reframe_note'))} &middot; long pauses shortened by {esc(c.get('tightened_s'))} s "
            f"(no words removed)</p><p><b>Loudness:</b> {esc(c.get('loudness'))}</p>"
            f"<p><b>Watermark:</b> present in {c['watermark_presence']['present_frames']}/{c['watermark_presence']['frames']} sampled frames</p>"
            f"{base}<ul>{ex}</ul></div>"
            + (f"<img src='{esc(sheet_href)}' alt='measured boxes'>" if sheet_href else "") + "</div>")


CSS = """body{font-family:Segoe UI,Arial,sans-serif;margin:24px;max-width:1500px}table{border-collapse:collapse;font-size:13px}
td,th{border:1px solid #ccc;padding:4px 6px;vertical-align:top}th{background:#f3f3f3}.card{border:1px solid #ddd;margin:18px 0;
padding:12px}.card video{width:300px;float:left;margin-right:16px}.meta{overflow:hidden;font-size:14px}.card img{width:100%;
margin-top:8px}h2{margin-top:36px}.legend{font-size:13px;color:#444}"""


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--baseline", required=True)
    ap.add_argument("--rerender", required=True)
    ap.add_argument("--holdout")
    ap.add_argument("--holdout-postfix")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    base_c, base_v = load(Path(a.baseline))
    rr_c, rr_v = load(Path(a.rerender))
    parts = [f"<html><head><meta charset='utf-8'><title>Engine v2 review</title><style>{CSS}</style></head><body>",
             "<h1>Engine v2: review</h1><p class='legend'>Nothing here is approved for publication. Measured facts come from "
             "the run records (final-file gate, Windows Media Player's own duration, rendered-text boxes, face detection). "
             "Creative quality and audio still need your eyes and ears. Sheets: green = measured text box, blue = face "
             "eyes-to-mouth area, yellow = watermark, red = assumed platform UI zones.</p>"]
    folders = {"A-same-five": (rr_c, rr_v, Path(a.rerender))}
    if a.holdout:
        ho_c, ho_v = load(Path(a.holdout))
        folders["B-holdout"] = (ho_c, ho_v, Path(a.holdout))
    if a.holdout_postfix:
        hp_c, hp_v = load(Path(a.holdout_postfix))
        folders["C-holdout-postfix"] = (hp_c, hp_v, Path(a.holdout_postfix))
    for name, (cards, vis, run) in folders.items():
        (out / name).mkdir(exist_ok=True)
        for c in cards:
            shutil.copyfile(c["path"], out / name / c["file"])
            sh = vis.get(c["file"], {}).get("sheet")
            if sh and Path(sh).exists():
                shutil.copyfile(sh, out / name / (Path(c["file"]).stem + "_check.jpg"))
    base_rel = "../../explore-hf/REVIEW/"
    parts.append(section("Before: rejected baseline (originals, untouched)", base_c, base_v, base_rel,
                         "Same five source selections; measured now with the new gates."))
    parts.append(section("After: same five selections, engine v2.1 (A-same-five/)", rr_c, rr_v, "A-same-five/",
                         "The engine re-decided cut points, headline, emphasis, framing; no per-clip edits."))
    if a.holdout:
        parts.append(section("Holdout: untouched section, full v2 pipeline (B-holdout/)", ho_c, ho_v, "B-holdout/",
                             "Section 3318 s to the end of the same episode, chosen before tuning; same episode, so not "
                             "an independent test."))
    if a.holdout_postfix:
        parts.append(section("Holdout re-render after the v2.1 fix (C-holdout-postfix/) - NOT a clean holdout",
                             hp_c, hp_v, "C-holdout-postfix/",
                             "The clean holdout above showed two headlines cut with an ellipsis. v2.1 makes headlines fit two "
                             "lines and checks drawn text; this re-runs the editorial pass and render on the same holdout pool "
                             "and votes. Because the fix was found on the holdout, this is no longer an unseen test."))
    base_by_id = {c["candidate_id"]: c for c in base_c}
    for name, (cards, vis, run) in folders.items():
        parts.append(f"<h2>{esc(name)}: clip details</h2>")
        for c in cards:
            b = base_by_id.get(c["candidate_id"]) if name == "A-same-five" else None
            sheet = f"{name}/{Path(c['file']).stem}_check.jpg" if (out / name / (Path(c["file"]).stem + "_check.jpg")).exists() else None
            parts.append(card_html(c, vis, f"{name}/{c['file']}", sheet, base_rel + b["file"] if b else None))
    parts.append("</body></html>")
    (out / "index.html").write_text("".join(parts), encoding="utf-8")
    json.dump({"baseline": base_c, "rerender": rr_c, "holdout": folders.get("B-holdout", ([],))[0],
               "holdout_postfix": folders.get("C-holdout-postfix", ([],))[0]},
              open(out / "review.json", "w", encoding="utf-8"), indent=1, default=str)
    print("wrote", out / "index.html")


if __name__ == "__main__":
    main()
