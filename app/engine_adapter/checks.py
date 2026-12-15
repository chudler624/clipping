"""Turn measurements of a rendered version into check results (mandatory / advisory). Pure logic: the measuring lives in verify.py.

Mandatory = a defect confirmed by a rule or measurement (clipcore/review_policy.py): it blocks approval. Advisory = a flag the owner may
accept. Owner preferences (e.g. 30-45 s) are advisory; only a campaign's own stated rule is mandatory.
"""
from __future__ import annotations
import re
from . import cut

FPS_OK = (29.0, 31.0)
LUFS_OK = (-16.0, -12.0)
DURATION_TOL_S = 0.35
RANGE_TOL_S = 0.06


def _norm(text: str) -> str:
    t = re.sub(r"\{[^}]*\}", " ", text or "")
    t = t.replace("\\N", " ").replace("\\n", " ")
    return " ".join(re.sub(r"[^a-z0-9' ]+", " ", t.lower()).split())


def apply_fixes(text: str, fixes) -> str:
    """The expected caption wording after the owner's word corrections (whole-word, case-insensitive)."""
    for f in fixes or []:
        text = re.sub(r"(?<![\w'])" + r"\s+".join(map(re.escape, f["from"].split())) + r"(?![\w'])", f["to"], text or "", flags=re.I)
    return text


def _c(cid, title, severity, status, detail, evidence=None):
    return {"id": cid, "title": title, "severity": severity, "status": status, "detail": detail, "evidence": evidence or {}}


def build_checks(m: dict, expected: dict, prefs: dict) -> dict:
    from clipcore import review_policy as RP
    out = []
    p = m["probe"]
    fmt_problems = []
    if (p.get("width"), p.get("height")) != (1080, 1920):
        fmt_problems.append(f"size {p.get('width')}x{p.get('height')} (expected 1080x1920)")
    if p.get("vcodec") != "h264":
        fmt_problems.append(f"video codec {p.get('vcodec')} (expected h264)")
    if not p.get("acodec"):
        fmt_problems.append("no audio track")
    if p.get("fps") is None or not (FPS_OK[0] <= p["fps"] <= FPS_OK[1]):
        fmt_problems.append(f"frame rate {p.get('fps')} (expected about 30)")
    out.append(_c("media.format", "Vertical 1080x1920, H.264 with audio", "mandatory", "fail" if fmt_problems else "pass",
                  "; ".join(fmt_problems) or "1080x1920, H.264, audio present, about 30 fps", {"probe": p}))
    g = m["gate"]
    out.append(_c("file.gate", "Final-file gate (container, timestamps, decode)", "mandatory", "pass" if g.get("ok") else "fail",
                  "passed" if g.get("ok") else "; ".join(f"{x.get('check')}: {x.get('problem')}" for x in g.get("problems", []))[:400] or "failed", {"problems": g.get("problems", [])}))
    exp_d = expected.get("duration_s")
    if exp_d is not None:
        ok = abs(p.get("duration_s", 0) - exp_d) <= DURATION_TOL_S
        out.append(_c("duration.matches", "File duration matches the render report", "mandatory", "pass" if ok else "fail",
                      f"file {p.get('duration_s'):.2f} s, render reported {exp_d:.2f} s", {"file_s": p.get("duration_s"), "reported_s": exp_d}))
    w = m["watermark"]
    if w.get("applicable") is False:
        # a genuine no-watermark render: there is nothing to detect. The proof is that the export copied the renderer's video stream bit for bit (no overlay step ran).
        same = bool(w.get("video_md5_final")) and w.get("video_md5_final") == w.get("video_md5_engine_render")
        out.append(_c("watermark.present", "Watermark treatment of this file", "advisory", "not_applicable" if same else "warn",
                      "No watermark was added: the export copied the renderer's video stream unchanged (video hash identical before and after export), so no overlay or placeholder image was composited. "
                      "Branding that is part of the source footage is a separate matter." if same else
                      "This version was meant to have no watermark, but the export's video hash differs from the renderer's own output, so it cannot be proven that nothing was drawn.", w))
    else:
        out.append(_c("watermark.present", "Required campaign watermark present throughout", "mandatory", "pass" if w.get("ok") else "fail",
                      f"{w.get('present_frames')}/{w.get('frames')} sampled frames", w))
    q = m["clipsmith_qa"]
    out.append(_c("engine.qa", "Engine QA (black frames, frozen video, silence)", "mandatory", "pass" if q.get("ok") else "fail",
                  "passed" if q.get("ok") else "; ".join(map(str, q.get("problems", [])))[:300] or "failed", q))
    hp = m.get("headline_problems", [])
    out.append(_c("headline.grounded", "Headline is supported by the clip's own words", "mandatory", "fail" if hp else "pass", "; ".join(hp)[:300] or "every claim in the headline appears in the cut"))
    defects = RP._text_defects(expected.get("first_line", ""), expected.get("last_line", "")) if expected.get("first_line") is not None else []
    out.append(_c("text.complete", "Opens and ends on complete sentences", "mandatory", "fail" if defects else "pass",
                  "; ".join(d["detail"] for d in defects) or "no mid-sentence opening or ending detected", {"defects": defects}))
    # requested change present in the actual render
    if expected.get("headline"):
        a, b = _norm(m.get("ass_text", "")), _norm(expected["headline"])
        out.append(_c("change.headline_in_render", "Headline in the rendered file is the intended headline", "mandatory", "pass" if b and b in a else "fail",
                      "the caption file used for the burn-in contains the headline" if b and b in a else f"the burn-in headline is '{a[:80]}', expected '{b}'"))
    fixes = expected.get("caption_fixes") or []
    if fixes and m.get("srt_text") is not None:
        srt = _norm(m["srt_text"])
        missing = [f["to"] for f in fixes if _norm(f["to"]) not in srt]
        left = [f["from"] for f in fixes if re.search(r"(?<![\w'])" + re.escape(_norm(f["from"])) + r"(?![\w'])", srt) and _norm(f["from"]) != _norm(f["to"])]
        out.append(_c("change.caption_fix_in_render", "Corrected caption words appear in the rendered captions", "mandatory", "fail" if (missing or left) else "pass",
                      ("the captions still contain " + ", ".join(left) if left else "the corrected word(s) " + ", ".join(missing) + " are missing from the captions") if (missing or left) else "the caption file used for the burn-in has the corrected spelling"))
    if expected.get("first_line") is not None and m.get("first_cue") is not None:
        a, b = _norm(m["first_cue"]).split()[:3], _norm(apply_fixes(expected["first_line"], fixes)).split()[:3]
        out.append(_c("change.first_cue", "First spoken words in the render match the intended opening", "mandatory", "pass" if a == b and a else "fail",
                      f"first caption '{m['first_cue']}'" + ("" if a == b else f" does not start with '{' '.join(b)}'")))
    mo = m.get("moments")
    if mo and expected.get("plan_start") is not None:
        want_start = max(0.0, expected["plan_start"])           # a lead-in before the first sentence of the episode cannot exist
        ok = abs(mo["start"] - want_start) <= RANGE_TOL_S and abs(mo["end"] - expected["plan_end"]) <= RANGE_TOL_S
        out.append(_c("change.source_range", "Rendered from the intended source timestamps", "mandatory", "pass" if ok else "fail",
                      f"source {mo['start']:.2f}-{mo['end']:.2f} s; intended {want_start:.2f}-{expected['plan_end']:.2f} s"))
    # advisory
    sc = expected.get("speech_clipped")
    if sc is not None:
        cut_in = max(sc.get("start_s", 0.0), sc.get("end_s", 0.0))
        if cut_in > 0.04:
            side = "start" if sc.get("start_s", 0.0) >= sc.get("end_s", 0.0) else "end"
            out.append(_c("boundary.speech_clipped", "Trim leaves every spoken word whole", "advisory", "warn",
                          f"the {side} trim removes {cut_in:.2f} s of the {'first' if side == 'start' else 'last'} sentence's speech; the {'opening' if side == 'start' else 'final'} word may be clipped. Listen to it before approving.", sc))
        else:
            out.append(_c("boundary.speech_clipped", "Trim leaves every spoken word whole", "advisory", "pass", "the trim only removes the quiet padding around the speech", sc))
    v = m["visual"]
    flags = list(v.get("problems", [])) + list(v.get("watermark_in_ui_zone", []))
    out.append(_c("text.layout", "Headline and captions clear of faces and platform UI", "advisory", "warn" if flags else "pass",
                  f"{len(flags)} layout flag(s) measured in the render" if flags else "no overlap measured", {"flags": flags[:10]}))
    l = m["loudness"]
    lok = l.get("lufs") is not None and LUFS_OK[0] <= l["lufs"] <= LUFS_OK[1] and (l.get("true_peak_dbtp") is None or l["true_peak_dbtp"] <= -1.0)
    out.append(_c("audio.loudness", "Loudness near -14 LUFS, true peak at or below -1 dBTP", "advisory", "pass" if lok else "warn",
                  f"{l.get('lufs')} LUFS, {l.get('true_peak_dbtp')} dBTP", l))
    dsc = expected.get("disclosure")
    if dsc is not None and dsc.get("overlay_text") is None:
        out.append(_c("disclosure.overlay", "Paid-promotion disclosure overlay in the first seconds", "advisory", "warn",
                      "No disclosure wording is chosen for this campaign, so none was drawn (the app does not invent one). Choose the wording; a new version is rendered with it.", {"overlay_text": None}))
    else:
        out.append(_c("disclosure.overlay", "Paid-promotion disclosure overlay in the first seconds", "advisory", "unchecked",
                      "added by the render preset; not measured by this verifier. Check it in the player before posting."))
    dur = p.get("duration_s") or exp_d or 0.0
    findings = cut.duration_findings(dur, prefs)
    pref = next((f for f in findings if f["kind"] == "owner_preference"), None)
    out.append(_c("duration.owner_preference", "Within your preferred length", "advisory", "warn" if pref else "pass",
                  pref["text"] if pref else f"{dur:.1f} s", {"preference_s": prefs.get("owner_duration_s")}))
    camp = next((f for f in findings if f["kind"] == "campaign_rule"), None)
    if prefs.get("campaign_duration_s"):
        out.append(_c("duration.campaign", "Within the campaign's stated length", "mandatory", "fail" if camp else "pass", camp["text"] if camp else f"{dur:.1f} s"))
    disc = expected.get("discovery")
    if disc:                                                    # a near miss: the engine's reviewer vetoed this cut; its objections stay visible, advisory only (mandatory checks above still block)
        for i, f in enumerate(disc.get("flags") or []):
            out.append(_c(f"discovery.{f.get('code', 'flag')}" + (f".{i}" if i else ""), "The engine's reviewer objected to this cut", "advisory", "warn",
                          str(f.get("detail") or disc.get("original_reason") or "the reviewer vetoed this cut")[:300], {"path": disc.get("path"), "original_verdict": disc.get("original_verdict")}))
    mand = [c for c in out if c["severity"] == "mandatory" and c["status"] == "fail"]
    summary = {"mandatory_failed": len(mand), "advisory_flags": sum(1 for c in out if c["severity"] == "advisory" and c["status"] == "warn"),
               "unchecked": sum(1 for c in out if c["status"] == "unchecked"), "approvable": not mand}
    return {"checks": out, "summary": summary}
