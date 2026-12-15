"""Version-specific verification of Story Edit edits against REAL rendered frames.

For one rendered version and the clean version it was made from, sample frames inside each edit's window and just outside it, and ask:
  * did the picture really change inside the window, by roughly as much as that kind of edit should change it?
  * did a small overlay (stat chip, location card) stay off the speaker's face?
  * is the picture unchanged just outside the window (nothing leaked into other moments)?
A measurement of pixels, not a judgement of taste. Nothing here is a listening test or a prediction of anything."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

from engine_adapter.profiles import CLIPSMITH_ROOT

PROBE = Path(__file__).resolve().parents[1] / "engine_adapter" / "frame_probe.py"
METHOD = "frame differences against the clean parent version (luma change > 24 of 255), OpenCV Haar face boxes on the parent's frames"

SMALL_OVERLAYS = {"stat_chip", "location_card"}
ZOOMS = {"emphasis_push_in", "gradual_push_in"}
FULL_PICTURE = {"source_cutaway", "wide_view", "fact_card_cutaway"}

OUTSIDE_MAX_MEAN_DIFF = 3.0          # re-encoding noise is far below this; a leaked edit is far above
SMALL_MIN_CHANGED = 0.002            # a compact chip is about 0.5-2 % of the frame
ZOOM_MIN_CHANGED = 0.03
FULL_MIN_CHANGED = 0.25
FACE_MAX_SHARE = 0.10                # at most 10 % of an overlay's changed pixels may fall inside a face box (re-encoding drift puts a few % there; a chip on a face puts most of its mass there)


def run_probe(parent: Path, child: Path, times: list[float], fork_python: Path | None = None) -> list[dict]:
    py = fork_python or CLIPSMITH_ROOT / ".venv" / "Scripts" / "python.exe"
    if not py.is_file():
        raise RuntimeError("the frame comparer (the renderer fork's Python with OpenCV) is not available")
    r = subprocess.run([str(py), str(PROBE), str(parent), str(child), *[f"{t:.3f}" for t in times]], capture_output=True, text=True, timeout=300)
    if r.returncode:
        raise RuntimeError("the frame comparer failed: " + r.stderr[-300:])
    return json.loads(r.stdout)


def _windows(edits: list[dict]) -> list[tuple[float, float]]:
    return [(float(e["start_s"]), float(e["end_s"])) for e in edits]


def _times(edit: dict, edits: list[dict], duration: float) -> tuple[list[float], list[float]]:
    s, e = float(edit["start_s"]), float(edit["end_s"])
    n = e - s
    inside = [round(s + max(0.25, n * f), 3) for f in (0.35, 0.65)] + [round(e - 0.15, 3)]
    inside = sorted({t for t in inside if s < t < e})
    wins = _windows(edits)
    outside = []
    for t in (s - 0.4, e + 0.4):
        if 0.05 <= t <= duration - 0.1 and not any(a - 0.1 <= t <= b + 0.1 for a, b in wins):
            outside.append(round(t, 3))
    return inside, outside


def verify_edits(parent_mp4: Path, child_mp4: Path, edits: list[dict], duration: float, probe=run_probe) -> dict:
    """{method, edits:[{edit_id, technique_id, verified, reason, ...measurements}], all_verified}. ``verified`` is True/False only when frames were read."""
    plan = [(ed, *_times(ed, edits, duration)) for ed in edits]
    wanted = sorted({t for _, i, o in plan for t in i + o})
    try:
        rows = {round(r["t"], 3): r for r in probe(Path(parent_mp4), Path(child_mp4), wanted)} if wanted else {}
    except RuntimeError as err:
        return {"method": METHOD, "edits": [{"edit_id": ed["edit_id"], "technique_id": ed["technique_id"], "verified": None, "reason": f"not checked: {err}"} for ed in edits], "all_verified": None}
    out = []
    for ed, inside, outside in plan:
        tid = ed["technique_id"]
        ins = [rows[t] for t in inside if t in rows and "error" not in rows[t]]
        outs = [rows[t] for t in outside if t in rows and "error" not in rows[t]]
        rec = {"edit_id": ed["edit_id"], "technique_id": tid, "start_s": ed["start_s"], "end_s": ed["end_s"], "inside_t": [r["t"] for r in ins], "outside_t": [r["t"] for r in outs],
               "changed_inside": [r["changed"] for r in ins], "mean_diff_outside": [r["mean_diff"] for r in outs]}
        if not ins:
            out.append({**rec, "verified": None, "reason": "no readable frames inside the edit window"})
            continue
        problems: list[str] = []
        ch = [r["changed"] for r in ins]
        if tid in SMALL_OVERLAYS:
            if sum(c >= SMALL_MIN_CHANGED for c in ch) < max(1, len(ch) - 1):
                problems.append("the overlay is not visible in the rendered frames")
            face_shares = [r["changed_in_face"] for r in ins if r.get("faces")]
            rec["face_frames"] = len(face_shares)
            rec["max_share_on_face"] = max(face_shares) if face_shares else None
            if face_shares and max(face_shares) > FACE_MAX_SHARE:
                problems.append(f"the overlay covers the speaker's face in {sum(s > FACE_MAX_SHARE for s in face_shares)} of {len(face_shares)} sampled frames")
        elif tid in ZOOMS:
            if max(ch) < ZOOM_MIN_CHANGED:
                problems.append("the picture barely changed, so the push-in is not visible")
        elif tid in FULL_PICTURE:
            if sorted(ch)[len(ch) // 2] < FULL_MIN_CHANGED:
                problems.append("the picture did not change as much as a cutaway should")
        else:
            problems.append(f"no verification rule for {tid}")
        leaked = [r for r in outs if r["mean_diff"] > OUTSIDE_MAX_MEAN_DIFF]
        if leaked:
            problems.append(f"the picture changed just outside the edit window (at {leaked[0]['t']} s)")
        out.append({**rec, "verified": not problems, "reason": "; ".join(problems) if problems else "the rendered frames show this edit inside its window and nothing changed just outside it"})
    return {"method": METHOD, "edits": out, "all_verified": all(e["verified"] is True for e in out) if out else None}


def annotate(edits: list[dict], verification: dict | None) -> list[dict]:
    """Copies of the stored edits with ``verified`` and ``verification_reason`` filled in from a verification record (stored data is never changed)."""
    by = {e["edit_id"]: e for e in (verification or {}).get("edits", [])}
    res = []
    for e in edits:
        v = by.get(e.get("edit_id"))
        res.append({**e, "verified": v["verified"], "verification_reason": v["reason"]} if v else dict(e))
    return res
