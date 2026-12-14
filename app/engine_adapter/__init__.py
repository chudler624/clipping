"""JSON-in / JSON-out adapter between the content-operations app and the clipping engine.

The adapter is stdlib-only and runs as a separate process (one per job). The engine modules it drives rebind module globals, so they are
never imported into the web process. See platform-plan/04-architecture.md and app/docs/engine-adapter-contract.md.
"""
CONTRACT = "engine-adapter/1"
