import { useState } from "react";
import { AlertTriangle, Ban, CheckCircle2, CircleHelp, Loader2, Sparkles } from "lucide-react";
import { ApiError, post } from "../api";
import { useNow } from "../hooks";
import type { ClipDetail, Interpretation, Revision, Version } from "../types";
import { ISSUE_LABEL, OP_LABEL, elapsed, tc } from "../util";
import { CustomHeadline, HeadlineOptions } from "./Headlines";
import { BackgroundMusic, requestedBackgroundTrack } from "./BackgroundMusic";

function opText(o: { op: string; args: Record<string, unknown> }) {
  const a = o.args;
  if (o.op === "set_headline") return `“${a.text}”`;
  if (["trim_start", "trim_end", "extend_start", "extend_end"].includes(o.op)) return `${a.seconds} s`;
  if (o.op === "fix_caption") return `“${a.from}” → “${a.to}”`;
  if (o.op === "add_emphasis" || o.op === "remove_emphasis") return `“${a.word}”`;
  if (o.op === "nudge_style") return `${String(a.target).replace(/_/g, " ")} ${Number(a.steps) > 0 ? "+" : ""}${a.steps}`;
  if (o.op === "set_start" || o.op === "set_end") return `transcript line ${a.line}`;
  if (o.op === "shift_start" || o.op === "shift_end") return `${Math.abs(Number(a.sentences))} sentence(s) ${Number(a.sentences) < 0 ? "earlier" : "later"}`;
  return "";
}

export function InterpretationCard({ rev, nextNumber, onChanged, onSuggest }: { rev: Revision; nextNumber: number; onChanged: () => void; onSuggest: (text: string) => void }) {
  const i = rev.interpretation as Interpretation;
  const [busy, setBusy] = useState(false), [err, setErr] = useState<string | null>(null);
  const confirm = async () => { setBusy(true); setErr(null); try { await post(`/api/revisions/${rev.id}/confirm`); onChanged(); } catch (e) { setErr(e instanceof ApiError ? e.message : String(e)); } finally { setBusy(false); } };
  const discard = async () => { setBusy(true); try { await post(`/api/revisions/${rev.id}/cancel`); onChanged(); } finally { setBusy(false); } };
  return (
    <section className="card ai" aria-label="Interpreted request">
      <div className="row2" style={{ justifyContent: "space-between" }}>
        <h3><Sparkles size={14} style={{ verticalAlign: -2, marginRight: 6 }} aria-hidden />What I understood</h3>
        <span className="tag ai" title={i.interpreter.includes("ollama") ? "Precise rules read what they could; a local model read the rest." : "Interpreted by precise rules. No model was used."}>{i.interpreter.includes("ollama") ? "Rules + local model" : "Rules"}</span>
      </div>
      <p className="muted" style={{ margin: "6px 0 10px" }}>“{rev.instruction}”</p>
      {i.operations.length > 0 && (
        <ul className="list">{(i.operations ?? []).map((o, n) => (
          <li key={n}><b>{OP_LABEL[o.op] ?? o.op}</b> · {opText(o)}{o.resolved?.note && <div className="muted" style={{ fontSize: 12.5 }}>{o.resolved.note}</div>}</li>
        ))}</ul>
      )}
      {i.changes.length > 0 && (
        <div className="diff" style={{ marginTop: 10 }}>
          {(i.changes ?? []).map((c) => (<><span className="muted" key={c.field + "l"}>{c.field}</span><span key={c.field}><span className="old">{c.from}</span><br /><span className="new">{c.to}</span></span></>))}
        </div>
      )}
      {i.expected && (
        <p style={{ marginTop: 10 }}>New length <b className="num">{i.expected.duration_s.toFixed(1)} s</b> <span className="muted">(now {i.expected.previous_duration_s.toFixed(1)} s)</span>. Opens with: <span className="ink2">“{i.expected.first_line.slice(0, 90)}{i.expected.first_line.length > 90 ? "…" : ""}”</span></p>
      )}
      <div style={{ display: "grid", gap: 6, marginTop: 10 }}>
        {(i.warnings ?? []).map((w, n) => (
          <div key={n} className={"callout" + (w.blocking ? " block" : "")}>{w.blocking ? <><Ban size={13} style={{ verticalAlign: -2 }} aria-hidden /> <b>Blocks rendering:</b> </> : <><AlertTriangle size={13} style={{ verticalAlign: -2 }} aria-hidden /> <b>{w.kind === "owner_preference" ? "Your preference:" : "Heads up:"}</b> </>}{w.text}</div>
        ))}
        {(i.issues ?? []).map((u, n) => (
          <div key={n} className="callout info"><CircleHelp size={13} style={{ verticalAlign: -2 }} aria-hidden /> <b>{ISSUE_LABEL[u.kind] ?? u.kind}:</b> {u.text}
            {u.suggestions.length > 0 && <div className="row2" style={{ marginTop: 6 }}>{u.suggestions.map((s) => <button key={s} className="btn sm" onClick={() => onSuggest(s)}>{s}</button>)}</div>}</div>
        ))}
        {(i.notes ?? []).map((n, k) => <div key={k} className="muted" style={{ fontSize: 12.5 }}>{n}</div>)}
      </div>
      {i.preserved.length > 0 && i.status === "ready" && <p className="muted" style={{ marginTop: 10, fontSize: 12.5 }}><b className="ink2">Stays exactly the same:</b> {i.preserved.join(" · ")}.</p>}
      {err && <div className="callout block" role="alert" style={{ marginTop: 10 }}>{err}</div>}
      <div className="row2" style={{ marginTop: 12 }}>
        {rev.status === "awaiting_confirmation" && <button className="btn primary" disabled={busy || i.blockers.length > 0} onClick={confirm}>{i.partial ? `Render the supported changes as v${nextNumber}` : `Render v${nextNumber}`}</button>}
        <button className="btn" onClick={discard} disabled={busy}>{rev.status === "awaiting_confirmation" ? "Discard" : "Dismiss"}</button>
      </div>
      {rev.status === "awaiting_confirmation" && <p className="muted" style={{ marginTop: 8, fontSize: 12.5 }}>Nothing is rendered until you press the button. The render creates a new version; v{nextNumber - 1} is never changed.</p>}
    </section>
  );
}

const STAGE_LABEL: Record<string, string> = { setup: "Preparing the transcript and settings", render: "Rendering with the existing engine", finalize: "Saving the new version", verify: "Checking the new file", done: "Finishing", qa: "Engine quality checks" };

export function JobCard({ rev, open }: { rev: Revision; open: (versionId: string) => void }) {
  const job = rev.job;
  useNow(rev.status === "running" || rev.status === "queued");
  const [log, setLog] = useState(false);
  if (rev.status === "completed" && rev.result_version_id) return <section className="card" style={{ borderColor: "var(--ok)" }}><p><CheckCircle2 size={14} style={{ verticalAlign: -2, color: "var(--ok)" }} aria-hidden /> <b>New version ready.</b> It has its own file and its own approval, and has not inherited any decision.</p><button className="btn sm" style={{ marginTop: 8 }} onClick={() => open(rev.result_version_id!)}>Open it</button></section>;
  if (rev.status === "failed") return <section className="card" style={{ borderColor: "var(--bad)" }}><p><span className="tag fail">Failed</span> {rev.error?.message ?? "The render failed."}</p><p className="muted" style={{ marginTop: 6, fontSize: 12.5 }}>No new version was created and the current version is unchanged.{rev.error?.code ? ` Code: ${rev.error.code}.` : ""} You can edit the request and try again.</p></section>;
  if (!job) return null;
  const stage = job.stage ?? "";
  const lines = (job.events ?? []).filter((e) => ["started", "stage", "engine_progress", "interrupted", "queued"].includes(e.kind));
  return (
    <section className="card" aria-live="polite">
      <div className="row2"><Loader2 size={15} className="spin" aria-hidden style={{ color: "var(--tally)" }} /><b>{job.status === "queued" ? "Waiting for a free slot" : STAGE_LABEL[stage] ?? "Working"}</b></div>
      <p className="muted num" style={{ marginTop: 6, fontSize: 12.5 }}>{job.status === "running" ? `Running for ${elapsed(job.started_at)} · ` : ""}attempt {Math.max(job.attempts, job.status === "queued" ? 0 : 1)}{job.status === "queued" ? " not started" : ""} · this stays here if you refresh the page</p>
      <p className="muted" style={{ marginTop: 4, fontSize: 12.5 }}>The progress shown is what the engine reports; no percentage is estimated.</p>
      <button className="btn sm" style={{ marginTop: 8 }} onClick={() => setLog(!log)} aria-expanded={log}>{log ? "Hide" : "Show"} job log</button>
      {log && <ul className="list num" style={{ marginTop: 8, fontSize: 12 }}>{lines.map((e, n) => <li key={n} className="muted">{e.ts.slice(11, 19)} · {e.kind}{e.data?.stage ? ` · ${String(e.data.stage)}` : ""}{e.data?.percent != null ? ` ${String(e.data.percent)}%` : ""}</li>)}</ul>}
    </section>
  );
}

export function ChoiceCard({ rev, onChanged, onSuggest }: { rev: Revision; onChanged: () => void; onSuggest: (text: string) => void }) {
  const i = rev.interpretation as Interpretation;
  const [busy, setBusy] = useState(false), [err, setErr] = useState<string | null>(null);
  const pick = async (body: { option_id?: string; text?: string }) => { setBusy(true); setErr(null); try { await post(`/api/revisions/${rev.id}/headline`, body); onChanged(); } catch (e) { setErr(e instanceof ApiError ? e.message : String(e)); } finally { setBusy(false); } };
  const discard = async () => { setBusy(true); try { await post(`/api/revisions/${rev.id}/cancel`); onChanged(); } finally { setBusy(false); } };
  const set = rev.headline_set;
  return (
    <section className="card ai" aria-label="Choose a headline">
      <h3><Sparkles size={14} style={{ verticalAlign: -2, marginRight: 6 }} aria-hidden />Pick a headline</h3>
      <p className="muted" style={{ margin: "6px 0 10px" }}>“{rev.instruction}”</p>
      {i.operations.length > 0 && <p className="ink2" style={{ marginBottom: 10 }}>Also ready: {(i.operations ?? []).map((o) => `${OP_LABEL[o.op] ?? o.op} ${opText(o)}`).join("; ")}. These render together with your choice.</p>}
      {set ? <HeadlineOptions set={set} busy={busy} onUse={(o) => pick({ option_id: o.id })} useLabel="Use this headline" /> : <div className="callout info">No options were produced. Type your own below.</div>}
      <div style={{ marginTop: 10 }}><CustomHeadline busy={busy} onUse={(text) => pick({ text })} label="Use my headline" /></div>
      {(i.issues ?? []).map((u, n) => <div key={n} className="callout info" style={{ marginTop: 8 }}><CircleHelp size={13} style={{ verticalAlign: -2 }} aria-hidden /> <b>{ISSUE_LABEL[u.kind] ?? u.kind}:</b> {u.text}{u.suggestions.length > 0 && <div className="row2" style={{ marginTop: 6 }}>{u.suggestions.map((s) => <button key={s} className="btn sm" onClick={() => onSuggest(s)}>{s}</button>)}</div>}</div>)}
      {err && <div className="callout block" role="alert" style={{ marginTop: 10 }}>{err}</div>}
      <div className="row2" style={{ marginTop: 12 }}><button className="btn" onClick={discard} disabled={busy}>Discard</button></div>
      <p className="muted" style={{ marginTop: 8, fontSize: 12.5 }}>Choosing a headline shows you the full change first. Nothing renders until you confirm it.</p>
    </section>
  );
}

function WritingCard({ rev }: { rev: Revision }) {
  useNow(true);
  return <section className="card" aria-live="polite"><div className="row2"><Loader2 size={15} className="spin" aria-hidden style={{ color: "var(--tally)" }} /><b>Writing three headline options</b></div>
    <p className="muted" style={{ marginTop: 6, fontSize: 12.5 }}>“{rev.instruction}”. A local model is reading the transcript. This continues if you leave the page; nothing is rendered yet.</p></section>;
}

const OPEN = ["awaiting_confirmation", "needs_clarification", "unsupported", "needs_choice", "generating_headlines"];

export function RevisionPanel({ detail, view, unusedNotes, refresh, focusRef, openVersion }: { detail: ClipDetail; view: Version; unusedNotes: string; refresh: () => void; focusRef: React.RefObject<HTMLTextAreaElement | null>; openVersion: (id: string) => void }) {
  const [text, setText] = useState(""), [busy, setBusy] = useState(false), [err, setErr] = useState<string | null>(null);
  const [musicHint, setMusicHint] = useState("");
  const current = detail.versions.find((v) => v.id === detail.clip.current_version_id)!;
  const latest = detail.revisions[0];
  const open = latest && OPEN.includes(latest.status) && latest.base_version_id === current.id;
  const active = latest && ["queued", "running"].includes(latest.status);
  const submit = async () => {
    const named = requestedBackgroundTrack(text);
    if (named) { setMusicHint(named); return; }
    setBusy(true); setErr(null);
    try { await post(`/api/clips/${detail.clip.id}/revisions`, { base_version_id: current.id, instruction: text }); setText(""); refresh(); }
    catch (e) { setErr(e instanceof ApiError ? e.message : String(e)); } finally { setBusy(false); }
  };
  const suggest = async (s: string) => {                                  // a suggestion starts a fresh request with that text
    setBusy(true); setErr(null);
    try { if (latest && OPEN.includes(latest.status)) await post(`/api/revisions/${latest.id}/cancel`); await post(`/api/clips/${detail.clip.id}/revisions`, { base_version_id: current.id, instruction: s }); refresh(); }
    catch (e) { setErr(e instanceof ApiError ? e.message : String(e)); } finally { setBusy(false); }
  };
  const onViewingOld = view.id !== current.id;
  const showForm = !active && !open;
  return (
    <div style={{ display: "grid", gap: 10 }}>
      <h3>Request a revision</h3>
      <BackgroundMusic key={view.id} clipId={detail.clip.id} view={view} hint={musicHint} refresh={refresh} openVersion={openVersion} />
      {onViewingOld && <div className="callout info">You are looking at v{view.number}. Revisions are made from the latest version, v{current.number}.</div>}
      {showForm && (
        <>
          <label className="sr" htmlFor="rev-text">Describe the change</label>
          <textarea id="rev-text" ref={focusRef} className="field" rows={3} value={text} onChange={(e) => setText(e.target.value)} placeholder={'For example: trim .25 seconds at the end, make a better headline, fix the caption “Sarhant” to “Serhant”'}
            onKeyDown={(e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey) && text.trim()) void submit(); }} />
          <div className="row2">
            <button className="btn primary" disabled={busy || !text.trim()} onClick={submit}>Preview the change</button>
            {unusedNotes && <button className="btn sm" onClick={() => setText((t) => (t ? t + ". " : "") + unusedNotes)}>Use my notes</button>}
            <span className="muted" style={{ fontSize: 12 }}><span className="kbd">Ctrl</span>+<span className="kbd">Enter</span></span>
          </div>
          {err && <div className="callout block" role="alert">{err}</div>}
          <p className="muted" style={{ fontSize: 12.5 }}>You can ask for several changes at once. Exact trims (“.25 seconds”, “250 ms”, “half a second”), a new headline (“make a better headline” offers three), caption word fixes, emphasis, and small headline or caption position and size changes. Anything unsupported is named back to you, and the rest still goes ahead.</p>
        </>
      )}
      {err && !showForm && <div className="callout block" role="alert">{err}</div>}
      {open && latest.status === "generating_headlines" && <WritingCard rev={latest} />}
      {open && latest.status === "needs_choice" && <ChoiceCard rev={latest} onChanged={refresh} onSuggest={suggest} />}
      {open && ["awaiting_confirmation", "needs_clarification", "unsupported"].includes(latest.status) && <InterpretationCard rev={latest} nextNumber={current.number + 1} onChanged={refresh} onSuggest={suggest} />}
      {latest && !open && <JobCard rev={latest} open={openVersion} />}
    </div>
  );
}
export { tc };
