"""Local-first security: bind to localhost, verify Host/Origin, a random session token in an HttpOnly SameSite=Strict cookie, and a custom header on writes."""
from __future__ import annotations
import hmac, secrets
from starlette.responses import JSONResponse
from .settings import Settings

COOKIE = "clipops_session"
CSRF_HEADER = "x-clipops"


def load_or_create_token(settings: Settings) -> str:
    settings.ensure_dirs()
    f = settings.token_file
    if f.exists() and f.read_text().strip():
        return f.read_text().strip()
    t = secrets.token_urlsafe(32)
    f.write_text(t)
    return t


def allowed_hosts(settings: Settings, extra: tuple[str, ...] = ()) -> set[str]:
    return {f"127.0.0.1:{settings.port}", f"localhost:{settings.port}", *extra}


def _err(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message}}, status_code=status)


class SecurityMiddleware:
    def __init__(self, app, settings: Settings, token: str, extra_hosts: tuple[str, ...] = ()):
        self.app, self.token, self.hosts = app, token, allowed_hosts(settings, extra_hosts)

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = {k.decode().lower(): v.decode() for k, v in scope["headers"]}
        path, method = scope["path"], scope["method"]
        resp = None
        if headers.get("host", "") not in self.hosts:
            resp = _err(403, "bad_host", "This service answers only on localhost.")
        elif method not in {"GET", "HEAD", "OPTIONS"}:
            origin = headers.get("origin")
            if origin and origin.split("://", 1)[-1] not in self.hosts:
                resp = _err(403, "bad_origin", "Cross-site request refused.")
            elif headers.get(CSRF_HEADER) != "1":
                resp = _err(403, "csrf", "Missing request header.")
        if resp is None and (path.startswith("/api/") or path.startswith("/media/")) and path != "/api/health":
            cookies = dict(p.strip().split("=", 1) for p in headers.get("cookie", "").split(";") if "=" in p)
            if not hmac.compare_digest(cookies.get(COOKIE, ""), self.token):
                resp = _err(401, "unauthenticated", "Open the app from the link printed when it started.")
        if resp is not None:
            return await resp(scope, receive, send)

        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                h = list(message.get("headers", []))
                h += [(b"x-content-type-options", b"nosniff"), (b"referrer-policy", b"no-referrer"), (b"x-frame-options", b"DENY"),
                      (b"content-security-policy", b"default-src 'self'; img-src 'self' data:; media-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'")]
                if path.startswith("/api/"):
                    h.append((b"cache-control", b"no-store"))
                message["headers"] = h
            await send(message)
        await self.app(scope, receive, send_with_headers)
