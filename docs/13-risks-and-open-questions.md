# 13 — Risks, Open Questions & Decisions Requiring Approval

> Revised after the Stage D adversarial review and the Stage F fact-checks (2026-12-11).

## 1. Decisions requiring the owner's approval (most important first)

| # | Decision | Recommendation | Why it needs the owner |
|---|---|---|---|
| **D1** | **Strategy:** start a market test within ~3 days using a commercial tool (no custom code), run a small PoC in parallel, and decide with cohort-based gates (day 14 / 28 / ~45). Don't build the platform described in the brief | **Approve** | Changes the brief's sequence. The research says distribution, not production, is the binding constraint ([02](02-market-research.md)) |
| **D2** | **Track B, with targets:** by day 30, 20 podcast pitches, ≥ 3 replies, ≥ 1 pilot conversation; ask 5 Presto Web Studio clients about 4–8 reels/month. About 15–20 min/day, inside the 90-minute budget | **Recommended.** By the plan's own numbers, retainers may pay 2–5× more per hour than clipping | Only the owner can sell |
| **D3** | **Clipsmith spike (≤ 4 h):** install into an isolated Python 3.12 venv, run its test suite, a 60 s transcription and a 5-minute end-to-end render. Fork and pin `9712f306` **only if it passes** | **Approve the spike; the fork follows automatically on pass** | First execution of third-party code |
| **D4** | **Spend:** OpusClip Starter $15/month for the market test (a paid plan is required for commercial use, verified); Anthropic API key with a **$25 cap**. Total ≈ $41–57 incl. a possible second OpusClip month; cancel OpusClip once the pipeline takes over to stay ≤ $50 | **Approve** | Subscription + paid API |
| **D5** | **Installs for the spike:** `uv` (installed from its official release, not via `irm … \| iex`), Python 3.12, Clipsmith's locked requirements (faster-whisper, CTranslate2, OpenCV-headless, onnxruntime, numpy, PyYAML, requests, yt-dlp, …), NVIDIA CUDA 12 / cuDNN 9 runtime wheels if needed, and model downloads (Whisper large-v3-turbo ≈ 1.6 GB, YuNet, WeSpeaker ResNet34, MiniLM, CED-tiny). Licenses of the last three are read before download | **Approve with D3** | Dependency installation |
| **D6** | **Move the project** to `C:\dev\clipping-biz` (outside OneDrive) and make the **first local git commit** of planning docs + skills | **Approve** | File locations; first commit |
| **D7** | **Niche, accounts and identity:** after the Phase 0 brief survey (≥ 5 fresh open-join campaigns in 7 days, briefs allow new accounts), create 1 TikTok, 1 YouTube, 1 Instagram Professional account by hand with one consistent niche identity, linked to one Content Rewards account | Proposed niche: **business / tech / entrepreneurship podcasts, excluding finance and investing** (TikTok restricts financial-services branded content; OpusClip bans "get rich quick" content) | Identity, accounts and niche are business decisions |
| **D8** | YouTube Data API key | **Defer.** No PoC test needs it (the creator-Shorts ranking backtest is deferred for lack of a compliant transcript source) | — |
| **D9** | **Disclosure standard:** on-screen `#ad · paid promotion` in the first seconds + caption starting with `#ad` on every paid clip; platform paid-promotion toggles where available and compatible with the brief (Instagram's partnership label unverified) | **Approve** | Legal/compliance posture |
| **D10** | **Manual posting and submission** throughout validation; no publishing APIs or schedulers until G2b | **Approve** | Defines the daily routine |
| **D11** | **Validation intensity:** ~90 min/day for up to ~45 days, with a day-14 early stop if distribution clearly fails (limits the downside to ~35–40 h) | **Approve**, or choose a lighter 2-edit/day version (~60–70 min/day; slower evidence) | Owner's time |
| **D12** | *Optional:* a one-off $50–150 critique of our first 10–20 clips by a working clipper | Worth it if the budget allows; it buys the expert judgment the owner lacks. Exceeds the $50 cap | Spend above the stated limit |
| **D13** | **Facts only you know:** country of residence (tax/KYC), whether to reuse any existing social accounts, and whether to post under your name or a brand name | — | Affects setup |

## 2. Risk register

Likelihood and impact: **H**igh / **M**edium / **L**ow.

| # | Risk | L | I | Mitigation | Trigger |
|---|---|---|---|---|---|
| R1 | **New-account posts don't clear payout minimums** (median new post ≈ 500–1,400 views vs ≈ 2,000 minimum) | H | H | Measure from day 1; fresh campaigns; ramp; **positive-control arm** separates distribution from selection | Day-14 early-warning rule |
| R2 | **Originality suppression of clip accounts** (YouTube Oct 2026, Instagram Apr 2026, TikTok) | M–H | H | **Editorial transformation features** (context card, setup→payoff, series framing, per-platform variants), not effects; consistent niche identity; track % non-followers and Shorts-feed share | Non-follower reach collapsing; any originality flag |
| R3 | **Budgets drain within days; ≈ 50–615 competing clippers per podcast campaign** | H | M | Join only < 72 h old or > 50% budget left; re-check before submission; stress scenario in [10](10-financial-model.md) | Budget-exhausted approvals paying $0 |
| R4 | **Payout delays, clawbacks, fraud flags, non-appealable rejections** | M | M | Count only received money; settlement test (≤ 17 days); never buy engagement | Received < 80% of approved |
| R5 | **Single-marketplace dependence** (Content Rewards ≈ 83% of tracked campaigns) | M | H | Track B; watch Vyro/X | Fee/terms change; supply drop |
| R6 | **LLM ranking no better than random** | H | M | LLM as gatekeeper; E1 pipeline-vs-random test; keep OpusClip picks if E1 fails | E1 Must bar fails twice |
| R7 | **Clipsmith fails or is immature** (3 weeks old, 1 maintainer, 34 open issues, never executed by us) | M | M (low for the business test) | ≤ 4 h spike with pass criteria; market test doesn't depend on it; fallback stays OpusClip | Spike fails |
| R8 | **CTranslate2 on Blackwell under Windows** | M | M | 60 s smoke test inside the spike; fallbacks CPU int8 overnight or whisper.cpp | Smoke test fails |
| R9 | **Owner time exceeds budget** | M–H | H | Stopwatch log per activity; 2-edit/day fallback; automate metrics/posting only after GO (payback rule) | Rolling 7-day average > 100 min/day |
| R10 | **Compliance failure** (missing disclosure, misrepresentation, unauthorized footage) | L–M | H | Review checklist; critic truthfulness flag; campaign-linked sources only; ask-first rule for pitch samples | Any disclosure rejection or complaint |
| R11 | **Over-reading small samples** | H | M | Cohort-based gates; pre-registered decisions; descriptive reports until n ≥ 150 | Strategy changed on < 10 clips |
| R12 | **Opportunity cost**: retainers/SMB editing may pay 2–5× more per hour | M | M | Track B with targets; G2b comparison | Track B lands a pilot |
| R13 | **Cross-posting forbidden by many briefs** (cuts posts/day by ~⅔) | M | H | Phase 0 brief survey; no-cross-posting scenario modeled ($1–31/h) | Most surveyed briefs forbid it |
| R14 | **Platform restricted industries** (TikTok branded content: financial services restricted, some finance prohibited) | M | M | Exclude finance/investing campaigns from TikTok; check each brief's industry | Branded-content toggle refused |
| R15 | **Security**: running third-party code; secret leakage | L | H | Spike in an isolated venv; Clipsmith's Claude Code plugin files verified metadata-only (no hooks/MCP); don't install it as a plugin; pinned commit; keyring; spend caps; no browser cookies | Unexpected network calls; key alerts |
| R16 | **Windows operations** (OneDrive locks; sleep; overnight update restarts) | M | L (now) / M (Phase 3) | Move project (D6); power/update settings in Phase 3 | Failed overnight batches |
| R17 | **Model/API changes** | L | L | Versions recorded; API key for pipeline | Price/terms change |

## 3. Open questions

| Question | Answered by |
|---|---|
| Share of our posts clearing minimums; approval rate; settlement reliability | E3 cohorts (G2a/G2b) |
| Distribution vs selection as the bottleneck | Positive-control arm + diagnostics (E3) |
| Do transformation features change non-follower reach? | E3 arm logging (directional only at this n) |
| Is cross-posting one edit to three platforms allowed by typical briefs? | Phase 0 brief survey |
| Does Clipsmith run here, at what quality? | Spike + E1/E2 |
| Instagram paid-partnership label mechanics vs the co-posting rule | In-app check before the first Instagram post |
| WeSpeaker ResNet34 and CED-tiny model licenses | Spike license check |
| Content Rewards fee (10% vs 7%), KYC, tax forms | Owner's dashboard; CPA |
| Local-model quality and speed on 8 GB | Phase 3 benchmark (optional overnight preview in PoC) |
| YouTube per-upload quota cost (1 vs ~100 units; pages conflict) | Immaterial until Phase 3 |
| Remotion license threshold | Only if Remotion is reconsidered |

**Resolved in Stage F:**
- Anthropic's OpenAI-compatible endpoint exists. It is limited but works with Clipsmith's plain requests, and an
  injected caller is preferred anyway.
- YouTube unverified-project uploads are no longer forced private.
- Content Rewards permits reading its public pages (no ToS ban; robots.txt allows).
- OpusClip commercial use needs a paid plan.
- TikTok restricts financial-services branded content.
- Clipsmith's plugin files contain no hooks or MCP servers.

## 4. Assumptions this plan depends on

1. Content Rewards' self-published data is roughly representative. If it overstates earnings, the economics are
   worse than modeled.
2. The owner can sustain ~90 min/day for up to 45 days (or the lighter variant).
3. Joining a campaign authorizes clipping its source, with evidence recorded per source.
4. One account per platform in one niche is enough to answer question 3 *for the default path*. A null result
   doesn't prove every niche fails; it does show a new entrant's default path doesn't pay.
