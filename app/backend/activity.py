"""What has happened in one campaign, from the records the app already keeps. Counts and sums only; nothing is estimated here and test records are kept apart from real ones."""
from __future__ import annotations
from collections import Counter
from sqlalchemy import select
from . import listing as LS, models as M, requirements as R, services as S


def campaign_activity(session, campaign_id: str) -> dict:
    clips = session.execute(select(M.Clip).where(M.Clip.campaign_id == campaign_id)).scalars().all()
    vids = [v for c in clips for v in session.execute(select(M.ClipVersion.id).where(M.ClipVersion.clip_id == c.id)).scalars()]
    approved = {"real": 0, "test": 0}
    for vid in vids:
        st = S.approval_state(session, vid)
        if st["state"] == "approved":
            approved["test" if st["is_test"] else "real"] += 1
    pk = session.execute(select(M.PostingPackage).where(M.PostingPackage.campaign_id == campaign_id)).scalars().all()
    pubs = [session.execute(select(M.Publication).where(M.Publication.package_id == p.id)).scalar_one_or_none() for p in pk]
    pubs = [p for p in pubs if p]
    is_test = {p.id: S.approval_state(session, p.version_id)["is_test"] for p in pubs}
    real = [p for p in pubs if not is_test[p.id] and p.state != "withdrawn"]
    tests = [p for p in pubs if is_test[p.id] and p.state != "withdrawn"]
    rv = R.current(session, campaign_id)
    summ = R.summary(session, campaign_id) if rv else None
    obs = session.execute(select(M.CampaignObservation).where(M.CampaignObservation.campaign_id == campaign_id)).scalars().all()
    return {
        "clips": len(clips), "versions": len(vids), "approved": approved,
        "packages": dict(Counter(p.status for p in pk)), "publications": dict(Counter(p.state for p in pubs)),
        "flagged_packages": sum(1 for p in pk if p.status == "ready" and p.needs_revalidation),
        "money": {"received_cents": sum(p.settled_cents or 0 for p in real), "approved_cents": sum(p.approved_cents or 0 for p in real if p.state == "accepted"),
                  "test_received_cents": sum(p.settled_cents or 0 for p in tests), "test_records": len(tests), "note": "Only money received counts as realized. Test records are kept apart and never counted."},
        "requirements": {"version": rv.number if rv else None, "unknown": summ["missing"] if summ else [], "has_brief": bool(summ and summ["has_brief"]), "updated_at": summ["created_at"] if summ else None},
        "observations": {"count": len(obs), "failed": sum(1 for o in obs if not o.ok)},
        "listing": LS.latest(session, campaign_id),
    }
