import { useCallback, useEffect, useMemo, useState } from "react";
import { ExternalLink, Search } from "lucide-react";
import { get } from "./api";
import { useLive } from "./hooks";
import type { Library as Lib, LibraryItem } from "./types";
import { tc } from "./util";

const TAG: Record<string, string> = { approved: "tag ok", rejected: "tag fail", awaiting_review: "tag plain", revised: "tag flag", revision_requested: "tag flag", revision_in_progress: "tag ai", deferred: "tag plain" };

function Card({ it, open, go }: { it: LibraryItem; open: boolean; go: (h: string) => void }) {
  const [sel, setSel] = useState(it.current.id);
  const v = it.versions.find((x) => x.id === sel) ?? it.current;
  return (
    <article className="card" style={{ display: "grid", gap: 8 }} aria-label={`${it.code} ${v.headline}`}>
      <video src={`${v.media_url}`} controls preload="metadata" playsInline style={{ width: "100%", aspectRatio: "9 / 16", maxHeight: 380, background: "#000", borderRadius: 4, objectFit: "contain" }} aria-label={`${it.code} version ${v.number}`} />
      <div className="row2" style={{ justifyContent: "space-between" }}><b>{it.code}</b><span className={TAG[it.status] ?? "tag plain"}>{it.status_label}{it.status === "approved" && !it.owner_approved ? " (test)" : ""}</span></div>
      <div style={{ fontSize: 14.5, lineHeight: 1.3 }}>{v.headline}</div>
      <div className="muted num" style={{ fontSize: 12.5 }}>v{v.number} · {tc(v.duration_s)} · {it.campaign?.name ?? "No campaign"}</div>
      <div className="row2" role="group" aria-label="Versions">{it.versions.map((x) => (
        <button key={x.id} className="btn sm" aria-pressed={x.id === v.id} style={x.id === v.id ? { borderColor: "var(--tally)" } : undefined} onClick={() => setSel(x.id)} title={`${x.headline} · ${x.approval.state}`}>
          v{x.number}{x.approval.state === "approved" ? " ✓" : x.approval.state === "rejected" ? " ✕" : ""}</button>))}</div>
      <div className="muted" style={{ fontSize: 12 }}>v{v.number} decision: {v.approval.state === "undecided" ? "none yet" : v.approval.state}{v.approval.is_test ? " (test record)" : ""}{v.is_current ? " · latest version" : ""}</div>
      {open && <div className="muted num" style={{ fontSize: 11.5, wordBreak: "break-all" }}>sha256 {v.sha256}</div>}
      <div className="row2">
        <button className="btn sm" onClick={() => go(`/review/${it.id}`)}>Open in Review</button>
        {it.campaign?.url && <a className="btn sm" href={it.campaign.url} target="_blank" rel="noopener noreferrer"><ExternalLink size={12} aria-hidden />Open campaign</a>}
      </div>
    </article>
  );
}

export function LibraryPage({ go }: { go: (h: string) => void }) {
  const [lib, setLib] = useState<Lib | null>(null), [status, setStatus] = useState(""), [q, setQ] = useState(""), [details, setDetails] = useState(false);
  const load = useCallback(() => { get<Lib>("/api/library").then(setLib).catch(() => setLib({ items: [], counts: { all: 0 }, statuses: [] })); }, []);
  useEffect(load, [load]);
  useLive(load);
  const items = useMemo(() => (lib?.items ?? []).filter((i) => (!status || i.status === status) && (!q.trim() || `${i.code} ${i.campaign?.name ?? ""} ${i.versions.map((v) => v.headline).join(" ")}`.toLowerCase().includes(q.trim().toLowerCase()))), [lib, status, q]);
  const present = (lib?.statuses ?? []).filter((s) => (lib?.counts[s.id] ?? 0) > 0);
  return (
    <div className="page">
      <div><h1>Library</h1><p className="ink2" style={{ marginTop: 6 }}>Every clip and every version, with its real review state. Approval belongs to one exact file: a revised version never inherits it.</p></div>
      <div className="row2">
        <div className="seg" role="group" aria-label="Filter by status">
          <button aria-pressed={status === ""} onClick={() => setStatus("")}>All {lib?.counts.all ?? ""}</button>
          {present.map((s) => <button key={s.id} aria-pressed={status === s.id} onClick={() => setStatus(s.id)}>{s.label} {lib?.counts[s.id]}</button>)}
        </div>
        <label className="row2" style={{ marginLeft: "auto" }}><Search size={14} aria-hidden /><span className="sr">Search the library</span>
          <input className="field" style={{ width: 240 }} value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search code, headline or campaign" /></label>
        <label className="row2 muted" style={{ fontSize: 12.5 }}><input type="checkbox" checked={details} onChange={(e) => setDetails(e.target.checked)} />Show file hashes</label>
      </div>
      {lib === null ? <p className="muted">Loading…</p> : items.length === 0 ? (
        <div className="card"><p>{lib.items.length === 0 ? "No clips yet. Clips appear here as soon as they are produced or imported." : "No clips match this filter."}</p></div>
      ) : (
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(230px, 1fr))", gap: 14 }}>{items.map((it) => <Card key={it.id} it={it} open={details} go={go} />)}</div>
      )}
    </div>
  );
}
