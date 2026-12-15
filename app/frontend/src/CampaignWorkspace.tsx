import { useCallback, useEffect, useState } from "react";
import { ArrowLeft, RefreshCw } from "lucide-react";
import { ApiError, get, post, put } from "./api";
import { CampaignLink } from "./Campaigns";
import { useLive, useNow } from "./hooks";
import type { CampaignRow, ProductionRunView, Readiness, Requirements, SourceRow } from "./types";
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
  const act = async (fn: () => Promise<{ conflicts?: unknown[]; version?: number }>, done: string) => {
    setBusy(true); setErr(null); setMsg(null);
    try { const r = await fn(); setMsg(done + (r.conflicts && r.conflicts.length ? ` ${r.conflicts.length} value(s) differ from what you confirmed; your confirmed values were kept.` : "")); load(); } catch (e) { setErr(errText(e)); } finally { setBusy(false); }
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

function SourcesCard({ id, sources, reload }: { id: string; sources: SourceRow[]; reload: () => void }) {
  const [path, setPath] = useState(""), [title, setTitle] = useState(""), [err, setErr] = useState<string | null>(null), [open, setOpen] = useState<string | null>(null), [note, setNote] = useState("");
  const add = async () => { setErr(null); try { await post(`/api/campaigns/${id}/sources`, { path, title }); setPath(""); setTitle(""); reload(); } catch (e) { setErr(errText(e)); } };
  const auth = async (sid: string) => { setErr(null); try { await post(`/api/sources/${sid}/authorize`, { note }); setOpen(null); setNote(""); reload(); } catch (e) { setErr(errText(e)); } };
  return (
    <div className="card" aria-labelledby="src-h">
      <h2 id="src-h">Source footage</h2>
      <p className="ink2" style={{ margin: "4px 0 10px" }}>Register the full video the campaign says you may use. The app never downloads anything: put the file on this computer first. You decide whether it is authorised; the AI does not.</p>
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

const RUN_STATUS: Record<string, string> = { queued: "Waiting to start", running: "Running", completed: "Finished", failed: "Failed", cancelled: "Cancelled" };
const STAGE_STATUS: Record<string, string> = { pending: "Not started", queued: "Waiting", running: "Running", done: "Done", reused: "Reused earlier work", failed: "Failed", cancelled: "Cancelled" };

function RunCard({ r, go, reload }: { r: ProductionRunView; go: (h: string) => void; reload: () => void }) {
  const active = r.status === "queued" || r.status === "running";
  const [err, setErr] = useState<string | null>(null);
  useNow(active);
  const cancel = async () => { setErr(null); try { await post(`/api/productions/${r.id}/cancel`); reload(); } catch (e) { setErr(errText(e)); } };
  return (
    <div className="card" style={{ background: "var(--panel2)" }}>
      <div className="row2" style={{ justifyContent: "space-between" }}>
        <div><b>{RUN_STATUS[r.status] ?? r.status}</b> {r.label && <span className="tag plain">{r.label}</span>} <span className="muted">· {active ? `started ${elapsed(r.created_at)} ago` : `took ${elapsed(r.created_at, r.finished_at)}`} · {r.source.title}</span></div>
        {active && <button className="btn sm danger" onClick={cancel}>Cancel production</button>}
      </div>
      {err && <div className="callout block" role="alert" style={{ marginTop: 6 }}>{err}</div>}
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
  const src = sid || authorised[0]?.id || sources[0]?.id || "";
  const load = useCallback(() => {
    get<Readiness>(`/api/campaigns/${id}/production-readiness${src ? `?source_id=${src}` : ""}`).then(setRd).catch(() => setRd(null));
    get<{ runs: ProductionRunView[] }>(`/api/productions?campaign_id=${id}`).then((r) => setRuns(r.runs)).catch(() => setRuns([]));
  }, [id, src]);
  useEffect(load, [load]);
  useLive(load);
  const start = async () => {
    setBusy(true); setErr(null);
    try { await post(`/api/campaigns/${id}/productions`, { source_id: src, target_count: n, direction: dir, label, edit_mode: mode, ...(mode === "story" ? { story_visuals: sv, story_audio: sa } : {}), ...(mn ? { duration_min_s: Number(mn) } : {}), ...(mx ? { duration_max_s: Number(mx) } : {}) }); load(); } catch (e) { setErr(errText(e)); } finally { setBusy(false); }
  };
  return (
    <div className="card" aria-labelledby="prod-h">
      <h2 id="prod-h">Production</h2>
      <p className="ink2" style={{ margin: "4px 0 10px" }}>The app finds moments in the footage, cuts and captions clips, and puts them in Review. This runs on this computer and takes a long time on a full episode; you can leave it running.</p>
      {sources.length > 1 && <div style={{ marginBottom: 8 }}><label className="lbl" htmlFor="prod-src">Footage</label><select id="prod-src" className="field" value={src} onChange={(e) => setSid(e.target.value)}>{sources.map((s) => <option key={s.id} value={s.id}>{s.title}{s.authorized ? "" : " (not authorised)"}</option>)}</select></div>}
      {rd && !rd.can_start && (
        <div className="callout" role="note"><b>Production cannot start yet.</b><ul style={{ margin: "4px 0 0", paddingLeft: 18 }}>{rd.missing.map((m) => <li key={m}>{m}</li>)}</ul></div>)}
      {rd?.can_start && (
        <div style={{ display: "grid", gap: 8, maxWidth: 560 }}>
          {rd.cached_note ? <div className="callout" role="note">{rd.cached_note}</div> : rd.note ? <p className="muted" style={{ fontSize: 12 }}>{rd.note}</p> : null}
          <div className="row2" style={{ gap: 14, flexWrap: "wrap" }}>
            <div><label className="lbl" htmlFor="p-n">How many clips to aim for</label><input id="p-n" className="field num" type="number" min={1} max={10} value={n} onChange={(e) => setN(Number(e.target.value))} style={{ width: 90 }} /></div>
            <div><label className="lbl" htmlFor="p-mn">Shortest (seconds)</label><input id="p-mn" className="field num" type="number" min={10} placeholder="default" value={mn} onChange={(e) => setMn(e.target.value)} style={{ width: 110 }} /></div>
            <div><label className="lbl" htmlFor="p-mx">Longest (seconds)</label><input id="p-mx" className="field num" type="number" min={10} placeholder="default" value={mx} onChange={(e) => setMx(e.target.value)} style={{ width: 110 }} /></div>
          </div>
          <p className="muted" style={{ fontSize: 12 }}>This is a target, not a quota. If fewer moments pass the checks, you get fewer clips.</p>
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
          <div><button className="btn primary" disabled={busy || !src || (mode === "story" && !sv && !sa)} onClick={start}>Start production</button></div>
        </div>)}
      {err && <div className="callout block" role="alert" style={{ marginTop: 8 }}>{err}</div>}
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
      <ProductionCard id={id} sources={sources} go={go} />
      <SourcesCard id={id} sources={sources} reload={load} />
      <RequirementsCard id={id} />
    </div>
  );
}
