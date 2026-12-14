# Engine adapter contract `engine-adapter/1`

The adapter is the only way the application touches the clipping engine. It is a command-line program, not a library: the worker starts one
process per job, so the engine's global state (`SR.bind()`, `V3.YAML_V3`, `SR.RUNTIME_SPEC`) never enters the web server.

```
C:\dev\clipping-biz\.venv\Scripts\python.exe -m engine_adapter <command> --storage-root <app\data> --request <request.json> [--out <file>]
```

* **stdin** is unused. **stdout** carries JSON lines only: `{"event":"stage",...}` progress lines, then exactly one `{"event":"result",...}`.
  Engine prints are redirected to stderr, which is kept as a log.
* **Exit codes:** `0` ok, `1` failed (render or check error), `2` rejected (the request broke the contract; nothing was run).
* Standard library only. It runs in the project's own `.venv`; Clipsmith itself runs in its own venv, started by the engine as it always was.

## Commands

| Command | Request fields | Result |
|---|---|---|
| `render-version` | `contract, command, request_id, profile, preset, out_dir, spec{start_k,end_k,payoff_k,headline,emphasis}` | `status: rendered`, `mp4, sha256, bytes, duration_s, plan{...}, headline, emphasis, preset, preset_sha256, engine{project_head,fork_head}, artifacts{...}, wall_s` |
| `verify-version` | `contract, command, request_id, profile, mp4, engine_dir, out_file, expected, prefs` | `status: verified`, per-measurement results (ffprobe, file gate, watermark, loudness, QA, SRT/ASS text); the application turns these into check rows |
| `sentences` | `contract, command, request_id, profile` | `{profile, campaign_key, aliases, sentences[]}` (the transcript the engine cuts on) |

Unknown fields are rejected at every level. `profile` selects a frozen engine profile (`serhant-v35`: prepared transcript folder, campaign spec,
source video, preset `serhant-v4`, watermark position).

## Safety rules enforced by `contract.py` (all covered by `tests/test_contract.py`)

* `out_dir` must be absolute, contain no `..`, resolve **inside the application storage root**, must **not exist** (a version folder is written once),
  and must not be inside a protected production or code folder (`runs, campaigns, config, docs, clipcore, scripts, skills, tests, tracker, ops, assets, env, tools`).
* Headline: 1-120 characters, one line, no control characters. At most 8 emphasis words. `headline_layout` is not accepted.
* Sentence boundaries are whole transcript sentences only (`start_k <= end_k`). A cut can never begin or end mid-word.
* Before any render the adapter checks that the headline is grounded in the clip's own words (the engine's `editorial.ground`); an ungrounded claim is a
  rejected request, not a render.
* The adapter never passes `force` to the engine and never deletes anything outside its own `out_dir`. The engine's `render_one` deletes its own work
  folder first, so the adapter points it at `out_dir/engine`, a folder that did not exist a moment earlier.
* `SR.RUNTIME_SPEC` (which `SR.setup()` rewrites, by default `runs/v33/serhant/serhant-run-spec.json`) is redirected into the version folder.

## Result of a real run (P05, headline revision)

`status: rendered`, 39.03 s, sha256 `bc6a5d6fbc99...`, plan 2935.07 to 2974.33 (sentence lines 715 to 725), preset `serhant-v4` unchanged, engine commits recorded in
the result so a version can always be traced to the code that made it. The application registers a version only after render **and** verify have both succeeded.

## Reproducibility proof

`render-version` with the original P05 spec reproduces the production render **byte for byte** (sha256 `32472337a912...`, 21,283,849 bytes). That equality is what makes
"the original is unchanged and the new version differs only by the requested change" a testable statement. It is not guaranteed for other machines or encoder versions.
