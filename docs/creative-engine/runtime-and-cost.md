# Running the creative director without an attended session: headless Claude Code on your subscription (2026-12-17)

These are official pages, fetched today. Quotes are as returned by the fetch tool; re-open each URL before relying on the legal wording.

## Is scripted use on a subscription supported?

**The documented route is the subscription token for scripts.**
- https://code.claude.com/docs/en/authentication:
  > "For CI pipelines, scripts, or other environments where interactive browser login isn't available, generate a one-year OAuth token with `claude setup-token`." … "This token authenticates with your Claude subscription and requires a Pro, Max, Ultra, Team, or Enterprise plan."
- `CLAUDE_CODE_OAUTH_TOKEN` is listed as "for CI pipelines and scripts".
- Headless mode (https://code.claude.com/docs/en/headless):
  > "Add the `-p` (or `--print`) flag to any `claude` command to run it non-interactively."

**What the terms say.**
- Consumer Terms §3(7) forbid automated or scripted access:
  > "Except when you are accessing our Services via an Anthropic API Key or where we otherwise explicitly permit it"

  The authentication page's script wording above is the explicit permission that this exception refers to.
- https://code.claude.com/docs/en/legal-and-compliance:
  > "Advertised usage limits for Pro, Max, and Ultra plans assume ordinary, individual usage of Claude Code and the Agent SDK"

  > "Developers building products or services that interact with Claude's capabilities … should use API key authentication."

  > "Nor does it prevent an end user from signing in to the unmodified Claude Code binary with their own Claude subscription."
- Usage Policy: no resale or proxying, and no "services that route requests through consumer subscriptions".
- Agent SDK:
  > "Unless previously approved, Anthropic does not allow third party developers to offer claude.ai login … for their products".

  This is aimed at products offered to others. A tool used only by you is not covered by its wording.

**Assessment: arguably permitted, not explicitly confirmed for this exact case.** A local tool, for your own business, that calls the unmodified `claude` binary with your own `setup-token` is the closest fit to the documented script use.

It would not be permitted if:
- other people used it;
- the token were shared;
- the app were sold or offered as a service.

Still unknown:
- whether daily production volume stays within "ordinary, individual usage";
- your plan's exact 5-hour and weekly caps.

The support article confirms: "Pro and Max plans have a five-hour session limit and a weekly limit."

## Built, not enabled (`creative/provider.py`)

- **`session` (default, used for everything in this test):** an attended Claude Code session dispatches one subagent per stage. $0 extra.
- **`claude_cli`:** headless `claude -p --output-format json --model opus --permission-mode dontAsk --max-turns 30`, with the allowed tools restricted to `Read`, writing that stage's response file only, and running the validator command only.
  - **Refuses to run** if `ANTHROPIC_API_KEY` or `ANTHROPIC_AUTH_TOKEN` is set. The docs: "In non-interactive mode (`-p`), the key is always used when present", which would bill the API instead of the subscription.
  - **Never uses `--bare`**, which "doesn't use your claude.ai login".
  - Records the result's `total_cost_usd` (a client-side estimate, not billing), `usage`, turn count and duration per stage.
  - Disabled in config until you decide.
- **`anthropic_api`:** a stub, disabled. It needs your approval, a Console credential and a hard budget cap; `clipcore/llm.py` already has a spending ledger.

## To enable headless runs (your actions; nothing done)

1. Install the Claude Code CLI on PATH. Today it exists only inside the VS Code extension.
2. Run `claude setup-token` and store the token as `CLAUDE_CODE_OAUTH_TOKEN` for the worker only.
3. Make sure `ANTHROPIC_API_KEY` is not set for the worker.
4. Set `config/creative/provider.json` to `{"provider": "claude_cli", "claude_cli": {"enabled": true, "model": "opus"}}`.
5. Run 3–5 real clips, then watch `/status` and your plan usage. If daily volume hits the 5-hour or weekly limits, the API (with a cap) is the clean alternative.

## Measured consumption in this test

The `session` provider runs subagents inside this conversation. Their token counts are reported per stage in `docs/creative-engine/REPORT-v2.md`. Measured stage counts and durations are the best available estimate of plan usage. They are not billing data.
