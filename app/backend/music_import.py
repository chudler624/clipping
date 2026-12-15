"""Import a file the owner has already downloaded from Meta Sound Collection."""
import json
import math
from pathlib import Path
from contextlib import asynccontextmanager
import subprocess
from tempfile import TemporaryDirectory
from urllib.parse import unquote

from pydantic import BaseModel, Field, ValidationError
from starlette.concurrency import run_in_threadpool

from . import assets as A

MAX_BYTES = 32 * 1024 * 1024
FORMATS = {".mp3": "mp3", ".wav": "wav", ".flac": "flac", ".m4a": "mov", ".mp4": "mov", ".ogg": "ogg"}
TERMS = "https://www.facebook.com/sound/collection/terms"
COLLECTION = "https://www.facebook.com/sound/collection/"

class MusicFields(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
    title: str = Field(min_length=1, max_length=160)
    creator: str = Field(min_length=1, max_length=160)
    track_id: str = Field(pattern=r"^[0-9]{5,24}$")
    opted_in: bool
    instrumental: bool = False

@asynccontextmanager
async def stage_upload(request, root: Path):
    header = request.headers.get("x-clipops-track", "")
    if len(header) > 4000:
        raise A.AssetError("invalid", "Track details are too long.")
    try:
        meta = MusicFields.model_validate_json(unquote(header))
    except ValidationError:
        raise A.AssetError("invalid", "Enter a title, artist and the official Sound Collection track ID.") from None
    if not meta.opted_in or not meta.title.strip() or not meta.creator.strip():
        raise A.AssetError("invalid", "Confirm this is the official download and that you accepted Meta’s terms.")
    ext = Path(meta.filename).suffix.lower()
    if ext not in FORMATS:
        raise A.AssetError("bad_format", "Choose an MP3, WAV, FLAC, M4A, OGG or audio-only MP4 file.")
    with TemporaryDirectory(prefix="music-", dir=root) as tmp:
        staged = Path(tmp) / ("track" + ext)
        size = 0
        with staged.open("wb") as file:
            async for part in request.stream():
                size += len(part)
                if size > MAX_BYTES:
                    raise A.AssetError("too_large", "Choose an audio file smaller than 32 MiB.")
                file.write(part)
        if not size:
            raise A.AssetError("invalid_audio", "Choose a nonempty audio file.")
        duration = await run_in_threadpool(inspect_audio, staged, ext)
        yield meta, staged, duration

def inspect_audio(path, ext):
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-protocol_whitelist", "file",
                            "-f", FORMATS[ext], "-show_entries", "stream=codec_type:stream_disposition=attached_pic:format=duration",
                            "-of", "json", str(path)], capture_output=True, text=True, timeout=12, check=True)
        info = json.loads(r.stdout)
        streams = info.get("streams", [])
        duration = float(info["format"]["duration"])
        if (not math.isfinite(duration) or duration <= 0
            or sum(s.get("codec_type") == "audio" for s in streams) != 1
            or any(s.get("codec_type") != "audio" and not s.get("disposition", {}).get("attached_pic") for s in streams)):
            raise ValueError
        return round(duration, 3)
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        raise A.AssetError("invalid_audio", "This file did not verify as a supported audio recording.") from None

def register_track(session, settings, meta, staged, duration):
    source = "https://lookaside.facebook.com/sound/download/?audio_resource_id=" + meta.track_id
    return _register(session, settings, staged, duration, source, meta.track_id, "music",
                     meta.title, meta.creator, meta.instrumental, "Owner attested official download.")


def register_download(session, settings, staged, duration, source, kind, title, creator):
    url, track_id = source
    instrumental = kind == "sfx" or "(instrumental)" in title.lower()
    return _register(session, settings, staged, duration, url, track_id, kind,
                     title, creator, instrumental, "Windows browser marked this download as originating from Sound Collection.")


def _register(session, settings, staged, duration, official, track_id, kind, title, creator, instrumental, evidence):
    from uuid import uuid4
    # Meta gives its audio-only AAC container an .mp4 extension.
    # inspect_audio has already rejected files containing any real video stream;
    # the equivalent .m4a name keeps this in the audio library and preview route.
    suffix = ".m4a" if staged.suffix.lower() == ".mp4" else staged.suffix
    destination = settings.data_dir / "assets" / (uuid4().hex + suffix)
    staged.replace(destination)
    keep = False
    try:
        asset, created = A.register_asset(
            session, settings, type=kind, title=title, path=str(destination),
            creator=creator, origin=A.META_SOUND_ORIGIN, source_url=official, allow_platform_source=True,
            license_name="Meta Sound Collection", license_source=TERMS,
            license_evidence=evidence + " Meta terms permit use on Meta products only." + (f" Track ID: {track_id}." if track_id else ""),
            commercial_use="yes", sync_permission="yes", modification_permission="yes", attribution_required="no",
            has_lyrics="no" if instrumental else "unknown", platform_scope="Instagram, Facebook", verified_duration=duration,
            notes="Meta destinations only. Campaign permission is separate.", use_scope="publication",
        )
        if created:
            asset.duration_s = duration
            session.commit()
            keep = True
        elif asset.origin != A.META_SOUND_ORIGIN:
            raise A.AssetError("duplicate_scope_conflict", "These exact bytes already exist under different rights. This import has not changed that record.")
        return {"created": created, "asset": A.asset_dict(session, settings, asset, detail=True)}
    finally:
        if not keep:
            destination.unlink(missing_ok=True)
