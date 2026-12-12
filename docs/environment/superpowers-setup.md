# Superpowers setup (project-local)

Installed 2026-12-11 by manual copy because `/plugin` was unavailable.

- Source: https://github.com/obra/superpowers (Jesse Vincent / Prime Radiant), MIT
- Version: 7.1.0
- Upstream commit: `522986dabe61efd8bee711a6ffe30df679cf6195` (2026-12-11)
- Every installed file is byte-identical to that commit (verified by git blob hash).
- Location: `.claude/skills/` in this project only. Global `~/.claude` and the Presto skills were not modified.
- Machine-readable provenance: `.claude/skills/.superpowers-install-manifest.json`

## Installed skills (11)

| Skill | Role in the workflow | Supporting files |
|---|---|---|
| brainstorming | 1. Design before building (hard approval gate) | visual-companion.md, builder-check-prompt.md, scripts/ (optional local browser server) |
| writing-plans | 2. Turn approved design into a task plan | none |
| using-git-worktrees | 3. Isolated workspace before execution | none |
| executing-plans | 4a. Inline execution (cheaper) | scripts/task-start, task-done |
| subagent-driven-development | 4b. Subagent per task + reviews (thorough) | prompts, references/, scripts/ (sdd-repo, sdd-workspace, task-brief, review-package) |
| test-driven-development | 5. Red/green discipline during execution | writing-good-tests.md |
| requesting-code-review | 6. Final whole-branch review template | code-reviewer.md |
| finishing-a-development-branch | 7. Merge / PR / keep decision | none |
| systematic-debugging | On any bug or failure | root-cause-tracing.md, defense-in-depth.md, condition-based-waiting.md (+ example .ts), find-polluter.sh |
| verification-before-completion | Before any "done/passing" claim | none |
| dispatching-parallel-agents | 2+ independent investigations | none |

`requesting-code-review` and `finishing-a-development-branch` were not in the original ask of four.
They were added because `executing-plans` and SDD's final review load `code-reviewer.md` and both execution
paths end by invoking `finishing-a-development-branch`; without them a plan stalls at its last step.

## Invoking skills

No hooks are installed, so nothing is injected automatically. Invoke explicitly, e.g. "use the brainstorming skill".
Skill text says `superpowers:<name>`; the harness only accepts the plain `<name>` (tested: the prefixed form is rejected).

Typical flow: brainstorming -> writing-plans -> (choose) executing-plans OR subagent-driven-development -> finishing-a-development-branch.

## Configuration changes (all project-scoped)

| File | Purpose |
|---|---|
| `.claude/skills/*` | the 11 skills + provenance manifest |
| `.claude/settings.json` | `env.SUPERPOWERS_DISABLE_TELEMETRY=1` (disables the logo/version beacon in brainstorming's visual companion) |
| `.gitignore` | excludes secrets, footage, downloads, renders, model weights, local DBs, temp/cache, `.superpowers/` scratch, worktree dirs |
| `.gitattributes` | pins LF for skills/scripts (this machine has `core.autocrlf=true`, which would break the bash scripts in fresh worktree checkouts) |
| `.git/` | local repo, branch `main`, no commits, no remote |

`docs/superpowers/` (specs, plans) is tracked. `.superpowers/` (brainstorm sessions with an access token, SDD ledgers) is ignored.

## Not installed, on purpose

- Hooks (`session-start`): would edit settings and inject `using-superpowers` into every session.
- `using-superpowers`, `receiving-code-review`, `writing-skills`, `diagnosing-superpowers`, plugin manifests for other harnesses.

## Known limitations

1. **Unresolved references (2, non-blocking):** `executing-plans` mentions `../using-superpowers/references/` (only for harnesses with no subagent tool);
   `test-driven-development/writing-good-tests.md` mentions `writing-skills` (a pointer). 110 references were checked; no others are missing.
2. **First commit required.** `sdd-repo`, `task-start`, worktrees and `EnterWorktree` all need at least one commit. Skills and settings are untracked
   until committed, so a worktree checkout will NOT contain them. Commit `.gitignore`, `.gitattributes`, `.claude/`, `docs/` first.
3. **Autonomy:** `executing-plans` and `subagent-driven-development` run all tasks without check-ins, stopping only for destructive actions,
   security-sensitive actions, outside-worktree side effects (merge/push/publish), or a broken plan. They do not know about paid MCP tools
   (e.g. Higgsfield credits). State spending limits in the brief.
4. **Auto dependency install:** `using-git-worktrees` Step 2 auto-runs `npm install` / `pip install -r requirements.txt` / `cargo build` etc.
   when those manifests exist. Review any dependency list before approving a worktree setup.
5. **OneDrive:** the project lives under OneDrive. `.git/` inside OneDrive can sync-conflict or corrupt, and `.worktrees/` plus media would sync too.
   Consider moving the project outside OneDrive (or excluding it) before heavy work.
6. **Visual companion** (`brainstorming/scripts/`) was reviewed, never run. It needs bash + Node (both present), binds 127.0.0.1 with a session token.
7. **Windows:** scripts are run as `bash <script>` in Git Bash; parse-checked with `bash -n` / `node --check` only, never executed.

## Update / remove

- Update: re-clone upstream, review the diff, copy over, re-verify hashes, update the manifest.
- Remove: delete the 11 folders under `.claude/skills/` and the manifest; delete the `env` entry in `.claude/settings.json`.
