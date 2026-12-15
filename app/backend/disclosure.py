"""Paid-promotion disclosure: what each platform and campaign needs, kept apart.

Sources: Content Rewards' FTC Compliance & Transparency Guide (https://contentrewards.com/ftc-compliance, last updated 2026-11-13 as read on 2026-12-15), the campaign brief, and the
destination platform. Read from the page by a person; the sections cited below are the guide's own numbering.

Five separate things, never substituted for each other:
  overlay     the on-screen disclosure at the start of the video          (guide 4.3a, 5.1b)   required
  caption     the written disclosure at or near the TOP of the caption     (guide 4.3b, 5.1c, 5.2b, 6.2)  required; not buried in hashtags; campaign hashtags come after it
  native      the platform's own paid-partnership / paid-promotion setting (guide 5.1d, 5.2a, 5.3a, 5.4c) required where the platform offers it; set BY THE OWNER, by hand
  spoken      an oral disclosure in the first 10 seconds                   (guide 5.1a)         conditional: only if the poster appears on camera or adds a voiceover
  thumbnail   a disclosure in the thumbnail                                (guide 5.4e)         conditional: YouTube, if the poster's image appears or the content is promotion-focused

Nothing here guesses. If the wording, the partner name a wording needs, the platform or the baked overlay is unknown, the plan says so and Ready to Post stays blocked. Nothing here posts,
uploads, or taps a setting in any app."""
from __future__ import annotations
import json, re
from pathlib import Path
from . import requirements as R

GUIDE_URL = "https://contentrewards.com/ftc-compliance"
GUIDE_NOTE = "Content Rewards FTC Compliance & Transparency Guide, last updated 2026-11-13 (read 2026-12-15)"
WORDINGS = {
    "ad": {"label": "#ad", "template": "#ad", "needs_partner": False, "guide": "6.1(a)"},
    "paid_partnership": {"label": "Paid partnership with [partner]", "template": "Paid partnership with {partner}", "needs_partner": True, "guide": "6.1(b)"},
    "sponsored_by": {"label": "Sponsored by [partner]", "template": "Sponsored by {partner}", "needs_partner": True, "guide": "6.1(d)"},
    "advertisement": {"label": "Advertisement", "template": "Advertisement", "needs_partner": False, "guide": "6.1(e)"},
    "paid_to_post": {"label": "I was paid to post this", "template": "I was paid to post this", "needs_partner": False, "guide": "6.1(c)"},
}
NOT_ACCEPTED = ["#collab", "#collaboration", "#sp", "#spon", "thanks to [brand]", "partnership (alone)", "tagging the brand's account (alone)"]
MIN_OVERLAY_S, MAX_OVERLAY_S, DEFAULT_OVERLAY_S = 3.0, 10.0, 5.0
# Layout: the preset's disclosure box overlapped the headline box on a real export (measured on P03: disclosure y 224-286 px, headline top 268 px, 1080x1920). The safe layout moves the
# disclosure up two steps (about 58 px) and one step larger, which leaves a clear gap above the headline and stays below the platforms' top bars (about 8% of the height).
DISCLOSURE_SAFE_STYLE = {"disclosure_y": -2, "disclosure_size": 1}
TOP_SAFE_MARGIN_PX = 150
PLATFORMS = {
    "Instagram": {"native": "Instagram's “Paid partnership” label",
                  "how": ["Open the finished post screen in Instagram (Reel).", "Open Advanced settings (or More options).", "Turn on the paid partnership label. If it asks for a partner, tag the brand or creator the campaign is for.",
                          "If your account does not offer the label, say so below. The on-video and caption disclosures are still required."],
                  "guide": "5.2(a)", "caption": "Put the wording at or near the beginning of the caption, before the hashtags (5.2b-c)."},
    "TikTok": {"native": "TikTok's content disclosure setting (paid partnership / branded content)",
               "how": ["On the TikTok post screen open More options.", "Open Content disclosure settings and turn it on.", "Choose the option that says the content is paid or branded, as it applies to this campaign.",
                       "If your account does not offer the setting, say so below. The on-video and caption disclosures are still required."],
               "guide": "5.3(a)", "caption": "Put the wording in the description, near the top (5.3c)."},
    "YouTube": {"native": "YouTube Studio's “Paid promotion” checkbox",
                "how": ["In YouTube Studio open the Short's Details.", "Open Show more.", "Tick the paid promotion checkbox (“My video contains paid promotion”).", "If it is not offered, say so below. The on-video and description disclosures are still required."],
                "guide": "5.4(c)", "caption": "Put the wording in the description, near the top (5.4b)."},
}
UI_NOTE = "The menu names are the platforms' usual ones and change between app versions. The requirement comes from the guide; confirm the label you see in your app."


def manual_labels(platform: str) -> dict:
    """Things only the owner can do or judge, by check id. The app never does them."""
    plat = PLATFORMS.get(platform)
    out = {"manual.disclosure_native": f"I turned on {plat['native']} when posting, or my app does not offer it (I will say so in the note)" if plat else "I used the platform's paid-partnership setting where it is offered",
           "manual.disclosure_spoken": "I checked whether I appear on camera or add a voiceover; if I do, I say the disclosure aloud in the first 10 seconds"}
    if platform == "YouTube":
        out["manual.disclosure_thumbnail"] = "My thumbnail carries the disclosure if my image appears or the content is promotion-focused, and it is not repetitive or non-matching"
    return out


def wording_text(w: dict | None) -> str | None:
    """The exact words, or None when the choice is incomplete (unknown wording, or a wording that names a partner without one)."""
    if not isinstance(w, dict):
        return None
    spec = WORDINGS.get(w.get("wording"))
    if not spec:
        return None
    if spec["needs_partner"]:
        partner = re.sub(r"\s+", " ", str(w.get("partner") or "")).strip()
        if not partner:
            return None
        return spec["template"].format(partner=partner)
    return spec["template"]


def validate_choice(v) -> dict:
    """Raises ValueError with a sentence the owner can act on."""
    if not isinstance(v, dict) or v.get("wording") not in WORDINGS:
        raise ValueError("Choose one of the accepted wordings: " + ", ".join(x["label"] for x in WORDINGS.values()) + ".")
    spec = WORDINGS[v["wording"]]
    partner = re.sub(r"\s+", " ", str(v.get("partner") or "")).strip()
    if spec["needs_partner"] and not partner:
        raise ValueError(f"“{spec['label']}” needs the partner's name, and the app will not guess it.")
    if len(partner) > 60:
        raise ValueError("The partner name is too long.")
    secs = float(v.get("overlay_seconds", DEFAULT_OVERLAY_S))
    if not (MIN_OVERLAY_S <= secs <= MAX_OVERLAY_S):
        raise ValueError(f"The on-screen disclosure should stay visible for {MIN_OVERLAY_S:g} to {MAX_OVERLAY_S:g} seconds.")
    return {"wording": v["wording"], "partner": partner or None, "overlay_seconds": secs}


def current_choice(session, campaign_id: str) -> dict:
    """{'text', 'overlay_seconds', 'state', 'source'} or {'text': None, 'why': ...}. The owner's explicit choice wins; the Serhant project default stays for that campaign only."""
    f = R.fields_of(R.current(session, campaign_id))
    c = f.get("disclosure_wording")
    if c and c.get("state") != "unknown" and c.get("value"):
        try:
            v = validate_choice(c["value"])
        except ValueError as e:
            return {"text": None, "why": str(e), "state": c["state"]}
        t = wording_text(v)
        if t:
            return {"text": t, "overlay_text": t, "overlay_seconds": v["overlay_seconds"], "wording": v["wording"], "partner": v["partner"], "state": c["state"], "source": c.get("source", "")}
    legacy = f.get("disclosure_policy")
    if legacy and legacy.get("state") in ("owner_preference", "owner_confirmed") and isinstance(legacy.get("value"), str) and "#ad" in legacy["value"].lower():
        return {"text": "#ad", "overlay_text": "#ad · paid promotion", "overlay_seconds": 3.0, "wording": "ad", "partner": None, "state": legacy["state"], "legacy": True,
                "source": "this campaign's earlier project default (not a campaign rule); choose a wording to replace it"}
    return {"text": None, "why": "No disclosure wording has been chosen for this campaign. The campaign's brief does not state one, so the app will not guess.", "state": "unknown"}


def baked_overlay(version_path: str | Path) -> dict | None:
    # version_path: the render's engine folder (preferred) or the video file beside it
    """What the render itself burned in, read from its own subtitle file: {'text','start_s','end_s','margin_v'}; None when no subtitle file exists beside the version."""
    base = Path(version_path)
    base = base if base.is_dir() else base.parent
    seen_any = None
    for ass in sorted(base.rglob("*.ass")):
        try:
            txt = ass.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        seen_any = seen_any or ass
        m = re.search(r"^Dialogue: \d+,(\d+):(\d+):([\d.]+),(\d+):(\d+):([\d.]+),Disclosure,,\d+,\d+,\d+,,(?:\{[^}]*\})?(.*)$", txt, re.M)
        if m:
            st = re.search(r"^Style: Disclosure,[^,]*,(\d+),.*,(\d+)$", txt, re.M)
            st2 = re.search(r"^Style: Disclosure,(.*)$", txt, re.M)
            fields = st2.group(1).split(",") if st2 else []
            sec = lambda h, mi, s_: int(h) * 3600 + int(mi) * 60 + float(s_)
            head_top = None
            for yml in base.rglob("clipper.effective.yaml"):
                hm = re.search(r"^headline:.*?^\s+position_y:\s*([\d.]+)", yml.read_text(encoding="utf-8", errors="replace"), re.M | re.S)
                if hm:
                    head_top = round(float(hm.group(1)) * 1920 - 20)           # the headline box starts about 20 px above its anchor (measured on a real export)
                    break
            return {"headline_top_px": head_top, "text": m.group(7).strip(), "start_s": sec(*m.group(1, 2, 3)), "end_s": sec(*m.group(4, 5, 6)),
                    "margin_v": int(fields[20]) if len(fields) > 20 and fields[20].isdigit() else None,
                    "font_size": int(float(fields[1])) if len(fields) > 1 else None, "file": str(ass)}
    if seen_any:
        return {"text": "", "start_s": 0.0, "end_s": 0.0, "margin_v": None, "file": str(seen_any)}
    return None


def caption_top_problem(caption: str, text: str | None) -> str | None:
    """None when the caption opens with the disclosure; otherwise what is wrong. The words must be at the very start (guide 4.3b, 6.2f: not at the end, not among hashtags)."""
    if not text:
        return "the disclosure wording is not chosen, so there is nothing to check the caption against"
    cap = (caption or "").lstrip()
    if not cap.lower().startswith(text.lower()):
        return f"the caption must start with “{text}”"
    return None


def plan(session, campaign_id: str, platform: str, *, version_path: str | Path | None = None, caption: str | None = None) -> dict:
    # version_path: where to look for the render's own subtitle record (the engine folder, else the folder of the video)
    """The disclosure plan for one platform: each requirement, who does it, and what blocks Ready to Post. Pure reading; nothing is changed anywhere."""
    f = R.fields_of(R.current(session, campaign_id))
    choice = current_choice(session, campaign_id)
    text = choice.get("text")
    plat = PLATFORMS.get(platform)
    blockers: list[str] = []
    allowed = (f.get("platforms") or {}).get("value")
    if allowed and platform not in allowed:
        blockers.append(f"The campaign's rules list {', '.join(allowed)}; {platform} is not one of them.")
    if not plat:
        blockers.append(f"The app has no disclosure instructions for {platform}.")
    if not text:
        blockers.append(choice.get("why", "The disclosure wording is not chosen."))
    secs = float(choice.get("overlay_seconds") or DEFAULT_OVERLAY_S)
    tags = (f.get("required_hashtags") or {}).get("value") or []
    comps = [
        {"id": "overlay", "label": "On-screen disclosure at the start", "requirement": "required", "who": "baked into the video by the app", "guide": "4.3(a), 5.1(b)",
         "text": choice.get("overlay_text"), "seconds": secs,
         "where": "Top safe area, left-aligned, below the platform's top bar, clear of the headline, captions, watermark and faces. Visible at least %g seconds." % secs,
         "status": "set" if text else "unknown"},
        {"id": "caption", "label": "Written disclosure at the top of the caption", "requirement": "required", "who": "you paste it; the app writes the caption", "guide": plat["guide"] if plat else "4.3(b)",
         "text": text, "where": (plat["caption"] if plat else "At or near the top, before the hashtags.") + (f" Then the campaign's hashtags ({' '.join(tags)})." if tags else ""),
         "status": "set" if text else "unknown"},
        {"id": "native", "label": (plat["native"] if plat else "The platform's paid-partnership setting"), "requirement": "required where the platform offers it", "who": "you, by hand in the platform app. The app never taps it.",
         "guide": plat["guide"] if plat else "5.7", "how": (plat["how"] if plat else []), "ui_note": UI_NOTE, "status": "owner_must_confirm",
         "note": "This setting does not replace the on-video or caption disclosure."},
        {"id": "spoken", "label": "Spoken disclosure in the first 10 seconds", "requirement": "conditional", "guide": "5.1(a)",
         "condition": "Needed if you appear on camera or add your own voiceover. A clip made only of the featured speaker's own words does not need it.", "who": "you", "status": "conditional"},
    ]
    if platform == "YouTube":
        comps.append({"id": "thumbnail", "label": "Disclosure in the thumbnail", "requirement": "conditional", "guide": "5.4(e)",
                      "condition": "Needed if your own image appears or the content is promotion-focused. The brief also bars repetitive or non-matching thumbnails when it says so.", "who": "you", "status": "conditional"})
    baked = baked_overlay(version_path) if version_path else None
    overlay_problems: list[str] = []
    overlay_layout: list[str] = []        # layout findings that need a look but do not by themselves stop posting
    if version_path:
        if baked is None:
            overlay_problems.append("The file's own subtitle record was not found, so the baked overlay cannot be read. Check the opening by eye before anything else.")
        elif not baked["text"]:
            overlay_problems.append("This file has no on-screen disclosure.")
        else:
            if text and baked["text"].strip().lower() != (choice.get("overlay_text") or "").strip().lower():
                overlay_problems.append(f"The file shows “{baked['text']}” but this campaign's chosen wording is “{choice.get('overlay_text')}”.")
            if baked["end_s"] - baked["start_s"] + 1e-6 < min(secs, MIN_OVERLAY_S):
                overlay_problems.append(f"The overlay is on screen {baked['end_s'] - baked['start_s']:.1f} s; the plan needs at least {min(secs, MIN_OVERLAY_S):g} s.")
            if baked["start_s"] > 0.5:
                overlay_problems.append("The overlay does not start at the beginning of the video.")
            if baked.get("margin_v") is not None and baked.get("font_size") and baked.get("headline_top_px"):
                bottom = round(baked["margin_v"] + 1.32 * baked["font_size"])               # box bottom, from the same real export: margin 236 / size 38 gave a box ending at 286 px
                if bottom > baked["headline_top_px"] - 4:
                    overlay_layout.append(f"The on-screen disclosure overlaps the headline box (estimated from the render's own layout numbers: the disclosure ends about {bottom} px from the top, the headline starts about {baked['headline_top_px']} px). Re-render with the safe layout.")
            if baked.get("margin_v") is not None and baked["margin_v"] < TOP_SAFE_MARGIN_PX:
                overlay_layout.append(f"The overlay starts {baked['margin_v']} px from the top edge, inside the area the platforms' top bars cover (about {TOP_SAFE_MARGIN_PX} px of 1920).")
    cap_problem = caption_top_problem(caption, text) if caption is not None else None
    return {"platform": platform, "wording": choice, "components": comps, "blockers": blockers, "overlay_in_file": baked, "overlay_problems": overlay_problems, "overlay_layout": overlay_layout, "caption_problem": cap_problem,
            "native_not_accepted": NOT_ACCEPTED, "source": GUIDE_NOTE, "guide_url": GUIDE_URL, "brief_states_disclosure": bool((f.get("disclosure_policy") or {}).get("state") == "public_listing"),
            "ready_to_plan": not blockers}


def apply_to_preset(preset_text: str, overlay_text: str, seconds: float) -> str:
    """The render preset's disclosure block rewritten for this campaign's chosen wording and duration. Pure text edit; the original preset file is never touched."""
    lines = preset_text.splitlines(keepends=True)
    out, in_sec, done_text, done_secs = [], False, False, False
    safe = overlay_text.replace("\\", "").replace('"', "'")
    for line in lines:
        if re.match(r"^\S", line) and not line.startswith("#"):
            in_sec = line.startswith("disclosure:")
        elif in_sec:
            eol = "\r\n" if line.endswith("\r\n") else "\n" if line.endswith("\n") else ""
            if re.match(r"^\s+text:", line):
                line, done_text = re.sub(r"text:.*$", f'text: "{safe}"', line.rstrip("\r\n")) + eol, True
            elif re.match(r"^\s+seconds:", line):
                line, done_secs = re.sub(r"seconds:.*$", f"seconds: {float(seconds):g}", line.rstrip("\r\n")) + eol, True
        out.append(line)
    if not (done_text and done_secs):
        raise ValueError("the preset has no disclosure.text / disclosure.seconds to set")
    return "".join(out)
