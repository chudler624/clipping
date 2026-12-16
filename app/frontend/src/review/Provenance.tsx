import type { Provenance, Recommendation, Version } from "../types";
import { tc } from "../util";

const ORIGIN: Record<string, string> = {
  confirmed_local_candidate: "Claude kept the local shortlist's range", revised_local_candidate: "Claude revised a local candidate's boundaries", outside_shortlist: "Claude found it outside the local shortlist",
  near_miss_flagged: "a local near miss the engine's reviewer vetoed (flagged)", accepted_by_engine: "accepted by the engine's own planner",
};
const REC_STATUS: Record<string, { label: string; cls: string }> = {
  applied: { label: "Applied in this render", cls: "tag ok" }, awaiting_owner: { label: "Awaiting your action", cls: "tag flag" }, unsupported: { label: "Not supported", cls: "tag plain" }, blocked: { label: "Blocked", cls: "tag fail" },
};

/** Which component chose and made this clip, read from the version's own record. Nothing here is a prediction of views. */
export function ProvenancePanel({ view }: { view: Version }) {
  const p: Provenance | null | undefined = view.provenance;
  if (!p) return <div className="card"><h4>How this clip was made</h4><p className="muted" style={{ marginTop: 6 }}>No provenance was recorded for this version (it was made before provenance existed). Its file hash and render settings are unchanged.</p></div>;
  const sel = p.selection;
  const who = sel.by === "claude" ? `Claude · ${sel.model_declared ?? ""}` : sel.by === "local" ? `Local · ${sel.model ?? "engine planner"}` : "You (manual range)";
  const rows: [string, string][] = [
    ["Transcription", p.transcription ? `${p.transcription.component} ${p.transcription.model ?? ""} (${p.transcription.device ?? "local"})${p.transcription.reused ? ", reused from earlier work" : ""}` : "—"],
    ["Candidate pool", p.candidates ? `${p.candidates.component}${p.candidates.n ? `, ${p.candidates.n} windows` : ""}` : "—"],
    ["Moment chosen by", `${who}${sel.origin ? ` — ${ORIGIN[sel.origin] ?? sel.origin}` : ""}${sel.local_candidate_id ?? sel.candidate_id ? ` (local candidate ${sel.local_candidate_id ?? sel.candidate_id})` : ""}`],
    ["Boundaries", p.boundaries?.proposed ? `proposed sentences ${p.boundaries.proposed.start_k}–${p.boundaries.proposed.end_k}${p.boundaries.validated_plan ? `; validated cut ${tc(p.boundaries.validated_plan.start_s)}–${tc(p.boundaries.validated_plan.end_s)} (${p.boundaries.validated_plan.duration_s.toFixed(1)} s)` : ""}; this version's actual start and end are shown beside the player` : "—"],
    ["Headline", p.headline ? `${p.headline.by === "claude" ? `Claude (${p.headline.model_declared ?? ""})` : `Local ${p.headline.model ?? ""}`}${p.headline.favorite_used === false && p.headline.substituted ? ` — Claude's favorite failed a check (${p.headline.substituted.reason}); “${p.headline.substituted.used}” was used` : ""}` : "—"],
    ["Rendered with", `${p.render?.preset ?? "—"} template`],
    ["Technical check", p.verification?.component ?? "—"], ["Editorial score", p.assessment ? `${p.assessment.model}, rubric ${p.assessment.rubric} (advisory)` : "—"],
  ];
  return (
    <div className="card" aria-label="How this clip was made">
      <h4>How this clip was made</h4>
      <dl style={{ margin: "8px 0 0", display: "grid", gridTemplateColumns: "max-content 1fr", gap: "4px 12px", fontSize: 13 }}>{rows.map(([k, v]) => <div key={k} style={{ display: "contents" }}><dt className="muted">{k}</dt><dd style={{ margin: 0, overflowWrap: "anywhere" }}>{v}</dd></div>)}</dl>
      {sel.by === "claude" && <p className="muted" style={{ fontSize: 12, marginTop: 8 }}>The model name is what the session declared when it submitted the answer; the app did not measure it.{sel.reported_tokens ? ` Reported ${sel.reported_tokens.toLocaleString()} tokens` : ""}{sel.reported_duration_s ? `, ${Math.round(sel.reported_duration_s)} s` : ""}.</p>}
      {p.revised_by && <p className="callout" style={{ marginTop: 8, fontSize: 12.5 }}>This version is a revision of an earlier one. The selection above is the original clip's; the revision changed only what its change note says.</p>}
    </div>
  );
}

/** Claude's editing recommendations with their true status. A recommendation is never shown as an edit unless it is in this render. */
export function RecommendationsPanel({ view }: { view: Version }) {
  const recs: Recommendation[] = view.recommendations ?? [];
  const notes = view.editorial_notes;
  if (!recs.length && !notes) return null;
  return (
    <div className="card" aria-label="Claude's recommendations">
      <h4>Claude's notes and recommendations</h4>
      {notes && <dl style={{ margin: "8px 0 0", fontSize: 13 }}>
        {([["first_3s_assessment", "First seconds"], ["cold_viewer_context", "Cold viewer"], ["payoff", "Payoff"], ["boundary_uncertainty", "Unsure about"]] as const).filter(([k]) => notes[k]).map(([k, l]) => <div key={k} style={{ marginBottom: 4 }}><dt className="muted" style={{ display: "inline" }}>{l}: </dt><dd style={{ display: "inline", margin: 0 }}>{notes[k]}</dd></div>)}</dl>}
      <p className="muted" style={{ fontSize: 12, marginTop: 8 }}>These are suggestions. Only those marked “Applied in this render” are in the video.</p>
      <ul className="list" style={{ marginTop: 6 }}>{recs.map((r, i) => (
        <li key={i} className="card" style={{ padding: "8px 10px" }}>
          <div className="row2" style={{ justifyContent: "space-between", alignItems: "flex-start" }}><b style={{ fontSize: 13 }}>{r.what}{r.at_s != null ? <span className="muted"> · at {tc(r.at_s)}</span> : null}</b><span className={REC_STATUS[r.status].cls}>{REC_STATUS[r.status].label}</span></div>
          {r.why && <p className="muted" style={{ fontSize: 12.5, marginTop: 4 }}>{r.why}</p>}
          <p style={{ fontSize: 12.5, marginTop: 4 }}>{r.detail}</p>
        </li>))}</ul>
    </div>
  );
}
