"""An opt-in observer for freshly downloaded, browser-marked Sound Collection audio.

No browser history, credentials, URLs fetched, or scans outside the Downloads folder.
"""
from __future__ import annotations

import json
import os
import re
import secrets
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from time import monotonic
from urllib.parse import parse_qs, urlsplit

from . import assets as A, music_import as MI

WINDOW_SECONDS = 15 * 60

def downloads_dir() -> Path:
    override = os.environ.get("CLIPOPS_DOWNLOADS_DIR")
    if override:
        return Path(override).resolve()
    if os.name == "nt":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as key:
                configured, _ = winreg.QueryValueEx(key, "{374DE290-123F-4565-9164-39C4925E467B}")
            return Path(os.path.expandvars(configured)).resolve()
        except OSError:
            pass
    return (Path.home() / "Downloads").resolve()

def from_zone(path: Path) -> tuple[str, str | None] | None:
    """Accept only the official download route, or Meta CDN with the exact catalog referrer."""
    try:
        with open(str(path) + ":Zone.Identifier", encoding="utf-8-sig", errors="replace") as file:
            tags = dict(line.strip().split("=", 1) for line in file.read(8192).splitlines() if "=" in line)
        # Edge can terminate the last Zone.Identifier value with a NUL.
        values = [tags.get(k, "").strip().rstrip(chr(0)).strip() for k in ("HostUrl", "ReferrerUrl")]
        if any(chr(0) in value for value in values):
            return None
        host, ref = (urlsplit(value) for value in values)
    except (OSError, ValueError):
        return None
    if host.scheme != "https" or host.username or host.password or host.netloc != host.hostname:
        return None
    if host.hostname == "lookaside.facebook.com" and host.path.rstrip("/") == "/sound/download":
        value = parse_qs(host.query).get("audio_resource_id", [])
        if len(value) == 1 and re.fullmatch(r"[0-9]{5,24}", value[0]):
            return f"https://lookaside.facebook.com/sound/download/?audio_resource_id={value[0]}", value[0]
    if (host.hostname and host.hostname.endswith(".fbcdn.net")
        and ref.scheme == "https" and ref.netloc in {"www.facebook.com", "facebook.com", "business.facebook.com"}
        and ref.path.rstrip("/") == "/sound/collection"):
        return MI.COLLECTION, None
    return None

def files(root):
    for path in root.iterdir():
        if path.suffix.lower() not in MI.FORMATS:
            continue
        try:
            if not path.is_symlink() and path.is_file() and path.resolve().parent == root:
                st = path.stat()
                yield path, (st.st_ctime_ns, st.st_mtime_ns, st.st_size)
        except OSError:
            continue

def tags(path):
    try:
        result = subprocess.run(["ffprobe", "-v", "error", "-protocol_whitelist", "file",
            "-f", MI.FORMATS[path.suffix.lower()], "-show_entries", "format_tags=title,artist",
            "-of", "json", str(path)], capture_output=True, text=True, timeout=8, check=True)
        return {k.lower(): value for k, value in json.loads(result.stdout).get("format", {}).get("tags", {}).items()}
    except (OSError, ValueError, subprocess.SubprocessError):
        return {}

def display_metadata(staged: Path, filename_title: str):
    meta = tags(staged)
    title = str(meta.get("title") or "").strip()
    # The audio from the catalog sometimes has only its numeric media ID as a tag.
    if not title or title.isdecimal():
        title = filename_title.strip() or "Sound Collection audio"
    return title[:160], str(meta.get("artist") or "").strip()[:160] or None


class DownloadWatch:
    def __init__(self):
        self.lock = Lock()
        self.state = None

    def start(self, kind):
        if kind not in {"music", "sfx"}:
            raise A.AssetError("invalid", "Choose music or sound effects.")
        root = downloads_dir()
        if not root.is_dir():
            raise A.AssetError("downloads_unavailable", "The default Downloads folder was not found. Use the file picker if your browser saves elsewhere.")
        with self.lock:
            token = secrets.token_urlsafe(18)
            self.state = {"token": token, "kind": kind, "root": root, "until": monotonic() + WINDOW_SECONDS,
                "seen": {path.name: stamp for path, stamp in files(root)}, "pending": {}, "last": 0.0}
        return {"token": token, "kind": kind, "seconds": WINDOW_SECONDS}

    def scan(self, session, settings, token):
        with self.lock:
            s = self.state
            now = monotonic()
            if not s or s["token"] != token or s["until"] <= now:
                return {"active": False, "added": [], "problem": ""}
            if now - s["last"] < 1.0:
                return {"active": True, "added": [], "problem": ""}
            s["last"] = now
            added = []
            problem = ""
            try:
                root = s["root"]
                candidates = sorted(files(root), key=lambda pair: pair[1][1], reverse=True)
            except OSError:
                return {"active": False, "added": [], "problem": "Downloads is no longer accessible."}
            for path, stamp in candidates:
                if s["seen"].get(path.name) == stamp or not 0 < stamp[2] <= MI.MAX_BYTES:
                    continue
                source = from_zone(path)
                if not source:
                    continue
                if s["pending"].get(path.name) != stamp:
                    s["pending"][path.name] = stamp
                    continue
                try:
                    data_root = settings.data_dir / "assets"
                    data_root.mkdir(parents=True, exist_ok=True)
                    with TemporaryDirectory(dir=data_root, prefix="meta-") as tmp:
                        staged = Path(tmp) / ("track" + path.suffix.lower())
                        with path.open("rb") as incoming:
                            payload = incoming.read(MI.MAX_BYTES + 1)
                        if len(payload) != stamp[2] or from_zone(path) != source:
                            continue
                        staged.write_bytes(payload)
                        duration = MI.inspect_audio(staged, staged.suffix)
                        name, creator = display_metadata(staged, path.stem)
                        asset = MI.register_download(session, settings, staged, duration, source, s["kind"], name, creator)
                        if asset["created"]:
                            added.append({"id": asset["asset"]["id"], "title": name, "type": s["kind"]})
                    s["seen"][path.name] = stamp
                    s["pending"].pop(path.name, None)
                except (A.AssetError, OSError) as exc:
                    problem = str(exc)
                    s["seen"][path.name] = stamp
                if len(added) >= 4:
                    break
            return {"active": True, "added": added, "problem": problem}
