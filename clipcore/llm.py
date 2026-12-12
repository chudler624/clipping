"""LLM clients: Ollama (native API, explicit num_ctx, truncation guard) and Anthropic (budget-guarded).

Standard library only. All network access goes through an injectable ``http`` callable
``(url, payload | None, headers, timeout) -> dict`` so tests never touch the network.
"""
from __future__ import annotations

import base64
import csv
import json
import math
import os
import socket
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

OLLAMA_HOST = "http://localhost:11434"
ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
ANTHROPIC_VERSION = "2023-06-01"
PRICES = {"claude-sonnet-5-5": (2.0, 10.0)}  # USD per million tokens (input, output); verified 2026-12-11
TRUNCATION_FRACTION = 0.98
CREDENTIAL_TARGET = "clipping-biz/anthropic"

HttpFn = Callable[[str, "dict | None", dict, float], dict]


class LLMError(RuntimeError):
    pass


class TruncationError(LLMError):
    """The server processed (almost) the whole context window: the prompt was probably truncated."""


class OutputTruncated(LLMError):
    """The answer stopped because it hit the output/context limit (done_reason == 'length')."""


class PromptTooLarge(LLMError):
    """The estimated prompt does not fit the requested context window; nothing was sent."""


class BudgetExceeded(LLMError):
    pass


class MissingKeyError(LLMError):
    pass


class LLMTimeout(LLMError):
    pass


class LLMConnectionError(LLMError):
    pass


@dataclass
class LLMResult:
    text: str
    model: str
    prompt_tokens: int
    output_tokens: int
    seconds: float
    usd: float
    settings: dict
    thinking: str = ""
    timings: dict = field(default_factory=dict)
    done_reason: str = ""


def estimate_tokens(text: str) -> int:
    """Conservative token estimate (3 characters per token) used for budgets and pre-flight checks."""
    return math.ceil(len(text) / 3)


def default_http(url: str, payload: "dict | None", headers: dict, timeout: float) -> dict:
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json", **headers},
                                 method="GET" if payload is None else "POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")[:500]
        raise LLMError(f"HTTP {e.code} from {url}: {body}") from None


def _post(url: str, payload: "dict | None", headers: dict, timeout: float, http: HttpFn,
          max_retries: int, backoff_s: float) -> dict:
    """POST with a bounded retry on connection failures only. Timeouts and HTTP errors are not retried."""
    attempt = 0
    while True:
        try:
            return http(url, payload, headers, timeout)
        except (socket.timeout, TimeoutError):
            raise LLMTimeout(f"no response within {timeout:.0f}s from {url}") from None
        except LLMError:
            raise
        except urllib.error.URLError as e:
            if isinstance(e.reason, (socket.timeout, TimeoutError)):
                raise LLMTimeout(f"no response within {timeout:.0f}s from {url}") from None
            if attempt >= max_retries:
                raise LLMConnectionError(f"cannot reach {url}: {e.reason}") from None
            attempt += 1
            time.sleep(backoff_s)


def ollama_chat(model: str, system: str, user: str, *, num_ctx: int, temperature: float, seed: int,
                think: "str | bool | None", schema: "dict | None" = None, keep_alive: "int | str" = "5m",
                max_output: "int | None" = None, timeout: float = 1800.0, max_retries: int = 1,
                backoff_s: float = 2.0, host: str = OLLAMA_HOST, http: "HttpFn | None" = None,
                preflight: bool = True, images: "list | None" = None) -> LLMResult:
    """One chat call to Ollama's native API. Raises PromptTooLarge before sending when the estimate cannot fit,
    and TruncationError after the call when the server's processed-prompt count fills the window."""
    http = http or default_http
    need = estimate_tokens(system + user) + (max_output or 0)
    if preflight and need > num_ctx:
        raise PromptTooLarge(f"estimated {estimate_tokens(system + user)} prompt + {max_output or 0} output tokens "
                             f"> num_ctx {num_ctx}")
    options = {"num_ctx": num_ctx, "temperature": temperature, "seed": seed}
    if max_output is not None:
        options["num_predict"] = max_output
    user_msg: dict = {"role": "user", "content": user}
    if images:  # vision models: base64 stills attached to the user message
        user_msg["images"] = [base64.b64encode(i if isinstance(i, bytes) else Path(i).read_bytes()).decode()
                              for i in images]
    payload: dict = {"model": model, "stream": False, "options": options, "keep_alive": keep_alive,
                     "messages": [{"role": "system", "content": system}, user_msg]}
    if think is not None:
        payload["think"] = think
    if schema is not None:
        payload["format"] = schema
    t0 = time.perf_counter()
    r = _post(f"{host}/api/chat", payload, {}, timeout, http, max_retries, backoff_s)
    wall = time.perf_counter() - t0
    msg = r.get("message") or {}
    prompt_tokens = int(r.get("prompt_eval_count", 0))
    if prompt_tokens >= TRUNCATION_FRACTION * num_ctx:
        raise TruncationError(f"{model}: processed {prompt_tokens} prompt tokens with num_ctx {num_ctx}; "
                              "the prompt was probably truncated. Raise num_ctx or shorten the input.")
    if r.get("done_reason") == "length":
        raise OutputTruncated(f"{model}: the answer was cut off at the length limit (num_ctx {num_ctx}, max_output "
                              f"{max_output}); raise them.")
    ns = lambda k: round(r.get(k, 0) / 1e9, 3)  # noqa: E731
    return LLMResult(
        text=msg.get("content", ""), model=model, prompt_tokens=prompt_tokens,
        output_tokens=int(r.get("eval_count", 0)), seconds=round(wall, 3), usd=0.0,
        settings={"model": model, "num_ctx": num_ctx, "temperature": temperature, "seed": seed, "think": think,
                  "max_output": max_output, "keep_alive": keep_alive, "structured": schema is not None},
        thinking=msg.get("thinking", "") or "",
        timings={"load_s": ns("load_duration"), "prompt_eval_s": ns("prompt_eval_duration"),
                 "eval_s": ns("eval_duration"), "total_s": ns("total_duration")},
        done_reason=r.get("done_reason", ""))


def unload(model: str, host: str = OLLAMA_HOST, http: "HttpFn | None" = None, timeout: float = 60.0) -> None:
    """Free the model's memory (keep_alive 0). Call before GPU transcription or rendering."""
    (http or default_http)(f"{host}/api/generate", {"model": model, "keep_alive": 0}, {}, timeout)


def ollama_ps(host: str = OLLAMA_HOST, http: "HttpFn | None" = None) -> list[dict]:
    """Loaded models with the share of each held in GPU memory (the rest is offloaded to system RAM)."""
    r = (http or default_http)(f"{host}/api/ps", None, {}, 10.0)
    out = []
    for m in r.get("models", []):
        size = m.get("size", 0) or 0
        out.append({"model": m["name"], "gpu_fraction": round((m.get("size_vram", 0) / size) if size else 0.0, 3),
                    "size_gb": round(size / 1e9, 2), "context_length": m.get("context_length")})
    return out


# ------------------------------------------------------------------------------------------- spending guard
LEDGER_COLUMNS = ["ts", "arm", "purpose", "model", "prompt_tokens", "output_tokens", "seconds", "usd"]


class Budget:
    """App-level hard cap on premium-model spend, persisted in a CSV ledger. A provider alert is not a cap."""

    def __init__(self, cap_usd: float, ledger: Path):
        self.cap_usd = cap_usd
        self.ledger = Path(ledger)

    def spent(self) -> float:
        if not self.ledger.exists():
            return 0.0
        with open(self.ledger, encoding="utf-8", newline="") as f:
            return round(sum(float(r["usd"]) for r in csv.DictReader(f)), 6)

    def check(self, estimated_usd: float) -> None:
        if self.spent() + estimated_usd > self.cap_usd:
            raise BudgetExceeded(f"spent ${self.spent():.4f} + estimated ${estimated_usd:.4f} would exceed "
                                 f"the ${self.cap_usd:.2f} cap; no request was made")

    def record(self, r: LLMResult, arm: str, purpose: str) -> None:
        new = not self.ledger.exists()
        self.ledger.parent.mkdir(parents=True, exist_ok=True)
        with open(self.ledger, "a", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            if new:
                w.writerow(LEDGER_COLUMNS)
            w.writerow([time.strftime("%Y-%m-%dT%H:%M:%S"), arm, purpose, r.model, r.prompt_tokens,
                        r.output_tokens, r.seconds, r.usd])


def read_windows_credential(target: str) -> "str | None":
    """Read a generic credential from Windows Credential Manager; None if absent or not on Windows."""
    if sys.platform != "win32":
        return None
    import ctypes
    from ctypes import wintypes

    class CREDENTIAL(ctypes.Structure):
        _fields_ = [("Flags", wintypes.DWORD), ("Type", wintypes.DWORD), ("TargetName", wintypes.LPWSTR),
                    ("Comment", wintypes.LPWSTR), ("LastWritten", wintypes.FILETIME),
                    ("CredentialBlobSize", wintypes.DWORD), ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)),
                    ("Persist", wintypes.DWORD), ("AttributeCount", wintypes.DWORD),
                    ("Attributes", ctypes.c_void_p), ("TargetAlias", wintypes.LPWSTR),
                    ("UserName", wintypes.LPWSTR)]

    adv = ctypes.windll.advapi32
    adv.CredReadW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                              ctypes.POINTER(ctypes.POINTER(CREDENTIAL))]
    pcred = ctypes.POINTER(CREDENTIAL)()
    if not adv.CredReadW(target, 1, 0, ctypes.byref(pcred)):  # 1 = CRED_TYPE_GENERIC
        return None
    try:
        blob = ctypes.string_at(pcred.contents.CredentialBlob, pcred.contents.CredentialBlobSize)
        return blob.decode("utf-16-le")
    finally:
        adv.CredFree(pcred)


def _default_key_lookup() -> "str | None":
    return os.environ.get("ANTHROPIC_API_KEY") or read_windows_credential(CREDENTIAL_TARGET)


def anthropic_chat(model: str, system: str, user: str, *, max_tokens: int, temperature: float, budget: Budget,
                   api_key: "str | None" = None, key_lookup: "Callable[[], str | None] | None" = None,
                   arm: str = "", purpose: str = "", timeout: float = 300.0, max_retries: int = 1,
                   backoff_s: float = 2.0, http: "HttpFn | None" = None,
                   estimate_override: "float | None" = None) -> LLMResult:
    """Premium-model call guarded by ``budget``: refuses before sending if the worst-case cost would pass the cap."""
    price_in, price_out = PRICES[model]  # KeyError for unpriced models: never call what we cannot cost
    est = estimate_override if estimate_override is not None else (
        estimate_tokens(system + user) * price_in / 1e6 + max_tokens * price_out / 1e6)
    budget.check(est)
    key = api_key or (key_lookup or _default_key_lookup)()
    if not key:
        raise MissingKeyError("No Anthropic key: set env ANTHROPIC_API_KEY or add a Windows Credential Manager "
                              f"generic credential named '{CREDENTIAL_TARGET}'.")
    payload = {"model": model, "max_tokens": max_tokens, "temperature": temperature, "system": system,
               "messages": [{"role": "user", "content": user}]}
    headers = {"x-api-key": key, "anthropic-version": ANTHROPIC_VERSION}
    t0 = time.perf_counter()
    try:
        r = _post(ANTHROPIC_URL, payload, headers, timeout, http or default_http, max_retries, backoff_s)
    except (LLMTimeout, LLMConnectionError):
        # The request may have been processed and billed even though no answer arrived: count the worst case.
        budget.record(LLMResult("", model, 0, 0, round(time.perf_counter() - t0, 3), round(est, 6),
                                {"model": model}), arm, f"{purpose} (unconfirmed: request may have been billed)")
        raise
    wall = time.perf_counter() - t0
    u = r.get("usage", {})
    inp, out = int(u.get("input_tokens", 0)), int(u.get("output_tokens", 0))
    text = "".join(b.get("text", "") for b in r.get("content", []) if b.get("type") == "text")
    res = LLMResult(text=text, model=model, prompt_tokens=inp, output_tokens=out, seconds=round(wall, 3),
                    usd=round(inp * price_in / 1e6 + out * price_out / 1e6, 6),
                    settings={"model": model, "max_tokens": max_tokens, "temperature": temperature},
                    done_reason=r.get("stop_reason", ""))
    budget.record(res, arm, purpose)
    return res
