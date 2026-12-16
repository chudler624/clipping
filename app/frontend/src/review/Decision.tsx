import { useState } from "react";
import { ApiError, post } from "../api";
import { PrepareForPosting } from "../Prepare";
import type { Check, ClipDetail, Version } from "../types";

export default function Decision({ detail, view, refresh, requestRevision, go }: { detail: ClipDetail; view: Version; refresh: () => void; requestRevision: () => void; go: (h: string) => void }) {
  const [prep, setPrep] = useState(false), [open, setOpen] = useState(false), [ack, setAck] = useState<string[]>([]), [note, setNote] = useState(""), [test, setTest] = useState(false);
  const [busy, setBusy] = useState(false), [err, setErr] = useState<string | null>(null);
  const rows: Check[] = detail.checks[view.id] ?? [];
  const failed = rows.filter((r) => r.severity === "mandatory" && r.status === "fail");
  const warns = rows.filter((r) => r.severity === "advisory" && r.status === "warn");
  const reason = rows.length === 0 ? "Not verified yet: run the checks first." : failed.length ? `Cannot approve: ${failed.map((f) => f.title).join("; ")}.` : null;
  const ap = view.approval;
  const send = async (decision: string) => {
    setBusy(true); setErr(null);
    try { await post(`/api/versions/${view.id}/decision`, { decision, acknowledged: decision === "approve" ? ack : [], note, is_test: test }); setOpen(false); setNote(""); setAck([]); setTest(false); refresh(); }
    catch (e) { setErr(e instanceof ApiError ? e.message : String(e)); } finally { setBusy(false); }
  };
  const label: Record<string, string> = { approved: "Approved", rejected: "Rejected", deferred: "Deferred", undecided: "No decision yet" };
  return (
    <div className="decision" role="region" aria-label="Decision">
      <div className="row2" style={{ justifyContent: "space-between" }}>
        <b>v{view.number}: {label[ap.state]}</b>
        {ap.state !== "undecided" && ap.is_test && <span className="tag flag">Test record · not your approval</span>}
        {ap.state === "approved" && !ap.is_test && <span className="tag human">Approved by you</span>}
      </div>
      {rows.some((r) => r.id.startsWith("discovery.")) && <div className="callout" role="note" aria-label="Near miss"><b>Near miss.</b> The engine's own reviewer vetoed this cut, and it is offered here for your judgement, not as an accepted clip. Its objection{rows.filter((r) => r.id.startsWith("discovery.")).length > 1 ? "s" : ""}: {rows.filter((r) => r.id.startsWith("discovery.")).map((r) => r.detail).join("; ")}. The same technical and campaign checks apply, and approving it means you accept those flags.</div>}
      <div className="banner" role="note"><b>Approving a clip does not publish it.</b> Nothing is posted or submitted from this app. Approval applies to this exact file only.</div>
      <p style={{ fontSize: 12.5 }}><a className="btn sm" data-testid="private-download" href={`/media/versions/${view.id}/download`} download title="A private copy of exactly this version (v{view.number}), checked against its recorded hash. Its file name says it is not for posting. The Ready to Post export is separate.">Download private copy of v{view.number}</a> <span className="muted">For your own review only. Not a post-ready export.</span></p>
      {ap.state === "approved" && <p className="muted num" style={{ fontSize: 12 }}>Bound to file sha256 {ap.sha256?.slice(0, 16)}…{ap.acknowledged.length ? ` · accepted: ${ap.acknowledged.join(", ")}` : ""}</p>}
      {!open ? (
        <div className="row">
          <button className="btn primary" disabled={!!reason || busy} onClick={() => setOpen(true)} title={reason ?? undefined}>Approve v{view.number}</button>
          <button className="btn" onClick={requestRevision}>Request another revision</button>
          <button className="btn" disabled={busy} onClick={() => send("defer")}>Defer</button>
          <button className="btn danger" disabled={busy} onClick={() => send("reject")}>Reject</button>
        </div>
      ) : (
        <div style={{ display: "grid", gap: 8 }}>
          <b>Confirm approval of v{view.number}</b>
          <p className="muted" style={{ fontSize: 12.5 }}>All required checks passed on this file. {rows.filter((r) => r.status === "unchecked").length > 0 && "Some items could not be measured here (shown as Not checked); look at them in the player."}</p>
          {warns.map((w) => (
            <label key={w.id} style={{ display: "flex", gap: 8, alignItems: "flex-start" }}>
              <input type="checkbox" checked={ack.includes(w.id)} onChange={(e) => setAck(e.target.checked ? [...ack, w.id] : ack.filter((x) => x !== w.id))} style={{ marginTop: 4 }} />
              <span><b>I accept this flag:</b> {w.title}. <span className="muted">{w.detail}</span></span>
            </label>
          ))}
          <label className="sr" htmlFor="dec-note">Note</label>
          <input id="dec-note" className="field" placeholder="Optional note" value={note} onChange={(e) => setNote(e.target.value)} />
          <label style={{ display: "flex", gap: 8, alignItems: "center", fontSize: 12.5 }}><input type="checkbox" checked={test} onChange={(e) => setTest(e.target.checked)} /> Record as a test approval (labelled, never counted as your approval)</label>
          {err && <div className="callout block" role="alert">{err}</div>}
          <div className="row"><button className="btn primary" disabled={busy || warns.some((w) => !ack.includes(w.id))} onClick={() => send("approve")}>Confirm approval</button><button className="btn" onClick={() => setOpen(false)}>Cancel</button></div>
        </div>
      )}
      {!open && err && <div className="callout block" role="alert">{err}</div>}
      {ap.state === "approved" && (
        <div style={{ borderTop: "1px solid var(--line)", paddingTop: 8, display: "grid", gap: 8 }}>
          {!prep ? <div className="row2"><button className="btn" onClick={() => setPrep(true)} data-testid="prepare-for-posting">Prepare for posting</button><span className="muted" style={{ fontSize: 12.5 }}>Approval does not post anything. Preparing a package does not either.</span></div>
            : <PrepareForPosting versionId={view.id} go={go} onCancel={() => setPrep(false)} />}
        </div>)}
    </div>
  );
}
