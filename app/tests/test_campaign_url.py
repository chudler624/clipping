"""The campaign's original marketplace link: validated, never invented, shown as 'Open campaign'."""
import pytest
from backend import campaigns as CA, models


@pytest.mark.parametrize("url", ["https://contentrewards.com/c/campaigns/0c325871-d6b5-48e5-a19b-1f8f75a4839c", "https://example.org/a/b?x=1#y", "http://example.org/x"])
def test_ordinary_web_links_are_accepted(url):
    assert CA.validate_link(url) == url


@pytest.mark.parametrize("url", ["javascript:alert(1)", "data:text/html,<script>1</script>", "file:///C:/Windows/win.ini", "ftp://example.org/x", "//evil.example/x",
                                 "https://user:pw@example.org/", "https://", "not a url", "", "https://exa mple.org", "https://example.org/\nSet-Cookie: x=1", "https://" + "a" * 600 + ".com"])
def test_dangerous_or_malformed_links_are_refused(url):
    with pytest.raises(CA.LinkError):
        CA.validate_link(url)


def test_a_campaign_without_a_link_stays_unknown_and_can_be_given_one(session):
    session.add(models.Campaign(id="cmp_x", key="x", name="X")); session.commit()
    assert CA.campaign_dict(session, session.get(models.Campaign, "cmp_x"))["url"] is None
    CA.set_link(session, "cmp_x", "https://contentrewards.com/c/campaigns/abc"); session.commit()
    assert CA.campaign_dict(session, session.get(models.Campaign, "cmp_x"))["url"] == "https://contentrewards.com/c/campaigns/abc"


def test_backfill_uses_repository_metadata_only_for_known_campaigns(session):
    session.add(models.Campaign(id="cmp_serhant", key="serhant-insidedeal", name="S")); session.add(models.Campaign(id="cmp_unknown", key="mystery", name="M")); session.commit()
    CA.backfill_links(session); session.commit()
    assert session.get(models.Campaign, "cmp_serhant").url == "https://contentrewards.com/c/campaigns/0c325871-d6b5-48e5-a19b-1f8f75a4839c"
    assert session.get(models.Campaign, "cmp_unknown").url is None            # never invented
