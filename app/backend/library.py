"""Library: one record per clip over the same clip / version / approval data the Review queue uses (no copies).

Status is derived, never stored. Later statuses (ready to post ... paid) are overlaid by the publishing module when it exists."""
from __future__ import annotations
from sqlalchemy import select
from . import models as M, services as S

STATUSES = ("awaiting_review", "revision_in_progress", "revision_requested", "revised", "approved", "rejected", "deferred")
LABEL = {"awaiting_review": "Awaiting review", "revision_in_progress": "Revision rendering", "revision_requested": "Revision requested", "revised": "Revised, needs review",
         "approved": "Approved", "rejected": "Rejected", "deferred": "Deferred", "ready_to_post": "Ready to post", "posted": "Posted", "submitted": "Submitted",
         "accepted": "Accepted", "rejected_by_campaign": "Rejected by campaign", "paid": "Paid"}
OVERLAYS: list = []      # callables (session, clip) -> status | None, registered by the publishing module


def version_row(session, v: M.ClipVersion, current_id: str) -> dict:
    ap = S.approval_state(session, v.id)
    return {"id": v.id, "number": v.number, "kind": v.kind, "headline": v.headline, "duration_s": v.duration_s, "sha256": v.sha256, "created_at": v.created_at.isoformat(),
            "media_url": f"/media/versions/{v.id}", "approval": ap, "is_current": v.id == current_id}


def status_of(session, clip: M.Clip, base: dict) -> str:
    for ov in OVERLAYS:
        s = ov(session, clip)
        if s:
            return s
    return base["state"]


def library(session, status: str | None = None, q: str | None = None, campaign_id: str | None = None) -> dict:
    items = []
    camps = {c.id: c for c in session.execute(select(M.Campaign)).scalars()}
    for clip in session.execute(select(M.Clip).order_by(M.Clip.code)).scalars():
        rs = S.review_status(session, clip)
        cur = rs["current"]
        st = status_of(session, clip, rs)
        camp = camps.get(clip.campaign_id)
        versions = [version_row(session, v, cur.id) for v in sorted(clip.versions, key=lambda v: v.number)]
        owner_approved = any(a["approval"]["state"] == "approved" and not a["approval"]["is_test"] for a in versions)
        items.append({"id": clip.id, "code": clip.code, "role": clip.role, "status": st, "status_label": LABEL.get(st, st),
                      "campaign": {"id": camp.id, "name": camp.name, "url": camp.url} if camp else None,
                      "current": version_row(session, cur, cur.id), "versions": versions, "version_count": len(versions),
                      "approved_versions": S.approved_versions(session, clip.id), "owner_approved": owner_approved,
                      "summary": S.check_summary(S.latest_checks(session, cur.id))})
    counts = {"all": len(items)}
    for it in items:
        counts[it["status"]] = counts.get(it["status"], 0) + 1
    needle = (q or "").strip().lower()
    out = []
    for it in items:
        if status and it["status"] != status:
            continue
        if campaign_id and (not it["campaign"] or it["campaign"]["id"] != campaign_id):
            continue
        if needle and needle not in " ".join([it["code"], it["campaign"]["name"] if it["campaign"] else "", *[v["headline"] or "" for v in it["versions"]]]).lower():
            continue
        out.append(it)
    return {"items": out, "counts": counts, "statuses": [{"id": k, "label": LABEL[k]} for k in LABEL]}
