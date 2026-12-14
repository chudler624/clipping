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
  return (
    <div className="page">
      <div><h1>Money</h1><p className="ink2" style={{ marginTop: 6, maxWidth: 720 }}>{m.note} Test approvals are never counted.</p></div>
      <section className="card"><table className="table"><tbody>
        <tr><td>Clips posted or beyond</td><td className="num">{m.publication_count}</td><td>By state</td><td className="num">{Object.entries(m.by_state).filter(([, c]) => c).map(([s, c]) => `${s} ${c}`).join(" · ") || "none"}</td></tr>
        <tr><td>Public views</td><td className="num">{n(T.public_views)}</td><td>Eligible views</td><td className="num">{n(T.eligible_views)}</td></tr>
        <tr><td>Estimated</td><td className="num">{usd(T.estimated_cents)}</td><td>Approved by campaign</td><td className="num">{usd(T.approved_cents)}</td></tr>
        <tr><td><b>Received (realized revenue)</b></td><td className="num"><b>{usd(m.realized_revenue_cents)}</b></td><td>Costs you recorded</td><td className="num">{usd(m.costs_cents)}</td></tr>
        <tr><td><b>Profit</b></td><td className="num"><b>{usd(m.profit_cents)}</b></td><td>Your hands-on time</td><td className="num">{m.active_minutes == null ? "not logged" : `${m.active_minutes} min`}</td></tr>
        <tr><td>Profit per hands-on hour</td><td className="num" colSpan={3}>{m.profit_per_active_hour_cents == null ? "unknown until you log your time" : usd(m.profit_per_active_hour_cents)}</td></tr>
      </tbody></table></section>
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
