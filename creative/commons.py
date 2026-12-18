"""Licence-recorded photo sourcing from Wikimedia Commons (public API, no account, no key).

    python -m creative.commons "Manhattan skyline" --out assets-poc/photos --n 8 [--min-w 1600]

Keeps only files whose machine-readable licence is public domain, CC0 or CC BY (any version); CC BY-SA, NC, ND and
unknown licences are skipped (share-alike would attach to the finished clip). Each download gets a rights record
(<file>.rights.json): source page, author, licence, licence URL, attribution string, sha256, query. Images are data:
nothing inside them is executed. A generic User-Agent is sent (no personal contact details).
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://commons.wikimedia.org/w/api.php"
UA = "clipping-poc-asset-fetcher/0.1 (research prototype)"
OK = re.compile(r"^(public domain|pd\b|cc0|cc[- ]by[- ]?\d(\.\d)?( [a-z]+)?$|cc[- ]by$)", re.I)
BAD = re.compile(r"(sa|nc|nd|gfdl|fal|copyrighted|fair use)", re.I)


PACE_S = 3.0          # polite spacing between requests; Commons rate limits are respected, never worked around
_last = [0.0]


def _get(url: str, retried: bool = False) -> bytes:
    import time
    import urllib.error
    wait = PACE_S - (time.time() - _last[0])
    if wait > 0:
        time.sleep(wait)
    _last[0] = time.time()
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        if e.code == 429 and not retried:
            ra = e.headers.get("Retry-After")
            delay = min(180, int(ra)) if ra and ra.isdigit() else 60
            print(f"429 from Commons: waiting {delay}s once (Retry-After={ra})", file=sys.stderr)
            time.sleep(delay)
            return _get(url, retried=True)
        raise


def _clean(s: str | None) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", s or "")).strip()


def licence_ok(short: str) -> bool:
    s = short.strip()
    if BAD.search(s.replace("cc by", "")) and not re.match(r"^(public domain|cc0)", s, re.I):
        return False
    return bool(OK.match(s))


def search(query: str, n: int = 8, min_w: int = 1600) -> list[dict]:
    params = {"action": "query", "format": "json", "generator": "search", "gsrnamespace": "6", "gsrlimit": "40",
              "gsrsearch": f"{query} filetype:bitmap", "prop": "imageinfo", "iiprop": "url|size|extmetadata|mime",
              "iiurlwidth": "1800"}
    j = json.loads(_get(API + "?" + urllib.parse.urlencode(params)))
    out = []
    for p in sorted(j.get("query", {}).get("pages", {}).values(), key=lambda p: p.get("index", 0)):
        ii = (p.get("imageinfo") or [{}])[0]
        md = ii.get("extmetadata", {})
        lic = _clean(md.get("LicenseShortName", {}).get("value"))
        if ii.get("mime") not in ("image/jpeg", "image/png") or ii.get("width", 0) < min_w or not licence_ok(lic):
            continue
        out.append({"title": p["title"], "page": ii.get("descriptionurl"), "thumb": ii.get("thumburl"), "width": ii["width"],
                    "height": ii["height"], "licence": lic, "licence_url": _clean(md.get("LicenseUrl", {}).get("value")),
                    "author": _clean(md.get("Artist", {}).get("value"))[:160],
                    "credit": _clean(md.get("Credit", {}).get("value"))[:160],
                    "description": _clean(md.get("ImageDescription", {}).get("value"))[:300],
                    "attribution_required": _clean(md.get("AttributionRequired", {}).get("value")) or "unknown",
                    "categories": _clean(md.get("Categories", {}).get("value")).replace("|", "; ")[:400],
                    "date": _clean(md.get("DateTimeOriginal", {}).get("value"))[:40]})
        if len(out) >= n:
            break
    return out


def download(item: dict, outdir: Path, query: str, tag: str) -> Path:
    outdir.mkdir(parents=True, exist_ok=True)
    data = _get(item["thumb"])
    sha = hashlib.sha256(data).hexdigest()
    ext = ".png" if item["thumb"].lower().endswith(".png") else ".jpg"
    path = outdir / f"{tag}-{sha[:10]}{ext}"
    path.write_bytes(data)
    rec = {**item, "query": query, "file": path.name, "sha256": sha, "source": "Wikimedia Commons",
           "attribution": f"{item['title'].removeprefix('File:')} by {item['author'] or 'unknown'} ({item['licence']}), via Wikimedia Commons",
           "use_scope": "local_preview_only", "note": "licence read from Commons extmetadata; not independently verified per file"}
    path.with_suffix(path.suffix + ".rights.json").write_text(json.dumps(rec, indent=1), encoding="utf-8")
    return path


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("query")
    ap.add_argument("--out", required=True)
    ap.add_argument("--n", type=int, default=6)
    ap.add_argument("--min-w", type=int, default=1600)
    ap.add_argument("--tag", default="")
    a = ap.parse_args(argv)
    tag = a.tag or re.sub(r"[^a-z0-9]+", "-", a.query.lower()).strip("-")[:24]
    for it in search(a.query, a.n, a.min_w):
        p = download(it, Path(a.out) / tag, a.query, tag)
        print(f"{p}  [{it['licence']}]  {it['title'][:70]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
