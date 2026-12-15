import { useCallback, useEffect, useState } from "react";
import { ExternalLink } from "lucide-react";
import { ApiError, get, post, put } from "./api";
import { useLive } from "./hooks";
import type { CampaignRow } from "./types";

export function CampaignLink({ c, onSaved }: { c: CampaignRow; onSaved: () => void }) {
  const [edit, setEdit] = useState(false), [url, setUrl] = useState(c.url ?? ""), [err, setErr] = useState<string | null>(null), [busy, setBusy] = useState(false);
  const save = async () => { setBusy(true); setErr(null); try { await put(`/api/campaigns/${c.id}/url`, { url }); setEdit(false); onSaved(); } catch (e) { setErr(e instanceof ApiError ? e.message : String(e)); } finally { setBusy(false); } };
  if (edit) return (
    <div style={{ display: "grid", gap: 6, minWidth: 280 }}>
      <label className="sr" htmlFor={`url-${c.id}`}>Campaign link</label>
      <input id={`url-${c.id}`} className="field" value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://…" />
      {err && <div className="callout block" role="alert">{err}</div>}
      <div className="row2"><button className="btn sm primary" disabled={busy || !url.trim()} onClick={save}>Save link</button><button className="btn sm" onClick={() => { setEdit(false); setErr(null); }}>Cancel</button></div>
    </div>
  );
  return (
    <div className="row2">
      {c.url ? <a className="btn sm" href={c.url} target="_blank" rel="noopener noreferrer" aria-label={`Open campaign ${c.name} in a new tab`}><ExternalLink size={13} aria-hidden />Open campaign</a> : <span className="muted">No link recorded</span>}
      <button className="btn sm" onClick={() => setEdit(true)}>{c.url ? "Change link" : "Add link"}</button>
    </div>
  );
}

function AddCampaign({ go, onDone }: { go: (h: string) => void; onDone: () => void }) {
  const [mode, setMode] = useState<"url" | "manual">("url"), [url, setUrl] = useState(""), [req, setReq] = useState(""), [srcUrl, setSrcUrl] = useState(""), [name, setName] = useState(""), [mkt, setMkt] = useState(""), [brief, setBrief] = useState("");
  const [busy, setBusy] = useState(false), [err, setErr] = useState<string | null>(null), [note, setNote] = useState<string | null>(null);
  const run = async (fn: () => Promise<{ campaign_id: string; existing?: boolean }>) => {
    setBusy(true); setErr(null); setNote(null);
    try { const r = await fn(); onDone(); go(`/campaigns/${r.campaign_id}`); } catch (e) { setErr(e instanceof ApiError ? e.message : String(e)); if (e instanceof ApiError && mode === "url") setNote("You can add the campaign by hand and paste its brief instead."); } finally { setBusy(false); }
  };
  return (
    <details className="card" open={false}>
      <summary><b>Add a campaign</b></summary>
      <div className="seg" role="tablist" aria-label="How to add" style={{ marginTop: 10 }}>
        <button role="tab" aria-selected={mode === "url"} className={mode === "url" ? "on" : ""} onClick={() => setMode("url")}>From campaign links</button>
        <button role="tab" aria-selected={mode === "manual"} className={mode === "manual" ? "on" : ""} onClick={() => setMode("manual")}>By hand</button>
      </div>
      {mode === "url" ? (
        <div style={{ display: "grid", gap: 8, marginTop: 10, maxWidth: 620 }}>
          <label className="lbl" htmlFor="imp-url">Campaign page link</label>
          <input id="imp-url" className="field" value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://contentrewards.com/c/campaigns/…" />
          <label className="lbl" htmlFor="imp-req">Requirements page link (optional)</label>
          <input id="imp-req" className="field" value={req} onChange={(e) => setReq(e.target.value)} placeholder="https://reachclipping.com/…" />
          <label className="lbl" htmlFor="imp-src">A specific video or media file link (optional)</label>
          <input id="imp-src" className="field" value={srcUrl} onChange={(e) => setSrcUrl(e.target.value)} placeholder="Only if you already have one exact video" />
          <details><summary className="muted">The requirements page needs a login? Paste its text instead</summary>
            <textarea id="imp-brief" className="field" rows={4} aria-label="Requirements text" value={brief} onChange={(e) => setBrief(e.target.value)} style={{ marginTop: 6 }} /></details>
          <p className="muted" style={{ fontSize: 12 }}>The app reads each public page once, like opening it in a browser, and shows what it found as unconfirmed. The campaign is saved even if a page cannot be read. It never logs in, joins a campaign, or downloads from a video platform.</p>
          <div><button className="btn primary" disabled={busy || !(url.trim() || req.trim() || srcUrl.trim() || brief.trim())} onClick={() => run(() => post("/api/campaigns/intake", { campaign_url: url, requirements_url: req, source_url: srcUrl, brief_text: brief }))}>Save campaign and read the pages</button></div>
        </div>
      ) : (
        <div style={{ display: "grid", gap: 8, marginTop: 10, maxWidth: 620 }}>
          <label className="lbl" htmlFor="man-name">Campaign name</label><input id="man-name" className="field" value={name} onChange={(e) => setName(e.target.value)} />
          <label className="lbl" htmlFor="man-mkt">Marketplace (optional)</label><input id="man-mkt" className="field" value={mkt} onChange={(e) => setMkt(e.target.value)} />
          <label className="lbl" htmlFor="man-url">Campaign link (optional)</label><input id="man-url" className="field" value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://…" />
          <label className="lbl" htmlFor="man-brief">Brief text (optional, you can paste it later)</label><textarea id="man-brief" className="field" rows={5} value={brief} onChange={(e) => setBrief(e.target.value)} />
          <div><button className="btn primary" disabled={busy || !name.trim()} onClick={() => run(() => post("/api/campaigns", { name, marketplace: mkt || null, url: url || null, brief: brief || null }))}>Add campaign</button></div>
        </div>
      )}
      {err && <div className="callout block" role="alert" style={{ marginTop: 8 }}>{err}</div>}
      {note && <div className="callout" role="note" style={{ marginTop: 8 }}>{note}</div>}
    </details>
  );
}

export function CampaignsPage({ go }: { go: (h: string) => void }) {
  const [rows, setRows] = useState<CampaignRow[] | null>(null);
  const load = useCallback(() => { get<{ campaigns: CampaignRow[] }>("/api/campaigns").then((r) => setRows(r.campaigns)).catch(() => setRows([])); }, []);
  useEffect(load, [load]);
  useLive(load);
  return (
    <div className="page">
      <div><h1>Campaigns</h1><p className="ink2" style={{ marginTop: 6 }}>The campaigns this app knows about. The link opens the original marketplace page in a new tab; it is only shown when it is recorded, never guessed.</p></div>
      <AddCampaign go={go} onDone={load} />
      <div className="card">
        {rows === null ? <p className="muted">Loading…</p> : rows.length === 0 ? <p className="muted">No campaigns yet.</p> : (
          <table className="table"><thead><tr><th>Campaign</th><th>Marketplace</th><th>Platforms</th><th>Clips</th><th>Link</th><th /></tr></thead><tbody>
            {rows.map((c) => (
              <tr key={c.id}><td><b>{c.name}</b></td><td>{c.marketplace ?? "—"}</td><td>{c.platforms.join(", ") || "—"}</td><td className="num">{c.clips}</td>
                <td><CampaignLink c={c} onSaved={load} /></td><td><div className="row2"><button className="btn sm primary" onClick={() => go(`/campaigns/${c.id}`)} aria-label={`Open workspace for ${c.name}`}>Workspace</button><button className="btn sm" onClick={() => go("/library")}>Clips in Library</button></div></td></tr>
            ))}
          </tbody></table>
        )}
      </div>
    </div>
  );
}
