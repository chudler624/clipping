import { useCallback, useEffect, useState } from "react";
import { ApiError, get, post, put } from "./api";
import type { Version, WatermarkView, WmStatus } from "./types";

const errText = (e: unknown) => (e instanceof ApiError ? e.message : String(e));
const PLATFORMS = ["Instagram", "TikTok", "YouTube"];
const STATE_WORDS: Record<string, string> = { required: "Required", optional: "Optional (not required)", prohibited: "Not permitted", unknown: "Unknown", conflict: "Statements disagree" };
const TAG: Record<string, string> = { required: "human", optional: "plain", prohibited: "flag", unknown: "flag", conflict: "fail" };

function Row({ platform, st }: { platform: string; st: WmStatus }) {
  return (
    <tr data-testid={`wm-row-${platform}`}>
      <td><b>{platform}</b></td>
      <td><span className={`tag ${TAG[st.state]}`}>{STATE_WORDS[st.state]}</span> <span className="muted" style={{ fontSize: 12 }}>{st.confirmed ? "confirmed by you" : st.explicit ? "not confirmed" : "nothing recorded"}</span></td>
      <td>{st.asset.available ? <span className="tag ok">Image on file</span> : <span className="tag plain">No image registered</span>}{st.asset.path && <div className="muted" style={{ fontSize: 11.5, overflowWrap: "anywhere" }}>{st.asset.path}</div>}</td>
      <td>{st.label}</td>
    </tr>
  );
}

export function WatermarkCard({ id }: { id: string }) {
  const [v, setV] = useState<WatermarkView | null>(null), [err, setErr] = useState<string | null>(null), [msg, setMsg] = useState<string | null>(null), [busy, setBusy] = useState(false);
  const [def, setDef] = useState("optional"), [over, setOver] = useState<Record<string, string>>({}), [excerpt, setExcerpt] = useState(""), [source, setSource] = useState("");
  const [aplat, setAplat] = useState("Instagram"), [apath, setApath] = useState("");
  const load = useCallback(() => { get<WatermarkView>(`/api/campaigns/${id}/watermark`).then(setV).catch((e) => setErr(errText(e))); }, [id]);
  useEffect(load, [load]);
  const run = async (fn: () => Promise<unknown>, done: string) => { setBusy(true); setErr(null); setMsg(null); try { await fn(); setMsg(done); load(); } catch (e) { setErr(errText(e)); } finally { setBusy(false); } };
  if (!v) return <div className="card"><h2>Watermark and disclosure</h2>{err ? <div className="callout block" role="alert">{err}</div> : <p className="muted">Loading…</p>}</div>;
  const o = v.overall, ev = v.stored_rule?.value.evidence?.length ? v.stored_rule.value.evidence : o.evidence;
  const confirmedBy = v.stored_rule?.state ?? (o.confirmed ? "owner_confirmed" : null);
  return (
    <div className="card" aria-labelledby="wm-h" data-testid="watermark-card">
      <h2 id="wm-h">Watermark and disclosure</h2>
      <p className="ink2" style={{ margin: "4px 0 10px" }}>A watermark is added to a draft only when this campaign requires one and its image is on file. When the rule is optional, not stated or in doubt, the draft is rendered clean and is simply not marked campaign-ready until the rule is settled.</p>
      <div className="row2" data-testid="wm-headline"><span className={`tag ${TAG[o.state]}`} data-testid="wm-state">{o.label}</span><span className="muted">Rule: {STATE_WORDS[o.state]}{o.requirement_version ? ` · requirements version ${o.requirement_version}` : ""} · {o.confirmed ? "confirmed by you" : "not confirmed by you"}</span></div>
      {o.conflicts.map((c, i) => <div key={i} className="callout block" role="alert" style={{ marginTop: 8 }} data-testid="wm-conflict">{c.detail}. Choose the right rule below.</div>)}
      {v.warnings.filter((w) => w.id.startsWith("disclosure")).map((w) => <div key={w.id} className="callout" role="note" style={{ marginTop: 8 }} data-testid="wm-disclosure-warning"><b>{w.label}.</b> {w.text}</div>)}
      <table className="table" style={{ marginTop: 10 }}><thead><tr><th>Destination</th><th>Rule</th><th>Watermark image</th><th>Status</th></tr></thead><tbody>{PLATFORMS.map((p) => v.platforms[p] && <Row key={p} platform={p} st={v.platforms[p]} />)}</tbody></table>
      <h3 style={{ marginTop: 14, fontSize: 14 }}>What the campaign said</h3>
      {ev.length === 0 ? <p className="muted" data-testid="wm-no-evidence">Nothing about watermarks has been read or recorded for this campaign. That is not the same as “optional”.</p> : (
        <ul className="list" style={{ marginTop: 6 }}>{ev.map((e, i) => <li key={i} className="callout info" data-testid="wm-evidence"><b>{STATE_WORDS[e.state] ?? e.state}</b> ({e.scope ?? "all platforms"}){e.excerpt ? <>: “{e.excerpt}”</> : null}<div className="muted" style={{ fontSize: 12 }}>{e.source ?? "source not recorded"}{e.method ? ` · ${e.method}` : ""}{e.observed_at ? ` · ${e.observed_at}` : ""} · {e.confirmed || confirmedBy === "owner_confirmed" ? "confirmed by you" : e.extracted ? "read from text, not confirmed" : "not confirmed"}</div></li>)}</ul>)}
      <div className="row2" style={{ marginTop: 8 }}>{o.source && <span className="muted" style={{ fontSize: 12 }}>Source: {o.source}</span>}</div>
      <details style={{ marginTop: 12 }}><summary>Set or correct the rule</summary>
        <div style={{ display: "grid", gap: 8, marginTop: 8, maxWidth: 560 }}>
          <label className="lbl" htmlFor="wm-def">For every platform</label>
          <select id="wm-def" className="field" value={def} onChange={(e) => setDef(e.target.value)}><option value="required">Required</option><option value="optional">Optional (explicitly not required)</option><option value="prohibited">Not permitted</option></select>
          <div className="row2" style={{ gap: 12 }}>{PLATFORMS.map((p) => <div key={p}><label className="lbl" htmlFor={`wm-o-${p}`}>{p} differs?</label><select id={`wm-o-${p}`} className="field" value={over[p] ?? ""} onChange={(e) => setOver({ ...over, [p]: e.target.value })}><option value="">same as above</option><option value="required">Required</option><option value="optional">Optional</option><option value="prohibited">Not permitted</option></select></div>)}</div>
          <label className="lbl" htmlFor="wm-ex">Where the brief says so (quote it)</label>
          <textarea id="wm-ex" className="field" rows={2} maxLength={600} value={excerpt} onChange={(e) => setExcerpt(e.target.value)} />
          <label className="lbl" htmlFor="wm-src">Source</label>
          <input id="wm-src" className="field" maxLength={400} value={source} onChange={(e) => setSource(e.target.value)} placeholder="For example: campaign brief, “Requirements” section" />
          <div><button className="btn primary" disabled={busy} data-testid="wm-save-rule" onClick={() => run(() => put(`/api/campaigns/${id}/watermark-rule`, { default: def, platforms: Object.fromEntries(Object.entries(over).filter(([, x]) => x)), excerpt, source, state: "owner_confirmed" }), "Rule saved as confirmed by you (a new requirements version; earlier versions and approved files are untouched).")}>Save as confirmed</button></div>
        </div>
      </details>
      <details style={{ marginTop: 8 }}><summary>Register a watermark image</summary>
        <div style={{ display: "grid", gap: 8, marginTop: 8, maxWidth: 560 }}>
          <p className="muted" style={{ margin: 0, fontSize: 12.5 }}>An image on file is not proof that the campaign requires it. It is only used when the rule is “required”.</p>
          <label className="lbl" htmlFor="wm-ap">Platform</label><select id="wm-ap" className="field" value={aplat} onChange={(e) => setAplat(e.target.value)}>{PLATFORMS.map((p) => <option key={p}>{p}</option>)}</select>
          <label className="lbl" htmlFor="wm-path">Path to the PNG on this computer</label><input id="wm-path" className="field" value={apath} onChange={(e) => setApath(e.target.value)} />
          <div><button className="btn" disabled={busy || !apath.trim()} onClick={() => run(() => post(`/api/campaigns/${id}/watermark-asset`, { platform: aplat, path: apath.trim() }), "Image registered.")}>Register image</button></div>
        </div>
      </details>
      {err && <div className="callout block" role="alert" style={{ marginTop: 8 }}>{err}</div>}
      {msg && <div className="callout" role="status" style={{ marginTop: 8 }}>{msg}</div>}
    </div>
  );
}

const STATE_TAG: Record<string, string> = { expected_present: "ok", expected_absent: "ok", not_selected: "plain", unresolved: "flag", incorrect_asset: "fail", wrong_platform: "fail", inconclusive: "flag" };

export function VersionWatermarkPanel({ view, refresh }: { view: Version; refresh: () => void }) {
  const w = view.watermark, [busy, setBusy] = useState(false), [err, setErr] = useState<string | null>(null), [msg, setMsg] = useState<string | null>(null);
  if (!w) return null;
  const queue = async (path: string, body: unknown, done: string) => { setBusy(true); setErr(null); setMsg(null); try { await post(path, body); setMsg(done); refresh(); } catch (e) { setErr(errText(e)); } finally { setBusy(false); } };
  const treatment = w.treatment === "none" ? "Clean render: no watermark was composited" : w.legacy ? `Watermark added by the original renderer${w.rendered_for ? ` (${w.rendered_for})` : ""}` : `Watermark added${w.rendered_for ? ` (${w.rendered_for})` : ""}`;
  return (
    <div className="card" data-testid="version-watermark" style={{ display: "grid", gap: 6 }}>
      <h4 style={{ fontSize: 13 }}>Watermark and disclosure <span className="muted" style={{ fontWeight: 400 }}>this exact file</span></h4>
      <div className="row2"><span className={`tag ${STATE_TAG[w.state] ?? "plain"}`} data-testid="version-wm-label">{w.label}</span>{w.blocks_ready_to_post ? <span className="tag flag">Blocks Ready to Post</span> : <span className="tag ok">Does not block Ready to Post</span>}</div>
      <div style={{ fontSize: 13 }}><b>Treatment:</b> {treatment}.</div>
      <div style={{ fontSize: 13 }}><b>Rule for {w.destination ?? "this destination"}:</b> {w.rule}{w.rule_confirmed ? " (confirmed by you)" : " (not confirmed)"}.</div>
      <div style={{ fontSize: 13 }}>{w.detail}</div>
      <div className="muted" style={{ fontSize: 12 }}>Measured on the file: {w.measurement ? `${w.measurement.status} — ${w.measurement.detail}` : "no watermark measurement recorded for this version"}</div>
      {w.proof?.video_md5_final && <div className="muted" style={{ fontSize: 11.5, overflowWrap: "anywhere" }}>Picture identical to the engine's own render (md5 {w.proof.video_md5_final}); no mark was composited.</div>}
      <div style={{ fontSize: 13 }} data-testid="version-disclosure"><span className={`tag ${w.disclosure.blocks ? "flag" : "ok"}`}>{w.disclosure.label}</span> {w.disclosure.detail}</div>
      <div className="row2">
        <button className="btn sm" disabled={busy} onClick={() => queue(`/api/versions/${view.id}/watermark-revision`, { treatment: "follow_rule" }, "A new version is being rendered with the campaign's current rule. It needs its own checks and approval.")}>New version following the current rule</button>
        <button className="btn sm" disabled={busy} onClick={() => queue(`/api/versions/${view.id}/watermark-revision`, { treatment: "none" }, "A clean version is being rendered.")}>New clean version</button>
        {w.disclosure.state === "needs_render" && <button className="btn sm" disabled={busy} onClick={() => queue(`/api/versions/${view.id}/disclosure-revision`, {}, "A new version is being rendered with the chosen disclosure.")}>New version with the chosen disclosure</button>}
      </div>
      <p className="muted" style={{ margin: 0, fontSize: 12 }}>A change makes a new version. It is never approved automatically and the approved file is never edited.</p>
      {err && <div className="callout block" role="alert">{err}</div>}{msg && <div className="callout" role="status">{msg}</div>}
    </div>
  );
}
