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
