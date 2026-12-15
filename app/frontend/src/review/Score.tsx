import { useState } from "react";
import { ApiError, post } from "../api";
import type { AssessmentView, ClipDetail, Version } from "../types";

const fmt = (n: number) => (Number.isInteger(n) ? String(n) : n.toFixed(1));

export function ScoreChip({ a, blocked }: { a: AssessmentView | null; blocked?: boolean }) {
  if (!a) return <span className="tag plain" title="No editorial assessment yet">not scored</span>;
  const prov = a.status !== "complete";
  return <span className={`tag ${blocked ? "plain" : "ai"}`} title={`${a.label}: ${fmt(a.awarded)} of the ${fmt(a.assessed_max)} points that could be assessed (${Math.round(a.coverage * 100)}% coverage). Rubric ${a.rubric_version}.`}>
    <b className="num">{fmt(a.awarded)}</b>{prov ? <span>· prov.</span> : null}</span>;
}


/** The version's persisted score, always shown as a number or an explicit reason there is none. Never a guess. */
export function ScoreBadge({ a, blocked, version, big }: { a: AssessmentView | null; blocked?: boolean; version?: number; big?: boolean }) {
  const of = version ? ` for v${version}` : "";
  if (blocked) {
    return <span className="sbadge blocked" data-testid="score-badge" data-state="blocked" title={`Blocked by a mandatory check, so it cannot be posted${a ? `; its editorial score${of} is ${fmt(a.awarded)} of 100` : ""}.`}>
      <b>Blocked</b><i>{a ? `scored ${fmt(a.awarded)} · cannot be posted` : "cannot be posted"}</i></span>;
  }
  if (!a) return <span className="sbadge none" data-testid="score-badge" data-state="unscored" title={`No editorial score${of} has been recorded yet, so this clip is not ranked by a score.`}><b>Unscored</b><i>no points yet</i></span>;
  const prov = a.status !== "complete";
  return <span className={`sbadge ${prov ? "prov" : "full"}${big ? " big" : ""}`} data-testid="score-badge" data-state={prov ? "provisional" : "complete"} data-awarded={a.awarded}
    title={`Editorial score${of}: ${fmt(a.awarded)} of 100 points. ${Math.round(a.coverage * 100)}% of the rubric could be assessed (${fmt(a.assessed_max)} points)${prov && a.normalized_estimate != null ? `; if the unassessed parts matched the rest it would be about ${a.normalized_estimate}` : ""}. It is not a prediction of views.`}>
    <b className="num">{fmt(a.awarded)}</b><i>/100 · {prov ? "provisional" : "complete"} · {Math.round(a.coverage * 100)}% assessed</i></span>;
}

export function ScoreTab({ detail, view, refresh }: { detail: ClipDetail; view: Version; refresh: () => void }) {
  const a = detail.assessments?.[view.id] ?? null;
  const [busy, setBusy] = useState(false), [err, setErr] = useState<string | null>(null);
  const [cap, setCap] = useState("ok"), [int, setInt] = useState("ok"), [open, setOpen] = useState<string | null>(null);
  const run = async (fn: () => Promise<unknown>) => { setBusy(true); setErr(null); try { await fn(); refresh(); } catch (e) { setErr(e instanceof ApiError ? e.message : String(e)); } finally { setBusy(false); } };
  const hist = (detail.assessment_history ?? []).filter((h) => h.version_id === view.id);
  const fails = detail.checks[view.id]?.filter((c) => c.severity === "mandatory" && c.status === "fail") ?? [];
  return (
    <div className="tabbody">
      <div>
        <h3>Editorial score for v{view.number}</h3>
        <p className="muted" style={{ marginTop: 4, fontSize: 12.5 }}>Helps you decide what to review first. It does not predict views, virality, revenue or acceptance, and it never overrides a mandatory check.</p>
      </div>
      {fails.length > 0 && <div className="callout block" role="alert"><b>Blocked by a mandatory check.</b> A high score does not change that. {fails.map((f) => f.title).join("; ")}</div>}
      {!a ? (
        <div className="card"><p>This version has not been scored.</p>
          <p className="muted" style={{ fontSize: 12.5, marginTop: 4 }}>Scoring measures what it can from the file and asks the local model to judge the hook, payoff and headline. Nothing is sent off this computer.</p>
          <div style={{ marginTop: 8 }}><button className="btn" disabled={busy} onClick={() => run(() => post(`/api/versions/${view.id}/assess`, {}))}>Score this version</button></div></div>
      ) : (
        <>
          <div className="card" style={{ display: "grid", gap: 6 }}>
            <div className="row2" style={{ alignItems: "baseline" }}>
              <span style={{ font: "600 28px var(--ui)" }} className="num">{fmt(a.awarded)}</span><span className="muted">of {fmt(a.assessed_max)} assessable points</span>
              <span className={`tag ${a.status === "complete" ? "ok" : "flag"}`}>{a.status === "complete" ? "complete" : "provisional"}</span>
            </div>
            <p className="muted" style={{ fontSize: 12.5 }}>Coverage {Math.round(a.coverage * 100)}% (out of 100). {a.status !== "complete" && a.normalized_estimate != null ? `Provisional estimate ${a.normalized_estimate} / 100 if the unassessed parts matched the rest. It is not a complete score.` : ""}</p>
            <p className="muted" style={{ fontSize: 12 }}>Rubric {a.rubric_version} · {a.method} · {new Date(a.created_at).toLocaleString()}</p>
          </div>
          <ul className="list" aria-label="Score breakdown">
            {a.criteria?.map((c) => (
              <li key={c.key}>
                <button className="cmt" aria-expanded={open === c.key} onClick={() => setOpen(open === c.key ? null : c.key)} style={{ width: "100%" }}>
                  <span className="at num">{c.awarded == null ? "–" : fmt(c.awarded)}/{c.max}</span><span>{c.label}{c.status !== "assessed" ? <span className="muted"> · {c.status === "partial" ? `assessed ${fmt(c.assessed_max)} of ${c.max}` : "not assessed"}</span> : null}</span>
                </button>
                {open === c.key && (
                  <ul style={{ margin: "4px 0 10px 12px", display: "grid", gap: 6, fontSize: 12.5 }}>
                    {c.aspects.map((x) => (
                      <li key={x.key}>
                        <b className="num">{x.awarded == null ? "–" : fmt(x.awarded)}/{x.max}</b> {x.label}
                        {x.status === "requires_human_review" && <span className="tag human" style={{ marginLeft: 6 }}>needs you</span>}
                        {x.status === "not_assessed" && <span className="tag plain" style={{ marginLeft: 6 }}>not assessed</span>}
                        <div className="muted">{x.explanation}</div>
                        {x.evidence.length > 0 && <div className="ink2" style={{ fontStyle: "italic" }}>“{x.evidence[0]}”</div>}
                        <div className="muted" style={{ fontSize: 11.5 }}>{x.method}{x.confidence ? ` · confidence ${x.confidence}` : ""}</div>
                      </li>
                    ))}
                  </ul>
                )}
              </li>
            ))}
          </ul>
          {a.missing && a.missing.some((m) => m.status === "requires_human_review") && (
            <div className="card" style={{ display: "grid", gap: 8 }}>
              <h4 style={{ fontSize: 12.5 }}>Your check <span className="tag human">yours</span></h4>
              <p className="muted" style={{ fontSize: 12.5 }}>Only a person can judge two things. Watch once with sound and record what you found; this adds a new assessment and keeps the earlier one.</p>
              <label className="lbl" htmlFor="oc-cap">Captions: names, numbers and spelling match what is said</label>
              <select id="oc-cap" className="field" value={cap} onChange={(e) => setCap(e.target.value)}><option value="ok">All correct</option><option value="minor">Minor slip</option><option value="fail">Wrong in a way that matters</option></select>
              <label className="lbl" htmlFor="oc-int">Audio: every spoken word is clearly audible</label>
              <select id="oc-int" className="field" value={int} onChange={(e) => setInt(e.target.value)}><option value="ok">All clear</option><option value="minor">Mostly clear</option><option value="fail">Hard to follow</option></select>
              <div><button className="btn" disabled={busy} onClick={() => run(() => post(`/api/versions/${view.id}/owner-check`, { caption_accuracy: cap, intelligibility: int }))}>Record my check</button></div>
            </div>
          )}
          <div><button className="btn sm" disabled={busy} onClick={() => run(() => post(`/api/versions/${view.id}/assess`, {}))}>Score again</button></div>
          {hist.length > 1 && <p className="muted" style={{ fontSize: 12 }}>{hist.length} assessments are kept for this version: {hist.map((h) => `${fmt(h.awarded)}${h.source === "owner_check" ? " (your check)" : ""}`).join(" → ")}.</p>}
        </>
      )}
      {err && <div className="callout block" role="alert">{err}</div>}
    </div>
  );
}
