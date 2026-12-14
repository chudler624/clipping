import { useCallback, useEffect, useState } from "react";
import { ExternalLink } from "lucide-react";
import { ApiError, get, put } from "./api";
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

export function CampaignsPage({ go }: { go: (h: string) => void }) {
  const [rows, setRows] = useState<CampaignRow[] | null>(null);
  const load = useCallback(() => { get<{ campaigns: CampaignRow[] }>("/api/campaigns").then((r) => setRows(r.campaigns)).catch(() => setRows([])); }, []);
  useEffect(load, [load]);
  useLive(load);
  return (
    <div className="page">
      <div><h1>Campaigns</h1><p className="ink2" style={{ marginTop: 6 }}>The campaigns this app knows about. The link opens the original marketplace page in a new tab; it is only shown when it is recorded, never guessed.</p></div>
      <div className="card">
        {rows === null ? <p className="muted">Loading…</p> : rows.length === 0 ? <p className="muted">No campaigns yet.</p> : (
          <table className="table"><thead><tr><th>Campaign</th><th>Marketplace</th><th>Platforms</th><th>Clips</th><th>Link</th><th /></tr></thead><tbody>
            {rows.map((c) => (
              <tr key={c.id}><td><b>{c.name}</b></td><td>{c.marketplace ?? "—"}</td><td>{c.platforms.join(", ") || "—"}</td><td className="num">{c.clips}</td>
                <td><CampaignLink c={c} onSaved={load} /></td><td><button className="btn sm" onClick={() => go("/library")}>Clips in Library</button></td></tr>
            ))}
          </tbody></table>
        )}
      </div>
    </div>
  );
}
