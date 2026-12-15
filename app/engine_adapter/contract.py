"""Versioned request/result contract (engine-adapter/1). Strict validation: unknown fields are errors, paths are checked, nothing is trusted."""
from __future__ import annotations
import re
from pathlib import Path
from . import CONTRACT
from . import story as ST
from .profiles import PROFILES, PROJECT_ROOT, PROTECTED_DIRS, get_profile, known

__all__ = ["ContractError", "validate_render_request", "validate_verify_request", "PROJECT_ROOT", "CONTRACT"]

ID_RX = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
RENDER_FIELDS = {"contract", "command", "request_id", "profile", "preset", "out_dir", "spec"}
SPEC_FIELDS = {"start_k", "end_k", "payoff_k", "headline", "emphasis", "headline_layout", "trim_start_s", "trim_end_s", "caption_fixes", "style", "story", "watermark", "disclosure"}
STYLE_BOUNDS = {"headline_y": (-3, 1), "caption_y": (-4, 1), "headline_size": (-3, 2), "caption_size": (-3, 2),
                "disclosure_y": (-4, 0), "disclosure_size": (0, 3)}
PLAIN = re.compile(r"[^\x00-\x1f\x7f<>]{1,40}")
VERIFY_FIELDS = {"contract", "command", "request_id", "profile", "mp4", "engine_dir", "out_file", "expected", "prefs"}


class ContractError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(f"{code}: {message}")
        self.code, self.message = code, message


def _inside(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def _common(req: dict, command: str, fields: set) -> None:
    if not isinstance(req, dict):
        raise ContractError("request", "the request must be a JSON object")
    extra = set(req) - fields
    if extra:
        raise ContractError("unknown_field", f"unexpected field(s): {sorted(extra)}")
    if req.get("contract") != CONTRACT:
        raise ContractError("contract_version", f"expected {CONTRACT}, got {req.get('contract')!r}")
    if req.get("command") != command:
        raise ContractError("command", f"expected {command}, got {req.get('command')!r}")
    if not isinstance(req.get("request_id"), str) or not ID_RX.match(req["request_id"]):
        raise ContractError("request_id", "request_id must be 1-64 letters, digits, '_' or '-'")
    if not known(req.get("profile")):
        raise ContractError("unknown_profile", f"unknown engine profile {req.get('profile')!r}")


def _safe_path(raw, storage_root: Path, what: str, must_not_exist: bool = False) -> Path:
    if not isinstance(raw, str) or not raw or "\x00" in raw:
        raise ContractError(f"{what}_path", f"{what} must be a non-empty path string")
    p = Path(raw)
    if not p.is_absolute() or ".." in p.parts:
        raise ContractError("out_dir_outside_storage", f"{what} must be an absolute path without '..'")
    rp = p.resolve()
    if not _inside(rp, storage_root):
        raise ContractError("out_dir_outside_storage", f"{what} is outside the application storage root")
    if any(_inside(rp, d) for d in PROTECTED_DIRS):
        raise ContractError("out_dir_protected", f"{what} is inside a protected production or code folder")
    if must_not_exist and rp.exists():
        raise ContractError("out_dir_exists", f"{what} already exists; a version folder is written once and never reused")
    return rp


def _watermark_block(w) -> dict:
    """{"treatment": "none"} (no compositing step at all) or {"treatment": "mark", platform, asset_sha256, file} naming an existing PNG whose hash matches."""
    if not isinstance(w, dict) or w.get("treatment") not in ("none", "mark"):
        raise ContractError("watermark", "watermark.treatment must be 'none' or 'mark'")
    if w["treatment"] == "none":
        if set(w) != {"treatment"}:
            raise ContractError("watermark", "a no-watermark render takes no other watermark field")
        return {"treatment": "none"}
    f = w.get("file")
    if not isinstance(f, str) or not Path(f).is_absolute() or ".." in Path(f).parts or not Path(f).is_file() or Path(f).suffix.lower() != ".png":
        raise ContractError("watermark_file", "watermark.file must be the absolute path of an existing PNG")
    import hashlib
    if not isinstance(w.get("platform"), str) or not PLAIN.fullmatch(w["platform"]):
        raise ContractError("watermark", "watermark.platform must be a platform name")
    sha = hashlib.sha256(Path(f).read_bytes()).hexdigest()
    if w.get("asset_sha256") and w["asset_sha256"] != sha:
        raise ContractError("watermark_hash", "the watermark file no longer matches the hash recorded for this version")
    return {"treatment": "mark", "platform": w["platform"], "asset_sha256": sha, "file": f}


def _disclosure_block(d) -> dict:
    """{"overlay_text": str, "overlay_seconds": n} or {"overlay_text": None} (no wording chosen: nothing is drawn)."""
    if not isinstance(d, dict) or set(d) - {"overlay_text", "overlay_seconds"} or "overlay_text" not in d:
        raise ContractError("disclosure", "disclosure takes overlay_text (or null) and overlay_seconds")
    t = d["overlay_text"]
    if t is None:
        return {"overlay_text": None}
    sec = d.get("overlay_seconds", 3.0)
    if not isinstance(t, str) or not PLAIN.fullmatch(t) or isinstance(sec, bool) or not isinstance(sec, (int, float)) or not (0.5 <= sec <= 10):
        raise ContractError("disclosure", "overlay_text must be 1-40 characters of plain text and overlay_seconds between 0.5 and 10")
    return {"overlay_text": t, "overlay_seconds": float(sec)}


def validate_render_request(req: dict, storage_root: Path) -> dict:
    _common(req, "render-version", RENDER_FIELDS)
    prof = get_profile(req["profile"])
    if req.get("preset") not in prof["presets"]:
        raise ContractError("unknown_preset", f"preset {req.get('preset')!r} is not one of {sorted(prof['presets'])}")
    spec = req.get("spec")
    if not isinstance(spec, dict):
        raise ContractError("spec_type", "spec must be an object")
    extra = set(spec) - SPEC_FIELDS
    if extra:
        raise ContractError("unknown_field", f"unexpected spec field(s): {sorted(extra)}")
    for f in ("start_k", "end_k"):
        if not isinstance(spec.get(f), int) or isinstance(spec.get(f), bool):
            raise ContractError("spec_type", f"spec.{f} must be an integer sentence index")
    if "payoff_k" in spec and spec["payoff_k"] is not None and (not isinstance(spec["payoff_k"], int) or isinstance(spec["payoff_k"], bool)):
        raise ContractError("spec_type", "spec.payoff_k must be an integer or null")
    if spec["start_k"] < 0 or spec["end_k"] < spec["start_k"]:
        raise ContractError("spec_range", f"sentence range {spec['start_k']}..{spec['end_k']} is invalid")
    h = spec.get("headline")
    if not isinstance(h, str) or not (1 <= len(h.strip()) <= 120) or re.search(r"[\x00-\x1f\x7f]", h):
        raise ContractError("headline", "headline must be 1-120 characters of plain text on one line")
    em = spec.get("emphasis", [])
    if not isinstance(em, list) or len(em) > 8 or any(not isinstance(x, str) or not (1 <= len(x) <= 40) or re.search(r"[\x00-\x1f\x7f]", x) for x in em):
        raise ContractError("emphasis", "emphasis must be at most 8 short plain-text phrases")
    if spec.get("headline_layout") is not None:
        raise ContractError("unsupported_spec_field", "headline_layout is not supported by this adapter version")
    out = dict(req)
    out["spec"] = {"start_k": spec["start_k"], "end_k": spec["end_k"], "payoff_k": spec.get("payoff_k"), "headline": h.strip(), "emphasis": list(em)}
    for f in ("trim_start_s", "trim_end_s"):
        if f in spec:
            v = spec[f]
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not (-30 <= v <= 300):
                raise ContractError("spec_type", f"spec.{f} must be a number of seconds between -30 and 300")
            out["spec"][f] = float(v)
    if "caption_fixes" in spec:
        cf = spec["caption_fixes"]
        if not isinstance(cf, list) or len(cf) > 8 or any(not isinstance(x, dict) or set(x) != {"from", "to"} or not all(isinstance(x[k], str) and PLAIN.fullmatch(x[k]) for k in ("from", "to")) for x in cf):
            raise ContractError("caption_fixes", "caption_fixes must be at most 8 {from, to} pairs of plain text (1-40 characters)")
        out["spec"]["caption_fixes"] = [{"from": x["from"], "to": x["to"]} for x in cf]
    if "style" in spec:
        st = spec["style"]
        if not isinstance(st, dict) or any(k not in STYLE_BOUNDS or isinstance(v, bool) or not isinstance(v, int) or not (STYLE_BOUNDS[k][0] <= v <= STYLE_BOUNDS[k][1]) for k, v in st.items()):
            raise ContractError("style", f"style keys must be among {sorted(STYLE_BOUNDS)} with whole-number steps inside the safe range")
        out["spec"]["style"] = dict(st)
    if spec.get("watermark") is not None:
        out["spec"]["watermark"] = _watermark_block(spec["watermark"])
    if spec.get("disclosure") is not None:
        out["spec"]["disclosure"] = _disclosure_block(spec["disclosure"])
    if spec.get("story") is not None:
        try:
            out["spec"]["story"] = ST.validate_story(spec["story"], Path(storage_root))
        except ST.StoryError as e:
            raise ContractError(e.code, e.message)
    out["out_dir"] = _safe_path(req.get("out_dir"), Path(storage_root), "out_dir", must_not_exist=True)
    return out


def validate_verify_request(req: dict, storage_root: Path) -> dict:
    _common(req, "verify-version", VERIFY_FIELDS)
    exp = req.get("expected")
    if not isinstance(exp, dict):
        raise ContractError("expected", "expected must be an object")
    for p in ("mp4", "engine_dir"):
        v = req.get(p)
        if not isinstance(v, str) or not Path(v).is_absolute() or ".." in Path(v).parts:
            raise ContractError(f"{p}_path", f"{p} must be an absolute path without '..'")
    out = dict(req)
    out["mp4"], out["engine_dir"] = Path(req["mp4"]), Path(req["engine_dir"])
    out["out_file"] = _safe_path(req.get("out_file"), Path(storage_root), "out_file")
    out.setdefault("prefs", {})
    return out
