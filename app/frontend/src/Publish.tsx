import { useCallback, useEffect, useMemo, useState } from "react";
import { AlertTriangle, Search } from "lucide-react";
import { get } from "./api";
import { useLive, useNow } from "./hooks";
import { PrepareForPosting } from "./Prepare";
import { PubInspector, STATE_LABEL, usd } from "./PubInspector";
import type { Publication, PublishView } from "./types";

type Filter = "attention" | "prepare" | "ready" | "posted" | "submitted" | "accepted" | "rejected" | "paid" | "withdrawn" | "all";
const FILTER_LABEL: Record<Filter, string> = { attention: "Needs attention", prepare: "To prepare", ready: "Ready to post", posted: "Posted", submitted: "Submitted", accepted: "Accepted", rejected: "Rejected", paid: "Paid", withdrawn: "Withdrawn", all: "All" };

function rowCountdown(p: Publication): string {
  const c = p.countdown;
  if (p.state === "posted" && (c.state === "running" || c.state === "due_soon" || c.state === "overdue") && c.deadline_at) {
    const secs = Math.round((new Date(c.deadline_at).getTime() - Date.now()) / 1000), a = Math.abs(secs), m = Math.floor(a / 60);
    return secs >= 0 ? `submit within ${m}:${String(a % 60).padStart(2, "0")}` : `overdue ${m}:${String(a % 60).padStart(2, "0")}`;
  }
  if (p.state === "posted" && c.state === "confirmation_needed") return "submission window unknown";
  return "";
}

export function PublishPage({ go, sel }: { go: (h: string) => void; sel?: string }) {
  const [v, setV] = useState<PublishView | null>(null), [filter, setFilter] = useState<Filter | null>(null), [q, setQ] = useState("");
  const load = useCallback(() => { get<PublishView>("/api/publish").then(setV).catch(() => setV(null)); }, []);
  useEffect(load, [load]);
  useLive(load);
  useNow(!!v?.publications.some((p) => p.state === "posted" && p.countdown.deadline_at));
  const pubs = v?.publications ?? [];
  const counts = useMemo(() => {
    const c: Record<Filter, number> = { attention: 0, prepare: 0, ready: 0, posted: 0, submitted: 0, accepted: 0, rejected: 0, paid: 0, withdrawn: 0, all: pubs.length };
    for (const p of pubs) { c[p.state] += 1; if (p.needs_attention) c.attention += 1; }
    c.prepare = (v?.approved ?? []).filter((a) => !a.has_package).length;
    return c;
  }, [pubs, v]);
  const active: Filter = filter ?? (counts.attention > 0 ? "attention" : counts.prepare > 0 && pubs.length === 0 ? "prepare" : "all");
  const needle = q.trim().toLowerCase();
  const match = (p: Publication) => !needle || [p.clip_code, p.handle, p.platform, p.campaign.name, p.headline, p.state, p.post_url ?? "", p.needs_attention ?? ""].some((x) => x.toLowerCase().includes(needle));
  const shown = pubs.filter((p) => match(p) && (active === "all" || active === "prepare" ? true : active === "attention" ? !!p.needs_attention : p.state === active));
  const toPrepare = (v?.approved ?? []).filter((a) => !a.has_package && (!needle || [a.clip_code, a.headline, a.campaign_name ?? ""].some((x) => x.toLowerCase().includes(needle))));
  const showPrepare = active === "all" || active === "prepare";
  const prep = sel?.startsWith("ver_") ? sel : undefined;
  const picked = !prep && sel ? pubs.find((p) => p.id === sel) : undefined;
  const S = v?.summary;
  return (
    <div className="page" style={{ maxWidth: 1360 }}>
      <div><h1>Publish</h1><p className="ink2" style={{ marginTop: 6, maxWidth: 760 }}>Prepare an approved clip for one account, post it yourself, submit it yourself, then record what happened. Nothing is posted, uploaded or submitted by this app.</p></div>
      {S && (
        <section aria-label="Status summary" className="grid3" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(130px, 1fr))" }}>
          {([["attention", "Needs attention"], ["prepare", "To prepare"], ["ready", "Ready to post"], ["posted", "Posted, not submitted"], ["submitted", "Submitted"], ["accepted", "Accepted, not paid"], ["paid", "Paid"]] as [Filter, string][]).map(([k, l]) => (
            <button key={k} className="stat" style={{ textAlign: "left", cursor: "pointer", outline: active === k ? "2px solid var(--tally)" : undefined }} onClick={() => setFilter(k)} aria-pressed={active === k} data-testid={`sum-${k}`}>
              <b style={{ fontSize: 24, color: k === "attention" && counts.attention > 0 ? "var(--warn)" : undefined }}>{counts[k]}</b><span className="ink2" style={{ fontSize: 12.5 }}>{l}</span></button>))}
        </section>)}
      {S && (S.overdue > 0 || S.due_soon > 0) && <div className={"callout" + (S.overdue > 0 ? " block" : "")} role="alert" data-testid="deadline-banner"><AlertTriangle size={13} style={{ verticalAlign: -2 }} aria-hidden /> {S.overdue > 0 ? `${S.overdue} submission deadline${S.overdue === 1 ? " has" : "s have"} passed.` : ""} {S.due_soon > 0 ? `${S.due_soon} submission${S.due_soon === 1 ? " is" : "s are"} due within 10 minutes.` : ""}</div>}
      {S && S.accepted > 0 && <div className="callout info" role="note">Outstanding accepted payout: {usd(S.outstanding_approved_cents)} approved (not received) across {S.accepted} clip{S.accepted === 1 ? "" : "s"}. Record the money only when it has settled.</div>}
      <div style={{ display: "grid", gridTemplateColumns: "minmax(300px, 400px) minmax(0, 1fr)", gap: 16, alignItems: "start" }} className="pubgrid">
        <section aria-label="Queue" style={{ display: "grid", gap: 8 }}>
          <div className="row2" style={{ position: "relative" }}>
            <Search size={14} aria-hidden style={{ position: "absolute", left: 10, color: "var(--ink3)" }} />
            <label className="sr" htmlFor="pub-q">Search posting packages</label>
            <input id="pub-q" className="field" style={{ paddingLeft: 30 }} placeholder="Search clip, account, campaign, link…" value={q} onChange={(e) => setQ(e.target.value)} />
          </div>
          <div className="row2" role="group" aria-label="Filter">{(Object.keys(FILTER_LABEL) as Filter[]).filter((k) => k === "all" || counts[k] > 0 || k === active).map((k) => (
            <button key={k} className={"btn sm" + (active === k ? " primary" : "")} aria-pressed={active === k} onClick={() => setFilter(k)}>{FILTER_LABEL[k]} {counts[k]}</button>))}</div>
          {v === null ? <p className="muted">Loading…</p> : (
            <ul className="list" data-testid="queue">
              {showPrepare && toPrepare.map((a) => (
                <li key={a.version_id}><button className="card" style={{ width: "100%", textAlign: "left", display: "grid", gap: 3, outline: prep === a.version_id ? "2px solid var(--tally)" : undefined }} onClick={() => go(`/publish/${a.version_id}`)} aria-current={prep === a.version_id ? "true" : undefined} data-testid="prepare-row">
                  <span className="row2" style={{ justifyContent: "space-between" }}><b>{a.clip_code} · v{a.number}</b><span className="tag plain">To prepare</span></span>
                  <span className="muted" style={{ fontSize: 12.5 }}>{a.headline}</span>
                  <span className="muted" style={{ fontSize: 12 }}>{a.campaign_name ?? "No campaign"} · {a.platforms.filter((p) => p.available).map((p) => p.platform).join(", ") || "no platform file"}{a.is_test ? " · test approval" : ""}</span></button></li>))}
              {shown.map((p) => (
                <li key={p.id}><button className="card" style={{ width: "100%", textAlign: "left", display: "grid", gap: 3, outline: picked?.id === p.id ? "2px solid var(--tally)" : undefined }} onClick={() => go(`/publish/${p.id}`)} aria-current={picked?.id === p.id ? "true" : undefined} data-testid="pub-row" data-state={p.state}>
                  <span className="row2" style={{ justifyContent: "space-between" }}><b>{p.clip_code} · v{p.version_number} <span className="muted" style={{ fontWeight: 400 }}>{p.platform} {p.handle}</span></b>
                    <span className={"tag " + (p.state === "paid" || p.state === "accepted" ? "ok" : p.state === "rejected" ? "fail" : "plain")}>{STATE_LABEL[p.state]}</span></span>
                  <span className="muted" style={{ fontSize: 12.5, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{p.headline}</span>
                  {p.needs_attention && <span style={{ fontSize: 12.5, color: "var(--warn)" }}>{p.needs_attention}{rowCountdown(p) ? ` · ${rowCountdown(p)}` : ""}</span>}
                  {p.is_test && <span className="tag flag" style={{ width: "fit-content" }}>TEST record</span>}</button></li>))}
              {shown.length === 0 && !(showPrepare && toPrepare.length) && (
                <li className="card"><p className="muted">{pubs.length === 0 && (v?.approved.length ?? 0) === 0 ? "No clip is approved yet. Approve an exact version in Review, then prepare it here." : `Nothing under “${FILTER_LABEL[active]}”${needle ? " matches your search" : ""}.`}</p>
                  {pubs.length === 0 && <button className="btn sm" style={{ marginTop: 8 }} onClick={() => go("/review")}>Go to Review</button>}</li>)}
            </ul>)}
          <a className="btn" href="/api/export/publications.csv" download data-testid="export-csv">Export the ledger as CSV</a>
        </section>
        <section aria-label="Inspector">
          {prep ? (
            <div className="card" style={{ display: "grid", gap: 8 }}><h2 style={{ fontSize: 18 }}>Prepare for posting</h2>{(() => { const a = v?.approved.find((x) => x.version_id === prep); return a ? <div className="muted">{a.clip_code} · v{a.number} · {a.headline}{a.is_test ? " · test approval" : ""}</div> : null; })()}
              <PrepareForPosting versionId={prep} go={go} onCancel={() => go("/publish")} /></div>
          ) : picked ? <PubInspector pub={picked} pkg={v?.packages[picked.package_id]} reload={load} go={go} />
            : <div className="card"><p className="muted">{v && (pubs.length > 0 || toPrepare.length > 0) ? "Choose a clip on the left to see its exact file, caption, checks and next step." : "Nothing here yet."}</p></div>}
        </section>
      </div>
    </div>
  );
}
