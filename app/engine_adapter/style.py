"""Bounded headline / caption position and size nudges, applied to a copy of the render preset's text. Pure text logic: no YAML dependency, no engine."""
from __future__ import annotations
import re

STEP_Y = 0.015                 # share of the canvas height per step (positive = lower on screen)
STEP_HEADLINE_SIZE = 6         # pixels per step
STEP_CAPTION_SIZE = 8
TARGETS = {"headline_y": ("headline", "position_y", STEP_Y), "caption_y": ("captions", "position_y", STEP_Y),
           "headline_size": ("headline", "font_size", STEP_HEADLINE_SIZE), "caption_size": ("captions", "font_size", STEP_CAPTION_SIZE),
           "disclosure_y": ("disclosure", "position_y", STEP_Y), "disclosure_size": ("disclosure", "font_size", STEP_HEADLINE_SIZE)}


class StyleError(ValueError):
    pass


def apply_style(preset_text: str, style: dict) -> tuple[str, dict]:
    if not style:
        return preset_text, {}
    lines = preset_text.splitlines(keepends=True)
    applied = {}
    for name, steps in style.items():
        if name not in TARGETS:
            raise StyleError(f"unknown style target {name}")
        section, key, step = TARGETS[name]
        in_sec, hit = False, None
        for i, line in enumerate(lines):
            if re.match(r"^\S", line) and not line.startswith("#"):
                in_sec = line.startswith(section + ":")
                continue
            if in_sec:
                m = re.match(rf"^(\s+){key}:\s*([\d.]+)(.*)$", line.rstrip("\r\n"))
                if m:
                    hit = (i, m)
                    break
        if not hit:
            raise StyleError(f"the preset has no {section}.{key} to adjust")
        i, m = hit
        old = float(m.group(2))
        new = round(old + steps * step, 4) if key == "position_y" else int(round(old + steps * step))
        eol = "\r\n" if lines[i].endswith("\r\n") else "\n" if lines[i].endswith("\n") else ""
        lines[i] = f"{m.group(1)}{key}: {new}{m.group(3)}{eol}"
        applied[name] = {"from": old if key == "position_y" else int(old), "to": new}
    return "".join(lines), applied


def apply_disclosure(preset_text: str, overlay_text: str | None, seconds: float = 3.0) -> str:
    """The preset's disclosure block for this version: the chosen wording and duration, or switched off when no wording is chosen (the app never invents one). Pure text edit of a copy."""
    lines = preset_text.splitlines(keepends=True)
    in_sec, seen = False, set()
    for i, line in enumerate(lines):
        if re.match(r"^\S", line) and not line.startswith("#"):
            in_sec = line.startswith("disclosure:")
            continue
        if not in_sec:
            continue
        eol = "\r\n" if line.endswith("\r\n") else "\n" if line.endswith("\n") else ""
        body = line.rstrip("\r\n")
        if re.match(r"^\s+enabled:", body):
            lines[i] = re.sub(r"enabled:.*$", f"enabled: {'true' if overlay_text else 'false'}", body) + eol; seen.add("enabled")
        elif overlay_text and re.match(r"^\s+text:", body):
            safe = overlay_text.replace("\\", "").replace('"', "'")
            lines[i] = re.sub(r"text:.*$", f'text: "{safe}"', body) + eol; seen.add("text")
        elif overlay_text and re.match(r"^\s+seconds:", body):
            lines[i] = re.sub(r"seconds:.*$", f"seconds: {float(seconds):g}", body) + eol; seen.add("seconds")
    if "enabled" not in seen or (overlay_text and not {"text", "seconds"} <= seen):
        raise StyleError("the preset has no disclosure block to set")
    return "".join(lines)
