import { useCallback, useEffect, useState } from "react";
import { ApiError, get, put } from "./api";
import type { DisclosureComponent, DisclosurePlanT, DisclosureView } from "./types";

const errText = (e: unknown) => (e instanceof ApiError ? e.message : String(e));
const REQ_TAG: Record<string, string> = { required: "human", conditional: "flag" };

export function PlanList({ plan, compact = false }: { plan: DisclosurePlanT; compact?: boolean }) {
  const row = (c: DisclosureComponent) => (
    <li key={c.id} data-testid={`disc-${c.id}`} style={{ marginBottom: 10 }}>
      <b>{c.label}</b> <span className={`tag ${REQ_TAG[c.requirement.split(" ")[0]] ?? "plain"}`}>{c.requirement}</span>
      <div className="muted" style={{ fontSize: 12.5 }}>Done by: {c.who} · Guide {c.guide}</div>
      {c.text && <div style={{ fontSize: 13 }}>Exact words: <code>{c.text}</code>{c.seconds ? ` · on screen at least ${c.seconds} s` : ""}</div>}
      {c.where && <div style={{ fontSize: 13 }}>{c.where}</div>}
      {c.condition && <div style={{ fontSize: 13 }}>{c.condition}</div>}
      {c.how && !compact && <ol style={{ fontSize: 13, margin: "4px 0 0 18px" }}>{c.how.map((h, i) => <li key={i}>{h}</li>)}</ol>}
      {c.how && !compact && c.ui_note && <div className="muted" style={{ fontSize: 12 }}>{c.ui_note}</div>}
      {c.note && <div className="muted" style={{ fontSize: 12.5 }}>{c.note}</div>}
    </li>);
  return (
    <div data-testid="disclosure-plan">
      {plan.blockers.length > 0 && <div className="callout block" role="alert">{plan.blockers.map((b, i) => <div key={i}>{b}</div>)}</div>}
      <ul className="list" style={{ listStyle: "none", paddingLeft: 0, marginTop: 8 }}>{plan.components.map(row)}</ul>
      {plan.overlay_in_file && <div className="muted" style={{ fontSize: 12.5 }}>This file's own subtitle record shows “{plan.overlay_in_file.text}” from {plan.overlay_in_file.start_s.toFixed(1)} s to {plan.overlay_in_file.end_s.toFixed(1)} s (read from the record, not from pixels).</div>}
      {plan.overlay_problems.map((p, i) => <div key={i} className="callout block" role="alert">{p}</div>)}
      {(plan.overlay_layout ?? []).map((p, i) => <div key={i} className="callout" role="note">{p}</div>)}
      <div className="muted" style={{ fontSize: 12 }}>Source: {plan.source}. <a href={plan.guide_url} target="_blank" rel="noopener noreferrer">Open the guide</a></div>
    </div>);
}

export function DisclosureCard({ id }: { id: string }) {
  const [v, setV] = useState<DisclosureView | null>(null), [err, setErr] = useState<string | null>(null), [busy, setBusy] = useState(false);
  const [wording, setWording] = useState("ad"), [partner, setPartner] = useState(""), [secs, setSecs] = useState("5"), [plat, setPlat] = useState("TikTok");
  const load = useCallback(() => { get<DisclosureView>(`/api/campaigns/${id}/disclosure`).then(setV).catch(() => setV(null)); }, [id]);
  useEffect(load, [load]);
  if (!v) return null;
  const needsPartner = v.wordings[wording]?.needs_partner;
  const save = async () => { setBusy(true); setErr(null); try { setV(await put<DisclosureView>(`/api/campaigns/${id}/disclosure`, { wording, partner, overlay_seconds: Number(secs) })); } catch (e) { setErr(errText(e)); } finally { setBusy(false); } };
  const plan = v.plans[plat];
  return (
    <div className="card" aria-labelledby="disc-h" data-testid="disclosure-card">
      <h2 id="disc-h">Paid-promotion disclosure</h2>
      <p className="ink2" style={{ maxWidth: 720 }}>Taking part in a paid campaign is a material connection, so every post needs a clear disclosure. The campaign brief does not state the words, so you choose from the ones Content Rewards accepts. The app never guesses the words or a partner name.</p>
      {v.choice.text
        ? <div className="callout" data-testid="disc-current">Chosen: <b>{v.choice.text}</b> {v.choice.legacy ? <span className="tag flag">earlier project default, not a campaign rule</span> : <span className="tag human">your choice</span>} · overlay {v.choice.overlay_seconds} s</div>
        : <div className="callout block" data-testid="disc-unset" role="alert">{v.choice.why}</div>}
      <div className="row2" style={{ marginTop: 8, flexWrap: "wrap" }}>
        <label className="muted" htmlFor="dw">Wording</label>
        <select id="dw" className="field" style={{ width: "auto" }} value={wording} onChange={(e) => setWording(e.target.value)}>{Object.entries(v.wordings).map(([k, w]) => <option key={k} value={k}>{w.label}</option>)}</select>
        {needsPartner && <><label className="muted" htmlFor="dp">Partner name</label><input id="dp" className="field" style={{ width: 200 }} value={partner} onChange={(e) => setPartner(e.target.value)} placeholder="exactly as it should read" /></>}
        <label className="muted" htmlFor="ds">On screen (s)</label><input id="ds" className="field" style={{ width: 70 }} value={secs} onChange={(e) => setSecs(e.target.value)} inputMode="decimal" />
        <button className="btn primary" disabled={busy || (needsPartner && !partner.trim())} onClick={save}>Save wording</button>
      </div>
      <p className="muted" style={{ fontSize: 12.5 }}>Not accepted by the guide: {v.not_accepted.join(", ")}. A platform setting alone, or the words buried in the hashtags, is not enough.</p>
      {err && <div className="callout block" role="alert">{err}</div>}
      <div className="row2" style={{ marginTop: 8 }} role="tablist" aria-label="Platform">{Object.keys(v.plans).map((p) => <button key={p} role="tab" aria-selected={p === plat} className={"btn sm" + (p === plat ? " primary" : "")} onClick={() => setPlat(p)}>{p}</button>)}</div>
      {plan && <PlanList plan={plan} />}
    </div>);
}
