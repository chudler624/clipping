# Dependency decisions (P12)

Rule applied: standard, free, maintained, permissively licensed; versions pinned; installs project-local; nothing global changed.

## Python (`app/.venv`, Python 3.12 via uv, `app/requirements.lock`, 27 pins)

| Package | Pin | Why | Licence |
|---|---|---|---|
| FastAPI / Starlette | 0.168.1 / 1.10.0 | API, SSE, Range file responses | MIT / BSD-3 |
| uvicorn | 0.57.0 | local ASGI server | BSD-3 |
| Pydantic | 2.14.4 | request/response validation | MIT |
| SQLAlchemy / Alembic | 2.1.10 / 1.20.1 | ORM and migrations (SQLite WAL) | MIT |
| httpx | 0.29.0 | test client only | BSD-3 |
| pytest | 9.2.0 | tests | MIT |

The adapter and engine scripts add **no** dependencies; they run in the project's existing venv. The Ollama client is `urllib` (no package).
`uv` itself is installed project-local at `C:\dev\tools\uv\uv.exe`. Licences of all 27 pins are MIT, BSD, ISC or Apache-2.0.

## Frontend (`app/frontend`, `package-lock.json`, all exact versions)

react / react-dom 19.3.1, @radix-ui/react-tabs 1.2.4, lucide-react 1.91.0, clsx 2.1.1; build: vite 8.4.3, @vitejs/plugin-react 6.3.1,
typescript 7.0.2, tailwindcss + @tailwindcss/vite 4.3.5. `npm audit`: 0 vulnerabilities at install time. Fonts are system fonts (Bahnschrift, Segoe UI): nothing is fetched at run time.

## Test tooling (not part of the app)

Playwright is the globally installed copy already present on this machine (`npm root -g`); the e2e scripts only `require` it. Nothing was added to the app's lockfiles for it.

## Deliberately not added

Redis, Celery, Docker, any cloud SDK, any analytics, any paid-API client, shadcn code generation (Radix Tabs is the only Radix primitive needed so far).
Anthropic access is not installed or configured; `settings.external_ai_enabled` is `False` and no code path reads Claude Code credentials.
