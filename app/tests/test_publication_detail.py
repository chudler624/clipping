"""Publication lifecycle detail, submission timing, payout estimates, hands-on minutes, the ledger and the CSV (Content Operations milestone).
Every record here lives in an isolated test database; nothing is posted or submitted anywhere."""
import csv, io
from datetime import datetime, timedelta, timezone
import pytest
from backend import models, packages as P, publications as PB, requirements as R, services as S
from conftest import good_checks

POST = "https://www.instagram.com/reel/ABC123/"
WINDOW_SRC = "Content Rewards submission policy (owner confirmed it applies to this campaign)"


def utc(**kw): return datetime.now(timezone.utc) + timedelta(**kw)


def build(session, seeded, settings, window=None, extra=None, test_approval=False):
    session.get(models.Campaign, "cmp_1").key = "serhant-insidedeal"; session.commit()
    R.seed_reference(session, "cmp_1")
    ch = dict(extra or {})
    if window is not None:
        ch["submission_window_minutes"] = {"value": window, "state": "owner_confirmed", "source": WINDOW_SRC}
    if ch:
        R.add_version(session, "cmp_1", ch, actor="owner"); session.commit()
    S.record_checks(session, "ver_v1", good_checks(), sha256=seeded["v1"].sha256)
    S.decide(session, settings, "ver_v1", "approve", is_test=test_approval); session.commit()
    p = P.create_package(session, settings, version_id="ver_v1", platform="Instagram", handle="@mypage")
    pub = PB.open_for_package(session, p.id); session.commit()
    for c in [*P.MANUAL, *P.DISCLOSURE_MANUAL[:2]]:
        P.confirm_manual(session, p.id, c)
    session.commit()
    return pub


@pytest.fixture
def pub(session, seeded, settings): return build(session, seeded, settings)
@pytest.fixture
def pub30(session, seeded, settings): return build(session, seeded, settings, window=30)


def posted(session, pub, **kw):
    kw.setdefault("post_url", POST)
    PB.mark_posted(session, pub.id, **kw); session.commit()
    return session.get(models.Publication, pub.id)


# ---------------------------------------------------------------------------------------------------------------- posting
def test_posting_keeps_the_final_caption_which_defaults_to_the_suggestion(session, pub):
    p = posted(session, pub, note="posted from the phone")
    assert p.final_caption == session.get(models.PostingPackage, pub.package_id).caption and p.notes == "posted from the phone"


def test_an_edited_final_caption_is_what_is_kept_and_the_suggestion_is_unchanged(session, pub):
    p = posted(session, pub, final_caption="#ad my own words #TheInsideDeal #SamSchneider")
    assert p.final_caption.startswith("#ad my own words")
    assert session.get(models.PostingPackage, pub.package_id).caption != p.final_caption


def test_a_posting_time_in_the_future_is_refused(session, pub):
    with pytest.raises(PB.PublicationError) as e:
        PB.mark_posted(session, pub.id, post_url=POST, posted_at=utc(hours=2).isoformat())
    assert e.value.code == "bad_time"


def test_the_posting_time_is_what_the_owner_entered_not_the_click_time(session, pub):
    when = utc(hours=-3)
    p = posted(session, pub, posted_at=when.isoformat())
    assert abs((p.posted_at.replace(tzinfo=timezone.utc) - when).total_seconds()) < 1


def test_the_deadline_starts_at_the_posting_time_not_at_package_creation(session, pub30):
    pkg_created = session.get(models.PostingPackage, pub30.package_id).created_at
    when = utc(hours=-2)
    p = posted(session, pub30, posted_at=when.isoformat())
    assert p.deadline_at - p.posted_at == timedelta(minutes=30)
    assert abs((p.deadline_at.replace(tzinfo=timezone.utc) - (when + timedelta(minutes=30))).total_seconds()) < 1
    assert p.deadline_at != pkg_created + timedelta(minutes=30)


def test_window_provenance_is_stored_with_the_posting(session, pub30):
    p = posted(session, pub30, posted_at=utc(minutes=-1).isoformat())
    assert p.window_minutes == 30 and p.window_source == WINDOW_SRC and p.window_requirement_version_id == R.current(session, "cmp_1").id


@pytest.mark.parametrize("minutes", [10, 45, 120, 1440])
def test_other_confirmed_windows_work(session, seeded, settings, minutes):
    pb = build(session, seeded, settings, window=minutes)
    p = posted(session, pb, posted_at=utc(minutes=-2).isoformat())
    assert p.deadline_at - p.posted_at == timedelta(minutes=minutes)


def test_an_unconfirmed_or_unknown_window_never_creates_a_deadline(session, seeded, settings):
    pb = build(session, seeded, settings, extra={"submission_window_minutes": {"value": 30, "state": "extracted", "source": "read from pasted text"}})
    p = posted(session, pb)
    assert p.deadline_at is None and p.window_minutes is None
    c = PB.countdown(p)
    assert c["state"] == "confirmation_needed" and c["deadline_at"] is None and "confirm" in c["message"].lower()


def test_countdown_states_and_messages(session, pub30):
    p = posted(session, pub30, posted_at=utc(minutes=-6).isoformat())          # 24 minutes left
    c = PB.countdown(p)
    assert c["state"] == "running" and "24 minutes" in c["message"]
    soon = PB.countdown(p, now=utc(minutes=17))                                  # 7 minutes left
    assert soon["state"] == "due_soon" and "7 minutes" in soon["message"]
    late = PB.countdown(p, now=utc(minutes=40))
    assert late["state"] == "overdue" and late["seconds_remaining"] < 0 and "overdue" in late["message"].lower()


def test_countdown_does_not_run_before_posting(session, pub30):
    c = PB.countdown(session.get(models.Publication, pub30.id))
    assert c["state"] == "not_started" and c["deadline_at"] is None


def test_the_deadline_is_read_from_the_stored_time_so_it_survives_a_restart(session, factory, pub30):
    p = posted(session, pub30, posted_at=utc(minutes=-5).isoformat())
    before = PB.countdown(p)["deadline_at"]
    s2 = factory()                                                                # a new session = a restarted app reading the same database
    assert PB.countdown(s2.get(models.Publication, pub30.id))["deadline_at"] == before; s2.close()


def test_the_deadline_is_timezone_aware_in_the_output(session, pub30):
    p = posted(session, pub30, posted_at="2026-12-14T10:00:00-05:00")
    assert p.posted_at == datetime(2026, 12, 14, 15, 0, 0) and PB.iso_z(p.deadline_at) == "2026-12-14T15:30:00Z"


def test_correcting_the_posting_time_recalculates_the_deadline_and_keeps_the_old_value(session, pub30):
    posted(session, pub30, posted_at=utc(minutes=-20).isoformat())
    new = utc(minutes=-5)
    PB.correct(session, pub30.id, "posted_at", new.isoformat(), reason="I typed the wrong time"); session.commit()
    p = session.get(models.Publication, pub30.id)
    assert abs((p.deadline_at.replace(tzinfo=timezone.utc) - (new + timedelta(minutes=30))).total_seconds()) < 1
    ev = PB.events(session, pub30.id)[-1]
    assert ev.kind == "correction" and '"old"' in ev.data_json and "wrong time" in ev.note


# ---------------------------------------------------------------------------------------------------------------- submission
def test_submission_records_reference_url_evidence_and_on_time_status(session, pub30):
    t0 = utc(minutes=-10)
    posted(session, pub30, posted_at=t0.isoformat())
    PB.mark_submitted(session, pub30.id, submitted_at=utc(minutes=-4).isoformat(), reference="CR-1234", submitted_url=POST, evidence="screenshot of the submission page saved as shot1.png"); session.commit()
    p = session.get(models.Publication, pub30.id)
    assert p.state == "submitted" and p.submission_ref == "CR-1234" and p.submitted_url == POST and "shot1.png" in p.evidence_notes
    c = PB.countdown(p)
    assert c["state"] == "met" and c["timing"] == "on_time"


def test_a_late_submission_is_recorded_as_late(session, pub30):
    posted(session, pub30, posted_at=utc(minutes=-50).isoformat())
    PB.mark_submitted(session, pub30.id, submitted_at=utc(minutes=-1).isoformat()); session.commit()
    c = PB.countdown(session.get(models.Publication, pub30.id))
    assert c["state"] == "late" and c["timing"] == "late"


def test_submission_timing_is_unknown_when_no_window_is_confirmed(session, pub):
    posted(session, pub); PB.mark_submitted(session, pub.id); session.commit()
    c = PB.countdown(session.get(models.Publication, pub.id))
    assert c["timing"] == "unknown" and "confirm" in c["message"].lower()


def test_submission_cannot_be_before_posting_and_the_link_must_be_https(session, pub30):
    posted(session, pub30, posted_at=utc(minutes=-10).isoformat())
    with pytest.raises(PB.PublicationError) as e:
        PB.mark_submitted(session, pub30.id, submitted_at=utc(minutes=-20).isoformat())
    assert e.value.code == "bad_time"
    with pytest.raises(PB.PublicationError) as e:
        PB.mark_submitted(session, pub30.id, submitted_url="javascript:alert(1)")
    assert e.value.code == "bad_link"


def test_draft_preapproval_is_separate_from_the_submission_countdown(session, seeded, settings):
    pb = build(session, seeded, settings, window=30, extra={"draft_preapproval_required": {"value": True, "state": "owner_confirmed", "source": "brief"}})
    rows = {r["id"]: r for r in P.checks(session, pb.package_id)}
    assert rows["manual.draft_preapproval"]["kind"] == "manual" and rows["manual.draft_preapproval"]["status"] == "unchecked"
    with pytest.raises(PB.PublicationError) as e:
        PB.mark_posted(session, pb.id, post_url=POST)                          # the owner has not confirmed the draft was preapproved
    assert e.value.code in {"manual_checks_pending", "not_ready"}
    P.confirm_manual(session, pb.package_id, "manual.draft_preapproval"); session.commit()
    p = posted(session, pb, posted_at=utc(minutes=-1).isoformat())
    assert p.deadline_at - p.posted_at == timedelta(minutes=30)                # the preapproval never moved the deadline


def test_draft_preapproval_unknown_is_shown_as_unknown_not_passed(session, pub):
    rows = {r["id"]: r for r in P.checks(session, pub.package_id)}
    assert rows["campaign.draft_preapproval"]["status"] == "unknown"


# ---------------------------------------------------------------------------------------------------------------- decision
def test_acceptance_records_details_and_is_not_payment(session, pub30):
    posted(session, pub30, posted_at=utc(days=-3).isoformat()); PB.mark_submitted(session, pub30.id, submitted_at=utc(days=-2).isoformat())
    PB.record_metrics(session, pub30.id, public_views=9000)
    PB.decide(session, pub30.id, "accepted", decided_at=utc(days=-1).isoformat(), eligible_views=7000, approved_cents=875, marketplace_ref="DEC-9", note="looks good"); session.commit()
    p = session.get(models.Publication, pub30.id)
    assert p.state == "accepted" and p.eligible_views == 7000 and p.approved_cents == 875 and p.marketplace_ref == "DEC-9" and p.settled_cents is None
    assert p.decided_at < datetime.utcnow() - timedelta(hours=20)
    m = PB.money(session)
    assert m["realized_revenue_cents"] == 0 and m["totals"]["approved_cents"] == 875                 # accepted money is not received money


def test_eligible_views_cannot_exceed_public_views_at_acceptance(session, pub30):
    posted(session, pub30); PB.mark_submitted(session, pub30.id); PB.record_metrics(session, pub30.id, public_views=100)
    with pytest.raises(PB.PublicationError) as e:
        PB.decide(session, pub30.id, "accepted", eligible_views=500)
    assert e.value.code == "bad_number"


def test_rejection_keeps_reason_feedback_and_the_resubmission_answer(session, pub30):
    posted(session, pub30); PB.mark_submitted(session, pub30.id)
    PB.decide(session, pub30.id, "rejected", reason="Watermark too small", feedback="Please enlarge it", resubmission="unknown"); session.commit()
    p = session.get(models.Publication, pub30.id)
    assert p.state == "rejected" and p.rejection_reason == "Watermark too small" and p.marketplace_feedback == "Please enlarge it" and p.resubmission == "unknown"
    with pytest.raises(PB.PublicationError): PB.decide(session, pub30.id, "rejected", reason="x", resubmission="maybe")


def test_resubmission_is_manual_allowed_unless_forbidden_and_history_is_kept(session, pub30):
    posted(session, pub30); PB.mark_submitted(session, pub30.id)
    PB.decide(session, pub30.id, "rejected", reason="Too short", resubmission="yes"); session.commit()
    PB.mark_submitted(session, pub30.id, note="resubmitted after the owner fixed it"); session.commit()
    assert session.get(models.Publication, pub30.id).state == "submitted"
    PB.decide(session, pub30.id, "accepted"); session.commit()
    p = session.get(models.Publication, pub30.id)
    assert p.state == "accepted" and p.rejection_reason is None
    kinds = [e.kind for e in PB.events(session, pub30.id)]
    assert kinds.count("rejected") == 1 and kinds.count("submitted") == 2
    rej = [e for e in PB.events(session, pub30.id) if e.kind == "rejected"][0]
    assert "Too short" in rej.data_json


def test_a_rejection_that_forbids_resubmission_cannot_be_resubmitted(session, pub30):
    posted(session, pub30); PB.mark_submitted(session, pub30.id); PB.decide(session, pub30.id, "rejected", reason="Banned topic", resubmission="no"); session.commit()
    with pytest.raises(PB.PublicationError) as e:
        PB.mark_submitted(session, pub30.id)
    assert e.value.code == "wrong_state"


# ---------------------------------------------------------------------------------------------------------------- payment
def test_payment_records_currency_reference_gross_and_fees(session, pub30):
    posted(session, pub30, posted_at=utc(days=-5).isoformat()); PB.mark_submitted(session, pub30.id, submitted_at=utc(days=-4).isoformat()); PB.decide(session, pub30.id, "accepted", decided_at=utc(days=-3).isoformat())
    PB.mark_paid(session, pub30.id, settled_cents=1125, settled_at=utc(days=-1).isoformat(), currency="usd", payment_ref="WHOP-77", gross_cents=1250, fee_cents=125); session.commit()
    p = session.get(models.Publication, pub30.id)
    assert (p.state, p.settled_cents, p.currency, p.payment_ref, p.gross_cents, p.fee_cents) == ("paid", 1125, "USD", "WHOP-77", 1250, 125)


def test_payment_validation(session, pub30):
    posted(session, pub30); PB.mark_submitted(session, pub30.id); PB.decide(session, pub30.id, "accepted")
    with pytest.raises(PB.PublicationError): PB.mark_paid(session, pub30.id, settled_cents=100, currency="dollars")
    with pytest.raises(PB.PublicationError): PB.mark_paid(session, pub30.id, settled_cents=100, gross_cents=50)          # received more than the gross
    with pytest.raises(PB.PublicationError): PB.mark_paid(session, pub30.id, settled_cents=-1)
    with pytest.raises(PB.PublicationError): PB.mark_paid(session, pub30.id, settled_cents=100, settled_at=utc(days=3).isoformat())


def test_money_in_another_currency_is_not_added_to_dollars(session, pub30):
    posted(session, pub30); PB.mark_submitted(session, pub30.id); PB.decide(session, pub30.id, "accepted"); PB.mark_paid(session, pub30.id, settled_cents=900, currency="EUR"); session.commit()
    m = PB.money(session)
    assert m["realized_revenue_cents"] == 0 and m["other_currencies"] == [{"currency": "EUR", "settled_cents": 900, "publications": 1}]


# ---------------------------------------------------------------------------------------------------------------- withdraw
def test_withdraw_needs_a_reason_and_keeps_history(session, pub30):
    with pytest.raises(PB.PublicationError): PB.withdraw(session, pub30.id, "")
    PB.withdraw(session, pub30.id, "wrong clip chosen"); session.commit()
    p = session.get(models.Publication, pub30.id)
    assert p.state == "withdrawn" and session.get(models.PostingPackage, p.package_id).status == "withdrawn"
    assert PB.events(session, pub30.id)[-1].kind == "withdrawn"


def test_a_paid_publication_cannot_be_withdrawn(session, pub30):
    posted(session, pub30); PB.mark_submitted(session, pub30.id); PB.decide(session, pub30.id, "accepted"); PB.mark_paid(session, pub30.id, settled_cents=100); session.commit()
    with pytest.raises(PB.PublicationError) as e:
        PB.withdraw(session, pub30.id, "changed my mind")
    assert e.value.code == "wrong_state"


# ---------------------------------------------------------------------------------------------------------------- minutes and ledger
def test_hands_on_minutes_are_null_until_entered_and_editable_with_history(session, pub30):
    assert session.get(models.Publication, pub30.id).hands_on_minutes is None
    PB.set_minutes(session, pub30.id, 12.5); PB.set_minutes(session, pub30.id, 20); session.commit()
    assert session.get(models.Publication, pub30.id).hands_on_minutes == 20
    ev = [e for e in PB.events(session, pub30.id) if e.kind == "minutes"]
    assert len(ev) == 2 and '"old": 12.5' in ev[1].data_json
    for bad in (-1, 100000, "x", True):
        with pytest.raises(PB.PublicationError): PB.set_minutes(session, pub30.id, bad)


def test_revenue_per_recorded_hour_needs_minutes_and_is_not_called_profit(session, pub30):
    posted(session, pub30); PB.mark_submitted(session, pub30.id); PB.decide(session, pub30.id, "accepted"); PB.mark_paid(session, pub30.id, settled_cents=1200); session.commit()
    m = PB.money(session)
    assert m["realized_revenue_cents"] == 1200 and m["revenue_per_recorded_hour_cents"] is None and m["recorded_minutes_total"] is None     # no minutes: no invented rate
    PB.set_minutes(session, pub30.id, 30); PB.add_work(session, "cmp_1", "review", 30.0); session.commit()
    m = PB.money(session)
    assert m["recorded_minutes_publications"] == 30 and m["recorded_minutes_other"] == 30.0 and m["recorded_minutes_total"] == 60.0
    assert m["revenue_per_recorded_hour_cents"] == 1200 and m["profit_cents"] == 1200 and "not necessarily" in m["revenue_per_hour_note"].lower()


def test_funnel_counts_and_acceptance_rate(session, seeded, settings):
    assert PB.money(session)["acceptance_rate"] is None                       # nothing decided: no rate, no division by zero
    pb = build(session, seeded, settings)
    posted(session, pb); PB.mark_submitted(session, pb.id); PB.decide(session, pb.id, "rejected", reason="r"); session.commit()
    m = PB.money(session)
    assert (m["posted_count"], m["submitted_count"], m["accepted_count"], m["rejected_count"], m["paid_count"]) == (1, 1, 0, 1, 0) and m["acceptance_rate"] == 0.0
    assert m["funnel_scope"]


def test_test_approvals_are_excluded_from_the_ledger_but_marked_in_the_view(session, seeded, settings):
    pb = build(session, seeded, settings, test_approval=True)
    posted(session, pb); PB.mark_submitted(session, pb.id); PB.decide(session, pb.id, "accepted"); PB.mark_paid(session, pb.id, settled_cents=5000); session.commit()
    assert PB.money(session)["realized_revenue_cents"] == 0 and PB.money(session)["posted_count"] == 0
    assert PB.publication_dict(session, session.get(models.Publication, pb.id))["is_test"] is True


# ---------------------------------------------------------------------------------------------------------------- estimates
def est(session, pub, **fields):
    PB.record_metrics(session, pub.id, **fields); session.commit()
    return PB.estimate(session, pub.id)


def test_estimate_needs_eligible_views_and_never_uses_public_views(session, pub30):
    posted(session, pub30)
    PB.record_metrics(session, pub30.id, public_views=50000); session.commit()
    e = PB.estimate(session, pub30.id)
    assert e["cents"] is None and any("eligible views" in u.lower() for u in e["unknown"])


def test_estimate_below_the_minimum_qualifying_views_is_zero_with_the_reason(session, pub30):
    posted(session, pub30)
    e = est(session, pub30, public_views=5000, eligible_views=1500)
    assert e["cents"] == 0 and any("minimum qualifying views" in a.lower() for a in e["assumptions"])


def test_estimate_applies_the_rate_and_the_cap(session, pub30):
    posted(session, pub30)
    assert est(session, pub30, public_views=20000, eligible_views=10000)["cents"] == 1250                        # 10 x $1.25
    assert est(session, pub30, public_views=2_000_000, eligible_views=1_000_000)["cents"] == 40000              # capped at $400


def test_estimate_respects_the_minimum_payout(session, seeded, settings):
    pb = build(session, seeded, settings, extra={"min_views": {"value": 1000, "state": "owner_confirmed", "source": "brief"}})
    posted(session, pb)
    e = est(session, pb, public_views=1500, eligible_views=1200)               # 1.2 x 1.25 = $1.50, under the $2.50 minimum payout
    assert e["cents"] == 0 and any("minimum payout" in a.lower() for a in e["assumptions"])


def test_estimate_prefers_a_confirmed_platform_rate_and_says_when_it_is_an_upper_bound(session, seeded, settings):
    pb = build(session, seeded, settings, extra={"platform_rates": {"value": {"Instagram": {"rate_per_1k_usd": 1.0, "up_to": True}}, "state": "owner_confirmed", "source": "public page"}})
    posted(session, pb)
    e = est(session, pb, public_views=20000, eligible_views=10000)
    assert e["cents"] == 1000 and e["precise"] is False and any("up to" in a.lower() for a in e["assumptions"]) and any("platform-specific" in a.lower() for a in e["assumptions"])


def test_estimate_does_not_use_an_unconfirmed_rate(session, seeded, settings):
    pb = build(session, seeded, settings, extra={"pay_rate_per_1k_usd": {"value": 9.99, "state": "public_listing", "source": "page"}})
    posted(session, pb)
    R.add_version(session, "cmp_1", {"pay_rate_per_1k_usd": {"value": None, "state": "unknown", "source": "n/a"}}, actor="owner"); session.commit()
    e = est(session, pb, public_views=20000, eligible_views=10000)
    assert e["cents"] is None and any("rate" in u.lower() for u in e["unknown"])


def test_estimate_states_the_pay_by_country_assumption_when_the_campaign_pays_by_viewer_country(session, seeded, settings):
    pb = build(session, seeded, settings, extra={"pay_by_country": {"value": "Tier 1 countries $1.25/1K; other countries not paid", "state": "public_listing", "source": "page"}})
    posted(session, pb)
    e = est(session, pb, public_views=20000, eligible_views=10000)
    assert e["precise"] is False and any("viewer country" in a.lower() for a in e["assumptions"])


def test_applying_an_estimate_stores_only_the_estimate_and_its_assumptions(session, pub30):
    posted(session, pub30)
    PB.record_metrics(session, pub30.id, public_views=20000, eligible_views=10000); session.commit()
    PB.apply_estimate(session, pub30.id); session.commit()
    p = session.get(models.Publication, pub30.id)
    assert p.estimated_cents == 1250 and p.approved_cents is None and p.settled_cents is None
    ev = [e for e in PB.events(session, pub30.id) if e.kind == "estimate"][-1]
    assert "assumptions" in ev.data_json


# ---------------------------------------------------------------------------------------------------------------- csv
def rows_of(session):
    return list(csv.DictReader(io.StringIO(PB.export_csv(session))))


def test_csv_has_the_identifiers_timing_and_money_columns_and_matches_the_records(session, pub30):
    p0 = posted(session, pub30, posted_at=utc(minutes=-20).isoformat(), final_caption='My "caption"\nwith a newline, and a comma')
    PB.mark_submitted(session, pub30.id, submitted_at=utc(minutes=-10).isoformat(), reference="CR-1", submitted_url=POST, evidence="note")
    PB.record_metrics(session, pub30.id, public_views=9000, eligible_views=7000, estimated_cents=875)
    PB.decide(session, pub30.id, "accepted", eligible_views=7000, approved_cents=800, marketplace_ref="DEC-9"); PB.mark_paid(session, pub30.id, settled_cents=700, currency="USD", payment_ref="PAY-1", gross_cents=800, fee_cents=100)
    PB.set_minutes(session, pub30.id, 25); session.commit()
    r = rows_of(session)[0]
    for col in ("publication_id", "campaign_id", "campaign", "clip_id", "clip", "version_id", "version", "file_sha256", "platform", "handle", "post_url", "posted_at", "submitted_at", "submission_deadline",
                "submission_status", "public_views", "eligible_views", "estimated_cents", "approved_cents", "settled_cents", "currency", "hands_on_minutes", "settled_at", "rejection_reason", "notes", "final_caption", "test_record"):
        assert col in r, col
    assert r["campaign_id"] == "cmp_1" and r["version_id"] == "ver_v1" and len(r["file_sha256"]) == 64
    assert r["submission_status"] == "on_time" and r["submission_deadline"] == PB.iso_z(p0.deadline_at)
    assert (r["public_views"], r["eligible_views"], r["estimated_cents"], r["approved_cents"], r["settled_cents"], r["hands_on_minutes"]) == ("9000", "7000", "875", "800", "700", "25.0")
    assert r["final_caption"] == 'My "caption"\nwith a newline, and a comma'                  # quoting round-trips exactly
    assert r["estimated_amount"] == "8.75" and r["settled_amount"] == "7.00"
    assert r["test_record"] == "False"


def test_csv_leaves_unknown_values_empty_not_zero(session, pub30):
    posted(session, pub30)
    r = rows_of(session)[0]
    assert r["public_views"] == "" and r["settled_cents"] == "" and r["hands_on_minutes"] == "" and r["submission_deadline"] != ""


def test_csv_neutralises_formulas_in_every_text_column(session, pub30):
    posted(session, pub30, note='=cmd|"/c calc"!A1', final_caption="@SUM(1+1)")
    PB.mark_submitted(session, pub30.id, reference="+1+1", evidence="-2+3"); PB.decide(session, pub30.id, "rejected", reason='=HYPERLINK("http://evil","x")', feedback="\t=1+1", marketplace_ref=None); session.commit()
    for r in rows_of(session):
        for k, v in r.items():
            assert not v.startswith(("=", "+", "@", "\t", "\r")), (k, v)
            assert not (v.startswith("-") and not v[1:2].isdigit()), (k, v)
    r = rows_of(session)[0]
    assert r["rejection_reason"].startswith("'=") and r["notes"].startswith("'=") and r["final_caption"].startswith("'@")


def test_csv_marks_test_records(session, seeded, settings):
    pb = build(session, seeded, settings, test_approval=True)
    posted(session, pb)
    assert rows_of(session)[0]["test_record"] == "True"
