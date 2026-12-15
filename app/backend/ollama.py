"""One small client for the local Ollama server. Localhost only (the base URL is a constant, never taken from a request), schema-constrained
JSON, explicit num_ctx (Ollama's default here is 4096), temperature controlled by the caller. Errors are classified so the UI can say what happened."""
from __future__ import annotations
import json, urllib.error, urllib.request

BASE_URL = "http://127.0.0.1:11434"


class ModelUnavailable(RuntimeError):
    """Ollama is not running, the model is not installed, or it timed out."""


class BadModelOutput(RuntimeError):
    """The model answered, but not with JSON in the requested shape."""


def chat_json(model: str, system: str, user: str, schema: dict, *, num_ctx: int = 8192, num_predict: int = 900, temperature: float = 0.0, seed: int = 7, timeout: float = 240.0) -> dict:
    body = {"model": model, "stream": False, "format": schema, "think": False,
            "options": {"temperature": temperature, "num_ctx": num_ctx, "num_predict": num_predict, "seed": seed},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    rq = urllib.request.Request(BASE_URL + "/api/chat", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(rq, timeout=timeout) as r:
            msg = json.loads(r.read())["message"]["content"]
    except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
        raise ModelUnavailable(f"{type(e).__name__}: {e}") from e
    try:
        out = json.loads(msg)
    except json.JSONDecodeError as e:
        raise BadModelOutput(f"not JSON: {msg[:120]!r}") from e
    if not isinstance(out, dict):
        raise BadModelOutput("expected a JSON object")
    return out


def describe_image(model: str, image_path: str, prompt: str, schema: dict, *, num_ctx: int = 4096, num_predict: int = 300, timeout: float = 240.0) -> dict:
    """Ask a LOCAL vision model about one still image (base64 over localhost; nothing leaves the machine). Schema-constrained JSON, temperature 0."""
    import base64
    with open(image_path, "rb") as f:
        img = base64.b64encode(f.read()).decode()
    body = {"model": model, "stream": False, "format": schema, "think": False, "options": {"temperature": 0.0, "num_ctx": num_ctx, "num_predict": num_predict, "seed": 7},
            "messages": [{"role": "user", "content": prompt, "images": [img]}]}
    rq = urllib.request.Request(BASE_URL + "/api/chat", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(rq, timeout=timeout) as r:
            msg = json.loads(r.read())["message"]["content"]
    except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
        raise ModelUnavailable(f"{type(e).__name__}: {e}") from e
    try:
        out = json.loads(msg)
    except json.JSONDecodeError as e:
        raise BadModelOutput(f"not JSON: {msg[:120]!r}") from e
    if not isinstance(out, dict):
        raise BadModelOutput("expected a JSON object")
    return out


def installed_models(timeout: float = 3.0) -> list[str]:
    try:
        with urllib.request.urlopen(BASE_URL + "/api/tags", timeout=timeout) as r:
            return [m["name"] for m in json.loads(r.read()).get("models", [])]
    except Exception:
        return []
