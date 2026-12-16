import { useCallback, useEffect, useState } from "react";
import { ArrowLeft, RefreshCw } from "lucide-react";
import { ApiError, get, post, put } from "./api";
import { CampaignActivity } from "./CampaignActivity";
import { CampaignLink } from "./Campaigns";
import { DisclosureCard } from "./Disclosure";
import { ManualDraftCard } from "./ManualDraft";
import { WatermarkCard } from "./Watermark";
import { useLive, useNow } from "./hooks";
import type { CampaignRow, IntakeReport, ProductionRunView, Readiness, Requirements, SourceLeadRow, SourceRow } from "./types";
import { elapsed } from "./util";

const STATE_LABEL: Record<string, string> = { public_listing: "Public listing", extracted: "Read from text, not confirmed", owner_confirmed: "Confirmed by you", owner_preference: "Your preference", unknown: "Unknown" };
const STATE_TAG: Record<string, string> = { public_listing: "plain", extracted: "flag", owner_confirmed: "human", owner_preference: "human", unknown: "flag" };
const show = (v: unknown): string => v === null || v === undefined || v === "" ? "—" : typeof v === "string" ? v : Array.isArray(v) ? v.map(show).join(", ") : typeof v === "object" ? Object.entries(v as Record<string, unknown>).map(([k, x]) => `${k}: ${show(x)}`).join(" · ") : String(v);
const errText = (e: unknown) => e instanceof ApiError ? e.message : String(e);
const asValue = (s: string): unknown => { const t = s.trim(); if (!t) return null; if (/^[\[{]/.test(t) || /^-?\d+(\.\d+)?$/.test(t) || t === "true" || t === "false") { try { return JSON.parse(t); } catch { return t; } } return t; };
const raw = (v: unknown) => v === null || v === undefined ? "" : typeof v === "string" ? v : JSON.stringify(v);
const dur = (s: number | null) => s == null ? "" : `${Math.floor(s / 60)} min ${Math.round(s % 60)} s`;

function RequirementsCard({ id }: { id: string }) {
  const [rq, setRq] = useState<Requirements | null>(null), [editing, setEditing] = useState<string | null>(null), [val, setVal] = useState(""), [err, setErr] = useState<string | null>(null);
  const [brief, setBrief] = useState(""), [msg, setMsg] = useState<string | null>(null), [busy, setBusy] = useState(false);
  const load = useCallback(() => { get<Requirements>(`/api/campaigns/${id}/requirements`).then(setRq).catch(() => setRq(null)); }, [id]);
  useEffect(load, [load]);
  const save = async (field: string, value: unknown, state: string) => { setErr(null); try { await put(`/api/campaigns/${id}/requirements/${field}`, { value, state, source: "owner" }); setEditing(null); load(); } catch (e) { setErr(errText(e)); } };
  const act = async (fn: () => Promise<{ conflicts?: unknown[]; version?: number; ok?: boolean; message?: string }>, done: string) => {
    setBusy(true); setErr(null); setMsg(null);
    try { const r = await fn(); if (r.ok === false) { setErr(r.message ?? "The page could not be read. Nothing was changed."); return; } setMsg(done + (r.conflicts && r.conflicts.length ? ` ${r.conflicts.length} value(s) differ from what you confirmed; your confirmed values were kept.` : "")); load(); } catch (e) { setErr(errText(e)); } finally { setBusy(false); }
  };
  if (!rq) return <div className="card"><h2>Requirements</h2><p className="muted">Loading…</p></div>;
  return (
    <div className="card" aria-labelledby="req-h">
      <h2 id="req-h">Requirements <span className="muted num" style={{ fontWeight: 400 }}>{rq.version ? `version ${rq.version}` : "none recorded yet"}</span></h2>
      <p className="ink2" style={{ margin: "4px 0 10px" }}>Only values you confirm are used by the app (for example, to start a deadline). Anything read from text stays unconfirmed until you say it is right. Unknown means nobody has said.</p>
      {rq.missing.length > 0 && <div className="callout" role="note">Still unknown: {rq.missing.join(", ")}.</div>}
      {err && <div className="callout block" role="alert" style={{ marginTop: 8 }}>{err}</div>}
      {msg && <div className="callout" role="status" style={{ marginTop: 8 }}>{msg}</div>}
      <table className="table" style={{ marginTop: 10 }}><thead><tr><th>Requirement</th><th>Value</th><th>Where it comes from</th><th /></tr></thead><tbody>
        {rq.rows.map((r) => (
          <tr key={r.field}>
            <td><b>{r.label}</b></td>
            <td style={{ maxWidth: 380, overflowWrap: "anywhere" }}>{editing === r.field ? (
              <div style={{ display: "grid", gap: 6 }}>
                <label className="sr" htmlFor={`rq-${r.field}`}>{r.label}</label>
                <input id={`rq-${r.field}`} className="field" value={val} onChange={(e) => setVal(e.target.value)} />
                <div className="row2"><button className="btn sm primary" onClick={() => save(r.field, asValue(val), val.trim() ? "owner_confirmed" : "unknown")}>Save as confirmed</button><button className="btn sm" onClick={() => save(r.field, asValue(val), "owner_preference")}>Save as my preference</button><button className="btn sm" onClick={() => setEditing(null)}>Cancel</button></div>
              </div>) : show(r.value)}</td>
            <td><span className={`tag ${STATE_TAG[r.state] ?? "plain"}`}>{STATE_LABEL[r.state] ?? r.state}</span>{r.source && <div className="muted" style={{ fontSize: 12, marginTop: 3 }}>{r.source}</div>}</td>
            <td><div className="row2">
              {(r.state === "extracted" || r.state === "public_listing") && r.value !== null && <button className="btn sm" onClick={() => save(r.field, r.value, "owner_confirmed")} aria-label={`Confirm ${r.label}`}>Confirm</button>}
              {editing !== r.field && <button className="btn sm" onClick={() => { setEditing(r.field); setVal(raw(r.value)); }} aria-label={`Edit ${r.label}`}>Edit</button>}
            </div></td>
          </tr>))}
      </tbody></table>
      <details style={{ marginTop: 12 }}><summary>Update from the brief</summary>
        <div style={{ display: "grid", gap: 8, marginTop: 8 }}>
          <label className="lbl" htmlFor="brief-paste">Paste the campaign brief text. It is treated as data; values are suggestions you confirm above.</label>
          <textarea id="brief-paste" className="field" rows={6} value={brief} onChange={(e) => setBrief(e.target.value)} />
          <div className="row2">
            <button className="btn primary" disabled={busy || !brief.trim()} onClick={() => act(() => post(`/api/campaigns/${id}/brief`, { text: brief }), "Brief saved as a new requirements version.")}>Save brief</button>
            <button className="btn" disabled={busy} onClick={() => act(() => post(`/api/campaigns/${id}/refresh`), "Refreshed from the public page.")}><RefreshCw size={13} aria-hidden />Refresh from the campaign page</button>
          </div>
          <p className="muted" style={{ fontSize: 12 }}>Refresh makes one request to the public page you recorded. It never overwrites a value you confirmed.</p>
        </div>
      </details>
    </div>
  );
}

function BriefLinks({ id }: { id: string }) {
  const [links, setLinks] = useState<string[]>([]);
  useEffect(() => { get<Requirements>(`/api/campaigns/${id}/requirements`).then((r) => { const v = r.rows.find((x) => x.field === "source_links")?.value; setLinks(Array.isArray(v) ? (v as unknown[]).filter((x): x is string => typeof x === "string" && /^https:\/\//.test(x)) : []); }).catch(() => setLinks([])); }, [id]);
  if (links.length === 0) return null;
  return (
    <div className="callout" role="note" style={{ marginBottom: 10 }}>
      <b>Footage links listed in the campaign brief</b>
      <ul style={{ margin: "4px 0 0", paddingLeft: 18 }}>{links.map((l) => <li key={l} style={{ overflowWrap: "anywhere" }}><a href={l} target="_blank" rel="noopener noreferrer">{l}</a></li>)}</ul>
      <div className="muted" style={{ fontSize: 12, marginTop: 4 }}>The app does not download these. Save the file yourself, then register it below.</div>
    </div>
  );
}


const LEAD_KIND: Record<string, string> = { channel: "Channel (a place to look)", video: "One video", direct_asset: "Direct media link", shared_file: "Shared file link", profile: "Profile" };
const LEAD_STATUS: Record<string, string> = { lead: "Lead: not footage", candidate: "Candidate", needs_file: "Needs a file from you", acquired: "File registered", rejected: "Rejected", excluded: "Excluded" };
const ELIG: Record<string, string> = { listed_channel: "On a channel the campaign lists", not_listed: "Not on a listed channel", unverified: "Could not be checked", campaign_supplied: "Campaign-supplied (you confirmed)", unknown: "" };
const PAGE_STATE: Record<string, string> = { ok: "Read", gated: "Needs a login or blocks automated reading", not_found: "Not found", unreachable: "Could not be reached", empty: "No readable text", not_allowed: "Not a page the app reads", http_error: "The site returned an error" };

function IntakeCard({ id, reload }: { id: string; reload: () => void }) {
  const [rep, setRep] = useState<IntakeReport | null>(null), [err, setErr] = useState<string | null>(null), [busy, setBusy] = useState(false), [url, setUrl] = useState(""), [text, setText] = useState("");
  const [fileFor, setFileFor] = useState<string | null>(null), [path, setPath] = useState(""), [confirm, setConfirm] = useState<Record<string, boolean>>({});
  const load = useCallback(() => { get<IntakeReport | { report: null }>(`/api/campaigns/${id}/intake`).then((r) => setRep("campaign" in r ? r : null)).catch(() => setRep(null)); }, [id]);
  useEffect(load, [load]);
  const act = async (fn: () => Promise<unknown>) => { setBusy(true); setErr(null); try { await fn(); load(); reload(); } catch (e) { setErr(errText(e)); } finally { setBusy(false); } };
  if (!rep) return null;
  const pages = Object.entries(rep.pages).filter(([, v]) => v) as [string, { url: string; state: string; detail: string }][];
  const unread = pages.filter(([, v]) => v.state !== "ok");
  return (
    <div className="card" aria-labelledby="intake-h" data-testid="intake-card">
      <h2 id="intake-h">What the app found</h2>
      <div className="callout" role="note" data-testid="intake-next"><b>Next step:</b> {rep.next.text}</div>
      {pages.length > 0 && <ul className="list" style={{ marginTop: 8 }}>{pages.map(([k, v]) => (
        <li key={k}><b>{k === "campaign_page" ? "Campaign page" : "Requirements page"}</b>: <span className={`tag ${v.state === "ok" ? "human" : "flag"}`}>{PAGE_STATE[v.state] ?? v.state}</span> <a href={v.url} target="_blank" rel="noopener noreferrer">{v.url}</a>{v.state !== "ok" && <div className="muted" style={{ fontSize: 12.5 }}>{v.detail}</div>}</li>))}</ul>}
      {rep.suggest_requirements_url && <div className="callout" role="note" style={{ marginTop: 8 }}>The campaign page links a requirements page: <a href={rep.suggest_requirements_url} target="_blank" rel="noopener noreferrer">{rep.suggest_requirements_url}</a>{" "}
        <button className="btn sm primary" disabled={busy} onClick={() => act(() => post("/api/campaigns/intake", { campaign_url: rep.campaign.url ?? "", requirements_url: rep.suggest_requirements_url }))}>Read it too</button></div>}
      {unread.length > 0 && <div className="callout" role="note" style={{ marginTop: 8 }}>The campaign is saved. To fill in its rules, paste the requirements text here (nothing is signed in to or bypassed).
        <textarea className="field" aria-label="Requirements text" rows={4} value={text} onChange={(e) => setText(e.target.value)} style={{ marginTop: 6 }} />
        <div style={{ marginTop: 6 }}><button className="btn sm primary" disabled={busy || !text.trim()} onClick={() => act(async () => { await post(`/api/campaigns/${id}/brief`, { text }); setText(""); })}>Use this text</button></div></div>}
      {rep.rules.length > 0 && <><h3 style={{ marginTop: 12 }}>Rules the app read</h3><p className="muted" style={{ fontSize: 12.5 }}>Read from the page, not yet confirmed by you. Confirm or edit them in Requirements below.</p>
        <table className="table" data-testid="intake-rules"><tbody>{rep.rules.map((r) => <tr key={r.field}><td><b>{r.label}</b></td><td>{show(r.value)}</td></tr>)}</tbody></table></>}
      <h3 style={{ marginTop: 12 }}>Where to find footage</h3>
      {rep.leads.length === 0 ? <p className="muted">No channels or links found yet.</p> : (
        <div style={{ display: "grid", gap: 8 }} data-testid="intake-leads">{rep.leads.map((l: SourceLeadRow) => (
          <div key={l.id} style={{ borderTop: "1px solid var(--line)", paddingTop: 8 }}>
            <div className="row2" style={{ justifyContent: "space-between", alignItems: "flex-start" }}>
              <div style={{ minWidth: 0 }}><b style={{ overflowWrap: "anywhere" }}>{l.label || l.url}</b> <span className="tag plain">{LEAD_KIND[l.kind] ?? l.kind}</span> <span className={`tag ${l.status === "acquired" ? "human" : "flag"}`}>{LEAD_STATUS[l.status] ?? l.status}</span>
                {ELIG[l.eligibility ?? "unknown"] && <span className="tag plain">{ELIG[l.eligibility ?? "unknown"]}</span>}
                <div className="muted" style={{ fontSize: 12, overflowWrap: "anywhere" }}><a href={l.url} target="_blank" rel="noopener noreferrer">{l.url}</a>{typeof l.detail.channel === "string" ? ` · channel ${l.detail.channel}` : ""}</div></div>
              <div className="row2">
                {l.kind === "direct_asset" && l.status !== "acquired" && <>
                  <label style={{ fontSize: 12.5 }}><input type="checkbox" checked={!!confirm[l.id]} onChange={(e) => setConfirm({ ...confirm, [l.id]: e.target.checked })} /> The campaign supplied this file for clipping</label>
                  <button className="btn sm primary" disabled={busy || !confirm[l.id]} onClick={() => act(() => post(`/api/source-leads/${l.id}/acquire`, { confirm_campaign_supplied: true }))}>Fetch it once</button></>}
                {(l.kind === "video" || l.kind === "shared_file" || l.kind === "direct_asset") && l.status !== "acquired" && <button className="btn sm" onClick={() => { setFileFor(l.id); setPath(""); }}>I have the file…</button>}
              </div>
            </div>
            {l.kind === "channel" && <div className="muted" style={{ fontSize: 12.5 }}>A channel is where to look. Paste one exact video link from it below.</div>}
            {l.kind === "video" && l.status !== "acquired" && <div className="muted" style={{ fontSize: 12.5 }}>The app does not download from video platforms. Save a copy you are permitted to use and enter its path.</div>}
            {fileFor === l.id && <div style={{ display: "grid", gap: 6, marginTop: 6 }}><label className="lbl" htmlFor={`lf-${l.id}`}>Full path of the file on this computer</label>
              <input id={`lf-${l.id}`} className="field" value={path} onChange={(e) => setPath(e.target.value)} placeholder="C:\\Users\\you\\Videos\\episode.mp4" />
              <div className="row2"><button className="btn sm primary" disabled={busy || !path.trim()} onClick={() => act(async () => { await post(`/api/source-leads/${l.id}/register-file`, { path }); setFileFor(null); })}>Register this file</button><button className="btn sm" onClick={() => setFileFor(null)}>Cancel</button></div></div>}
          </div>))}</div>)}
      <div style={{ display: "grid", gap: 6, marginTop: 12 }}>
        <label className="lbl" htmlFor="lead-url">Paste one exact video link, or a direct link to a media file</label>
        <div className="row2"><input id="lead-url" className="field" style={{ flex: 1 }} value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://www.youtube.com/watch?v=…" />
          <button className="btn" disabled={busy || !url.trim()} onClick={() => act(async () => { await post(`/api/campaigns/${id}/source-leads`, { url }); setUrl(""); })}>Add</button></div>
      </div>
      {err && <div className="callout block" role="alert" style={{ marginTop: 8 }}>{err}</div>}
      {rep.problems.length > 0 && <ul className="list" style={{ marginTop: 8 }}>{rep.problems.map((p, i) => <li key={i} className="muted">{p.url}: {p.message}</li>)}</ul>}
      <ul className="list muted" style={{ fontSize: 12.5, marginTop: 8 }}>{rep.notes.map((n, i) => <li key={i}>{n}</li>)}</ul>
    </div>
  );
}

function SourcesCard({ id, sources, reload }: { id: string; sources: SourceRow[]; reload: () => void }) {
  const [path, setPath] = useState(""), [title, setTitle] = useState(""), [err, setErr] = useState<string | null>(null), [open, setOpen] = useState<string | null>(null), [note, setNote] = useState("");
  const add = async () => { setErr(null); try { await post(`/api/campaigns/${id}/sources`, { path, title }); setPath(""); setTitle(""); reload(); } catch (e) { setErr(errText(e)); } };
  const auth = async (sid: string) => { setErr(null); try { await post(`/api/sources/${sid}/authorize`, { note }); setOpen(null); setNote(""); reload(); } catch (e) { setErr(errText(e)); } };
  return (
    <div className="card" aria-labelledby="src-h">
      <h2 id="src-h">Source footage</h2>
      <p className="ink2" style={{ margin: "4px 0 10px" }}>Register the full video the campaign says you may use. The app does not download from video platforms or drive links: save the file on this computer first. It fetches a direct media link once, only after you confirm the campaign supplied it. You decide whether footage is authorised; the AI does not.</p>
      <BriefLinks id={id} />
      {sources.length === 0 ? <p className="muted">No footage registered yet.</p> : (
        <div style={{ display: "grid", gap: 8 }}>{sources.map((s) => (
          <div key={s.id} className="row2" style={{ alignItems: "flex-start", justifyContent: "space-between", borderTop: "1px solid var(--line)", paddingTop: 8 }}>
            <div style={{ minWidth: 0 }}><b>{s.title}</b> <span className={`tag ${s.authorized ? "human" : "flag"}`}>{s.authorized ? "Authorised by you" : "Not authorised yet"}</span>
              <div className="muted" style={{ fontSize: 12, overflowWrap: "anywhere" }}>{s.path} · {dur(s.duration_s)} · {s.width}×{s.height}</div>
              {s.authorization_note && <div style={{ fontSize: 12.5, marginTop: 2 }}>Your note: {s.authorization_note}</div>}</div>
            {!s.authorized && (open === s.id ? (
              <div style={{ display: "grid", gap: 6, minWidth: 320 }}>
                <label className="lbl" htmlFor={`an-${s.id}`}>Where did this footage come from, and why may you use it?</label>
                <textarea id={`an-${s.id}`} className="field" rows={3} value={note} onChange={(e) => setNote(e.target.value)} placeholder="For example: file supplied through the link in the campaign brief" />
                <div className="row2"><button className="btn sm primary" disabled={note.trim().length < 10} onClick={() => auth(s.id)}>I confirm it is authorised</button><button className="btn sm" onClick={() => setOpen(null)}>Cancel</button></div>
              </div>) : <button className="btn sm" onClick={() => { setOpen(s.id); setNote(""); }}>Confirm authorisation…</button>)}
          </div>))}</div>)}
      {err && <div className="callout block" role="alert" style={{ marginTop: 8 }}>{err}</div>}
      <div style={{ display: "grid", gap: 6, marginTop: 12 }}>
        <label className="lbl" htmlFor="src-path">Full path of a video file on this computer</label>
        <input id="src-path" className="field" value={path} onChange={(e) => setPath(e.target.value)} placeholder="C:\Users\you\Videos\episode.mp4" />
        <label className="lbl" htmlFor="src-title">Name (optional)</label>
        <input id="src-title" className="field" value={title} onChange={(e) => setTitle(e.target.value)} />
        <div><button className="btn" disabled={!path.trim()} onClick={add}>Register footage</button></div>
      </div>
    </div>
  );
}

const RUN_STATUS: Record<string, string> = { queued: "Waiting to start", running: "Running", completed: "Finished", failed: "Failed", cancelled: "Cancelled", awaiting_editorial: "Waiting for Claude", validating: "Checking Claude's answer" };
const STAGE_STATUS: Record<string, string> = { pending: "Not started", queued: "Waiting", running: "Running", done: "Done", reused: "Reused earlier work", waiting_for_you: "Waiting for you", failed: "Failed", cancelled: "Cancelled" };

function RunCard({ r, go, reload }: { r: ProductionRunView; go: (h: string) => void; reload: () => void }) {
  const active = r.status === "queued" || r.status === "running" || r.status === "validating";
  const [err, setErr] = useState<string | null>(null);
  useNow(active);
  const cancel = async () => { setErr(null); try { await post(`/api/productions/${r.id}/cancel`); reload(); } catch (e) { setErr(errText(e)); } };
  const failedClips = r.clips.filter((c) => c.status === "failed");
  const canResume = r.status === "failed" || (r.status === "completed" && failedClips.length > 0);
  const resumeFrom = r.status === "failed" && r.error?.stage ? (r.stages.find((s) => s.id === r.error?.stage)?.label ?? r.error.stage) : `${failedClips.length} failed clip render${failedClips.length === 1 ? "" : "s"}`;
  const [copied, setCopied] = useState(false);
  const ed = r.editorial;
  const copy = async () => { if (!ed?.command) return; try { await navigator.clipboard.writeText(ed.command); setCopied(true); setTimeout(() => setCopied(false), 2500); } catch { setErr("Copy failed: select the command and copy it by hand."); } };
  const act = async (path: string, confirmText?: string) => { if (confirmText && !window.confirm(confirmText)) return; setErr(null); try { await post(`/api/productions/${r.id}/editorial/${path}`); reload(); } catch (e) { setErr(errText(e)); } };
  const resume = async () => { setErr(null); try { await post(`/api/productions/${r.id}/resume`); reload(); } catch (e) { setErr(errText(e)); } };
  return (
    <div className="card" style={{ background: "var(--panel2)" }}>
      <div className="row2" style={{ justifyContent: "space-between" }}>
        <div><b>{RUN_STATUS[r.status] ?? r.status}</b> {r.label && <span className="tag plain">{r.label}</span>} <span className="muted">· {active ? `started ${elapsed(r.created_at)} ago` : `took ${elapsed(r.created_at, r.finished_at)}`} · {r.source.title}</span></div>
        {(active || r.status === "awaiting_editorial") && <button className="btn sm danger" onClick={cancel}>Cancel production</button>}
        {canResume && <button className="btn sm primary" onClick={resume} title="Continues from the step that failed. Finished work (transcript, ranking, plan, earlier renders) is kept and not repeated.">Resume: {resumeFrom}</button>}
      </div>
      {err && <div className="callout block" role="alert" style={{ marginTop: 6 }}>{err}</div>}
      {r.status === "awaiting_editorial" && ed && (
        <div className="callout info" role="note" data-testid="awaiting-claude" style={{ margin: "8px 0" }}>
          <b>Waiting for Claude.</b> Nothing has failed. The transcript is ready and the app wrote a text-only pack for Claude. Open Claude Code in <code style={{ overflowWrap: "anywhere" }}>{ed.repo}</code> and run this one command:
          <div className="row2" style={{ marginTop: 6, alignItems: "stretch" }}><code data-testid="editorial-command" style={{ flex: 1, padding: "6px 8px", background: "var(--panel)", border: "1px solid var(--line)", borderRadius: 6, overflowWrap: "anywhere", userSelect: "all" }}>{ed.command}</code>
            <button className="btn sm primary" onClick={copy}>{copied ? "Copied" : "Copy command"}</button></div>
          <p className="muted" style={{ fontSize: 12, marginTop: 6 }}>Claude chooses up to {String(r.config.target_count ?? 3)} clips from the whole transcript; the app then checks every boundary and headline against the transcript and starts rendering by itself. If Claude's usage limit is reached or the session stops, nothing is lost: run the same command again later.</p>
          {ed.last_attempt && !ed.last_attempt.valid && <div className="callout block" role="alert" style={{ marginTop: 6 }}><b>The last answer was rejected (attempt {ed.last_attempt.n}):</b><ul style={{ margin: "4px 0 0", paddingLeft: 18 }}>{ed.last_attempt.errors.map((e, i) => <li key={i} style={{ overflowWrap: "anywhere" }}>{e}</li>)}</ul><span className="muted">Run the command again; Claude is given these errors.</span></div>}
          <div className="row2" style={{ marginTop: 8, flexWrap: "wrap" }}>
            <button className="btn sm" onClick={reload}>Check again</button>
            {ed.reusable && <button className="btn sm" onClick={() => act("reuse", `Reuse the answer from production ${ed.reusable!.run_id}? It is checked again against this production's transcript first.`)}>Reuse Claude's earlier answer ({ed.reusable.run_id})</button>}
            <button className="btn sm" onClick={() => act("use-local", "Choose the clips with the LOCAL models instead? It is slower and has produced weaker clips so far. Nothing is sent to Claude. This production will be labelled as locally chosen.")}>Use local models instead</button>
          </div>
        </div>)}
      {r.history && r.history.length > 0 && <p className="muted" style={{ fontSize: 12 }}>History: {r.history.map((h) => h.event === "resumed" ? `resumed${h.stage ? ` from ${h.stage}` : ""}` : h.event.replace(/_/g, " ")).join(" → ")}</p>}
      <ol className="list" style={{ margin: "8px 0", paddingLeft: 18 }}>{r.stages.map((s) => (
        <li key={s.id}><span style={{ fontWeight: s.status === "running" ? 600 : 400 }}>{s.label}</span> — {STAGE_STATUS[s.status] ?? s.status}{s.status === "running" && s.started_at ? ` · ${elapsed(s.started_at)}` : s.elapsed_s != null ? ` · ${s.elapsed_s < 60 ? `${s.elapsed_s} s` : `${Math.floor(s.elapsed_s / 60)} min ${s.elapsed_s % 60} s`}` : ""}{s.note ? <div className="muted" style={{ fontSize: 12 }}>{s.note}</div> : null}{s.error?.message ? <div className="callout block">{s.error.message}</div> : null}</li>))}</ol>
      {r.plan.evaluated != null && <p className="ink2">Looked at {r.plan.evaluated} of {r.plan.pool_size} candidate moments{r.clips.length ? `; ${r.clips.length} passed the checks and ${r.clips.length === 1 ? "became a clip" : "became clips"}.` : "."}</p>}
      {r.outcome === "no_clips" && (
        <div className="callout" role="note"><b>No moment passed the engine's checks, so no clips were made.</b> Nothing is wrong with the app: clips are rejected when they open in the middle of a thought, lack a finished ending, or cannot carry a readable headline.
          Try again with a different instruction or a longer search.
          {r.plan.rejected.length > 0 && <details style={{ marginTop: 6 }}><summary>Why each moment was rejected ({r.plan.rejected.length})</summary><ul style={{ margin: "4px 0 0", paddingLeft: 18 }}>{r.plan.rejected.map((x) => <li key={x.candidate_id} style={{ overflowWrap: "anywhere" }}><span className="num">Moment {x.candidate_id}</span>: {x.reason}</li>)}</ul></details>}</div>)}
      {r.near_misses && (r.near_misses.offered > 0 || r.near_misses.fix_required.length > 0 || r.near_misses.infrastructure.length > 0) && (
        <div className="callout" role="note" aria-label="Near misses"><b>{r.outcome === "near_misses_only" ? "The engine accepted no clips. These are near misses." : "Near misses"}</b>{" "}
          {r.near_misses.rendered > 0 ? `${r.near_misses.rendered} cut${r.near_misses.rendered === 1 ? " was" : "s were"} accepted by the engine's rule planner and vetoed only by its reviewer on subjective grounds (opening, ending or headline wording). ${r.near_misses.rendered === 1 ? "It is" : "They are"} rendered and flagged in Review with the reviewer's own words. Nothing is approved.` : `${r.near_misses.offered} found, none rendered.`}
          {r.near_misses.deferred > 0 && ` ${r.near_misses.deferred} more were not rendered to save GPU time.`}
          {r.near_misses.fix_required.length > 0 && <details style={{ marginTop: 6 }}><summary>{r.near_misses.fix_required.length} cut{r.near_misses.fix_required.length === 1 ? "" : "s"} need a boundary fix first, so none was rendered</summary><ul style={{ margin: "4px 0 0", paddingLeft: 18 }}>{r.near_misses.fix_required.map((x) => <li key={x.candidate_id}><span className="num">Moment {x.candidate_id}</span>: {x.headline}. {x.mandatory.map((m) => m.detail ?? m.code).join("; ")}</li>)}</ul></details>}
          {r.near_misses.infrastructure.length > 0 && <details style={{ marginTop: 6 }}><summary>{r.near_misses.infrastructure.length} moment{r.near_misses.infrastructure.length === 1 ? "" : "s"} failed for a technical reason, not a judgement</summary><ul style={{ margin: "4px 0 0", paddingLeft: 18 }}>{r.near_misses.infrastructure.map((x) => <li key={x.candidate_id}><span className="num">Moment {x.candidate_id}</span>: {x.why}</li>)}</ul></details>}
        </div>)}
      {r.error && <div className="callout block" role="alert">Stopped at {r.error.stage ?? "a stage"}: {r.error.message}</div>}
      {r.skipped.length > 0 && <p className="muted">Skipped: {r.skipped.map((x) => x.reason).join("; ")}</p>}
      {r.clips.length > 0 && <div><b>Clips</b><ul className="list" style={{ marginTop: 4 }}>{r.clips.map((c) => (
        <li key={c.clip_id} className="row2"><span className="num">{c.code}</span><span>{c.near_miss && <span className="tag flag">near miss</span>}{c.story && <span className={`tag ${c.story.state === "ready" ? "ok" : c.story.state === "failed" || c.story.state === "no_plan" ? "flag" : "plain"}`} title={c.story.detail}>Story Edit: {({ planning: "choosing edits", rendering: "rendering", ready: "version ready", nothing: "no edits chosen", no_plan: "no plan", failed: "render failed" } as Record<string, string>)[c.story.state] ?? c.story.state}</span>}{c.status === "ready_for_review" ? "Ready for your review" : c.status === "failed" ? "Could not be rendered" : "Rendering"}</span>
          {c.status === "ready_for_review" && <button className="btn sm" onClick={() => go(`/review/${c.clip_id}`)}>Open in Review</button>}{c.error?.message && <span className="muted">{c.error.message}</span>}</li>))}</ul>
        <p className="muted" style={{ fontSize: 12 }}>Nothing here is approved. Each clip waits for you in Review.</p></div>}
    </div>
  );
}

function ProductionCard({ id, sources, go }: { id: string; sources: SourceRow[]; go: (h: string) => void }) {
  const authorised = sources.filter((s) => s.authorized);
  const [sid, setSid] = useState(""), [rd, setRd] = useState<Readiness | null>(null), [runs, setRuns] = useState<ProductionRunView[]>([]), [err, setErr] = useState<string | null>(null), [busy, setBusy] = useState(false);
  const [n, setN] = useState(3), [mn, setMn] = useState(""), [mx, setMx] = useState(""), [dir, setDir] = useState(""), [label, setLabel] = useState("");
  const [mode, setMode] = useState<"clean" | "story">("clean"), [sv, setSv] = useState(true), [sa, setSa] = useState(true);
  const [ed, setEd] = useState<"claude" | "local">("claude"), [share, setShare] = useState(false), [basis, setBasis] = useState("");
  const src = sid || authorised[0]?.id || sources[0]?.id || "";
  const load = useCallback(() => {
    get<Readiness>(`/api/campaigns/${id}/production-readiness?editorial=${ed}${src ? `&source_id=${src}` : ""}`).then(setRd).catch(() => setRd(null));
    get<{ runs: ProductionRunView[] }>(`/api/productions?campaign_id=${id}`).then((r) => setRuns(r.runs)).catch(() => setRuns([]));
  }, [id, src, ed]);
  useEffect(load, [load]);
  useLive(load);
  const start = async () => {
    setBusy(true); setErr(null);
    try { await post(`/api/campaigns/${id}/productions`, { source_id: src, target_count: n, direction: dir, label, edit_mode: mode, editorial: ed, ...(ed === "claude" ? { share_transcript: { confirmed: share, basis } } : {}), ...(mode === "story" ? { story_visuals: sv, story_audio: sa } : {}), ...(mn ? { duration_min_s: Number(mn) } : {}), ...(mx ? { duration_max_s: Number(mx) } : {}) }); load(); } catch (e) { setErr(errText(e)); } finally { setBusy(false); }
  };
  return (
    <div className="card" aria-labelledby="prod-h">
      <h2 id="prod-h">Production</h2>
      <p className="ink2" style={{ margin: "4px 0 10px" }}>The app finds moments in the footage, cuts and captions clips, and puts them in Review. This runs on this computer and takes a long time on a full episode; you can leave it running.</p>
      {sources.length > 1 && <div style={{ marginBottom: 8 }}><label className="lbl" htmlFor="prod-src">Footage</label><select id="prod-src" className="field" value={src} onChange={(e) => setSid(e.target.value)}>{sources.map((s) => <option key={s.id} value={s.id}>{s.title}{s.authorized ? "" : " (not authorised)"}</option>)}</select></div>}
      {rd && !rd.can_start && (
        <div className="callout block" role="alert" data-testid="prod-blockers"><b>Production cannot start yet.</b> These stop the work itself:<ul style={{ margin: "4px 0 0", paddingLeft: 18 }}>{rd.missing.map((m) => <li key={m}>{m}</li>)}</ul></div>)}
      {(rd?.warnings ?? []).length > 0 && (
        <div className="callout" role="note" data-testid="prod-warnings" style={{ marginBottom: 8 }}><b>Before you post (these do not stop production):</b>
          <ul style={{ margin: "4px 0 0", paddingLeft: 18 }}>{rd!.warnings!.map((w) => <li key={w.id}><b>{w.label}.</b> {w.text}</li>)}</ul></div>)}
      {rd?.can_start && (
        <div style={{ display: "grid", gap: 8, maxWidth: 560 }}>
          {rd.cached_note ? <div className="callout" role="note">{rd.cached_note}</div> : rd.note ? <p className="muted" style={{ fontSize: 12 }}>{rd.note}</p> : null}
          <div className="row2" style={{ gap: 14, flexWrap: "wrap" }}>
            <div><label className="lbl" htmlFor="p-n">How many clips to aim for</label><input id="p-n" className="field num" type="number" min={1} max={10} value={n} onChange={(e) => setN(Number(e.target.value))} style={{ width: 90 }} /></div>
            <div><label className="lbl" htmlFor="p-mn">Shortest (seconds)</label><input id="p-mn" className="field num" type="number" min={10} placeholder="default" value={mn} onChange={(e) => setMn(e.target.value)} style={{ width: 110 }} /></div>
            <div><label className="lbl" htmlFor="p-mx">Longest (seconds)</label><input id="p-mx" className="field num" type="number" min={10} placeholder="default" value={mx} onChange={(e) => setMx(e.target.value)} style={{ width: 110 }} /></div>
          </div>
          <p className="muted" style={{ fontSize: 12 }}>This is a target, not a quota. If fewer moments pass the checks, you get fewer clips.</p>
          <fieldset aria-label="Who chooses the clips" data-testid="editorial-choice" style={{ border: "1px solid var(--line)", borderRadius: 6, padding: "6px 10px" }}>
            <legend className="lbl">Who chooses the clips</legend>
            <label style={{ display: "flex", gap: 8, alignItems: "flex-start" }}><input type="radio" name="p-ed" checked={ed === "claude"} onChange={() => setEd("claude")} style={{ marginTop: 4 }} /><span><b>Claude, in your Claude Code session</b> <span className="muted">Faster and the better editor so far. The transcript text (never the video) is read by Claude; after the transcript is ready you run one command and the app continues by itself.</span></span></label>
            <label style={{ display: "flex", gap: 8, alignItems: "flex-start", marginTop: 4 }}><input type="radio" name="p-ed" checked={ed === "local"} onChange={() => setEd("local")} style={{ marginTop: 4 }} /><span><b>Local models only</b> <span className="muted">Slower (over an hour on a long episode) and weaker so far. Nothing leaves this computer.</span></span></label>
            {ed === "claude" && <div style={{ marginTop: 6, display: "grid", gap: 6 }}>
              <label style={{ display: "flex", gap: 8, alignItems: "flex-start" }}><input type="checkbox" checked={share} onChange={(e) => setShare(e.target.checked)} style={{ marginTop: 4 }} /><span>I confirm that sharing this source's transcript text with Claude is allowed for this production.</span></label>
              <div><label className="lbl" htmlFor="p-basis">Why it is allowed (a short sentence, kept with the production)</label><input id="p-basis" className="field" maxLength={300} value={basis} onChange={(e) => setBasis(e.target.value)} placeholder="For example: the campaign brief invites clips of this public episode" /></div>
            </div>}
            <p className="muted" style={{ fontSize: 12, marginTop: 6 }}>Look: <b>Business &amp; Tech</b> template (clean headline above the speaker, readable captions). It is a brand style only; campaign rules such as watermarks and disclosure are handled separately.</p>
          </fieldset>
          <fieldset aria-label="Edit style" style={{ border: "1px solid var(--line)", borderRadius: 6, padding: "6px 10px" }}>
            <legend className="lbl">Edit style</legend>
            <label style={{ display: "flex", gap: 8, alignItems: "flex-start" }}><input type="radio" name="p-mode" checked={mode === "clean"} onChange={() => setMode("clean")} style={{ marginTop: 4 }} /><span><b>Clean Edit</b> <span className="muted">The cut, captions and headline only. This is what production always made.</span></span></label>
            <label style={{ display: "flex", gap: 8, alignItems: "flex-start", marginTop: 4 }}><input type="radio" name="p-mode" checked={mode === "story"} onChange={() => setMode("story")} style={{ marginTop: 4 }} /><span><b>Story Edit</b> <span className="muted">After each clean clip is made, a second version follows with a few restrained edits tied to what the speaker says. The clean version always stays, and nothing is approved for you.</span></span></label>
            {mode === "story" && <div style={{ marginLeft: 24, marginTop: 4, display: "grid", gap: 2 }}>
              <label style={{ display: "flex", gap: 8 }}><input type="checkbox" checked={sv} onChange={(e) => setSv(e.target.checked)} /> Allow pictures: figure chips, location cards, zooms, and alternate framing of the same shot</label>
              <label style={{ display: "flex", gap: 8 }}><input type="checkbox" checked={sa} onChange={(e) => setSa(e.target.checked)} /> Allow music and sound accents from the asset library (preview-only assets are never baked into a post-ready file)</label>
              {!sv && !sa && <span className="muted" role="alert">Choose at least one.</span>}
            </div>}
          </fieldset>
          <div><label className="lbl" htmlFor="p-dir">What should the AI look for? (optional)</label><textarea id="p-dir" className="field" rows={2} maxLength={300} value={dir} onChange={(e) => setDir(e.target.value)} placeholder="For example: moments about buying a first property" /></div>
          <div><label className="lbl" htmlFor="p-label">Label (optional)</label><input id="p-label" className="field" maxLength={60} value={label} onChange={(e) => setLabel(e.target.value)} placeholder="For example: integration test" /></div>
          <div><button className="btn primary" disabled={busy || !src || (mode === "story" && !sv && !sa) || (ed === "claude" && !(share && basis.trim().length >= 10))} onClick={start}>Start production</button>{ed === "claude" && !(share && basis.trim().length >= 10) && <span className="muted" style={{ marginLeft: 8, fontSize: 12 }}>Confirm sharing and say why (or choose local models) to start.</span>}</div>
        </div>)}
      {err && <div className="callout block" role="alert" style={{ marginTop: 8 }}>{err}</div>}
      <ManualDraftCard id={id} sources={sources} go={go} />
      {runs.length > 0 && <div style={{ display: "grid", gap: 10, marginTop: 14 }}><h3>Productions</h3>{runs.map((r) => <RunCard key={r.id} r={r} go={go} reload={load} />)}</div>}
    </div>
  );
}

export function CampaignWorkspace({ id, go }: { id: string; go: (h: string) => void }) {
  const [c, setC] = useState<CampaignRow | null | undefined>(undefined), [sources, setSources] = useState<SourceRow[]>([]);
  const load = useCallback(() => {
    get<{ campaigns: CampaignRow[] }>("/api/campaigns").then((r) => setC(r.campaigns.find((x) => x.id === id) ?? null)).catch(() => setC(null));
    get<{ sources: SourceRow[] }>(`/api/campaigns/${id}/sources`).then((r) => setSources(r.sources)).catch(() => setSources([]));
  }, [id]);
  useEffect(load, [load]);
  if (c === undefined) return <div className="page"><p className="muted">Loading…</p></div>;
  if (c === null) return <div className="page"><p>That campaign was not found.</p><button className="btn" onClick={() => go("/campaigns")}>Back to Campaigns</button></div>;
  return (
    <div className="page">
      <div><button className="btn sm" onClick={() => go("/campaigns")}><ArrowLeft size={13} aria-hidden />All campaigns</button>
        <h1 style={{ marginTop: 8 }}>{c.name}</h1>
        <div className="row2" style={{ marginTop: 6 }}><span className="ink2">{c.marketplace ?? "Marketplace not recorded"} · {c.clips} clip{c.clips === 1 ? "" : "s"}</span><CampaignLink c={c} onSaved={load} /></div></div>
      <CampaignActivity id={id} marketplace={c.marketplace ?? null} go={go} />
      <ProductionCard id={id} sources={sources} go={go} />
      <IntakeCard id={id} reload={load} />
      <SourcesCard id={id} sources={sources} reload={load} />
      <WatermarkCard id={id} />
      <DisclosureCard id={id} />
      <RequirementsCard id={id} />
    </div>
  );
}
