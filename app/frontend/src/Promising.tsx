import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, get, post } from "./api";
import type { MarketplaceRow, Opportunity, Promising } from "./types";

const money = (cents?: number) => cents === undefined ? null : `$${Math.round(cents / 100).toLocaleString()}`;
const ago = (iso: string | null) => {
  if (!iso) return "never";
  const s = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 1000));
  return s < 90 ? "just now" : s < 5400 ? `${Math.round(s / 60)} min ago` : s < 129600 ? `${Math.round(s / 3600)} h ago` : `${Math.round(s / 86400)} days ago`;
};
const STATUS_TAG: Record<string, [string, string]> = {
  checked: ["ok", "Checked"], no_open: ["plain", "Checked: none open"], checking: ["ai", "Checking…"], failed: ["fail", "Could not check"], stale: ["flag", "Saved results are old"],
  unchecked: ["plain", "Not checked yet"], manual: ["plain", "Manual only"], restricted: ["flag", "Terms forbid automation"], unsupported: ["plain", "Not supported"],
};
const marketTag = (m: MarketplaceRow): [string, string] => m.support === "automated" ? (STATUS_TAG[m.status] ?? ["plain", m.status]) : (STATUS_TAG[m.support] ?? ["plain", m.support_label]);

function OppCard({ o, open, toggle, onAct, busy, go }: { o: Opportunity; open: boolean; toggle: () => void; onAct: (kind: "dismiss" | "restore" | "import", o: Opportunity) => void; busy: boolean; go: (h: string) => void }) {
  const f = o.fields, d = o.detail;
  const confirmed = o.availability === "confirmed_open";
  const maxPay = d?.max_payout_usd, minPay = d?.min_payout_usd;
  const unknowns = [...new Set([...(o.rank.unknowns ?? []), ...(o.unknowns ?? [])])];
  return (
    <li className="card" data-testid="promising-card" data-opportunity={o.id} style={{ display: "grid", gap: 6 }}>
      <div className="row2" style={{ justifyContent: "space-between", alignItems: "flex-start" }}>
        <div style={{ minWidth: 0 }}>
          <div className="ink2" style={{ fontSize: 12 }}>{o.brand ?? "Unknown organizer"} · Content Rewards{d?.category ? ` · ${d.category}` : ""}</div>
          <h4 style={{ margin: "2px 0 0", fontSize: 15 }}>{o.name}</h4>
        </div>
        <div className="row2">
          {confirmed ? <span className="tag ok" title="Its own page said it is accepting clips">Confirmed open</span> : <span className="tag flag" title="Seen on the list; its own page has not been read yet">Listed, not yet confirmed open</span>}
          {o.imported_campaign_id && <span className="tag plain">In Campaigns</span>}
        </div>
      </div>
      <p style={{ margin: 0 }} data-testid="promising-why"><b>Why it is on this list:</b> {o.rank.why}</p>
      <dl className="kv" style={{ display: "flex", flexWrap: "wrap", gap: "2px 18px", margin: 0, fontSize: 13 }}>
        <div><dt className="muted" style={{ display: "inline" }}>Rate </dt><dd style={{ display: "inline", margin: 0 }}>{f.rate_text ?? f.pool_text ?? "unknown"}</dd></div>
        <div><dt className="muted" style={{ display: "inline" }}>Budget left </dt><dd style={{ display: "inline", margin: 0 }}>{f.budget_remaining_cents !== undefined ? `${money(f.budget_remaining_cents)} of ${money(f.budget_total_cents)}${f.budget_verified_on_page ? " (read on its page)" : " (as listed)"}` : "unknown"}</dd></div>
        <div><dt className="muted" style={{ display: "inline" }}>Platforms </dt><dd style={{ display: "inline", margin: 0 }}>{d?.platforms?.join(", ") ?? "unknown"}</dd></div>
        <div><dt className="muted" style={{ display: "inline" }}>Payout limits </dt><dd style={{ display: "inline", margin: 0 }}>{minPay !== undefined || maxPay !== undefined ? `min ${minPay !== undefined ? "$" + minPay : "?"} · max ${maxPay !== undefined ? "$" + maxPay : "?"}` : "unknown"}</dd></div>
        <div><dt className="muted" style={{ display: "inline" }}>Listed </dt><dd style={{ display: "inline", margin: 0 }}>{f.age_text ? `${f.age_text} ago` : "unknown"}</dd></div>
      </dl>
      {unknowns.length > 0 && <p className="muted" style={{ margin: 0, fontSize: 12.5 }} data-testid="promising-unknowns">Not known: {unknowns.join("; ")}.</p>}
      {o.conflicts.length > 0 && <div className="callout" role="note">The list and the campaign page disagree on: {o.conflicts.map((c) => c.field.replace(/_/g, " ")).join(", ")}.</div>}
      <div className="muted" style={{ fontSize: 12 }} data-testid="promising-checked">Last checked {ago(o.last_checked_at)}{o.last_verified_at ? ` · its page was read ${ago(o.last_verified_at)}` : " · its page has not been read"}</div>
      <div className="row2">
        <a className="btn sm" href={o.url} target="_blank" rel="noopener noreferrer" data-testid="promising-open">Open original listing ↗</a>
        <button className="btn sm" onClick={toggle} aria-expanded={open}>{open ? "Hide details" : "Inspect"}</button>
        {o.imported_campaign_id ? <button className="btn sm" onClick={() => go(`/campaigns/${o.imported_campaign_id}`)}>Open in Campaigns</button>
          : <button className="btn sm" disabled={busy} onClick={() => onAct("import", o)} title="Reads this public page into Campaigns. It does not join the campaign.">Import into Campaigns</button>}
        {o.dismissed_at ? <button className="btn sm" disabled={busy} onClick={() => onAct("restore", o)}>Restore</button> : <button className="btn sm" disabled={busy} onClick={() => onAct("dismiss", o)}>Dismiss</button>}
      </div>
      {open && (
        <div className="callout info" role="region" aria-label={`Details for ${o.name}`} style={{ display: "grid", gap: 6 }} data-testid="promising-inspect">
          <b>How it was scored{o.rank.score !== null ? `: ${o.rank.score} of 100 over what could be read (${Math.round(o.rank.coverage * 100)}% of the scale assessed)` : ": nothing could be assessed"}</b>
          <ul style={{ margin: 0, paddingLeft: 18 }}>{o.rank.components.map((c) => <li key={c.key}>{c.label}: {c.points} of {c.max} — {c.evidence}</li>)}</ul>
          <span className="muted">{o.rank.note}</span>
          <b>Where this came from</b>
          <ul style={{ margin: 0, paddingLeft: 18 }}>{Object.entries(o.provenance).map(([k, p]) => <li key={k}>{k === "list" ? "List page" : "Campaign page"}: {p.method}{p.read_at ? `, read ${ago(p.read_at)}` : ""}{p.parser ? ` (${p.parser})` : ""}</li>)}</ul>
          {d?.status_text && <span>Its own page says: “{d.status_text}”.</span>}
          {d?.health && d.health.length > 0 && <span>Reader notes: {d.health.join("; ")}</span>}
          <span className="muted">This marketplace is read only from its public pages. Nothing here joins, signs in, submits or contacts anyone.</span>
        </div>
      )}
    </li>
  );
}

export function PromisingCampaigns({ go }: { go: (h: string) => void }) {
  const [p, setP] = useState<Promising | null>(null), [err, setErr] = useState<string | null>(null), [msg, setMsg] = useState<string | null>(null), [busy, setBusy] = useState<string | null>(null);
  const [showDismissed, setShowDismissed] = useState(false), [openId, setOpenId] = useState<string | null>(null), [showSources, setShowSources] = useState(false);
  const timer = useRef<number | undefined>(undefined);
  const load = useCallback(async () => {
    try { setP(await get<Promising>("/api/promising?include_dismissed=true")); setErr(null); }
    catch (e) { setErr(e instanceof ApiError ? e.message : String(e)); }
  }, []);
  useEffect(() => { void load(); }, [load]);
  const checking = !!p?.marketplaces.some((m) => m.status === "checking") || !!p?.auto_refresh_started;
  useEffect(() => {                                         // poll the saved result while a check runs; Today itself never waits for it
    window.clearTimeout(timer.current);
    if (checking) timer.current = window.setTimeout(() => void load(), 2500);
    return () => window.clearTimeout(timer.current);
  }, [checking, p, load]);
  const refresh = async () => {
    setMsg(null); setBusy("refresh");
    try { const r = await post<{ started: boolean; reason?: string }>("/api/promising/refresh"); if (!r.started) setMsg(r.reason ?? "Not started."); await load(); }
    catch (e) { setMsg(e instanceof ApiError ? e.message : String(e)); } finally { setBusy(null); }
  };
  const act = async (kind: "dismiss" | "restore" | "import", o: Opportunity) => {
    setBusy(o.id); setMsg(null);
    try {
      if (kind === "import") { const r = await post<{ campaign_id: string; existing?: boolean }>(`/api/promising/${o.id}/import`); setMsg(r.existing ? `“${o.name}” was already in Campaigns.` : `Imported “${o.name}” into Campaigns. You have not joined it; open the campaign to review its rules.`); }
      else await post(`/api/promising/${o.id}/${kind}`, kind === "dismiss" ? { reason: "dismissed from Today" } : {});
      await load();
    } catch (e) { setMsg(e instanceof ApiError ? e.message : String(e)); } finally { setBusy(null); }
  };
  const cr = p?.marketplaces.find((m) => m.marketplace === "content_rewards");
  const [tagCls, tagTxt] = cr ? marketTag(cr) : ["plain", ""];
  const couldNot = cr?.status === "failed";
  return (
    <section className="card" aria-labelledby="promising-h" data-testid="promising">
      <div className="row2" style={{ justifyContent: "space-between" }}>
        <div><h3 id="promising-h">Promising Campaigns</h3><p className="ink2" style={{ margin: "2px 0 0", fontSize: 13 }}>Open paid clipping campaigns found on public marketplace pages, ranked by fit with your interests and what the listing states.</p></div>
        <div className="row2">{cr && <span className={`tag ${tagCls}`} data-testid="promising-status">{tagTxt}</span>}<button className="btn sm" onClick={refresh} disabled={busy === "refresh" || checking} data-testid="promising-refresh">{checking ? "Checking…" : "Refresh"}</button></div>
      </div>
      {err && <div className="callout block" role="alert" style={{ marginTop: 8 }}>Promising Campaigns could not be loaded: {err}</div>}
      {msg && <div className="callout info" role="status" style={{ marginTop: 8 }} data-testid="promising-msg">{msg}</div>}
      {!p && !err && <p className="muted" style={{ marginTop: 8 }}>Loading saved results…</p>}
      {p && cr && <p className="ink2" style={{ margin: "8px 0 0", fontSize: 13 }} data-testid="promising-summary">{cr.status_note}{cr.last_success_at ? ` Last successful check ${ago(cr.last_success_at)}${cr.freshness === "stale" ? " (old)" : ""}.` : ""}{cr.last_attempt_at && cr.status === "failed" ? ` Last attempt ${ago(cr.last_attempt_at)}.` : ""}</p>}
      {p && p.opportunities.length === 0 && !checking && (
        <div className="callout" style={{ marginTop: 8 }} data-testid="promising-empty">{couldNot ? "Nothing to show: the marketplace could not be checked, which is not the same as having no campaigns." : cr?.status === "unchecked" ? "Nothing saved yet. Choose Refresh to check Content Rewards (one public list page and a few campaign pages)." : "No open campaigns were found on the last check."}</div>
      )}
      {p && p.opportunities.length > 0 && (
        <ul className="list" style={{ marginTop: 10 }} aria-label="Promising campaigns">
          {p.opportunities.map((o) => <OppCard key={o.id} o={o} open={openId === o.id} toggle={() => setOpenId(openId === o.id ? null : o.id)} onAct={act} busy={busy === o.id} go={go} />)}
        </ul>
      )}
      {p && p.total > p.opportunities.length && <p className="muted" style={{ marginTop: 8, fontSize: 12.5 }}>Showing the top {p.opportunities.length} of {p.total} saved campaigns.</p>}
      {p && p.dismissed_count > 0 && (
        <div style={{ marginTop: 8 }}>
          <button className="btn sm" onClick={() => setShowDismissed(!showDismissed)} aria-expanded={showDismissed} data-testid="promising-dismissed-toggle">{showDismissed ? "Hide" : "Show"} dismissed ({p.dismissed_count})</button>
          {showDismissed && <ul className="list" style={{ marginTop: 8 }}>{p.dismissed.map((o) => <OppCard key={o.id} o={o} open={openId === o.id} toggle={() => setOpenId(openId === o.id ? null : o.id)} onAct={act} busy={busy === o.id} go={go} />)}</ul>}
        </div>
      )}
      {p && (
        <div style={{ marginTop: 10 }}>
          <button className="btn sm" onClick={() => setShowSources(!showSources)} aria-expanded={showSources} data-testid="promising-sources-toggle">{showSources ? "Hide" : "Show"} marketplace sources</button>
          {showSources && (
            <table className="table" style={{ marginTop: 8 }} data-testid="promising-sources"><thead><tr><th>Marketplace</th><th>Status</th><th>How it is covered</th></tr></thead><tbody>
              {p.marketplaces.map((m) => { const [c, t] = marketTag(m); return (
                <tr key={m.marketplace} data-marketplace={m.marketplace}>
                  <td>{m.name}</td><td><span className={`tag ${c}`}>{t}</span></td>
                  <td><div>{m.status_note}</div><div className="muted" style={{ fontSize: 12 }}>{m.research.method}</div>
                    {m.manual_url && <a href={m.manual_url} target="_blank" rel="noopener noreferrer">Browse {m.name} yourself ↗</a>}
                    <div className="muted" style={{ fontSize: 11.5 }}>Researched {m.research.researched}. Terms: {m.research.terms}</div></td>
                </tr>); })}
            </tbody></table>
          )}
        </div>
      )}
      <p className="muted" style={{ marginTop: 8, fontSize: 12.5 }}>{p?.note ?? "Nothing here is a promise of earnings."} Opening a listing or importing it never joins a campaign.</p>
    </section>
  );
}
