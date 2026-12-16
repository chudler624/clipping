import { useState } from "react";
import { CheckCircle2, Loader2, Sparkles } from "lucide-react";
import { ApiError, post } from "../api";
import { useNow } from "../hooks";
import type { ClipDetail, HeadlineOption, HeadlineSet, Version } from "../types";
import { APPROACH_LABEL, elapsed } from "../util";

const STATE_TAG: Record<string, { label: string; cls: string }> = {
  proposed: { label: "Proposed", cls: "tag ai" }, selected: { label: "Selected, not rendered yet", cls: "tag flag" }, rendered: { label: "Rendered in a version", cls: "tag plain" }, approved: { label: "Approved", cls: "tag ok" },
};

/** Three options for one headline request. Choosing one does not render anything by itself. */
export function HeadlineOptions({ set, onUse, busy, useLabel }: { set: HeadlineSet; onUse: (o: HeadlineOption) => void; busy: boolean; useLabel: string }) {
  if (set.status === "model_unavailable" || set.status === "failed") return <div className="callout block" role="alert">{set.message || "No headlines were written."} Nothing was invented. You can type your own headline below.</div>;
  return (
    <ul className="list" aria-label="Headline options">
      {set.options.map((o) => (
        <li key={o.id} className="card" style={{ padding: "10px 12px" }}>
          <div className="row2" style={{ justifyContent: "space-between", alignItems: "flex-start" }}>
            <b style={{ fontSize: 15, lineHeight: 1.3 }}>{o.text}</b>
            <button className="btn sm primary" disabled={busy || o.state === "rendered" || o.state === "approved"} onClick={() => onUse(o)}>{useLabel}</button>
          </div>
          <div className="row2" style={{ marginTop: 6 }}>
            <span className="tag plain">{APPROACH_LABEL[o.approach] ?? o.approach}</span>
            {o.recommended && <span className="tag ai" title="The model's pick. It is advice, not a prediction of views.">{set.model?.startsWith("claude") ? "Claude's favorite" : "AI pick"}</span>}
            <span className={STATE_TAG[o.state].cls}>{STATE_TAG[o.state].label}{o.rendered_in.length ? ` (v${o.rendered_in.join(", v")})` : ""}</span>
          </div>
          {o.why && <p className="muted" style={{ marginTop: 6, fontSize: 12.5 }}>{o.why}</p>}
          <p className="muted" style={{ marginTop: 4, fontSize: 12 }}>Grounded in transcript line{o.evidence.length === 1 ? "" : "s"} {o.evidence.join(", ")} · reads {o.readability ?? "—"} on screen</p>
          {o.warnings.map((w, n) => <div key={n} className="callout" style={{ marginTop: 6, fontSize: 12.5 }}>{w}</div>)}
        </li>
      ))}
      {set.options.length < (set.model?.startsWith("claude") ? 5 : 3) && <li className="muted" style={{ fontSize: 12.5 }}>Only {set.options.length} option{set.options.length === 1 ? "" : "s"} passed the checks. {set.rejected.length} were rejected for being unsupported, too long or too similar.</li>}
    </ul>
  );
}

export function CustomHeadline({ onUse, busy, label }: { onUse: (text: string) => void; busy: boolean; label: string }) {
  const [text, setText] = useState("");
  return (
    <div style={{ display: "grid", gap: 6 }}>
      <label htmlFor="own-headline" className="muted" style={{ fontSize: 12.5 }}>Or write your own</label>
      <div className="row2"><input id="own-headline" className="field" style={{ flex: 1 }} maxLength={120} value={text} onChange={(e) => setText(e.target.value)} placeholder="Your headline" />
        <button className="btn" disabled={busy || !text.trim()} onClick={() => onUse(text.trim())}>{label}</button></div>
    </div>
  );
}

export function HeadlineStudio({ detail, view, refresh, openRevision }: { detail: ClipDetail; view: Version; refresh: () => void; openRevision: () => void }) {
  const [direction, setDirection] = useState(""), [busy, setBusy] = useState(false), [err, setErr] = useState<string | null>(null);
  const job = detail.headline_job;
  useNow(!!job);
  const current = detail.versions.find((v) => v.id === detail.clip.current_version_id)!;
  const sets = detail.headlines;
  const latest = sets[0];
  const rev = detail.revisions[0];
  const revisionBusy = !!rev && ["queued", "running", "awaiting_confirmation", "generating_headlines", "needs_choice"].includes(rev.status) && rev.base_version_id === current.id;
  const generate = async () => { setBusy(true); setErr(null); try { await post(`/api/clips/${detail.clip.id}/headlines`, { direction, version_id: current.id }); setDirection(""); refresh(); } catch (e) { setErr(e instanceof ApiError ? e.message : String(e)); } finally { setBusy(false); } };
  const use = async (body: { option_id?: string; text?: string }) => {
    setBusy(true); setErr(null);
    try { await post(`/api/clips/${detail.clip.id}/headline-revision`, { ...body, base_version_id: current.id }); refresh(); openRevision(); } catch (e) { setErr(e instanceof ApiError ? e.message : String(e)); } finally { setBusy(false); }
  };
  return (
    <div className="tabbody">
      <div><h3>Headline studio</h3><p className="muted" style={{ marginTop: 4, fontSize: 12.5 }}>Written locally from this clip's transcript. Every option is checked against what is actually said. Choosing one prepares a revision you still confirm; nothing renders and nothing is approved until you decide.</p></div>
      <div className="card"><div className="muted" style={{ fontSize: 12 }}>Headline on v{current.number}{view.id !== current.id ? ` (you are viewing v${view.number})` : ""}</div><b style={{ fontSize: 15 }}>{current.headline}</b></div>
      {job ? (
        <div className="card" aria-live="polite"><div className="row2"><Loader2 size={15} className="spin" aria-hidden style={{ color: "var(--tally)" }} /><b>{job.status === "queued" ? "Waiting for the local model" : "Writing headline options"}</b></div>
          <p className="muted num" style={{ fontSize: 12.5, marginTop: 6 }}>{job.status === "running" ? `Running for ${elapsed(job.started_at)}. ` : ""}A local model is reading the transcript; this takes up to a minute and continues if you leave this page.</p></div>
      ) : (
        <div style={{ display: "grid", gap: 6 }}>
          <label htmlFor="hl-dir" className="muted" style={{ fontSize: 12.5 }}>Optional direction (for example “shorter”, “more curious”, “about the money”)</label>
          <div className="row2"><input id="hl-dir" className="field" style={{ flex: 1 }} maxLength={120} value={direction} onChange={(e) => setDirection(e.target.value)} placeholder="Leave empty for three fresh options" />
            <button className="btn primary" disabled={busy} onClick={generate}><Sparkles size={14} aria-hidden />{latest ? "Write three more" : "Suggest three headlines"}</button></div>
        </div>
      )}
      {err && <div className="callout block" role="alert">{err}</div>}
      {revisionBusy && <div className="callout info">A revision is already open for v{current.number}. Finish or discard it in Notes before preparing another.</div>}
      {latest && <><div className="muted" style={{ fontSize: 12 }}>{latest.direction ? `Direction: “${latest.direction}” · ` : ""}{latest.model}{latest.payoff ? ` · payoff: “${latest.payoff}”` : ""}</div>
        <HeadlineOptions set={latest} busy={busy || revisionBusy} onUse={(o) => use({ option_id: o.id })} useLabel="Use this one" /></>}
      <CustomHeadline busy={busy || revisionBusy} onUse={(text) => use({ text })} label="Use my headline" />
      {sets.length > 1 && (
        <details><summary className="muted" style={{ cursor: "pointer", fontSize: 12.5 }}>Earlier suggestions ({sets.length - 1})</summary>
          <div style={{ display: "grid", gap: 10, marginTop: 8 }}>{sets.slice(1).map((s) => <div key={s.id}><div className="muted" style={{ fontSize: 12 }}>{s.created_at.slice(0, 16).replace("T", " ")}{s.direction ? ` · “${s.direction}”` : ""}</div>
            <ul className="list">{s.options.map((o) => <li key={o.id} className="row2"><span>{o.text}</span><span className={STATE_TAG[o.state].cls}>{STATE_TAG[o.state].label}</span></li>)}</ul></div>)}</div></details>
      )}
      <p className="muted" style={{ fontSize: 12 }}><CheckCircle2 size={12} style={{ verticalAlign: -1 }} aria-hidden /> Headlines are advice from a local model. Nothing here predicts how a clip will perform.</p>
    </div>
  );
}
