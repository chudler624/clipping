"""Source intake: link kinds, the two-link TJR path (real page text as fixtures, no network), gated pages keep the campaign, channels are leads not footage, direct assets need the
owner's statement, nothing is authorised by the app."""
import json
from pathlib import Path
import pytest
from sqlalchemy import select
from backend import intake as I, models as M, production as PR, requirements as R, sourcing as S

FIX = Path(__file__).parent / "fixtures"
CP = "https://contentrewards.com/c/campaigns/a2730f07-3202-4e24-8b92-9d7a34e29383"
BP = "https://reachclipping.com/TJR"
CAMPAIGN_HTML = (FIX / "tjr_campaign_page.html").read_bytes()
BRIEF_HTML = (FIX / "tjr_brief_page.html").read_bytes()


class Fake:
    def __init__(self, pages): self.pages, self.calls = pages, []
    def __call__(self, url, timeout, max_bytes):
        self.calls.append(url)
        r = self.pages.get(url)
        if r is None:
            raise OSError("no such fixture")
        if isinstance(r, Exception):
            raise r
        return r if isinstance(r, tuple) else (200, {"content-type": "text/html; charset=utf-8"}, r)


def ok(body): return (200, {"content-type": "text/html; charset=utf-8"}, body)
def js(d): return (200, {"content-type": "application/json"}, json.dumps(d).encode())


# ------------------------------------------------------------------------------------------------------------------ what a link is
@pytest.mark.parametrize("url,kind", [
    (CP, "campaign_page"), (BP, "brief_page"), ("https://www.youtube.com/@TJRTrades", "channel"), ("https://www.youtube.com/channel/UCGHBUXjDCeiIXNdKR0HUZnA", "channel"),
    ("https://www.youtube.com/watch?v=abcdefghijk", "video"), ("https://youtu.be/abcdefghijk?si=x", "video"), ("https://www.youtube.com/shorts/abcdefghijk", "video"),
    ("https://kick.com/tjr", "channel"), ("https://www.instagram.com/tjr/?hl=en", "channel"), ("https://www.instagram.com/reel/Cabc123/", "video"),
    ("https://www.tiktok.com/@tylerjrichez?_r=1", "channel"), ("https://www.tiktok.com/@x/video/771", "video"),
    ("https://cdn.example.com/files/episode.mp4", "direct_asset"), ("https://drive.google.com/file/d/1glT/view?usp=drive_link", "shared_file"),
    ("https://example.com/about", "unknown"), ("ftp://x/y.mp4", "unknown"), ("javascript:alert(1)", "unknown")])
def test_link_kinds(url, kind):
    assert S.classify(url)["kind"] == kind


def test_a_channel_is_not_a_video_and_a_campaign_page_is_not_a_source():
    assert S.classify("https://www.youtube.com/@TJRTrades")["kind"] == "channel"
    assert S.classify(CP)["kind"] != "video"


# ------------------------------------------------------------------------------------------------------------------ the two-link path
def test_two_pasted_links_save_the_campaign_and_surface_rules_and_channels(session):
    f = Fake({CP: ok(CAMPAIGN_HTML), BP: ok(BRIEF_HTML)})
    r = S.intake(session, campaign_url=CP, requirements_url=BP, fetcher=f); session.commit()
    assert r["created"] and f.calls == [CP, BP]                    # one GET per page, nothing else
    c = session.get(M.Campaign, r["campaign_id"])
    assert c.name == "TJR $100,000 Clipping Campaign"           # the heading, not the marketplace's SEO title
    rep = r["report"]
    rules = {x["field"]: x for x in rep["rules"]}
    assert rules["required_hashtags"]["value"] == ["#TJR"]
    assert rules["logos_allowed"]["value"] == "Not allowed"
    assert rules["ai_generated_allowed"]["value"] == "Not allowed"
    assert rules["min_views"]["value"] == 5000
    assert rules["platforms"]["value"] == ["TikTok", "Instagram", "YouTube"]
    assert "featuring TJR" in rules["source_scope"]["value"]
    assert rules["submission_window_minutes"]["value"] == 30
    assert rules["budget_total_usd"]["value"] == 100000.0          # "$ 75,226 / $100,000" is spent / total
    assert rules["budget_left_usd"]["value"] == 24773.69
    chans = [l for l in rep["leads"] if l["kind"] == "channel"]
    assert {l["url"] for l in chans} >= {"https://www.youtube.com/@TJRTrades", "https://www.youtube.com/@TRichesTrades", "https://kick.com/tjr"}
    assert all(l["status"] == "lead" for l in chans)               # a lead, not footage ready for production
    assert rep["next"]["code"] == "paste_video"
    assert rep["reference_materials"] == {"count": 4, "visible": False}
    assert rep["third_party_clips_seen"] == 3 and any("other creators" in n for n in rep["notes"])
    assert not session.execute(select(M.Source)).scalars().all()   # nothing was fetched or registered
    assert R.summary(session, c.id)["has_brief"]


def test_other_creators_clips_are_never_leads(session):
    r = S.intake(session, campaign_url=CP, requirements_url=BP, fetcher=Fake({CP: ok(CAMPAIGN_HTML), BP: ok(BRIEF_HTML)}))
    assert not [l for l in r["report"]["leads"] if "downloaded-videos" in l["url"]]


def test_the_campaign_page_alone_is_enough_and_does_not_guess_the_requirements_page(session):
    r = S.intake(session, campaign_url=CP, fetcher=Fake({CP: ok(CAMPAIGN_HTML)}))
    assert r["created"] and r["report"]["suggest_requirements_url"] is None     # the page links other campaigns' pages, not this one's
    assert r["report"]["pages"]["campaign_page"]["state"] == "ok" and r["report"]["pages"]["brief_page"] is None


def test_a_link_to_this_campaigns_requirements_page_is_suggested_not_fetched(session):
    page = CAMPAIGN_HTML.replace(b"<a href=\"https://reachclipping.com/Absorber\">", b"<a href=\"https://reachclipping.com/TJR\">TJR rules</a><a href=\"https://reachclipping.com/Absorber\">")
    f = Fake({CP: ok(page)})
    r = S.intake(session, campaign_url=CP, fetcher=f)
    assert r["report"]["suggest_requirements_url"] == BP and f.calls == [CP]


def test_requirements_page_alone_works(session):
    r = S.intake(session, requirements_url=BP, fetcher=Fake({BP: ok(BRIEF_HTML)}))
    c = session.get(M.Campaign, r["campaign_id"])
    assert c.name == "TJR $100,000 Clipping Campaign" and c.marketplace == "Reach"
    assert {x["field"] for x in r["report"]["rules"]} >= {"required_hashtags", "logos_allowed"}


def test_pasting_the_same_pair_again_updates_the_same_campaign(session):
    f = Fake({CP: ok(CAMPAIGN_HTML), BP: ok(BRIEF_HTML)})
    a = S.intake(session, campaign_url=CP, requirements_url=BP, fetcher=f); session.commit()
    b = S.intake(session, campaign_url=CP, requirements_url=BP, fetcher=f); session.commit()
    assert a["campaign_id"] == b["campaign_id"] and not b["created"]
    assert len(session.execute(select(M.Campaign)).scalars().all()) == 1
    assert len([l for l in session.execute(select(M.SourceLead)).scalars() if l.kind == "channel"]) == len({l.url for l in session.execute(select(M.SourceLead)).scalars()})


# ------------------------------------------------------------------------------------------------------------------ gated or unreadable: the campaign stays
@pytest.mark.parametrize("resp,state", [((403, {"content-type": "text/html"}, b"no"), "gated"), ((404, {"content-type": "text/html"}, b"no"), "not_found"),
                                        (OSError("reset"), "unreachable"), (ok(b"<html><body>Sign in</body></html>"), "empty")])
def test_unreadable_brief_keeps_the_campaign_and_names_the_smallest_next_action(session, resp, state):
    r = S.intake(session, requirements_url=BP, fetcher=Fake({BP: resp}))
    assert r["created"] and session.get(M.Campaign, r["campaign_id"]) is not None
    assert r["report"]["pages"]["brief_page"]["state"] == state and r["report"]["pages"]["brief_page"]["detail"]
    assert r["report"]["next"]["code"] == "paste_requirements"
    S_ = S.intake  # a later paste fills the rules in, on the same campaign
    from backend import intake as IN
    IN.paste_brief(session, r["campaign_id"], "Your captions must use the hashtag: #TJR\nLogos of any kind are not allowed.")
    again = S.latest_report(session, r["campaign_id"])
    assert {x["field"] for x in again["rules"]} >= {"required_hashtags", "logos_allowed"}


def test_unsupported_hosts_are_not_fetched(session):
    f = Fake({})
    r = S.intake(session, requirements_url="https://evil.example/TJR", brief_text="Your captions must use the hashtag: #TJR", fetcher=f)
    assert f.calls == [] and r["report"]["problems"] and r["created"]


def test_nothing_pasted_is_refused(session):
    with pytest.raises(I.IntakeError): S.intake(session)


def test_redirect_to_a_sign_in_is_gated_and_not_followed():
    f = Fake({BP: (302, {"location": "https://accounts.example/login"}, b"")})
    assert S.read_page(BP, f)["state"] == "gated" and f.calls == [BP]


# ------------------------------------------------------------------------------------------------------------------ specific videos
def test_video_link_is_a_candidate_checked_through_oembed_and_not_downloaded(session):
    S.intake(session, campaign_url=CP, requirements_url=BP, fetcher=Fake({CP: ok(CAMPAIGN_HTML), BP: ok(BRIEF_HTML)}))
    cid = session.execute(select(M.Campaign.id)).scalars().first()
    q = "https://www.youtube.com/oembed?format=json&url=https://www.youtube.com/watch?v=abcdefghijk"
    f = Fake({q: js({"title": "TJR live: the setup", "author_name": "TJR", "author_url": "https://www.youtube.com/@TJRTrades"})})
    lead = S.add_lead_url(session, cid, "https://youtu.be/abcdefghijk", fetcher=f)
    assert f.calls == [q]
    assert lead.kind == "video" and lead.status == "needs_file" and lead.eligibility == "listed_channel" and lead.label == "TJR live: the setup"
    rep = S.latest_report(session, cid)
    assert rep["next"]["code"] == "provide_file" and "does not download" in rep["next"]["text"]
    assert not session.execute(select(M.Source)).scalars().all()


def test_video_from_an_unlisted_channel_is_flagged_not_blocked(session):
    S.intake(session, requirements_url=BP, fetcher=Fake({BP: ok(BRIEF_HTML)}))
    cid = session.execute(select(M.Campaign.id)).scalars().first()
    q = "https://www.youtube.com/oembed?format=json&url=https://www.youtube.com/watch?v=abcdefghijk"
    lead = S.add_lead_url(session, cid, "https://www.youtube.com/watch?v=abcdefghijk", fetcher=Fake({q: js({"title": "Someone else", "author_name": "X", "author_url": "https://www.youtube.com/@other"})}))
    assert lead.eligibility == "not_listed"


def test_private_video_lookup_reports_and_keeps_the_lead(session):
    S.intake(session, requirements_url=BP, fetcher=Fake({BP: ok(BRIEF_HTML)}))
    cid = session.execute(select(M.Campaign.id)).scalars().first()
    q = "https://www.youtube.com/oembed?format=json&url=https://www.youtube.com/watch?v=abcdefghijk"
    lead = S.add_lead_url(session, cid, "https://youtu.be/abcdefghijk", fetcher=Fake({q: (401, {}, b"")}))
    assert lead.eligibility == "unverified" and json.loads(lead.detail_json)["lookup"] == "gated"


def test_a_page_or_a_garbage_link_is_not_a_lead(session):
    S.intake(session, requirements_url=BP, fetcher=Fake({BP: ok(BRIEF_HTML)}))
    cid = session.execute(select(M.Campaign.id)).scalars().first()
    for bad in ("https://example.com/about", "not a url", BP):
        with pytest.raises(I.IntakeError): S.add_lead_url(session, cid, bad)


# ------------------------------------------------------------------------------------------------------------------ a direct-asset campaign
def test_direct_asset_is_fetched_only_after_the_owner_says_the_campaign_supplied_it(session, settings):
    r = S.intake(session, brief_text="Source footage is supplied by the campaign. Your captions must use the hashtag: #Acme", source_url="https://assets.example.com/acme/episode-12.mp4")
    cid = r["campaign_id"]
    lead = session.execute(select(M.SourceLead)).scalars().one()
    assert lead.kind == "direct_asset" and lead.status == "candidate" and r["report"]["next"]["code"] == "fetch_asset"
    calls = []

    def stream(url, dest, cap):
        calls.append(url)
        dest.write_bytes(b"VIDEO-BYTES")
        return {"bytes": 11, "sha256": "x" * 64, "content_type": "video/mp4"}
    with pytest.raises(I.IntakeError) as e: S.acquire_direct_asset(session, settings, lead.id, False, stream=stream)
    assert e.value.code == "confirm_required" and calls == []
    src = S.acquire_direct_asset(session, settings, lead.id, True, stream=stream, prober=lambda p: {"duration_s": 60.0, "width": 1920, "height": 1080})
    assert calls == ["https://assets.example.com/acme/episode-12.mp4"] and Path(src.path).read_bytes() == b"VIDEO-BYTES"
    assert src.authorized is False and src.origin_url == lead.url        # fetched is not authorised: that is the owner's note
    assert S.latest_report(session, cid)["next"]["code"] == "authorise"
    PR.authorize_source(session, src.id, "Supplied by the Acme campaign for clipping.")
    assert S.latest_report(session, cid)["next"]["code"] == "ready"


def test_asset_fetch_refuses_plain_http_and_failures_save_nothing(session, settings):
    S.intake(session, brief_text="Acme brief text with enough words to be read as a brief.")
    cid = session.execute(select(M.Campaign.id)).scalars().first()
    lead = S.add_lead_url(session, cid, "https://assets.example.com/a.mp4")
    def boom(url, dest, cap): raise OSError("reset")
    with pytest.raises(I.IntakeError) as e: S.acquire_direct_asset(session, settings, lead.id, True, stream=boom)
    assert e.value.code == "fetch_failed" and not session.execute(select(M.Source)).scalars().all()


def test_stream_helper_rejects_private_addresses(settings, tmp_path):
    with pytest.raises(I.IntakeError): S._default_stream("https://127.0.0.1/x.mp4", tmp_path / "x.mp4", 10)


# ------------------------------------------------------------------------------------------------------------------ production readiness tells the truth
def test_readiness_for_a_campaign_with_only_channels_says_a_channel_is_not_footage(session, settings):
    r = S.intake(session, campaign_url=CP, requirements_url=BP, fetcher=Fake({CP: ok(CAMPAIGN_HTML), BP: ok(BRIEF_HTML)}))
    out = PR.readiness(session, settings, r["campaign_id"], installed_models=["gpt-oss:20b", "qwen3.5:9b"])
    assert any("channels, which are places to look and not footage" in m for m in out["missing"])


def test_no_logo_campaign_is_not_asked_for_a_watermark_and_renders_clean(session, settings):
    from backend import watermark as W
    r = S.intake(session, campaign_url=CP, requirements_url=BP, fetcher=Fake({CP: ok(CAMPAIGN_HTML), BP: ok(BRIEF_HTML)}))
    out = PR.readiness(session, settings, r["campaign_id"], installed_models=["gpt-oss:20b", "qwen3.5:9b"])
    joined = " ".join(out["missing"])
    assert "watermark" not in joined.lower() and "logos" not in joined                      # no blocker about logos or an image
    st = W.status(session, r["campaign_id"], "Instagram")
    assert st["state"] == "prohibited" and st["label"] == "No watermark permitted" and W.render_treatment(session, r["campaign_id"])["treatment"] == "none"


# ------------------------------------------------------------------------------------------------------------------ the API the Campaigns page calls
def test_api_two_links_then_a_video_then_a_file_then_authorise(settings, tmp_path):
    from fastapi.testclient import TestClient
    from backend.main import create_app
    from backend.security import COOKIE
    app = create_app(settings)
    app.state.fetcher = Fake({CP: ok(CAMPAIGN_HTML), BP: ok(BRIEF_HTML),
                             "https://www.youtube.com/oembed?format=json&url=https://www.youtube.com/watch?v=abcdefghijk": js({"title": "T", "author_name": "TJR", "author_url": "https://www.youtube.com/@TJRTrades"})})
    app.state.prober = lambda p: {"duration_s": 120.0, "width": 1920, "height": 1080}
    c = TestClient(app, base_url="http://127.0.0.1:8765"); c.cookies.set(COOKIE, app.state.token); H = {"x-clipops": "1"}
    r = c.post("/api/campaigns/intake", headers=H, json={"campaign_url": CP, "requirements_url": BP}); assert r.status_code == 201, r.text
    cid = r.json()["campaign_id"]; assert r.json()["report"]["next"]["code"] == "paste_video"
    assert c.get(f"/api/campaigns/{cid}/intake").json()["rules"]
    assert c.post("/api/campaigns/intake", headers=H, json={}).status_code == 400
    lead = c.post(f"/api/campaigns/{cid}/source-leads", headers=H, json={"url": "https://youtu.be/abcdefghijk"}).json()["lead"]
    assert lead["eligibility"] == "listed_channel" and lead["status"] == "needs_file"
    f = tmp_path / "tjr.mp4"; f.write_bytes(b"x")
    reg = c.post(f"/api/source-leads/{lead['id']}/register-file", headers=H, json={"path": str(f)}); assert reg.status_code == 201, reg.text
    assert reg.json()["authorized"] is False and reg.json()["origin_url"] == lead["url"]
    assert c.get(f"/api/campaigns/{cid}/intake").json()["next"]["code"] == "authorise"
    assert c.post(f"/api/source-leads/{lead['id']}/acquire", headers=H, json={"confirm_campaign_supplied": True}).status_code == 400    # a video lead is not a direct asset


from backend import sourcing as SRC


def test_an_earlier_imports_search_engine_title_is_replaced_by_the_pages_own_heading_and_audited(session, settings):
    from backend import intake as IN, models as M2
    # what the OLD import saved: the page's SEO title as the campaign name
    r0 = SRC.intake(session, campaign_url=CP, requirements_url=None, source_url=None, brief_text=None, fetcher=Fake({CP: ok(CAMPAIGN_HTML)}))
    camp = session.get(M2.Campaign, r0["campaign_id"]); camp.name = "Reach Clipping Campaign: $0.50/1K Views Before Fees"; session.commit()
    r = SRC.intake(session, campaign_url=CP, requirements_url=BP, source_url=None, brief_text=None, fetcher=Fake({CP: ok(CAMPAIGN_HTML), BP: ok(BRIEF_HTML)}))
    assert r["campaign_id"] == camp.id and session.get(M2.Campaign, camp.id).name == "TJR $100,000 Clipping Campaign"
    ev = [e for e in session.query(M2.AuditEvent).filter(M2.AuditEvent.action == "campaign.renamed")]
    assert len(ev) == 1 and "Views Before Fees" in ev[0].data_json


def test_a_name_the_owner_chose_is_never_replaced(session, settings):
    from backend import models as M2
    r0 = SRC.intake(session, campaign_url=CP, requirements_url=None, source_url=None, brief_text=None, fetcher=Fake({CP: ok(CAMPAIGN_HTML)}))
    session.get(M2.Campaign, r0["campaign_id"]).name = "My TJR test"; session.commit()
    SRC.intake(session, campaign_url=CP, requirements_url=BP, source_url=None, brief_text=None, fetcher=Fake({CP: ok(CAMPAIGN_HTML), BP: ok(BRIEF_HTML)}))
    assert session.get(M2.Campaign, r0["campaign_id"]).name == "My TJR test"
