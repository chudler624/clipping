import { useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, CircleDashed, CircleHelp, Copy, ExternalLink, XCircle } from "lucide-react";
import { ApiError, get, post, put } from "./api";
import { useNow } from "./hooks";
import { PlanList } from "./Disclosure";
import type { Countdown, Estimate, Pkg, PkgCheck, Publication } from "./types";

export const STATE_LABEL: Record<string, string> = { ready: "Ready to post", posted: "Posted", submitted: "Submitted", accepted: "Accepted", rejected: "Rejected by campaign", paid: "Paid", withdrawn: "Withdrawn" };
const CHECK_ICON: Record<string, React.ReactElement> = {
  passed: <CheckCircle2 size={15} style={{ color: "var(--ok)" }} aria-label="Passed" />, owner_confirmed: <CheckCircle2 size={15} style={{ color: "var(--ok)" }} aria-label="Confirmed by you" />,
  failed: <XCircle size={15} style={{ color: "var(--bad)" }} aria-label="Failed" />, requires_attention: <AlertTriangle size={15} style={{ color: "var(--warn)" }} aria-label="Needs attention" />,
  unchecked: <CircleDashed size={15} style={{ color: "var(--ink3)" }} aria-label="Not checked" />, unknown: <CircleHelp size={15} style={{ color: "var(--ink3)" }} aria-label="Unknown" />, not_applicable: <CircleDashed size={15} style={{ color: "var(--ink3)" }} aria-label="Not applicable" />,
};
const STATUS_WORD: Record<string, string> = { passed: "Passed", owner_confirmed: "Confirmed by you", failed: "Failed", requires_attention: "Needs attention", unchecked: "Not checked", unknown: "Unknown", not_applicable: "Not applicable" };
const CHECK_TITLE: Record<string, string> = {
  "file.hash_matches": "File is exactly the approved file", "approval.exact_version": "This exact version is approved", "export.platform_matches": "File was rendered for this platform", "watermark.present": "Watermark present (measured)",
  "verify.media.format": "Video format and integrity (measured)", "verify.file.gate": "Final-file gate: container, timestamps, decode (measured)", "verify.duration.matches": "File duration matches the render report (measured)",
  "verify.engine.qa": "Engine QA: black frames, frozen video, silence (measured)", "verify.duration.actual": "Actual duration", "verify.av_sync": "Audio and video synchronisation",
  "video.disclosure_overlay": "On-screen disclosure (measured)", "caption.required_hashtags": "Required hashtags in the caption", "caption.credit": "Credit in the caption", "caption.disclosure_prefix": "Caption starts with the chosen disclosure",
  "disclosure.wording": "Disclosure wording chosen (accepted by the guide)", "disclosure.platform_allowed": "Platform allowed by the campaign", "campaign.draft_preapproval": "Draft preapproval rule (before posting)",
  "manual.disclosure_native": "Platform paid-partnership setting (set by you, in the app)", "manual.disclosure_spoken": "Spoken disclosure, if you appear or speak", "manual.disclosure_thumbnail": "Thumbnail disclosure (YouTube)",
  "campaign.duration": "Length rule", "campaign.requirements_current": "Campaign requirements unchanged since this package was made",
  "manual.source_authorized": "The source footage is authorised for this campaign", "manual.account_eligible": "This account is eligible under the campaign's rules", "manual.watermark_correct": "The watermark shows the right platform and handle",
  "manual.caption_reviewed": "I read the caption and it says what I want", "manual.draft_preapproval": "The campaign preapproved my draft before I posted",
  "audio.assets_cleared": "Music and effects in the file are cleared for this campaign", "manual.audio_choice": "I reviewed the audio handoff and will add or skip any in-app sound myself",
};
const errText = (e: unknown) => (e instanceof ApiError ? e.message : String(e));
export const usd = (c: number | null) => (c == null ? "not entered" : (c / 100).toLocaleString(undefined, { style: "currency", currency: "USD" }));
const num = (s: string) => (s.trim() === "" ? null : Number(s.replace(/[, ]/g, "")));
const cents = (s: string) => (s.trim() === "" ? null : Math.round(Number(s.replace(/[$, ]/g, "")) * 100));
const pad = (n: number) => String(n).padStart(2, "0");
export const localNow = () => { const d = new Date(); return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`; };
const iso = (local: string) => (local ? new Date(local).toISOString() : undefined);
const copy = (t: string) => { void navigator.clipboard?.writeText(t); };
const when = (s: string | null) => (s ? new Date(s).toLocaleString() : "—");
function left(s: number) { const a = Math.abs(s), m = Math.floor(a / 60), sec = a % 60; return `${m} min ${pad(sec)} s`; }

export function CountdownView({ c }: { c: Countdown }) {
  useNow(c.state === "running" || c.state === "due_soon" || c.state === "overdue");
  if (c.state === "not_started") return null;
  if (c.state === "confirmation_needed") return <div className="callout info" role="status"><CircleHelp size={13} style={{ verticalAlign: -2 }} aria-hidden /> <b>Submission window unknown.</b> {c.message}</div>;
  if (c.state === "met" || c.state === "late") return <div className={"callout" + (c.state === "late" ? " block" : "")} role="status"><b>{c.state === "late" ? "Submitted after the deadline" : "Submitted on time"}</b> <span className="muted">(deadline {when(c.deadline_at)})</span></div>;
  const secs = Math.round((new Date(c.deadline_at!).getTime() - Date.now()) / 1000);
  return (
    <div className={"callout" + (secs < 0 ? " block" : "")} role="timer" aria-label="Submission countdown" data-state={secs < 0 ? "overdue" : c.state}>
      <b>{secs >= 0 ? `Submit within ${left(secs)}` : `Overdue by ${left(secs)}`}</b>{c.state === "due_soon" && secs >= 0 && <span className="tag flag" style={{ marginLeft: 8 }}>Due soon</span>}
      <div className="muted" style={{ fontSize: 12.5 }}>Deadline {when(c.deadline_at)} · {c.window_minutes} min window{c.window_source ? ` · from: ${c.window_source}` : ""} · counted from the time you posted it</div>
    </div>
  );
}

function Checks({ rows, busy, onSet }: { rows: PkgCheck[]; busy: boolean; onSet: (id: string, status: string, note: string) => void }) {
  const [asking, setAsking] = useState<{ id: string; status: string } | null>(null), [note, setNote] = useState("");
  const tech = rows.filter((r) => r.kind === "technical"), man = rows.filter((r) => r.kind === "manual");
  return (
    <div style={{ display: "grid", gap: 10 }}>
      <div><h4 style={{ fontSize: 12.5, color: "var(--ink2)" }}>Measured by the app</h4>
        {tech.map((c) => <div className="chk" key={c.id} data-check={c.id} data-status={c.status}><span className="ic">{CHECK_ICON[c.status]}</span><div><b>{CHECK_TITLE[c.id] ?? c.id}</b> <span className="tag plain">{STATUS_WORD[c.status]}</span><div className="muted" style={{ fontSize: 12.5 }}>{c.detail}</div></div></div>)}</div>
      <div><h4 style={{ fontSize: 12.5, color: "var(--ink2)" }}>Checked by you <span className="tag human">yours</span></h4>
        {man.map((c) => (
          <div className="chk" key={c.id} data-check={c.id} data-status={c.status}><span className="ic">{CHECK_ICON[c.status]}</span>
            <div style={{ flex: 1 }}><b>{CHECK_TITLE[c.id] ?? c.id}</b> <span className="tag plain">{STATUS_WORD[c.status]}</span>
              {c.status !== "unchecked" && c.detail && c.detail !== CHECK_TITLE[c.id] && <div className="muted" style={{ fontSize: 12.5 }}>{c.detail}</div>}
              {asking?.id === c.id ? (
                <div className="row2" style={{ marginTop: 4 }}><input className="field" style={{ flex: 1 }} aria-label="Why" placeholder={asking.status === "failed" ? "What is wrong?" : "Why does it not apply?"} value={note} onChange={(e) => setNote(e.target.value)} />
                  <button className="btn sm" disabled={busy || !note.trim()} onClick={() => { onSet(c.id, asking.status, note); setAsking(null); setNote(""); }}>Save</button><button className="btn sm" onClick={() => setAsking(null)}>Cancel</button></div>
              ) : (
                <div className="row2" style={{ marginTop: 4 }}>
                  {c.status !== "owner_confirmed" && <button className="btn sm" disabled={busy} onClick={() => onSet(c.id, "owner_confirmed", "")} aria-label={`I confirm: ${CHECK_TITLE[c.id] ?? c.id}`}>I confirm</button>}
                  {c.status !== "failed" && <button className="btn sm danger" disabled={busy} onClick={() => { setAsking({ id: c.id, status: "failed" }); setNote(""); }} aria-label={`This failed: ${CHECK_TITLE[c.id] ?? c.id}`}>It fails</button>}
                  {c.status !== "not_applicable" && <button className="btn sm" disabled={busy} onClick={() => { setAsking({ id: c.id, status: "not_applicable" }); setNote(""); }} aria-label={`Does not apply: ${CHECK_TITLE[c.id] ?? c.id}`}>Does not apply</button>}
                </div>)}
            </div></div>))}</div>
    </div>
  );
}

const CORRECTABLE: [string, string][] = [["post_url", "Post link"], ["posted_at", "Posting time"], ["final_caption", "Posted caption"], ["submitted_at", "Submission time"], ["submitted_url", "Submitted link"], ["submission_ref", "Submission reference"],
  ["evidence_notes", "Evidence notes"], ["decided_at", "Decision time"], ["rejection_reason", "Rejection reason"], ["marketplace_ref", "Marketplace reference"], ["public_views", "Public views"], ["eligible_views", "Eligible views"],
  ["estimated_cents", "Estimated (cents)"], ["approved_cents", "Approved (cents)"], ["settled_cents", "Received (cents)"], ["gross_cents", "Gross (cents)"], ["fee_cents", "Fees (cents)"], ["settled_at", "Payment date"], ["payment_ref", "Payment reference"], ["notes", "Notes"]];
const TIME_F = new Set(["posted_at", "submitted_at", "decided_at", "settled_at"]);
const INT_F = new Set(["public_views", "eligible_views", "estimated_cents", "approved_cents", "settled_cents", "gross_cents", "fee_cents"]);

export function PubInspector({ pub, pkg, reload, go }: { pub: Publication; pkg: Pkg | undefined; reload: () => void; go: (h: string) => void }) {
  const [busy, setBusy] = useState(false), [err, setErr] = useState<string | null>(null), [msg, setMsg] = useState<string | null>(null);
  const run = async (fn: () => Promise<unknown>, ok?: string) => { setBusy(true); setErr(null); setMsg(null); try { await fn(); if (ok) setMsg(ok); reload(); } catch (e) { setErr(errText(e)); } finally { setBusy(false); } };
  const [f, setF] = useState({ url: "", at: localNow(), caption: pkg?.caption ?? "", note: "", subAt: localNow(), ref: "", subUrl: "", evidence: "", decAt: localNow(), eligible: "", approved: "", mref: "", reason: "", feedback: "", resub: "unknown",
    paid: "", cur: "USD", payAt: localNow(), payRef: "", gross: "", fee: "", minutes: pub.hands_on_minutes == null ? "" : String(pub.hands_on_minutes), withdraw: "" });
  const [cap, setCap] = useState(pkg?.caption ?? ""), [capWhy, setCapWhy] = useState(""), [corr, setCorr] = useState({ field: "post_url", value: "", reason: "" }), [m, setM] = useState({ pv: "", ev: "" });
  const [est, setEst] = useState<Estimate | null>(null), [verified, setVerified] = useState<string | null>(null);
  useEffect(() => { setCap(pkg?.caption ?? ""); setF((x) => ({ ...x, caption: pkg?.caption ?? "", minutes: pub.hands_on_minutes == null ? "" : String(pub.hands_on_minutes), url: "", subUrl: pub.post_url ?? "" })); setEst(null); setVerified(null); setErr(null); setMsg(null); }, [pub.id, pkg?.caption, pub.hands_on_minutes, pub.post_url]);
  const set = (k: keyof typeof f, v: string) => setF((x) => ({ ...x, [k]: v }));
  const urlHost = pub.platform.toLowerCase() + ".com";
  const live = pub.state === "ready" && pkg;
  return (
    <article className="card" style={{ display: "grid", gap: 12 }} aria-label={`${pub.clip_code} ${pub.platform} ${pub.handle}`} data-testid="inspector" data-state={pub.state}>
      <div className="row2" style={{ justifyContent: "space-between", alignItems: "flex-start" }}>
        <div><h2 style={{ fontSize: 18 }}>{pub.clip_code} · v{pub.version_number} <span className="muted" style={{ fontWeight: 400 }}>→ {pub.platform} {pub.handle}</span></h2>
          <div className="muted" style={{ fontSize: 13 }}>{pub.headline}</div>
          <div className="row2" style={{ marginTop: 4 }}>
            {pub.campaign.url ? <a href={pub.campaign.url} target="_blank" rel="noopener noreferrer"><ExternalLink size={12} aria-hidden /> Open the campaign page</a> : <span className="muted">No campaign link recorded</span>}
            <button className="btn sm" onClick={() => go(`/campaigns/${pub.campaign.id}`)}>Campaign: {pub.campaign.name}</button></div></div>
        <div style={{ display: "grid", gap: 4, justifyItems: "end" }}><span className={"tag " + (pub.state === "paid" || pub.state === "accepted" ? "ok" : pub.state === "rejected" ? "fail" : "plain")} data-testid="state-tag">{STATE_LABEL[pub.state]}</span>
          {pub.is_test && <span className="tag flag" title="Made with a test approval. Never counted as real.">TEST record: not counted</span>}</div>
      </div>
      {pub.needs_attention && <div className="callout" role="note"><AlertTriangle size={13} style={{ verticalAlign: -2 }} aria-hidden /> <b>{pub.needs_attention}</b></div>}
      <CountdownView c={pub.countdown} />
      {err && <div className="callout block" role="alert">{err}</div>}{msg && <div className="callout" role="status">{msg}</div>}

      {pkg && (
        <section aria-label="Video" style={{ display: "grid", gap: 6 }}>
          <div className="row2" style={{ alignItems: "flex-start", gap: 14 }}>
            <video src={pkg.media_url} controls preload="metadata" playsInline style={{ width: 200, aspectRatio: "9 / 16", background: "#000", borderRadius: 4 }} aria-label="The exact approved video" data-testid="pkg-video" />
            <div style={{ display: "grid", gap: 6, fontSize: 13 }}>
              <div><b>Exact approved file</b> · v{pkg.version_number} · <span className="num">{pkg.duration_s.toFixed(1)} s</span></div>
              <div className="muted num" style={{ fontSize: 12, overflowWrap: "anywhere" }}>sha256 <span data-testid="pkg-sha">{pkg.file_sha256}</span></div>
              <div className="row2"><a className="btn" href={pkg.media_url} download>Save the exact MP4</a>
                <button className="btn" disabled={busy} onClick={() => run(async () => { const r = await post<Pkg>(`/api/packages/${pkg.id}/reverify`); const ok = r.checks.find((c) => c.id === "file.hash_matches"); setVerified(ok?.status === "passed" ? `Verified now: the file on disk is byte-for-byte the approved file (${r.file_sha256.slice(0, 16)}…).` : "The file on disk does not match the approved version. Do not post it."); })}>Verify the file again</button></div>
              {verified && <div className={"callout" + (verified.startsWith("Verified") ? "" : " block")} role="status" data-testid="verify-msg">{verified}</div>}
              <div className="muted" style={{ fontSize: 12.5 }}>Approval is for this exact file. {pkg.approval_is_test ? "It is a TEST approval." : ""} Package {pkg.copy_number > 1 ? `(additional copy ${pkg.copy_number})` : ""} pinned to requirements version {pkg.requirement_version_id?.slice(-4) ?? "—"}.</div>
            </div></div>
        </section>)}

      {pkg && (
        <section aria-label="Caption and instructions" style={{ display: "grid", gap: 6 }}>
          <div className="row2" style={{ justifyContent: "space-between" }}><b style={{ fontSize: 13 }}>{live ? "Suggested caption" : "Suggested caption (as packaged)"}</b>
            <div className="row2"><button className="btn sm" onClick={() => copy(live ? cap : pkg.caption)} data-testid="copy-caption"><Copy size={12} aria-hidden />Copy caption</button>
              <button className="btn sm" onClick={() => copy(pkg.instructions)} data-testid="copy-instructions"><Copy size={12} aria-hidden />Copy posting instructions</button></div></div>
          {live ? (
            <>
              <textarea className="field" rows={5} aria-label="Caption" value={cap} onChange={(e) => setCap(e.target.value)} />
              {cap !== pkg.caption && <div className="row2"><input className="field" style={{ flex: 1 }} aria-label="Why you changed the caption" placeholder="Why (kept in the history)" value={capWhy} onChange={(e) => setCapWhy(e.target.value)} />
                <button className="btn sm" disabled={busy || !cap.trim()} onClick={() => run(() => put(`/api/packages/${pkg.id}/caption`, { caption: cap, reason: capWhy }), "Caption saved. Read it again and confirm it below.")}>Save caption</button></div>}
              {pkg.caption_history.length > 0 && <details><summary className="muted" style={{ fontSize: 12.5 }}>Caption changes ({pkg.caption_history.length})</summary><ul className="list" style={{ fontSize: 12.5 }}>{pkg.caption_history.map((h, i) => <li key={i} className="muted">{when(h.at)} · {h.reason || "no reason given"}</li>)}</ul></details>}
            </>) : <pre className="field" style={{ whiteSpace: "pre-wrap", margin: 0, fontFamily: "inherit" }}>{pkg.caption}</pre>}
          <details><summary className="muted" style={{ fontSize: 12.5, cursor: "pointer" }}>Posting instructions</summary><pre className="field" style={{ whiteSpace: "pre-wrap", margin: "6px 0 0", fontFamily: "inherit", fontSize: 12.5 }} data-testid="instructions">{pkg.instructions}</pre></details>
          {pub.final_caption && pub.state !== "ready" && <div><b style={{ fontSize: 13 }}>Caption you actually posted</b> <button className="btn sm" onClick={() => copy(pub.final_caption!)}><Copy size={12} aria-hidden />Copy</button><pre className="field" style={{ whiteSpace: "pre-wrap", margin: "4px 0 0", fontFamily: "inherit" }}>{pub.final_caption}</pre></div>}
        </section>)}

      {pkg && live && pkg.needs_revalidation && <div className="callout"><AlertTriangle size={13} style={{ verticalAlign: -2 }} aria-hidden /> The campaign's requirements changed after this package was made. Read them, then <button className="btn sm" disabled={busy} onClick={() => run(() => post(`/api/packages/${pkg.id}/revalidate`), "Revalidated against the current requirements.")}>Revalidate this package</button></div>}
      {pkg && <section aria-label="Checks" style={{ display: "grid", gap: 6 }}>
        <Checks rows={pkg.checks} busy={busy || !live} onSet={(id, status, note) => run(() => post(`/api/packages/${pkg.id}/checks/${id}/set`, { status, note }))} />
        {pkg.audio && <details className="card"><summary><b style={{ fontSize: 12.5 }}>Audio handoff: {pkg.audio.label}</b></summary><p style={{ fontSize: 13 }}>{pkg.audio.instructions}</p><p className="muted" style={{ fontSize: 12 }}>{pkg.audio.nothing_published}</p></details>}
        {pkg.disclosure_plan && <details className="card" data-testid="pkg-disclosure"><summary><b style={{ fontSize: 12.5 }}>Paid-promotion disclosure: how to post it on {pkg.platform}</b></summary><PlanList plan={pkg.disclosure_plan} /></details>}
        {live && pkg.readiness.blockers.length > 0 && <div className="callout block" role="alert" data-testid="blockers">{pkg.readiness.blockers.map((b, i) => <div key={i}>{b}</div>)}</div>}
        {live && pkg.readiness.blockers.length === 0 && pkg.readiness.to_confirm.length > 0 && <div className="callout" role="note">Still for you to confirm before handoff: {pkg.readiness.to_confirm.length} item{pkg.readiness.to_confirm.length === 1 ? "" : "s"}.</div>}
        {live && pkg.readiness.ready && pkg.readiness.to_confirm.length === 0 && <div className="callout info" role="status" data-testid="ready-ok">Every measured check has no failure and every check of yours is resolved. This does not mean the campaign will accept or pay for it.</div>}
      </section>}

      {live && (
        <section aria-label="Record that you posted it" style={{ display: "grid", gap: 8 }}>
          <h3 style={{ fontSize: 14 }}>After you post it yourself</h3>
          <div className="row2"><div style={{ flex: 1, minWidth: 260 }}><label className="lbl" htmlFor="f-url">Link to your live post</label><input id="f-url" className="field" value={f.url} onChange={(e) => set("url", e.target.value)} placeholder={`https://… on ${urlHost}`} /></div>
            <div><label className="lbl" htmlFor="f-at">When you posted it</label><div className="row2"><input id="f-at" type="datetime-local" className="field" style={{ width: 210 }} value={f.at} onChange={(e) => set("at", e.target.value)} /><button className="btn sm" onClick={() => set("at", localNow())}>Now</button></div></div></div>
          <div><label className="lbl" htmlFor="f-cap">Caption you posted (change it if you did)</label><textarea id="f-cap" className="field" rows={3} value={f.caption} onChange={(e) => set("caption", e.target.value)} /></div>
          <div><label className="lbl" htmlFor="f-note">Note (optional)</label><input id="f-note" className="field" value={f.note} onChange={(e) => set("note", e.target.value)} /></div>
          <div className="row2"><button className="btn primary" disabled={busy || !f.url.trim()} onClick={() => run(() => post(`/api/publications/${pub.id}/posted`, { post_url: f.url.trim(), posted_at: iso(f.at), final_caption: f.caption, note: f.note }))}>I posted it</button>
            <span className="muted" style={{ fontSize: 12.5 }}>This app never posts for you. Recording it re-checks the file and starts the submission countdown from the time above.</span></div>
        </section>)}

      {pub.state === "posted" && (
        <section aria-label="Record the submission" style={{ display: "grid", gap: 8 }}>
          <h3 style={{ fontSize: 14 }}>After you submit it to the campaign yourself</h3>
          <div className="row2"><div><label className="lbl" htmlFor="s-at">When you submitted it</label><div className="row2"><input id="s-at" type="datetime-local" className="field" style={{ width: 210 }} value={f.subAt} onChange={(e) => set("subAt", e.target.value)} /><button className="btn sm" onClick={() => set("subAt", localNow())}>Now</button></div></div>
            <div style={{ flex: 1, minWidth: 200 }}><label className="lbl" htmlFor="s-ref">Marketplace reference (if given)</label><input id="s-ref" className="field" value={f.ref} onChange={(e) => set("ref", e.target.value)} /></div></div>
          <div><label className="lbl" htmlFor="s-url">Link you submitted</label><input id="s-url" className="field" value={f.subUrl} onChange={(e) => set("subUrl", e.target.value)} /></div>
          <div><label className="lbl" htmlFor="s-ev">Evidence notes (screenshots, screen recording, form receipt)</label><textarea id="s-ev" className="field" rows={2} value={f.evidence} onChange={(e) => set("evidence", e.target.value)} /></div>
          <div className="row2"><button className="btn primary" disabled={busy} onClick={() => run(() => post(`/api/publications/${pub.id}/submitted`, { submitted_at: iso(f.subAt), reference: f.ref, submitted_url: f.subUrl, evidence: f.evidence }))}>I submitted it</button></div>
        </section>)}

      {pub.state === "submitted" && (
        <section aria-label="Record the campaign's decision" style={{ display: "grid", gap: 10 }}>
          <h3 style={{ fontSize: 14 }}>The campaign's decision</h3>
          <div className="row2"><div><label className="lbl" htmlFor="d-at">Decision date</label><input id="d-at" type="datetime-local" className="field" style={{ width: 210 }} value={f.decAt} onChange={(e) => set("decAt", e.target.value)} /></div>
            <div><label className="lbl" htmlFor="d-ev">Verified eligible views (if shown)</label><input id="d-ev" className="field" style={{ width: 150 }} value={f.eligible} onChange={(e) => set("eligible", e.target.value)} /></div>
            <div><label className="lbl" htmlFor="d-ap">Approved payout, $ (if shown)</label><input id="d-ap" className="field" style={{ width: 150 }} value={f.approved} onChange={(e) => set("approved", e.target.value)} /></div>
            <div style={{ flex: 1, minWidth: 160 }}><label className="lbl" htmlFor="d-ref">Marketplace reference</label><input id="d-ref" className="field" value={f.mref} onChange={(e) => set("mref", e.target.value)} /></div></div>
          <div className="row2"><button className="btn primary" disabled={busy} onClick={() => run(() => post(`/api/publications/${pub.id}/outcome`, { outcome: "accepted", decided_at: iso(f.decAt), eligible_views: num(f.eligible), approved_cents: cents(f.approved), marketplace_ref: f.mref }))}>Campaign accepted it</button>
            <span className="muted" style={{ fontSize: 12.5 }}>Accepted is not paid. Record the money when it arrives.</span></div>
          <div style={{ display: "grid", gap: 6, borderTop: "1px solid var(--line)", paddingTop: 8 }}>
            <div className="row2"><input className="field" style={{ flex: 1 }} aria-label="Reason the campaign gave" value={f.reason} onChange={(e) => set("reason", e.target.value)} placeholder="Reason the campaign gave for rejecting it" />
              <select className="field" style={{ width: "auto" }} aria-label="Can it be resubmitted?" value={f.resub} onChange={(e) => set("resub", e.target.value)}><option value="unknown">Resubmission: unknown</option><option value="yes">Resubmission: allowed</option><option value="no">Resubmission: not allowed</option></select></div>
            <input className="field" aria-label="Marketplace feedback" value={f.feedback} onChange={(e) => set("feedback", e.target.value)} placeholder="Feedback from the marketplace (optional)" />
            <div><button className="btn danger" disabled={busy || !f.reason.trim()} onClick={() => run(() => post(`/api/publications/${pub.id}/outcome`, { outcome: "rejected", reason: f.reason, feedback: f.feedback, resubmission: f.resub, decided_at: iso(f.decAt) }))}>Campaign rejected it</button></div></div>
        </section>)}

      {pub.state === "rejected" && (
        <section aria-label="Rejection" style={{ display: "grid", gap: 6 }}>
          <div className="callout block"><b>Rejected:</b> {pub.rejection_reason}{pub.marketplace_feedback ? ` · Feedback: ${pub.marketplace_feedback}` : ""} · Resubmission: {pub.resubmission === "yes" ? "allowed" : pub.resubmission === "no" ? "not allowed" : "unknown"}. The app never resubmits for you.</div>
          {pub.resubmission !== "no" && <div className="row2"><button className="btn" disabled={busy} onClick={() => run(() => post(`/api/publications/${pub.id}/submitted`, { submitted_at: iso(localNow()), note: "resubmitted by hand" }))}>I resubmitted it myself</button></div>}
        </section>)}

      {pub.state === "accepted" && (
        <section aria-label="Record the payment" style={{ display: "grid", gap: 8 }}>
          <h3 style={{ fontSize: 14 }}>Money received</h3>
          <p className="muted" style={{ margin: 0, fontSize: 12.5 }}>Only record this once the money has actually settled in your account. Approved: {usd(pub.approved_cents)}.</p>
          <div className="row2"><div><label className="lbl" htmlFor="p-amt">Net amount received</label><input id="p-amt" className="field" style={{ width: 150 }} value={f.paid} onChange={(e) => set("paid", e.target.value)} placeholder="$" /></div>
            <div><label className="lbl" htmlFor="p-cur">Currency</label><input id="p-cur" className="field" style={{ width: 80 }} maxLength={3} value={f.cur} onChange={(e) => set("cur", e.target.value.toUpperCase())} /></div>
            <div><label className="lbl" htmlFor="p-at">Payment date</label><input id="p-at" type="datetime-local" className="field" style={{ width: 210 }} value={f.payAt} onChange={(e) => set("payAt", e.target.value)} /></div>
            <div style={{ flex: 1, minWidth: 140 }}><label className="lbl" htmlFor="p-ref">Payment reference</label><input id="p-ref" className="field" value={f.payRef} onChange={(e) => set("payRef", e.target.value)} /></div></div>
          <div className="row2"><div><label className="lbl" htmlFor="p-gross">Gross, if known</label><input id="p-gross" className="field" style={{ width: 130 }} value={f.gross} onChange={(e) => set("gross", e.target.value)} placeholder="$" /></div>
            <div><label className="lbl" htmlFor="p-fee">Fees, if known</label><input id="p-fee" className="field" style={{ width: 130 }} value={f.fee} onChange={(e) => set("fee", e.target.value)} placeholder="$" /></div></div>
          <div><button className="btn primary" disabled={busy || cents(f.paid) == null || Number.isNaN(cents(f.paid))} onClick={() => run(() => post(`/api/publications/${pub.id}/paid`, { settled_cents: cents(f.paid), currency: f.cur, settled_at: iso(f.payAt), payment_ref: f.payRef, gross_cents: cents(f.gross), fee_cents: cents(f.fee) }))}>Record money received</button></div>
        </section>)}

      {pub.state !== "ready" && pub.post_url && <div className="row2"><a className="btn sm" href={pub.post_url} target="_blank" rel="noopener noreferrer"><ExternalLink size={12} aria-hidden />Open the post</a><span className="muted num" style={{ fontSize: 12 }}>posted {when(pub.posted_at)}</span></div>}

      {pub.state !== "ready" && pub.state !== "withdrawn" && (
        <section aria-label="Views, amounts and time" style={{ display: "grid", gap: 8 }}>
          <h3 style={{ fontSize: 14 }}>Views, money and your time</h3>
          <table className="table" data-testid="ledger"><tbody>
            <tr><td>Public views</td><td className="num">{pub.public_views ?? "not entered"}</td><td>Verified eligible views</td><td className="num">{pub.eligible_views ?? "not entered"}</td></tr>
            <tr><td>Estimated</td><td className="num">{usd(pub.estimated_cents)}</td><td>Approved by the campaign</td><td className="num">{usd(pub.approved_cents)}</td></tr>
            <tr><td><b>Received</b></td><td className="num"><b>{usd(pub.settled_cents)}</b>{pub.settled_cents != null ? ` ${pub.currency}` : ""}</td><td>Hands-on minutes</td><td className="num">{pub.hands_on_minutes ?? "not entered"}</td></tr>
          </tbody></table>
          <div className="row2"><input className="field" style={{ width: 150 }} aria-label="Public views" placeholder="public views" value={m.pv} onChange={(e) => setM({ ...m, pv: e.target.value })} /><input className="field" style={{ width: 170 }} aria-label="Eligible views" placeholder="verified eligible views" value={m.ev} onChange={(e) => setM({ ...m, ev: e.target.value })} />
            <button className="btn" disabled={busy || (!m.pv.trim() && !m.ev.trim())} onClick={() => run(async () => { await post(`/api/publications/${pub.id}/metrics`, { public_views: num(m.pv), eligible_views: num(m.ev) }); setM({ pv: "", ev: "" }); })}>Save views</button>
            <span className="muted" style={{ fontSize: 12 }}>Empty is not zero. Public views are never treated as eligible views.</span></div>
          <div className="row2"><button className="btn" disabled={busy} onClick={() => run(async () => setEst(await get<Estimate>(`/api/publications/${pub.id}/estimate`)))}>Estimate from the confirmed rules</button>
            <label className="sr" htmlFor="f-min">Hands-on minutes</label><input id="f-min" className="field" style={{ width: 150 }} placeholder="hands-on minutes" value={f.minutes} onChange={(e) => set("minutes", e.target.value)} />
            <button className="btn" disabled={busy || num(f.minutes) == null || Number.isNaN(num(f.minutes))} onClick={() => run(() => post(`/api/publications/${pub.id}/minutes`, { minutes: num(f.minutes) }), "Minutes saved.")}>Save minutes</button>
            <span className="muted" style={{ fontSize: 12 }}>One total for reviewing, revising, preparing, posting and submitting this clip.</span></div>
          {est && (
            <div className="callout info" role="status" data-testid="estimate">
              <b>{est.cents == null ? "No estimate yet" : `${usd(est.cents)} estimated${est.precise ? "" : " (rests on assumptions)"}`}</b>
              {est.unknown.length > 0 && <ul style={{ margin: "4px 0 0", paddingLeft: 18 }}>{est.unknown.map((u, i) => <li key={i}>{u}</li>)}</ul>}
              {est.assumptions.length > 0 && <ul className="muted" style={{ margin: "4px 0 0", paddingLeft: 18, fontSize: 12.5 }}>{est.assumptions.map((a, i) => <li key={i}>{a}</li>)}</ul>}
              {est.cents != null && <div style={{ marginTop: 6 }}><button className="btn sm" disabled={busy} onClick={() => run(async () => { await post(`/api/publications/${pub.id}/estimate`); setEst(null); }, "Estimate recorded. It is an estimate, not approved or received money.")}>Record this estimate</button></div>}
            </div>)}
        </section>)}

      {!["paid", "accepted", "withdrawn"].includes(pub.state) && (
        <details><summary className="muted" style={{ fontSize: 12.5, cursor: "pointer" }}>Withdraw this package</summary>
          <div className="row2" style={{ marginTop: 6 }}><input className="field" style={{ flex: 1 }} aria-label="Why you are withdrawing it" placeholder="Why (kept in the history)" value={f.withdraw} onChange={(e) => set("withdraw", e.target.value)} />
            <button className="btn danger" disabled={busy || !f.withdraw.trim()} onClick={() => run(() => post(`/api/publications/${pub.id}/withdraw`, { reason: f.withdraw }))}>Withdraw</button></div></details>)}

      <details open={pub.state !== "ready"}>
        <summary className="muted" style={{ cursor: "pointer", fontSize: 12.5 }}>History and corrections</summary>
        <ol className="list" style={{ fontSize: 12.5, margin: "8px 0" }} data-testid="history">{pub.events.map((e, i) => <li key={i} className="muted num">{when(e.at)} · <b>{e.kind}</b>{e.note ? ` · ${e.note}` : ""}{e.kind === "correction" ? ` · ${String(e.data.field)}: ${String(e.data.old)} → ${String(e.data.new)}` : ""}</li>)}</ol>
        {pub.state !== "ready" && <div className="row2"><select className="field" style={{ width: "auto" }} aria-label="Field to correct" value={corr.field} onChange={(e) => setCorr({ ...corr, field: e.target.value })}>{CORRECTABLE.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
          <input className="field" style={{ width: 200 }} aria-label="Corrected value" placeholder={TIME_F.has(corr.field) ? "2026-12-15T10:30:00-05:00" : "New value"} value={corr.value} onChange={(e) => setCorr({ ...corr, value: e.target.value })} />
          <input className="field" style={{ flex: 1, minWidth: 160 }} aria-label="Reason for the correction" placeholder="Why (kept in the history)" value={corr.reason} onChange={(e) => setCorr({ ...corr, reason: e.target.value })} />
          <button className="btn" disabled={busy || !corr.reason.trim()} onClick={() => run(() => post(`/api/publications/${pub.id}/correction`, { field: corr.field, value: INT_F.has(corr.field) ? num(corr.value) : corr.value, reason: corr.reason }), "Corrected. The old value is in the history.")}>Correct</button></div>}
      </details>
    </article>
  );
}
