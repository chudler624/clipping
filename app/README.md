# Clip operations (local-first content operations app)

Local-first, human-in-the-loop. Campaigns (import by link or paste a brief) -> authorised source footage -> production (the engine finds moments and renders clips on this computer) -> Review (natural-language revisions, three headline options per clip, exact-version approval) -> Library -> Publish (packages you post by hand) -> submission deadlines, outcomes and money you receive.
Operational MVP status, per-capability evidence and the owner-defect regression checklist: `docs/operational-mvp-checklist.md`. Earlier milestone: `docs/implementation-report.md`.

The workspaces: **Today** (real counts, productions in progress, feedback box), **Campaigns** (add a campaign, open its workspace: requirements with provenance, source footage and authorisation, Start production), **Review**, **Library**, **Publish**, **Money**.

**Approving a clip in this app does not publish it.** Nothing is posted, submitted or sent anywhere; you publish by hand.

## Run it

```powershell
cd C:\dev\clipping-biz\app
.\.venv\Scripts\python.exe -m backend.run          # API + UI on http://127.0.0.1:8765 and the background worker; opens your browser signed in
.\.venv\Scripts\python.exe -m backend.run --no-browser
```

The first line it prints is a sign-in link (`/auth/<token>`). The token lives in `data\auth\session-token`; the link sets a local-only cookie. Without it every API and media request returns 401.
Ctrl+C stops both processes. Data (database, media registry, logs, job work files) is in `app\data` (git-ignored); versions are in `app\data\versions\<version id>\`.
Imported v35 clips are referenced in place and never copied or modified.

First time on a new copy: `.\.venv\Scripts\python.exe -m backend.importer` (it creates the database, then imports the 10 v35 clips as unapproved version 1 and queues a read-only check on each).
Rebuild the UI after editing it: `cd frontend; npm ci; npm run build`.

## Keyboard (Review)

`Space` play/pause, `<-` `->` one frame (30 per second), `Shift` + arrow one second, `Up`/`Down` previous/next clip, `C` add a note at the current time, `R` write a revision request, `Tab` moves through everything else. Everything also has a visible button.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest tests -q                  # unit + API + worker with a fake engine (isolated temp storage)
.\.venv\Scripts\python.exe -m pytest tests -q -m engine        # real engine: reproduces the P05 production hash (about 1 minute, writes only under a temp folder)
.\.venv\Scripts\python.exe e2e\run_e2e.py                      # real browser + real render on an isolated instance (app\data-e2e, port 8766)
.\.venv\Scripts\python.exe e2e\ops_proof.py                    # workflows A (owner-feedback corrections), B (intake), D (ready to post -> paid), E (restart); isolated, port 8768
.\.venv\Scripts\python.exe e2e\production_proof.py             # workflow C: UI-started production on real footage; isolated, port 8767; takes about an hour
.\.venv\Scripts\python.exe eval\run_interpreter_eval.py rules  # interpreter gold set
.\.venv\Scripts\python.exe eval\contrast.py                    # colour contrast of the design tokens
```
