# 12 — Roadmap

> Progressive elaboration: Phases 0–2 are planned in detail in [11](11-mvp-implementation-plan.md). Later phases
> stay high-level until results justify them. **No phase after Phase 2 is assumed to be authorized.** Each needs
> its gate result plus the owner's approval.

```mermaid
flowchart LR
  P0[Phase 0<br/>Setup + brief survey<br/>days 0–2] --> P2[Phase 2<br/>Market validation E3<br/>days 2–45]
  P0 --> P1[Phase 1<br/>PoC: spike + E1/E2<br/>week 1–2]
  P1 -->|G1: producer switch| P2
  P2 -->|day 14 early warning| STOP1[Stop / change niche]
  P2 -->|G2a day 28| P2
  P2 -->|G2b ≥ $15/h| P3[Phase 3<br/>MVP automation<br/>payback-approved items]
  P2 -->|G2b < $5/h| STOP2[Stop clipping<br/>→ Track B / pivot]
  P3 -->|4 wks ≥ $15/h| P4[Phase 4<br/>Learning loop + content intelligence]
  P4 -->|4 wks ≥ $25/h| P5[Phase 5<br/>Scaling / diversification]
```

| Phase | Name | Objective | Entry gate | Key deliverables | Est. effort | Recommended model |
|---|---|---|---|---|---|---|
| **0** | Setup | Approvals; relocation; niche survey; accounts; tools | Owner approval of D1–D13 | Linked accounts; tracker; joined campaigns | 3–4 h owner | — |
| **1** | Proof of concept (Objective B) | Can local models with skills (and Sonnet) select better than random and run unattended, and is our editing competitive? | Phase 0 | Clipsmith spike; `clipcore` (LLM clients, selection runner, locator, rating); skill pack; E1 batch; G1-T | ≈ 15 h core build (+≤ 2 h conditional) | Sonnet (implementation); Opus for review |
| **2** | Business validation | Does money arrive at an acceptable $/hour? | Day 2–3 (runs in parallel with Phase 1) | E3 cohorts; weekly reports; G2a/G2b; Track B result | Owner operating time per D11 targets (60–75 → 15–30 min/day) | — |
| **3** | MVP automation (gated; small Tier-S items allowed earlier per ADR-020) | Cut owner minutes where payback < 3 months | G2b ≥ $15/h | Candidates, each approved by the payback rule: metrics import from platform APIs; YouTube direct upload (private → public); audited scheduler for TikTok/IG; campaign watcher (low-frequency public-page reads); full SQLite ledger; native LLM caller with caching and cost logging; review queue with per-clip timing; one Python worker + Task Scheduler + notifications; Windows power/update settings. **Local-model benchmark T1–T7** and portable skill packs | 25–40 h | Sonnet (build); Opus (architecture review); local models benchmarked |
| **4** | Learning loop & content intelligence | Improve paid views per post from our own data | 4 weeks ≥ $15/h and n ≥ 150 posts | Pattern library logging of all gated candidates; exploration slots (20%) with logged propensities; Bayesian hierarchical model; Thompson-sampling allocation; 2-model jury (Claude + a local model from a different family); re-fitted rubric weights; optional Derived-Metrics approval for competitor outlier research (RWLZ formula) | 20–40 h | Opus (methodology), Sonnet (build), local for bulk scoring |
| **5** | Scaling / diversification | Grow only what pays | ≥ 4 weeks at ≥ $25/h, no account flags, ≥ 5 fresh campaigns/week | Second niche/account set within platform rules; retainer/SMB client delivery on the same pipeline; optional Remotion templates if measured to help retention; review the productization question | Case by case | — |

## Decision points that could reorder the roadmap

- **Track B signs a pilot ≥ $250/month:** the pipeline is built for client delivery (Phase 3 items reprioritized
  around client turnaround and quality, not campaign speed), regardless of the clipping result.
- **Day-14 early warning or G2a NO-GO on distribution:** stop clipping. Keep the pipeline only if Track B needs it.
- **E1 fails twice:** keep the commercial tool for production. The custom pipeline isn't worth maintaining for
  clipping alone.
- **Platform policy change** (originality enforcement against clip accounts, or explicit exemptions for licensed
  clips): re-run the economics in [10](10-financial-model.md) before any phase transition.

## Secondary applications (not scheduled; evaluated at G2b)

| Application | Why it might be better | What it needs |
|---|---|---|
| Presto Web Studio SMB short-form editing | Warm leads; $40–100/h once landed; low algorithm risk | Client footage intake; brand templates; approval loop with clients |
| Podcast clipping retainers | $500–1,000/month per client publicly priced | Sales; per-client style; creator-authorized analytics (retention curves = the best moment signal) |
| Direct performance deals with podcasters | Removes the 10% fee and the 200–600-clipper scramble | A track record (the E3 portfolio) |
| Own content brands / productization | Long-term optionality | Only after a profitable core; not before |
