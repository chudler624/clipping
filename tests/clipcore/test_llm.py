import csv
import socket
import urllib.error
from pathlib import Path

import pytest

from clipcore import llm
from clipcore.llm import (Budget, BudgetExceeded, LLMConnectionError, LLMResult, LLMTimeout, MissingKeyError,
                          PromptTooLarge, TruncationError, anthropic_chat, estimate_tokens, ollama_chat,
                          ollama_ps, unload)


def ollama_reply(content="{}", prompt_tokens=100, **kw):
    r = {"message": {"role": "assistant", "content": content, "thinking": kw.pop("thinking", "")},
         "done": True, "done_reason": "stop", "total_duration": 5_000_000_000, "load_duration": 1_000_000_000,
         "prompt_eval_count": prompt_tokens, "prompt_eval_duration": 2_000_000_000,
         "eval_count": 50, "eval_duration": 2_000_000_000}
    r.update(kw)
    return r


class FakeHttp:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, url, payload, headers, timeout):
        self.calls.append({"url": url, "payload": payload, "headers": headers, "timeout": timeout})
        r = self.replies.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


def test_ollama_payload_sets_num_ctx_seed_temperature_think_format_keepalive():
    http = FakeHttp([ollama_reply()])
    schema = {"type": "object"}
    ollama_chat("gpt-oss:20b", "sys", "user", num_ctx=32768, temperature=0.2, seed=7, think="low",
                schema=schema, keep_alive="5m", max_output=1500, http=http)
    c = http.calls[0]
    assert c["url"] == "http://localhost:11434/api/chat"
    p = c["payload"]
    assert p["stream"] is False and p["model"] == "gpt-oss:20b"
    assert p["options"] == {"num_ctx": 32768, "temperature": 0.2, "seed": 7, "num_predict": 1500}
    assert p["think"] == "low" and p["format"] == schema and p["keep_alive"] == "5m"
    assert p["messages"] == [{"role": "system", "content": "sys"}, {"role": "user", "content": "user"}]


def test_ollama_result_has_tokens_timings_and_zero_cost():
    http = FakeHttp([ollama_reply("hello", prompt_tokens=1234, thinking="hmm")])
    r = ollama_chat("m", "s", "u", num_ctx=8192, temperature=0.0, seed=1, think=None, http=http)
    assert isinstance(r, LLMResult)
    assert r.text == "hello" and r.thinking == "hmm"
    assert r.prompt_tokens == 1234 and r.output_tokens == 50 and r.usd == 0.0
    assert r.timings == {"load_s": 1.0, "prompt_eval_s": 2.0, "eval_s": 2.0, "total_s": 5.0}
    assert r.settings["num_ctx"] == 8192 and r.settings["model"] == "m"


def test_truncation_error_when_prompt_fills_context():
    http = FakeHttp([ollama_reply(prompt_tokens=4090)])
    with pytest.raises(TruncationError):
        ollama_chat("m", "s", "u", num_ctx=4096, temperature=0, seed=1, think=None, http=http)


def test_no_truncation_error_below_threshold():
    http = FakeHttp([ollama_reply(prompt_tokens=4000)])
    ollama_chat("m", "s", "u", num_ctx=4096, temperature=0, seed=1, think=None, http=http)


def test_prompt_too_large_detected_before_calling_server():
    http = FakeHttp([ollama_reply()])
    big = "x" * 30000  # ~10k estimated tokens
    with pytest.raises(PromptTooLarge):
        ollama_chat("m", "s", big, num_ctx=4096, temperature=0, seed=1, think=None, http=http)
    assert http.calls == []


def test_estimate_tokens_is_ceil_chars_over_three():
    assert estimate_tokens("abcd") == 2 and estimate_tokens("") == 0 and estimate_tokens("abc") == 1


def test_timeout_is_passed_and_wrapped():
    http = FakeHttp([socket.timeout("timed out")])
    with pytest.raises(LLMTimeout):
        ollama_chat("m", "s", "u", num_ctx=4096, temperature=0, seed=1, think=None, timeout=12.5, http=http)
    assert http.calls[0]["timeout"] == 12.5


def test_connection_error_retried_once_then_succeeds():
    http = FakeHttp([urllib.error.URLError("refused"), ollama_reply()])
    r = ollama_chat("m", "s", "u", num_ctx=4096, temperature=0, seed=1, think=None, http=http,
                    max_retries=1, backoff_s=0)
    assert len(http.calls) == 2 and r.text == "{}"


def test_connection_error_raises_after_retries_exhausted():
    http = FakeHttp([urllib.error.URLError("refused")] * 3)
    with pytest.raises(LLMConnectionError):
        ollama_chat("m", "s", "u", num_ctx=4096, temperature=0, seed=1, think=None, http=http,
                    max_retries=1, backoff_s=0)
    assert len(http.calls) == 2


def test_unload_sends_keep_alive_zero():
    http = FakeHttp([{"done": True}])
    unload("gpt-oss:20b", http=http)
    p = http.calls[0]["payload"]
    assert p["keep_alive"] == 0 and p["model"] == "gpt-oss:20b" and http.calls[0]["url"].endswith("/api/generate")


def test_ollama_ps_reports_gpu_fraction():
    http = FakeHttp([{"models": [{"name": "gpt-oss:20b", "size": 14_000_000_000, "size_vram": 7_000_000_000,
                                  "context_length": 32768}]}])
    ps = ollama_ps(http=http)
    assert http.calls[0]["payload"] is None and http.calls[0]["url"].endswith("/api/ps")
    assert ps == [{"model": "gpt-oss:20b", "gpu_fraction": 0.5, "size_gb": 14.0, "context_length": 32768}]


# ---- Anthropic (premium) client: mocked HTTP only; no real calls in tests ----------------------------------
def anthropic_reply(inp=1_000_000, out=100_000, text="{}"):
    return {"content": [{"type": "text", "text": text}], "usage": {"input_tokens": inp, "output_tokens": out}}


def test_anthropic_cost_computed_from_usage(tmp_path):
    b = Budget(9.5, tmp_path / "ledger.csv")
    r = anthropic_chat("claude-sonnet-5-5", "s", "u", max_tokens=100, temperature=0.2, budget=b,
                       api_key="k", http=FakeHttp([anthropic_reply()]), estimate_override=0.01)
    assert r.usd == pytest.approx(3.00) and r.prompt_tokens == 1_000_000 and r.output_tokens == 100_000


def test_anthropic_payload_and_headers(tmp_path):
    b = Budget(9.5, tmp_path / "l.csv")
    http = FakeHttp([anthropic_reply(10, 5)])
    anthropic_chat("claude-sonnet-5-5", "sys", "usr", max_tokens=300, temperature=0.2, budget=b, api_key="KEY",
                   http=http)
    c = http.calls[0]
    assert c["url"] == "https://api.anthropic.com/v1/messages"
    assert c["headers"]["x-api-key"] == "KEY" and c["headers"]["anthropic-version"] == "2023-06-01"
    assert c["payload"]["system"] == "sys" and c["payload"]["max_tokens"] == 300
    assert c["payload"]["messages"] == [{"role": "user", "content": "usr"}]


def test_budget_blocks_call_that_would_exceed_cap_and_makes_no_request(tmp_path):
    ledger = tmp_path / "l.csv"
    b = Budget(9.50, ledger)
    b.record(LLMResult("", "claude-sonnet-5-5", 0, 0, 0.0, 9.40, {}), arm="E", purpose="x")
    http = FakeHttp([anthropic_reply()])
    with pytest.raises(BudgetExceeded):
        anthropic_chat("claude-sonnet-5-5", "s", "u", max_tokens=100, temperature=0, budget=b, api_key="k",
                       http=http, estimate_override=0.20)
    assert http.calls == []


def test_budget_estimate_uses_prompt_size_and_max_tokens(tmp_path):
    b = Budget(0.0001, tmp_path / "l.csv")  # tiny cap: any real call must be refused
    http = FakeHttp([anthropic_reply()])
    with pytest.raises(BudgetExceeded):
        anthropic_chat("claude-sonnet-5-5", "s", "u" * 3000, max_tokens=1000, temperature=0, budget=b,
                       api_key="k", http=http)
    assert http.calls == []


def test_budget_record_appends_ledger_row_and_spent_sums(tmp_path):
    ledger = tmp_path / "l.csv"
    b = Budget(9.5, ledger)
    b.record(LLMResult("", "claude-sonnet-5-5", 10, 5, 1.2, 0.25, {}), arm="E", purpose="select")
    b.record(LLMResult("", "claude-sonnet-5-5", 10, 5, 1.2, 0.50, {}), arm="E", purpose="select")
    rows = list(csv.DictReader(open(ledger, encoding="utf-8")))
    assert len(rows) == 2 and rows[0]["arm"] == "E" and rows[0]["model"] == "claude-sonnet-5-5"
    assert b.spent() == pytest.approx(0.75)
    assert Budget(9.5, ledger).spent() == pytest.approx(0.75)  # persisted across instances


def test_missing_api_key_raises_clear_error(tmp_path, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    b = Budget(9.5, tmp_path / "l.csv")
    with pytest.raises(MissingKeyError) as e:
        anthropic_chat("claude-sonnet-5-5", "s", "u", max_tokens=10, temperature=0, budget=b,
                       key_lookup=lambda: None, http=FakeHttp([]))
    assert "ANTHROPIC_API_KEY" in str(e.value) and "clipping-biz/anthropic" in str(e.value)


def test_unknown_model_price_is_refused(tmp_path):
    b = Budget(9.5, tmp_path / "l.csv")
    with pytest.raises(KeyError):
        anthropic_chat("claude-unknown", "s", "u", max_tokens=10, temperature=0, budget=b, api_key="k",
                       http=FakeHttp([]))


def test_real_http_is_not_used_when_http_injected_and_credential_lookup_is_safe():
    # reading a credential that does not exist must return None, never raise
    assert llm.read_windows_credential("clipping-biz/definitely-not-present") is None


def test_ollama_images_are_attached_base64_to_the_user_message(tmp_path):
    import base64
    img = tmp_path / "f.jpg"
    img.write_bytes(b"\xff\xd8fakejpeg")
    http = FakeHttp([ollama_reply()])
    ollama_chat("qwen3.5:9b", "s", "describe", num_ctx=8192, temperature=0, seed=1, think=False, images=[img],
                http=http)
    user = http.calls[0]["payload"]["messages"][1]
    assert user["images"] == [base64.b64encode(b"\xff\xd8fakejpeg").decode()] and user["content"] == "describe"


# ---- review fix #2: truncation / output-length guards -------------------------------------------------------------
def test_preflight_counts_the_output_budget_too():
    http = FakeHttp([ollama_reply()])
    prompt = "x" * 6000                                   # ~2000 estimated tokens
    with pytest.raises(PromptTooLarge):
        ollama_chat("m", "s", prompt, num_ctx=4096, temperature=0, seed=1, think=None, max_output=3000, http=http)
    assert http.calls == []


def test_output_cut_off_by_the_length_limit_raises():
    http = FakeHttp([ollama_reply('{"picks": [', done_reason="length")])
    with pytest.raises(llm.OutputTruncated):
        ollama_chat("m", "s", "u", num_ctx=8192, temperature=0, seed=1, think=None, max_output=100, http=http)


# ---- review fix #4: spending guard ---------------------------------------------------------------------------------
def test_timed_out_paid_call_records_the_worst_case_estimate_in_the_ledger(tmp_path):
    ledger = tmp_path / "l.csv"
    b = Budget(9.5, ledger)
    with pytest.raises(LLMTimeout):
        anthropic_chat("claude-sonnet-5-5", "s", "u", max_tokens=100, temperature=0, budget=b, api_key="k",
                       http=FakeHttp([socket.timeout("t")]), estimate_override=0.07, arm="E", purpose="select")
    rows = list(csv.DictReader(open(ledger, encoding="utf-8")))
    assert len(rows) == 1 and float(rows[0]["usd"]) == 0.07 and "unconfirmed" in rows[0]["purpose"]


def test_connection_failure_on_a_paid_call_also_records_the_estimate(tmp_path):
    ledger = tmp_path / "l.csv"
    b = Budget(9.5, ledger)
    with pytest.raises(LLMConnectionError):
        anthropic_chat("claude-sonnet-5-5", "s", "u", max_tokens=100, temperature=0, budget=b, api_key="k",
                       http=FakeHttp([urllib.error.URLError("x")] * 3), estimate_override=0.07, max_retries=1,
                       backoff_s=0)
    assert Budget(9.5, ledger).spent() == pytest.approx(0.07)
