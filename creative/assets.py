"""B-roll candidate acquisition for a director's asset needs, with licence filtering, objective image metrics and a labelled
contact sheet per need, so the director (a multimodal model) LOOKS at candidates instead of trusting filenames or keywords.

Sources (no account, no key, rate limits respected): Wikimedia Commons (creative.commons) and Openverse (api.openverse.org,
anonymous). Only public domain / CC0 / CC BY are kept. Every download gets a .rights.json record.

    python -m creative.assets fetch NEEDS.json --out DIR        # NEEDS: {"needs":[{"need_id","subject","queries":[..],"level_target"}]}
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import urllib.parse
from pathlib import Path

import cv2
import numpy as np

from creative import commons as C

ROOT = Path(__file__).resolve().parent.parent
LEDGER = ROOT / "assets-poc" / "ledger.json"
OV_API = "https://api.openverse.org/v1/images/"


def openverse(query: str, n: int = 6, min_w: int = 1200) -> list[dict]:
    params = {"q": query, "license": "cc0,pdm,by", "page_size": "20", "mature": "false"}
    try:
        j = json.loads(C._get(OV_API + "?" + urllib.parse.urlencode(params)))
    except Exception as e:                        # a source failing is recorded by the caller, never fatal
        return [{"error": f"openverse: {e}"}]
    out = []
    for r in j.get("results", []):
        lic = (r.get("license") or "").lower()
        if lic not in ("cc0", "pdm", "by") or (r.get("width") or 0) < min_w or (r.get("filetype") or "jpg") not in ("jpg", "jpeg", "png"):
            continue
        short = {"cc0": "CC0", "pdm": "Public domain", "by": f"CC BY {r.get('license_version') or ''}".strip()}[lic]
        out.append({"title": r.get("title") or "", "page": r.get("foreign_landing_url"), "thumb": r.get("url"), "width": r.get("width"),
                    "height": r.get("height"), "licence": short, "licence_url": r.get("license_url"), "author": (r.get("creator") or "")[:160],
                    "credit": r.get("attribution") or "", "description": "", "tags": "; ".join(t.get("name", "") for t in (r.get("tags") or [])[:25]),
                    "source_site": r.get("source") or r.get("provider"), "attribution_required": "yes" if lic == "by" else "no"})
        if len(out) >= n:
            break
    return out


def download_any(item: dict, outdir: Path, query: str, tag: str, source: str) -> Path | None:
    outdir.mkdir(parents=True, exist_ok=True)
    for rj in outdir.glob("*.rights.json"):            # cache: never fetch the same remote file twice
        try:
            if json.loads(rj.read_text(encoding="utf-8")).get("thumb") == item["thumb"]:
                return rj.with_name(rj.name.removesuffix(".rights.json"))
        except (json.JSONDecodeError, OSError):
            pass
    try:
        data = C._get(item["thumb"])
    except Exception:
        return None
    if len(data) < 20000:
        return None
    sha = hashlib.sha256(data).hexdigest()
    path = outdir / f"{tag}-{sha[:10]}.jpg"
    arr = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if arr is None:
        return None
    h, w = arr.shape[:2]
    if max(h, w) > 2000:                           # keep files reasonable; Openverse may return originals
        s = 2000 / max(h, w)
        arr = cv2.resize(arr, (int(w * s), int(h * s)), interpolation=cv2.INTER_AREA)
    cv2.imwrite(str(path), arr, [cv2.IMWRITE_JPEG_QUALITY, 92])
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    rec = {**item, "query": query, "file": path.name, "sha256": sha, "source": source,
           "attribution": f"{item.get('title') or 'image'} by {item.get('author') or 'unknown'} ({item['licence']}), via {source}",
           "use_scope": "local_preview_only", "note": f"licence read from {source} metadata; not independently verified per file"}
    path.with_suffix(path.suffix + ".rights.json").write_text(json.dumps(rec, indent=1), encoding="utf-8")
    return path


def metrics(path: Path) -> dict:
    from creative.build import phash
    im = cv2.imread(str(path))
    h, w = im.shape[:2]
    g = cv2.cvtColor(cv2.resize(im, (512, int(512 * h / w))), cv2.COLOR_BGR2GRAY)
    return {"w": w, "h": h, "aspect": round(w / h, 2), "orientation": "portrait" if h > w * 1.05 else ("landscape" if w > h * 1.05 else "square"),
            "sharpness": round(float(cv2.Laplacian(g, cv2.CV_64F).var()), 1), "brightness": round(float(g.mean()), 1), "phash": phash(path)}


LIBRARY_DIRS = [ROOT / "assets-poc" / "photos"]
_STOPQ = {"the", "a", "an", "of", "in", "on", "at", "and", "or", "for", "to", "with", "new", "city", "photo", "image", "logo"}


def library_search(queries: list[str], n: int = 4, exclude: set | None = None) -> list[tuple[Path, dict, float]]:
    """Search the local, rights-recorded asset library (previously acquired files) by token overlap with each record's title,
    description, categories, tags and date. Reuse beats re-downloading; the director still judges every candidate visually."""
    toks = {t for q in queries for t in re.findall(r"[a-z0-9]+", q.lower()) if t not in _STOPQ and len(t) > 1}
    if not toks:
        return []
    scored = []
    for d in LIBRARY_DIRS:
        for rj in d.rglob("*.rights.json"):
            try:
                rec = json.loads(rj.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                continue
            hay = " ".join(str(rec.get(k, "")) for k in ("title", "description", "categories", "tags", "date")).lower()
            words = set(re.findall(r"[a-z0-9]+", hay))
            hit = toks & words
            if len(hit) >= max(1, min(2, len(toks) // 2)):
                p = rj.with_name(rj.name.removesuffix(".rights.json"))
                if p.exists() and rec.get("sha256") not in (exclude or set()):
                    scored.append((p, rec, len(hit) / len(toks)))
    scored.sort(key=lambda x: -x[2])
    return scored[:n]


def ledger() -> list[dict]:
    return json.loads(LEDGER.read_text(encoding="utf-8")) if LEDGER.exists() else []


def ledger_add(entries: list[dict]) -> None:
    led = ledger()
    have = {(e["sha256"], e["clip"]) for e in led}
    led += [e for e in entries if (e["sha256"], e["clip"]) not in have]
    LEDGER.parent.mkdir(parents=True, exist_ok=True)
    LEDGER.write_text(json.dumps(led, indent=1), encoding="utf-8")


def sheet(cands: list[dict], out: Path, cols: int = 4, tw: int = 360) -> None:
    tiles = []
    for c in cands:
        im = cv2.imread(c["path"])
        h, w = im.shape[:2]
        s = tw / w
        im = cv2.resize(im, (tw, int(h * s)))
        th = 300
        tile = np.full((th + 74, tw, 3), 18, np.uint8)
        if im.shape[0] > th:
            y0 = (im.shape[0] - th) // 2
            tile[:th] = im[y0:y0 + th]
        else:
            tile[(th - im.shape[0]) // 2:(th - im.shape[0]) // 2 + im.shape[0]] = im
        cv2.rectangle(tile, (0, 0), (70, 30), (0, 0, 0), -1)
        cv2.putText(tile, c["cand_id"], (6, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)
        txt = re.sub(r"[^\x20-\x7e]", "?", (c["title"] or "").removeprefix("File:"))[:44]
        cv2.putText(tile, txt, (6, th + 22), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (230, 230, 230), 1)
        flags = f"{c['metrics']['w']}x{c['metrics']['h']} {c['licence'][:12]}" + (" DUP-RECENT" if c.get("recently_used_similar") else "")
        cv2.putText(tile, flags, (6, th + 46), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (120, 220, 255), 1)
        tiles.append(tile)
    if not tiles:
        return
    while len(tiles) % cols:
        tiles.append(np.zeros_like(tiles[0]))
    cv2.imwrite(str(out), np.vstack([np.hstack(tiles[i:i + cols]) for i in range(0, len(tiles), cols)]))


def fetch_needs(needs: list[dict], outdir: Path, clip: str, per_query: int = 4) -> list[dict]:
    from creative.build import hamming
    led = [e for e in ledger() if e["clip"] != clip]
    out = []
    for nd in needs:
        nid = re.sub(r"[^a-z0-9_-]+", "-", nd["need_id"].lower())
        ndir = outdir / nid
        cands, seen, log = [], set(), []
        for p, rec, score in library_search(nd.get("queries", [])[:3]):
            if rec["sha256"] in seen:
                continue
            seen.add(rec["sha256"])
            m = metrics(p)
            near = [e for e in led if hamming(m["phash"], e["phash"]) <= 12]
            cands.append({"cand_id": f"{nid[:6]}{len(cands) + 1}", "path": str(p.resolve().relative_to(ROOT)).replace("\\", "/"), "title": rec.get("title", ""),
                          "description": rec.get("description", ""), "categories": rec.get("categories", ""), "tags": rec.get("tags", ""),
                          "date": rec.get("date", ""), "licence": rec["licence"], "source": f"local library (originally {rec.get('source', '?')})",
                          "query": rec.get("query", ""), "metrics": m, "recently_used_similar": [e["clip"] for e in near], "library_match": round(score, 2)})
        for qi, q in enumerate(nd.get("queries", [])[:3]):
            sources = []
            try:
                sources.append(("Wikimedia Commons", C.search(q, per_query, 1200)))
            except Exception as e:                       # rate limit or outage: record, skip, never hammer the source
                log.append(f"commons: {e}")
            if qi == 0:                                  # Openverse: one query per need (its anonymous quota is small)
                sources.append(("Openverse", openverse(q, per_query)))
            for src, items in sources:
                for it in items:
                    if "error" in it:
                        log.append(it["error"])
                        continue
                    p = download_any(it, ndir, q, nid, src)
                    if p is None:
                        continue
                    rec = json.loads(p.with_suffix(p.suffix + ".rights.json").read_text(encoding="utf-8"))
                    if rec["sha256"] in seen:
                        continue
                    seen.add(rec["sha256"])
                    m = metrics(p)
                    near = [e for e in led if hamming(m["phash"], e["phash"]) <= 12]
                    cands.append({"cand_id": f"{nid[:6]}{len(cands) + 1}", "path": str(p.resolve().relative_to(ROOT)).replace("\\", "/"), "title": rec.get("title", ""),
                                  "description": rec.get("description", ""), "categories": rec.get("categories", ""), "tags": rec.get("tags", ""),
                                  "date": rec.get("date", ""), "licence": rec["licence"], "source": src, "query": q, "metrics": m,
                                  "recently_used_similar": [e["clip"] for e in near]})
        # drop near-duplicates among candidates (keep the sharper)
        kept = []
        for c in sorted(cands, key=lambda c: -c["metrics"]["sharpness"]):
            if all(hamming(c["metrics"]["phash"], k["metrics"]["phash"]) > 10 for k in kept):
                kept.append(c)
        kept = sorted(kept, key=lambda c: c["cand_id"])[:12]
        if kept:
            sheet(kept, outdir / f"{nid}.sheet.jpg")
        out.append({"need_id": nd["need_id"], "subject": nd.get("subject"), "level_target": nd.get("level_target"),
                    "sheet": str((outdir / f"{nid}.sheet.jpg").resolve().relative_to(ROOT)).replace("\\", "/") if kept else None,
                    "candidates": kept, "source_errors": log})
    return out


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fetch")
    f.add_argument("needs")
    f.add_argument("--out", required=True)
    f.add_argument("--clip", default="adhoc")
    a = ap.parse_args(argv)
    needs = json.loads(Path(a.needs).read_text(encoding="utf-8"))["needs"]
    r = fetch_needs(needs, Path(a.out), a.clip)
    print(json.dumps([{k: v for k, v in x.items() if k != "candidates"} | {"n": len(x["candidates"])} for x in r], indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
