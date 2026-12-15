import { useCallback, useEffect, useMemo, useState } from "react";
import { AlertTriangle, CheckCircle2, CircleDashed, CircleHelp, Copy, ExternalLink, XCircle } from "lucide-react";
import { ApiError, get, post } from "./api";
import { useLive, useNow } from "./hooks";
import { PlanList } from "./Disclosure";
import type { Countdown, Pkg, PkgCheck, Publication, PublishView } from "./types";

const STATE_LABEL: Record<string, string> = { ready: "Ready to post", posted: "Posted", submitted: "Submitted", accepted: "Accepted", rejected: "Rejected by campaign", paid: "Paid" };
const CHECK_ICON: Record<string, React.ReactElement> = {
  passed: <CheckCircle2 size={15} style={{ color: "var(--ok)" }} aria-label="Passed" />, owner_confirmed: <CheckCircle2 size={15} style={{ color: "var(--ok)" }} aria-label="Confirmed by you" />,
  failed: <XCircle size={15} style={{ color: "var(--bad)" }} aria-label="Failed" />, requires_attention: <AlertTriangle size={15} style={{ color: "var(--warn)" }} aria-label="Needs attention" />,
  unchecked: <CircleDashed size={15} style={{ color: "var(--ink3)" }} aria-label="Not checked" />, unknown: <CircleHelp size={15} style={{ color: "var(--ink3)" }} aria-label="Unknown" />, not_applicable: <CircleDashed size={15} style={{ color: "var(--ink3)" }} aria-label="Not applicable" />,
};
const STATUS_WORD: Record<string, string> = { passed: "Passed", owner_confirmed: "Confirmed by you", failed: "Failed", requires_attention: "Needs attention", unchecked: "Not checked", unknown: "Unknown", not_applicable: "Not applicable" };
const CHECK_TITLE: Record<string, string> = {
  "file.hash_matches": "File is exactly the approved file", "approval.exact_version": "This exact version is approved", "export.platform_matches": "File was rendered for this platform", "watermark.present": "Watermark present (measured)",
  "video.disclosure_overlay": "On-screen disclosure (measured)", "caption.required_hashtags": "Required hashtags in the caption", "caption.credit": "Credit in the caption", "caption.disclosure_prefix": "Caption starts with the chosen disclosure", "disclosure.wording": "Disclosure wording chosen (accepted by the guide)", "disclosure.platform_allowed": "Platform allowed by the campaign",
  "manual.disclosure_native": "Platform paid-partnership setting (set by you, in the app)", "manual.disclosure_spoken": "Spoken disclosure, if you appear or speak", "manual.disclosure_thumbnail": "Thumbnail disclosure (YouTube)",
  "campaign.duration": "Length rule", "campaign.requirements_current": "Campaign requirements unchanged since this package was made",
  "manual.source_authorized": "The source footage is authorised for this campaign", "manual.account_eligible": "This account is eligible under the campaign's rules", "manual.watermark_correct": "The watermark shows the right platform and handle",
  "manual.caption_reviewed": "I read the caption and it says what I want",
  "audio.assets_cleared": "Music and effects in the file are cleared for this campaign", "manual.audio_choice": "I reviewed the audio handoff and will add or skip any in-app sound myself",
};

function fmtLeft(s: number) { const a = Math.abs(s), m = Math.floor(a / 60), sec = a % 60; return `${m} min ${String(sec).padStart(2, "0")} s`; }
export function CountdownView({ c, deadline }: { c: Countdown; deadline: string | null }) {
  useNow(c.state === "running" || c.state === "overdue");
  if (c.state === "not_started") return null;
  if (c.state === "confirmation_needed") return <div className="callout info"><CircleHelp size={13} style={{ verticalAlign: -2 }} aria-hidden /> <b>Submission deadline unknown.</b> {c.message}</div>;
  if (c.state === "met" || c.state === "late") return <div className={"callout" + (c.state === "late" ? " block" : "")}>{c.message}</div>;
  const left = deadline ? Math.round((new Date(deadline).getTime() - Date.now()) / 1000) : (c.seconds_remaining ?? 0);
  return <div className={"callout" + (left < 0 ? " block" : "")} role="timer"><b>{left >= 0 ? `Submit within ${fmtLeft(left)}` : `Overdue by ${fmtLeft(left)}`}</b> <span className="muted">(deadline {new Date(c.deadline_at!).toLocaleString()}; from the campaign's confirmed window)</span></div>;
}

function Checks({ rows, onConfirm, busy }: { rows: PkgCheck[]; onConfirm: (id: string) => void; busy: boolean }) {
  const tech = rows.filter((r) => r.kind === "technical"), man = rows.filter((r) => r.kind === "manual");
  return (
    <div style={{ display: "grid", gap: 10 }}>
      <div><h4 style={{ fontSize: 12.5, color: "var(--ink2)" }}>Measured by the app</h4>
        {tech.map((c) => <div className="chk" key={c.id}><span className="ic">{CHECK_ICON[c.status]}</span><div><b>{CHECK_TITLE[c.id] ?? c.id}</b> <span className="tag plain">{STATUS_WORD[c.status]}</span><div className="muted" style={{ fontSize: 12.5 }}>{c.detail}</div></div></div>)}</div>
      <div><h4 style={{ fontSize: 12.5, color: "var(--ink2)" }}>Confirmed by you <span className="tag human">yours</span></h4>
        {man.map((c) => <div className="chk" key={c.id}><span className="ic">{CHECK_ICON[c.status]}</span><div style={{ flex: 1 }}><b>{CHECK_TITLE[c.id] ?? c.id}</b>
          {c.status === "owner_confirmed" ? <span className="tag ok" style={{ marginLeft: 6 }}>Confirmed</span> : <button className="btn sm" style={{ marginLeft: 8 }} disabled={busy} onClick={() => onConfirm(c.id)}>I confirm</button>}</div></div>)}</div>
    </div>
  );
}

function money(c: number | null) { return c == null ? "—" : (c / 100).toLocaleString(undefined, { style: "currency", currency: "USD" }); }

function Card({ pub, pkg, reload }: { pub: Publication; pkg: Pkg | undefined; reload: () => void }) {
  const [busy, setBusy] = useState(false), [err, setErr] = useState<string | null>(null), [url, setUrl] = useState(""), [reason, setReason] = useState(""), [paid, setPaid] = useState("");
  const [m, setM] = useState({ public_views: "", eligible_views: "", estimated: "", approved: "" }), [corr, setCorr] = useState({ field: "post_url", value: "", reason: "" }), [open, setOpen] = useState(false);
  const run = async (fn: () => Promise<unknown>) => { setBusy(true); setErr(null); try { await fn(); reload(); } catch (e) { setErr(e instanceof ApiError ? e.message : String(e)); } finally { setBusy(false); } };
  const num = (s: string) => (s.trim() === "" ? null : Number(s.replace(/[, ]/g, "")));
  const cents = (s: string) => (s.trim() === "" ? null : Math.round(Number(s.replace(/[$, ]/g, "")) * 100));
  const copy = (t: string) => { void navigator.clipboard?.writeText(t); };
  return (
    <article className="card" style={{ display: "grid", gap: 10 }} aria-label={`${pub.clip_code} ${pub.platform}`}>
      <div className="row2" style={{ justifyContent: "space-between" }}>
        <div><b>{pub.clip_code} · v{pub.version_number}</b> <span className="muted">→ {pub.platform} {pub.handle}</span>{pub.is_test && <span className="tag flag" style={{ marginLeft: 8 }}>Test approval: not counted</span>}</div>
        <span className={"tag " + (pub.state === "paid" || pub.state === "accepted" ? "ok" : pub.state === "rejected" ? "fail" : "plain")}>{STATE_LABEL[pub.state]}</span>
      </div>
      <div>{pub.headline}</div>
      <CountdownView c={pub.countdown} deadline={pub.countdown.deadline_at} />
      {pub.state === "ready" && pkg && (
        <>
          {pkg.needs_revalidation && <div className="callout"><AlertTriangle size={13} style={{ verticalAlign: -2 }} aria-hidden /> The campaign's requirements changed after this package was made. Read them, then <button className="btn sm" disabled={busy} onClick={() => run(() => post(`/api/packages/${pkg.id}/revalidate`))}>Revalidate this package</button></div>}
          <div className="row2"><a className="btn" href={pkg.media_url} target="_blank" rel="noopener noreferrer" download>Download the exact file</a><span className="muted num" style={{ fontSize: 12 }}>sha256 {pkg.file_sha256.slice(0, 16)}… (re-checked when you open it)</span></div>
          <video src={pkg.media_url} controls preload="metadata" playsInline style={{ width: 200, aspectRatio: "9 / 16", background: "#000", borderRadius: 4 }} aria-label="The exact file" />
          <div style={{ display: "grid", gap: 4 }}><div className="row2" style={{ justifyContent: "space-between" }}><b style={{ fontSize: 12.5 }}>Caption</b><button className="btn sm" onClick={() => copy(pkg.caption)}><Copy size={12} aria-hidden />Copy caption</button></div>
            <pre className="field" style={{ whiteSpace: "pre-wrap", margin: 0, fontFamily: "inherit" }}>{pkg.caption}</pre></div>
          {pkg.audio && (
            <div className="card" style={{ display: "grid", gap: 6 }} aria-label="Audio">
              <div className="row2" style={{ justifyContent: "space-between" }}><b style={{ fontSize: 12.5 }}>Audio</b><span className={pkg.audio.blockers.length ? "tag fail" : "tag plain"}>{pkg.audio.label}</span></div>
              {pkg.audio.instructions && <p style={{ fontSize: 13, margin: 0 }}>{pkg.audio.instructions}</p>}
              {pkg.audio.baked.map((b) => <div key={b.asset_id} className="muted" style={{ fontSize: 12.5 }}>{b.title}: {b.state.replace(/_/g, " ")}{b.problems.length ? ` (${b.problems.join("; ")})` : ""}</div>)}
              <p className="muted" style={{ fontSize: 12, margin: 0 }}>{pkg.audio.nothing_published}</p>
            </div>
          )}
          {pkg.disclosure_plan && <details className="card" open data-testid="pkg-disclosure"><summary><b style={{ fontSize: 12.5 }}>Paid-promotion disclosure: how to post it on {pkg.platform}</b></summary><PlanList plan={pkg.disclosure_plan} /></details>}
          <Checks rows={pkg.checks} busy={busy} onConfirm={(id) => run(() => post(`/api/packages/${pkg.id}/checks/${id}/confirm`))} />
          {pkg.readiness.blockers.length > 0 && <div className="callout block" role="alert">{pkg.readiness.blockers.map((b, i) => <div key={i}>{b}</div>)}</div>}
          <div style={{ display: "grid", gap: 6 }}>
            <label className="muted" style={{ fontSize: 12.5 }} htmlFor={`url-${pub.id}`}>After you post it yourself, paste the link to your post</label>
            <div className="row2"><input id={`url-${pub.id}`} className="field" style={{ flex: 1 }} value={url} onChange={(e) => setUrl(e.target.value)} placeholder={`https://… on ${pub.platform.toLowerCase()}.com`} />
              <button className="btn primary" disabled={busy || !url.trim()} onClick={() => run(() => post(`/api/publications/${pub.id}/posted`, { post_url: url.trim(), posted_at: new Date().toISOString() }))}>I posted it</button></div>
            <p className="muted" style={{ fontSize: 12.5 }}>This app never posts for you. Marking it posted records the time and re-checks the file.</p>
          </div>
        </>
      )}
      {pub.state !== "ready" && pub.post_url && <div className="row2"><a className="btn sm" href={pub.post_url} target="_blank" rel="noopener noreferrer"><ExternalLink size={12} aria-hidden />Open the post</a><span className="muted num" style={{ fontSize: 12 }}>posted {pub.posted_at ? new Date(pub.posted_at).toLocaleString() : ""}</span></div>}
      {pub.state === "posted" && <div className="row2"><button className="btn primary" disabled={busy} onClick={() => run(() => post(`/api/publications/${pub.id}/submitted`, {}))}>I submitted it to the campaign</button></div>}
      {pub.state === "submitted" && (
        <div style={{ display: "grid", gap: 6 }}>
          <div className="row2"><button className="btn primary" disabled={busy} onClick={() => run(() => post(`/api/publications/${pub.id}/outcome`, { outcome: "accepted" }))}>Campaign accepted it</button></div>
          <div className="row2"><input className="field" style={{ flex: 1 }} aria-label="Reason the campaign gave" value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Reason the campaign gave for rejecting it" />
            <button className="btn danger" disabled={busy || !reason.trim()} onClick={() => run(() => post(`/api/publications/${pub.id}/outcome`, { outcome: "rejected", reason }))}>Campaign rejected it</button></div>
        </div>
      )}
      {pub.state === "rejected" && <div className="callout block">Rejected: {pub.rejection_reason}</div>}
      {pub.state === "accepted" && (
        <div className="row2"><label className="sr" htmlFor={`paid-${pub.id}`}>Amount you received</label><input id={`paid-${pub.id}`} className="field" style={{ width: 160 }} value={paid} onChange={(e) => setPaid(e.target.value)} placeholder="Amount received, $" />
          <button className="btn primary" disabled={busy || cents(paid) == null || Number.isNaN(cents(paid))} onClick={() => run(() => post(`/api/publications/${pub.id}/paid`, { settled_cents: cents(paid) }))}>Record money received</button></div>
      )}
      {pub.state !== "ready" && (
        <details open={open} onToggle={(e) => setOpen((e.target as HTMLDetailsElement).open)}>
          <summary className="muted" style={{ cursor: "pointer", fontSize: 12.5 }}>Views and amounts · history · corrections</summary>
          <div style={{ display: "grid", gap: 10, marginTop: 8 }}>
            <table className="table"><tbody>
              <tr><td>Public views</td><td className="num">{pub.public_views ?? "not entered"}</td><td>Eligible views</td><td className="num">{pub.eligible_views ?? "not entered"}</td></tr>
              <tr><td>Estimated</td><td className="num">{money(pub.estimated_cents)}</td><td>Approved</td><td className="num">{money(pub.approved_cents)}</td></tr>
              <tr><td>Received</td><td className="num">{money(pub.settled_cents)}</td><td /><td /></tr>
            </tbody></table>
            <div className="row2">{(["public_views", "eligible_views", "estimated", "approved"] as const).map((k) => <input key={k} className="field" style={{ width: 130 }} aria-label={k.replace("_", " ")} placeholder={k.replace("_", " ")} value={m[k]} onChange={(e) => setM({ ...m, [k]: e.target.value })} />)}
              <button className="btn" disabled={busy} onClick={() => run(() => post(`/api/publications/${pub.id}/metrics`, { public_views: num(m.public_views), eligible_views: num(m.eligible_views), estimated_cents: cents(m.estimated), approved_cents: cents(m.approved) }))}>Save figures</button></div>
            <p className="muted" style={{ fontSize: 12 }}>Leave a box empty to leave that figure as it is. Empty is not zero.</p>
            <ol className="list" style={{ fontSize: 12.5 }}>{pub.events.map((e, i) => <li key={i} className="muted num">{new Date(e.at).toLocaleString()} · {e.kind}{e.note ? ` · ${e.note}` : ""}{e.kind === "correction" ? ` · ${String(e.data.field)}: ${String(e.data.old)} → ${String(e.data.new)}` : ""}</li>)}</ol>
            <div className="row2"><select className="field" style={{ width: "auto" }} aria-label="Field to correct" value={corr.field} onChange={(e) => setCorr({ ...corr, field: e.target.value })}>{["post_url", "public_views", "eligible_views", "estimated_cents", "approved_cents", "settled_cents", "rejection_reason"].map((f) => <option key={f}>{f}</option>)}</select>
              <input className="field" style={{ width: 160 }} aria-label="Corrected value" placeholder="New value" value={corr.value} onChange={(e) => setCorr({ ...corr, value: e.target.value })} />
              <input className="field" style={{ flex: 1 }} aria-label="Reason for the correction" placeholder="Why (kept in the history)" value={corr.reason} onChange={(e) => setCorr({ ...corr, reason: e.target.value })} />
              <button className="btn" disabled={busy || !corr.reason.trim()} onClick={() => run(() => post(`/api/publications/${pub.id}/correction`, { field: corr.field, value: ["post_url", "rejection_reason"].includes(corr.field) ? corr.value : num(corr.value), reason: corr.reason }))}>Correct</button></div>
          </div>
        </details>
      )}
      {err && <div className="callout block" role="alert">{err}</div>}
    </article>
  );
}

export function PublishPage({ go }: { go: (h: string) => void }) {
  const [v, setV] = useState<PublishView | null>(null), [err, setErr] = useState<string | null>(null), [handle, setHandle] = useState<Record<string, string>>({}), [plat, setPlat] = useState<Record<string, string>>({}), [busy, setBusy] = useState(false);
  const load = useCallback(() => { get<PublishView>("/api/publish").then(setV).catch(() => setV({ approved: [], publications: [], packages: {} })); }, []);
  useEffect(load, [load]);
  useLive(load);
  const todo = useMemo(() => (v?.approved ?? []).filter((a) => !a.has_package), [v]);
  const make = async (a: PublishView["approved"][number]) => {
    setBusy(true); setErr(null);
    try { await post(`/api/versions/${a.version_id}/packages`, { platform: plat[a.version_id] ?? a.export_platform ?? "Instagram", handle: handle[a.version_id] ?? "" }); load(); }
    catch (e) { setErr(e instanceof ApiError ? e.message : String(e)); } finally { setBusy(false); }
  };
  return (
    <div className="page">
      <div><h1>Publish</h1><p className="ink2" style={{ marginTop: 6, maxWidth: 720 }}>Prepare an approved clip for one account, post it yourself, then record what happened. Nothing is posted, uploaded or submitted by this app.</p></div>
      <section className="card" aria-label="Approved clips">
        <h3>Approved clips without a package</h3>
        {todo.length === 0 ? <p className="muted" style={{ marginTop: 8 }}>{(v?.approved.length ?? 0) === 0 ? "No clip is approved yet. Approve an exact version in Review first." : "Every approved version already has a package."}</p> : (
          <ul className="list" style={{ marginTop: 8 }}>{todo.map((a) => (
            <li key={a.version_id} className="row2" style={{ justifyContent: "space-between", alignItems: "flex-start" }}>
              <div><b>{a.clip_code} · v{a.number}</b> {a.is_test && <span className="tag flag">Test approval</span>}<div className="muted" style={{ fontSize: 12.5 }}>{a.headline}</div>
                <div className="muted" style={{ fontSize: 12.5 }}>{a.export_platform ? `Rendered for ${a.export_platform}.` : "No platform export is known for this file."}</div></div>
              <div className="row2"><select className="field" style={{ width: "auto" }} aria-label="Platform" value={plat[a.version_id] ?? a.export_platform ?? "Instagram"} onChange={(e) => setPlat({ ...plat, [a.version_id]: e.target.value })}>{["Instagram", "TikTok", "YouTube"].map((p) => <option key={p}>{p}</option>)}</select>
                <input className="field" style={{ width: 170 }} aria-label="The account handle you will post from" placeholder="@your_account" value={handle[a.version_id] ?? ""} onChange={(e) => setHandle({ ...handle, [a.version_id]: e.target.value })} />
                <button className="btn primary" disabled={busy || !(handle[a.version_id] ?? "").trim()} onClick={() => make(a)}>Prepare package</button></div>
            </li>))}</ul>
        )}
        {err && <div className="callout block" role="alert" style={{ marginTop: 8 }}>{err}</div>}
      </section>
      <section aria-label="Packages and publications" style={{ display: "grid", gap: 14 }}>
        <div className="row2" style={{ justifyContent: "space-between" }}><h3>Packages and what happened to them</h3><a className="btn sm" href="/api/export/publications.csv" download>Export CSV</a></div>
        {v === null ? <p className="muted">Loading…</p> : v.publications.length === 0 ? <div className="card"><p className="muted">Nothing packaged yet.</p><button className="btn sm" style={{ marginTop: 8 }} onClick={() => go("/review")}>Go to Review</button></div> :
          v.publications.map((p) => <Card key={p.id} pub={p} pkg={v.packages[p.package_id]} reload={load} />)}
      </section>
    </div>
  );
}
