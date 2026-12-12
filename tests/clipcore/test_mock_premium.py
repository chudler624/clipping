from pathlib import Path

from clipcore import selection as S
from clipcore.mock_premium import MockPremium
from tests.clipcore.test_selection import PACK, make_pool


def test_mock_passes_basic_contract():
    s = S.run_arm("E", "basic", MockPremium(), make_pool(8), brief="", k=3, pack=PACK, retries=0)
    assert s.ok and len(s.picks) == 3 and s.calls[0]["model"] == "mock-premium" and s.calls[0]["usd"] == 0.0


def test_mock_passes_skilled_contract_with_verifiable_quotes():
    s = S.run_arm("E", "skilled", MockPremium(), make_pool(8), brief="", k=3, pack=PACK, retries=0)
    assert s.ok and len(s.picks) == 3
    assert s.settings["quote_check"]["found"] == s.settings["quote_check"]["total"] > 0


def test_mock_passes_staged_contract():
    s = S.run_arm("E", "skilled", MockPremium(), make_pool(50), brief="", k=3, pack=PACK, retries=0, batch_size=20)
    assert s.ok and s.settings["staged"] is True and len(s.picks) == 3


def test_mock_is_deterministic():
    a = S.run_arm("E", "basic", MockPremium(), make_pool(8), brief="", k=3, pack=PACK, retries=0)
    b = S.run_arm("E", "basic", MockPremium(), make_pool(8), brief="", k=3, pack=PACK, retries=0)
    assert [p["id"] for p in a.picks] == [p["id"] for p in b.picks]
