import { useCallback, useEffect, useState } from "react";
import { ApiError, get, post } from "./api";
import { useLive } from "./hooks";
import type { Money } from "./types";

const usd = (c: number | null) => (c == null ? "not entered" : (c / 100).toLocaleString(undefined, { style: "currency", currency: "USD" }));
const n = (v: number | null) => (v == null ? "not entered" : v.toLocaleString());

export function MoneyPage() {
  const [m, setM] = useState<Money | null>(null), [err, setErr] = useState<string | null>(null), [cost, setCost] = useState({ kind: "", amount: "", note: "" }), [work, setWork] = useState({ activity: "", minutes: "" });
  const load = useCallback(() => { get<Money>("/api/money").then(setM).catch(() => setM(null)); }, []);
  useEffect(load, [load]);
  useLive(load);
  const run = async (fn: () => Promise<unknown>) => { setErr(null); try { await fn(); load(); } catch (e) { setErr(e instanceof ApiError ? e.message : String(e)); } };
  if (!m) return <div className="page"><h1>Money</h1><p className="muted">Loading…</p></div>;
  const T = m.totals;
  const hrs = (min: number | null) => (min == null ? "not recorded" : `${min} min (${(min / 60).toFixed(1)} h)`);
  return (
    <div className="page">
      <div><h1>Money</h1><p className="ink2" style={{ marginTop: 6, maxWidth: 760 }}>{m.note} Test approvals and withdrawn clips are never counted.</p></div>
      <section className="card" aria-labelledby="fun-h"><h3 id="fun-h">Where the clips stand</h3>
        <table className="table" data-testid="funnel"><tbody>
          <tr><td>Posted</td><td className="num">{m.posted_count}</td><td>Submitted</td><td className="num">{m.submitted_count}</td></tr>
          <tr><td>Accepted (including paid)</td><td className="num">{m.accepted_count}</td><td>Rejected</td><td className="num">{m.rejected_count}</td></tr>
          <tr><td>Paid</td><td className="num">{m.paid_count}</td><td>Acceptance rate</td><td className="num" data-testid="acceptance-rate">{m.acceptance_rate == null ? "unknown until a decision is recorded" : `${Math.round(m.acceptance_rate * 100)}% of ${m.accepted_count + m.rejected_count} decided`}</td></tr>
        </tbody></table><p className="muted" style={{ fontSize: 12, marginTop: 6 }}>{m.funnel_scope}</p></section>
      <section className="card" aria-labelledby="mon-h"><h3 id="mon-h">Money, kept apart</h3>
        <table className="table" data-testid="money-table"><tbody>
          <tr><td>Public views</td><td className="num">{n(T.public_views)}</td><td>Verified eligible views</td><td className="num">{n(T.eligible_views)}</td></tr>
          <tr><td>Estimated (not money)</td><td className="num">{usd(T.estimated_cents)}</td><td>Approved by the campaign (not yet received)</td><td className="num">{usd(T.approved_cents)}</td></tr>
          <tr><td><b>Received (realized revenue)</b></td><td className="num"><b data-testid="realized">{usd(m.realized_revenue_cents)}</b></td><td>Costs you recorded</td><td className="num">{usd(m.costs_cents)}</td></tr>
          <tr><td>Received minus recorded costs</td><td className="num" data-testid="profit">{usd(m.profit_cents)}</td><td>Accepted, waiting to be paid</td><td className="num">{m.outstanding_accepted_count ? `${m.outstanding_accepted_count} clip${m.outstanding_accepted_count === 1 ? "" : "s"} · ${usd(m.outstanding_accepted_cents)}` : "none"}</td></tr>
        </tbody></table>
        {m.other_currencies.length > 0 && <div className="callout" role="note" style={{ marginTop: 8 }}>Received in another currency, not added to the dollar figures: {m.other_currencies.map((o) => `${o.currency} ${(o.settled_cents / 100).toFixed(2)} (${o.publications})`).join("; ")}.</div>}
      </section>
      <section className="card" aria-labelledby="hrs-h"><h3 id="hrs-h">Your hands-on time</h3>
        <table className="table" data-testid="hours-table"><tbody>
          <tr><td>Minutes recorded on clips</td><td className="num">{hrs(m.recorded_minutes_publications)}</td><td>Other time you logged</td><td className="num">{hrs(m.recorded_minutes_other)}</td></tr>
          <tr><td><b>Total recorded</b></td><td className="num"><b>{hrs(m.recorded_minutes_total)}</b></td><td><b>Received revenue per recorded hour</b></td><td className="num"><b data-testid="rev-per-hour">{m.revenue_per_recorded_hour_cents == null ? "unknown until you record hands-on time" : usd(m.revenue_per_recorded_hour_cents)}</b></td></tr>
        </tbody></table><p className="muted" style={{ fontSize: 12, marginTop: 6 }}>{m.revenue_per_hour_note}</p></section>
      {err && <div className="callout block" role="alert">{err}</div>}
      <section className="card" style={{ display: "grid", gap: 8 }}><h3>Record a cost</h3>
        <div className="row2"><input className="field" style={{ width: 160 }} aria-label="What the cost was for" placeholder="What for" value={cost.kind} onChange={(e) => setCost({ ...cost, kind: e.target.value })} /><input className="field" style={{ width: 120 }} aria-label="Amount in dollars" placeholder="Amount, $" value={cost.amount} onChange={(e) => setCost({ ...cost, amount: e.target.value })} />
          <input className="field" style={{ flex: 1 }} aria-label="Note" placeholder="Note" value={cost.note} onChange={(e) => setCost({ ...cost, note: e.target.value })} />
          <button className="btn" disabled={!cost.kind.trim() || !cost.amount.trim()} onClick={() => run(async () => { await post("/api/costs", { kind: cost.kind, cents: Math.round(Number(cost.amount.replace(/[$, ]/g, "")) * 100), note: cost.note }); setCost({ kind: "", amount: "", note: "" }); })}>Add cost</button></div></section>
      <section className="card" style={{ display: "grid", gap: 8 }}><h3>Log hands-on time</h3>
        <div className="row2"><input className="field" style={{ width: 200 }} aria-label="What you did" placeholder="What you did (review, posting…)" value={work.activity} onChange={(e) => setWork({ ...work, activity: e.target.value })} /><input className="field" style={{ width: 110 }} aria-label="Minutes" placeholder="Minutes" value={work.minutes} onChange={(e) => setWork({ ...work, minutes: e.target.value })} />
          <button className="btn" disabled={!work.activity.trim() || !work.minutes.trim()} onClick={() => run(async () => { await post("/api/work", { activity: work.activity, minutes: Number(work.minutes) }); setWork({ activity: "", minutes: "" }); })}>Add time</button></div>
        <p className="muted" style={{ fontSize: 12.5 }}>The app does not measure your time. The 90% automation goal is a target, not something measured here.</p></section>
      <div><a className="btn" href="/api/export/publications.csv" download>Export publications as CSV</a></div>
    </div>
  );
}
