import { useCallback, useEffect, useState } from "react";
import { AlertTriangle, RefreshCw } from "lucide-react";
import { ApiError, get, post } from "./api";
import { useLive } from "./hooks";
import { usd } from "./PubInspector";

type Listing = { organizer: string | null; title: string | null; status: string | null; category: string | null; launched: string | null; budget: { total_cents: number; left_cents: number; spent_cents: number } | null;
  platforms: Record<string, { rate_per_1k_usd: number; up_to: boolean; min_payout_usd: number | null; max_payout_usd: number | null }>;
  pay_by_country: { paid: { tier: string; countries: string[]; rate_per_1k_usd: number }[]; not_paid: string[] } | null; reference_files: { count: number; visible: boolean } | null };
type Change = { field: string; old: unknown; new: unknown };
type Latest = { last_attempt: { at: string; ok: boolean; error_code: string | null; error: string | null }; observed_at: string | null; listing: Listing | null; status: string | null; health: string[]; stale: boolean; stale_note: string; changes?: Change[] };
type Activity = { clips: number; versions: number; approved: { real: number; test: number }; packages: Record<string, number>; publications: Record<string, number>; flagged_packages: number;
  money: { received_cents: number; approved_cents: number; test_received_cents: number; test_records: number }; requirements: { version: number | null; unknown: string[]; has_brief: boolean };
  observations: { count: number; failed: number }; listing: Latest | null; history: { id: number; observed_at: string; ok: boolean; error: string | null; changes: Change[] }[] };
type RefreshResult = { ok: boolean; message?: string; changes: Change[]; requirement_changes: Change[]; conflicts: { field: string; kept: unknown; observed: unknown }[]; health: string[]; new_version?: boolean };

const when = (s: string | null) => (s ? new Date(s).toLocaleString() : "never");
const val = (v: unknown, f = ""): string => v === null || v === undefined ? "not stated" : /_cents$/.test(f) && typeof v === "number" ? usd(v) : typeof v === "object" ? "changed (see the table above)" : String(v).length > 110 ? String(v).slice(0, 110) + "…" : String(v);
const FIELD_LABEL = (f: string) => ({ "budget.left_cents": "Budget left", "budget.total_cents": "Budget total", "budget.spent_cents": "Budget spent", status: "Status", pay_by_country: "Pay by viewer country", budget_left_usd: "Budget left (USD)", platform_rates: "Rates per platform", pay_rate_per_1k_usd: "Pay rate per 1,000 views" } as Record<string, string>)[f] ?? f.replace(/^platforms\./, "").replace(/\./g, " · ").replace(/_per_1k_usd/, " per 1,000 views (USD)").replace(/_usd/, " (USD)").replace(/_/g, " ");
const errText = (e: unknown) => (e instanceof ApiError ? e.message : String(e));
const counts = (o: Record<string, number>) => Object.entries(o).map(([k, n]) => `${n} ${k}`).join(", ") || "none";

export function CampaignActivity({ id, marketplace, go }: { id: string; marketplace: string | null; go: (h: string) => void }) {
  const [a, setA] = useState<Activity | null>(null), [busy, setBusy] = useState(false), [err, setErr] = useState<string | null>(null), [res, setRes] = useState<RefreshResult | null>(null), [msg, setMsg] = useState<string | null>(null);
  const load = useCallback(() => { get<Activity>(`/api/campaigns/${id}/activity`).then(setA).catch(() => setA(null)); }, [id]);
  useEffect(load, [load]);
  useLive(load);
  if (!a) return <div className="card"><h2>Campaign activity</h2><p className="muted">Loading…</p></div>;
  const L = a.listing, x = L?.listing ?? null, windowUnknown = a.requirements.unknown.some((u) => /window/i.test(u));
  const refresh = async () => { setBusy(true); setErr(null); setMsg(null); try { const r = await post<RefreshResult>(`/api/campaigns/${id}/refresh`); setRes(r); if (!r.ok) setErr(r.message ?? "The page could not be read."); load(); } catch (e) { setErr(errText(e)); } finally { setBusy(false); } };
  const applyWindow = async () => { setBusy(true); setErr(null); try { await post(`/api/campaigns/${id}/standard-window`); setMsg("Saved: a 30-minute submission window, confirmed by you, source named below. A package already made keeps the requirements it was made under."); load(); } catch (e) { setErr(errText(e)); } finally { setBusy(false); } };
  return (
    <section className="card" aria-labelledby="act-h" data-testid="activity" style={{ display: "grid", gap: 10 }}>
      <h2 id="act-h">What is happening in this campaign</h2>
      <div className="grid3" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(150px, 1fr))" }}>
        <div className="stat"><b>{a.clips}</b><span className="ink2">clips · {a.versions} versions</span></div>
        <div className="stat"><b data-testid="act-approved">{a.approved.real}</b><span className="ink2">approved by you{a.approved.test ? ` (+${a.approved.test} test)` : ""}</span></div>
        <div className="stat"><b>{Object.values(a.packages).reduce((s, n) => s + n, 0)}</b><span className="ink2">packages · {counts(a.packages)}</span></div>
        <div className="stat"><b>{Object.values(a.publications).reduce((s, n) => s + n, 0)}</b><span className="ink2">publications · {counts(a.publications)}</span></div>
        <div className="stat"><b data-testid="act-received">{usd(a.money.received_cents)}</b><span className="ink2">received{a.money.test_records ? ` (${a.money.test_records} test record${a.money.test_records === 1 ? "" : "s"} not counted)` : ""}</span></div>
      </div>
      {a.flagged_packages > 0 && <div className="callout" role="alert" data-testid="flagged"><AlertTriangle size={13} style={{ verticalAlign: -2 }} aria-hidden /> The requirements changed after {a.flagged_packages} package{a.flagged_packages === 1 ? " was" : "s were"} made. Open it in <button className="btn sm" onClick={() => go("/publish")}>Publish</button> and revalidate before posting. Nothing already posted was touched.</div>}

      <h3 style={{ fontSize: 14 }}>The public campaign page</h3>
      {!L && <p className="muted">The page has not been read yet. {marketplace === "Content Rewards" ? "Press the button to read it once. Everything it shows stays unconfirmed until you confirm it." : "Paste the brief below instead."}</p>}
      {L && L.stale && <div className="callout" role="note" data-testid="stale">{L.stale_note || "The page has not been read successfully."}</div>}
      {L && !L.last_attempt.ok && <div className="callout block" role="alert" data-testid="last-failed">The last attempt ({when(L.last_attempt.at)}) failed: {L.last_attempt.error}. Nothing was changed.</div>}
      {L?.health.map((h, i) => <div key={i} className="callout block" role="alert" data-testid="health">{h}</div>)}
      {x && (
        <>
          <div className="muted" style={{ fontSize: 12.5 }}>{x.organizer ? `${x.organizer} · ` : ""}{x.title ?? ""} · Status as of {when(L!.observed_at)}: <b data-testid="listing-status">{x.status ?? "not stated"}</b>
            {x.budget ? <> · Budget left <b data-testid="listing-budget">{usd(x.budget.left_cents)}</b> of {usd(x.budget.total_cents)}</> : null}</div>
          {Object.keys(x.platforms).length > 0 && <table className="table" aria-label="Rate per platform"><thead><tr><th>Platform</th><th>Per 1,000 views</th><th>Minimum payout</th><th>Maximum payout</th></tr></thead><tbody>
            {Object.entries(x.platforms).map(([p, r]) => <tr key={p}><td>{p}</td><td>${r.rate_per_1k_usd.toFixed(2)} {r.up_to && <span className="tag flag">“up to”: a ceiling, not a promise</span>}</td><td>{r.min_payout_usd == null ? "not stated" : `$${r.min_payout_usd.toFixed(2)}`}</td><td>{r.max_payout_usd == null ? "not stated" : `$${r.max_payout_usd.toFixed(2)}`}</td></tr>)}</tbody></table>}
          {x.pay_by_country && <div className="muted" style={{ fontSize: 12.5 }}>Pay by viewer country: {x.pay_by_country.paid.map((p) => `${p.tier} (${p.countries.join(", ")}) $${p.rate_per_1k_usd.toFixed(2)} per 1,000`).join("; ")}{x.pay_by_country.not_paid.length ? `; ${x.pay_by_country.not_paid.join(" and ").toLowerCase()}: not paid` : ""}. Eligible views are the ones from paid countries.</div>}
          {x.reference_files && <div className="muted" style={{ fontSize: 12.5 }}>{x.reference_files.count} reference file{x.reference_files.count === 1 ? "" : "s"}{x.reference_files.visible ? "" : " (visible only after joining; this app does not join campaigns)"}.</div>}
        </>)}
      {res?.ok && (
        <div className="callout info" role="status" data-testid="refresh-result">
          {res.changes.length === 0 ? "Read once. The page says the same as the last time you read it." : <>Read once. What changed on the page:<ul style={{ margin: "4px 0 0", paddingLeft: 18 }}>{res.changes.map((c, i) => <li key={i}>{FIELD_LABEL(c.field)}: {val(c.old, c.field)} → <b>{val(c.new, c.field)}</b></li>)}</ul></>}
          {res.requirement_changes.length > 0 && <div style={{ marginTop: 4 }} data-testid="req-changes">Requirement values updated from the page (still unconfirmed): {res.requirement_changes.map((c) => `${FIELD_LABEL(c.field)} ${val(c.old, c.field)} → ${val(c.new, c.field)}`).join("; ")}.</div>}
          {res.conflicts.length > 0 && <div style={{ marginTop: 4 }}>{res.conflicts.length} value{res.conflicts.length === 1 ? "" : "s"} on the page differ from what you confirmed; yours were kept: {res.conflicts.map((c) => `${c.field} (yours ${val(c.kept)}, page ${val(c.observed)})`).join("; ")}.</div>}
        </div>)}
      {err && <div className="callout block" role="alert">{err}</div>}{msg && <div className="callout" role="status">{msg}</div>}
      <div className="row2">
        <button className="btn" disabled={busy} onClick={refresh} data-testid="refresh-page"><RefreshCw size={13} aria-hidden />{L ? "Read the public page again" : "Read the public page"}</button>
        {marketplace === "Content Rewards" && windowUnknown && <button className="btn" disabled={busy} onClick={applyWindow} data-testid="standard-window">Use the documented Content Rewards policy (30 min)</button>}
        <span className="muted" style={{ fontSize: 12 }}>One request per click, to the public page only: no sign-in, no downloads, no retries. Your confirmed values are never overwritten.</span>
      </div>
      {windowUnknown && <div className="muted" style={{ fontSize: 12.5 }}>The submission window is not confirmed for this campaign, so no countdown starts. {marketplace === "Content Rewards" ? "The 30-minute helper is the owner-stated Content Rewards policy (see docs/content-ops/content-rewards-policy.md); it is saved as yours, with that source." : ""}</div>}
      {a.requirements.unknown.length > 0 && <div className="muted" style={{ fontSize: 12.5 }}>Still unknown: {a.requirements.unknown.join(", ")}.</div>}
      {a.history.length > 0 && <details><summary className="muted" style={{ fontSize: 12.5, cursor: "pointer" }}>Reads of the public page ({a.observations.count}{a.observations.failed ? `, ${a.observations.failed} failed` : ""})</summary>
        <ol className="list" style={{ fontSize: 12.5 }} data-testid="history-reads">{a.history.map((h) => <li key={h.id} className="muted">{when(h.observed_at)} · {h.ok ? (h.changes.length ? `${h.changes.length} change${h.changes.length === 1 ? "" : "s"}: ${h.changes.map((c) => FIELD_LABEL(c.field)).join(", ")}` : "no change") : `failed: ${h.error}`}</li>)}</ol></details>}
    </section>
  );
}
