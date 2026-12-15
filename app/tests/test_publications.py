"""Manual publication lifecycle, submission countdown, payout ledger, CSV export."""
import csv, io
from datetime import datetime, timedelta, timezone
import pytest
from backend import models, packages as P, publications as PB, requirements as R, services as S
from conftest import good_checks

POST = "https://www.instagram.com/reel/ABC123/"


@pytest.fixture
def pkg(session, seeded, settings):
    session.get(models.Campaign, "cmp_1").key = "serhant-insidedeal"; session.commit()
    R.seed_reference(session, "cmp_1")
    S.record_checks(session, "ver_v1", good_checks(), sha256=seeded["v1"].sha256)
    S.decide(session, settings, "ver_v1", "approve", is_test=False); session.commit()
    p = P.create_package(session, settings, version_id="ver_v1", platform="Instagram", handle="@mypage")
    pub = PB.open_for_package(session, p.id); session.commit()
    for c in [*P.MANUAL, *P.DISCLOSURE_MANUAL[:2]]:
        P.confirm_manual(session, p.id, c)
    session.commit()
    return pub


def utc(**kw): return datetime.now(timezone.utc) + timedelta(**kw)


def test_new_publication_is_ready_with_a_created_event(session, pkg):
    assert pkg.state == "ready" and [e.kind for e in PB.events(session, pkg.id)] == ["created"]
    assert PB.open_for_package(session, pkg.package_id).id == pkg.id                # idempotent: one publication per package


def test_cannot_mark_posted_until_manual_checks_are_confirmed(session, seeded, settings):
    session.get(models.Campaign, "cmp_1").key = "serhant-insidedeal"; session.commit(); R.seed_reference(session, "cmp_1")
    S.record_checks(session, "ver_v1", good_checks(), sha256=seeded["v1"].sha256); S.decide(session, settings, "ver_v1", "approve"); session.commit()
    p = P.create_package(session, settings, version_id="ver_v1", platform="Instagram", handle="@mypage"); pub = PB.open_for_package(session, p.id); session.commit()
    with pytest.raises(PB.PublicationError) as e:
        PB.mark_posted(session, pub.id, post_url=POST)
    assert e.value.code == "manual_checks_pending"


def test_posted_requires_a_matching_platform_link_and_a_timezone_aware_time(session, pkg):
    for bad in ("not a url", "http://www.instagram.com/reel/x", "https://www.tiktok.com/@a/video/1", "javascript:alert(1)"):
        with pytest.raises(PB.PublicationError): PB.mark_posted(session, pkg.id, post_url=bad)
    with pytest.raises(PB.PublicationError) as e:
        PB.mark_posted(session, pkg.id, post_url=POST, posted_at="2026-12-14T10:00:00")               # naive time
    assert e.value.code == "bad_time"
    PB.mark_posted(session, pkg.id, post_url=POST, posted_at=utc(minutes=-5).isoformat()); session.commit()
    assert session.get(models.Publication, pkg.id).state == "posted"


def test_handoff_refuses_when_the_file_changed(session, pkg, seeded):
    from pathlib import Path
    Path(seeded["v1"].mp4_path).write_bytes(b"changed")
    with pytest.raises(PB.PublicationError) as e:
        PB.mark_posted(session, pkg.id, post_url=POST)
    assert e.value.code == "file_changed"


def test_no_submission_window_means_confirmation_needed_never_a_made_up_deadline(session, pkg):
    PB.mark_posted(session, pkg.id, post_url=POST); session.commit()
    c = PB.countdown(session.get(models.Publication, pkg.id))
    assert c["state"] == "confirmation_needed" and c["deadline_at"] is None and "brief" in c["message"].lower()


def test_a_confirmed_window_gives_a_persistent_utc_deadline_and_a_running_countdown(session, pkg):
    R.add_version(session, "cmp_1", {"submission_window_minutes": {"value": 30, "state": "owner_confirmed", "source": "brief"}}, actor="owner"); session.commit()
    with pytest.raises(PB.PublicationError) as e:                                   # the package predates the new requirement, so it must be revalidated first
        PB.mark_posted(session, pkg.id, post_url=POST)
    assert e.value.code == "not_ready"
    P.revalidate(session, pkg.package_id); session.commit()
    PB.mark_posted(session, pkg.id, post_url=POST, posted_at=utc(minutes=-10).isoformat()); session.commit()
    pub = session.get(models.Publication, pkg.id)
    c = PB.countdown(pub)
    assert c["state"] == "running" and 19 * 60 <= c["seconds_remaining"] <= 20 * 60 + 2 and c["deadline_at"].endswith("Z")
    late = PB.countdown(pub, now=utc(minutes=40))
    assert late["state"] == "overdue" and late["seconds_remaining"] < 0


def test_lifecycle_posted_submitted_accepted_paid_with_ordering_enforced(session, pkg):
    with pytest.raises(PB.PublicationError): PB.mark_submitted(session, pkg.id)                    # cannot submit before posting
    PB.mark_posted(session, pkg.id, post_url=POST); PB.mark_submitted(session, pkg.id); session.commit()
    with pytest.raises(PB.PublicationError): PB.mark_paid(session, pkg.id, settled_cents=500)      # cannot be paid before acceptance
    with pytest.raises(PB.PublicationError): PB.decide(session, pkg.id, "rejected", reason="")      # a rejection needs its reason
    PB.decide(session, pkg.id, "accepted"); PB.mark_paid(session, pkg.id, settled_cents=1234); session.commit()
    pub = session.get(models.Publication, pkg.id)
    assert pub.state == "paid" and pub.settled_cents == 1234
    assert [e.kind for e in PB.events(session, pkg.id)] == ["created", "posted", "submitted", "accepted", "paid"]


def test_rejection_keeps_its_reason(session, pkg):
    PB.mark_posted(session, pkg.id, post_url=POST); PB.mark_submitted(session, pkg.id); PB.decide(session, pkg.id, "rejected", reason="Watermark too small"); session.commit()
    pub = session.get(models.Publication, pkg.id)
    assert pub.state == "rejected" and pub.rejection_reason == "Watermark too small"


def test_metrics_keep_null_distinct_from_zero_and_reject_impossible_values(session, pkg):
    PB.mark_posted(session, pkg.id, post_url=POST); session.commit()
    pub = session.get(models.Publication, pkg.id)
    assert pub.public_views is None and pub.eligible_views is None and pub.settled_cents is None
    PB.record_metrics(session, pkg.id, public_views=0, eligible_views=0); session.commit()
    assert pub.public_views == 0 and pub.eligible_views == 0 and pub.estimated_cents is None
    with pytest.raises(PB.PublicationError): PB.record_metrics(session, pkg.id, public_views=-1)
    with pytest.raises(PB.PublicationError): PB.record_metrics(session, pkg.id, public_views=100, eligible_views=200)


def test_corrections_are_audited_with_old_new_and_a_reason(session, pkg):
    PB.mark_posted(session, pkg.id, post_url=POST); session.commit()
    with pytest.raises(PB.PublicationError): PB.correct(session, pkg.id, "post_url", "https://www.instagram.com/reel/NEW/", reason="")
    PB.correct(session, pkg.id, "post_url", "https://www.instagram.com/reel/NEW/", reason="typo in the link"); session.commit()
    ev = PB.events(session, pkg.id)[-1]
    assert ev.kind == "correction" and '"old"' in ev.data_json and "typo" in ev.note and session.get(models.Publication, pkg.id).post_url.endswith("NEW/")
    with pytest.raises(PB.PublicationError): PB.correct(session, pkg.id, "version_id", "ver_x", reason="no")       # identity fields are not correctable


def test_money_separates_views_and_amounts_and_revenue_is_not_profit(session, pkg, settings):
    PB.mark_posted(session, pkg.id, post_url=POST); PB.mark_submitted(session, pkg.id)
    PB.record_metrics(session, pkg.id, public_views=5000, eligible_views=3000, estimated_cents=375, approved_cents=300)
    PB.decide(session, pkg.id, "accepted"); PB.mark_paid(session, pkg.id, settled_cents=300); session.commit()
    m = PB.money(session)
    assert m["totals"]["public_views"] == 5000 and m["totals"]["eligible_views"] == 3000 and m["totals"]["estimated_cents"] == 375 and m["totals"]["approved_cents"] == 300 and m["totals"]["settled_cents"] == 300
    assert m["realized_revenue_cents"] == 300 and m["profit_cents"] == 300 and m["active_minutes"] is None and m["profit_per_active_hour_cents"] is None   # hours unknown: no invented rate
    PB.add_cost(session, "cmp_1", "tools", 100, note="subscription"); PB.add_work(session, "cmp_1", "review", 30.0); session.commit()
    m = PB.money(session)
    assert m["costs_cents"] == 100 and m["profit_cents"] == 200 and m["active_minutes"] == 30.0 and m["profit_per_active_hour_cents"] == 400


def test_nothing_is_realized_until_money_is_received(session, pkg):
    PB.mark_posted(session, pkg.id, post_url=POST); PB.mark_submitted(session, pkg.id); PB.record_metrics(session, pkg.id, estimated_cents=900, approved_cents=900); session.commit()
    m = PB.money(session)
    assert m["realized_revenue_cents"] == 0 and m["totals"]["estimated_cents"] == 900 and m["totals"]["settled_cents"] is None and m["profit_cents"] == 0


def test_csv_export_neutralises_spreadsheet_formulas(session, pkg):
    PB.mark_posted(session, pkg.id, post_url=POST); session.commit()
    PB.correct(session, pkg.id, "rejection_reason", '=HYPERLINK("http://evil","x")', reason="test"); session.commit()
    rows = list(csv.reader(io.StringIO(PB.export_csv(session))))
    assert rows[0][0] == "publication_id"
    cell = rows[1][rows[0].index("rejection_reason")]
    assert cell.startswith("'=") and not cell.startswith("=")
    for r in rows[1:]:
        assert all(not c.startswith(("=", "+", "-", "@")) for c in r)
