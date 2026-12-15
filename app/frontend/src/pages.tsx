import { useCallback, useEffect, useState } from "react";
import { ApiError, get, post } from "./api";
import type { Today } from "./types";
import { elapsed } from "./util";
import { PromisingCampaigns } from "./Promising";

const JOB_LABEL: Record<string, string> = { render_revision: "Render clip or revision", verify_version: "Check clip", headlines: "Write headline options", produce_stage: "Production stage", produce_import: "Register moments" };

export function NotBuilt({ name, milestone, text }: { name: string; milestone: string; text: string }) {
  return (
    <div className="page">
      <div><h1>{name}</h1><p className="ink2" style={{ marginTop: 6 }}>Not built yet · planned for {milestone}</p></div>
      <div className="card" style={{ maxWidth: 560 }}><p>{text}</p><p className="muted" style={{ marginTop: 10 }}>This workspace is deliberately empty: it shows no sample data. Use Review for the working part of the app.</p></div>
    </div>
  );
}

const FB_CATEGORIES: [string, string][] = [["headlines", "Headlines"], ["editing", "Cuts and trims"], ["captions", "Captions"], ["campaigns", "Campaign information"], ["production", "Finding and making clips"], ["publishing", "Posting and tracking"], ["money", "Money"], ["other", "Something else"]];
type FeedbackView = { counts: Record<string, number>; items: { id: number; scope: string; category: string; text: string; created_at: string }[]; note: string };

function FeedbackCard() {
  const [fb, setFb] = useState<FeedbackView | null>(null), [cat, setCat] = useState("headlines"), [text, setText] = useState(""), [err, setErr] = useState<string | null>(null), [sent, setSent] = useState(false);
  const load = useCallback(() => { get<FeedbackView>("/api/feedback").then(setFb).catch(() => setFb(null)); }, []);
  useEffect(load, [load]);
  const send = async () => { setErr(null); setSent(false); try { await post("/api/feedback", { scope: "general", category: cat, text }); setText(""); setSent(true); load(); } catch (e) { setErr(e instanceof ApiError ? e.message : String(e)); } };
  const label = (k: string) => FB_CATEGORIES.find((c) => c[0] === k)?.[1] ?? k.replace(/_/g, " ");
  return (
    <section className="card" id="feedback" aria-labelledby="fb-h">
      <h3 id="fb-h">Tell me what to improve</h3>
      <p className="ink2" style={{ margin: "4px 0 8px" }}>{fb?.note ?? "Feedback is recorded and counted."}</p>
      <div style={{ display: "grid", gap: 8, maxWidth: 560 }}>
        <label className="lbl" htmlFor="fb-cat">About</label>
        <select id="fb-cat" className="field" value={cat} onChange={(e) => setCat(e.target.value)}>{FB_CATEGORIES.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
        <label className="lbl" htmlFor="fb-text">What would you like to be different?</label>
        <textarea id="fb-text" className="field" rows={3} maxLength={1500} value={text} onChange={(e) => setText(e.target.value)} />
        {err && <div className="callout block" role="alert">{err}</div>}{sent && <div className="callout" role="status">Recorded.</div>}
        <div><button className="btn" disabled={!text.trim()} onClick={send}>Record feedback</button></div>
      </div>
      {fb && Object.keys(fb.counts).length > 0 && <p className="ink2" style={{ marginTop: 10 }}>Recorded so far: {Object.entries(fb.counts).sort((a, b) => b[1] - a[1]).map(([k, n]) => `${label(k)} ${n}`).join(" · ")}</p>}
    </section>
  );
}

export function TodayPage({ today, go }: { today: Today | null; go: (h: string) => void }) {
  if (!today) return <div className="page"><h1>Today</h1><p className="muted">Loading…</p></div>;
  const c = today.counts;
  const waiting = (c.needs_review ?? 0);
  return (
    <div className="page">
      <div>
        <h1>{waiting ? `${waiting} clip${waiting === 1 ? "" : "s"} wait for your review` : "Nothing is waiting for review"}</h1>
        <p className="ink2" style={{ marginTop: 6 }}>{today.total_clips} clips imported · {today.owner_approved} approved by you · none published (this app never publishes)</p>
      </div>
      <div className="grid3">
        {[["needs_review", "Need review"], ["revising", "Revising now"], ["approved", "Approved"], ["deferred", "Deferred"], ["rejected", "Rejected"]].map(([k, l]) => (
          <div className="stat" key={k}><b>{c[k] ?? 0}</b><span className="ink2">{l}</span></div>
        ))}
      </div>
      <PromisingCampaigns go={go} />
      {today.publish && (
        <section className="card" aria-labelledby="pipe-h" data-testid="today-publish">
          <h3 id="pipe-h">Posting and submissions</h3>
          <div className="grid3" style={{ marginTop: 8 }}>
            {([["to_prepare", "Approved, to prepare"], ["ready", "Ready to post"], ["due_soon", "Submissions due soon"], ["overdue", "Submissions overdue"], ["accepted", "Accepted, not yet paid"], ["paid", "Paid"]] as [keyof NonNullable<Today["publish"]>, string][]).map(([k, l]) => (
              <div className="stat" key={k}><b data-testid={`today-${k}`}>{today.publish![k] as number}</b><span className="ink2">{l}</span></div>))}
          </div>
          {today.publish.overdue > 0 && <div className="callout block" role="alert" style={{ marginTop: 8 }}>{today.publish.overdue} submission deadline{today.publish.overdue === 1 ? " has" : "s have"} passed. Open Publish.</div>}
          {today.publish.window_unknown > 0 && <div className="callout info" role="note" style={{ marginTop: 8 }}>{today.publish.window_unknown} posted clip{today.publish.window_unknown === 1 ? " has" : "s have"} no confirmed submission window. Confirm it in the campaign's requirements.</div>}
          {today.publish.campaigns_to_confirm.length > 0 && (
            <div className="callout" role="note" style={{ marginTop: 8 }} data-testid="today-confirm"><b>Campaigns needing your confirmation</b>
              <ul style={{ margin: "4px 0 0", paddingLeft: 18 }}>{today.publish.campaigns_to_confirm.map((c) => <li key={c.id}><a href={`#/campaigns/${c.id}`}>{c.name}</a>: {c.no_requirements ? "no requirements recorded yet" : `${c.unconfirmed} value${c.unconfirmed === 1 ? "" : "s"} read but not confirmed${c.missing.length ? `; unknown: ${c.missing.join(", ")}` : ""}`}</li>)}</ul></div>)}
          <div className="row2" style={{ marginTop: 8 }}><button className="btn sm" onClick={() => go("/publish")}>Open Publish</button><button className="btn sm" onClick={() => go("/money")}>Open Money</button></div>
        </section>
      )}
      {(today.productions ?? []).length > 0 && (
        <section className="card" aria-labelledby="prod-today-h">
          <h3 id="prod-today-h">Productions in progress</h3>
          <ul className="list" style={{ marginTop: 8 }}>{today.productions!.map((r) => {
            const cur = r.stages.find((s) => s.status === "running" || s.status === "queued");
            return <li key={r.id} className="row2"><span className="tag ai">{r.label || "Production"}</span><span>{r.source.title}: {cur ? `${cur.label} (${cur.status === "running" ? `running ${elapsed(cur.started_at)}` : "waiting"})` : "finishing"}</span><button className="btn sm" onClick={() => go(`/campaigns/${r.campaign_id}`)}>Open</button></li>;
          })}</ul>
        </section>
      )}
      <section className="card">
        <h3>Running now</h3>
        {today.active_jobs.length === 0 ? <p className="ink2" style={{ marginTop: 8 }}>No jobs are running or queued.</p> : (
          <table className="table" style={{ marginTop: 8 }}><thead><tr><th>Job</th><th>State</th><th>Stage reported by the engine</th><th>Elapsed</th></tr></thead><tbody>
            {today.active_jobs.map((j) => <tr key={j.id}><td>{JOB_LABEL[j.kind] ?? j.kind}</td><td>{j.status === "queued" ? "Waiting" : "Running"}</td><td>{j.stage ?? "—"}</td><td className="num">{j.started_at ? elapsed(j.started_at) : "—"}</td></tr>)}
          </tbody></table>
        )}
      </section>
      {today.recent_failures.length > 0 && (
        <section className="card" style={{ borderColor: "var(--bad)" }}>
          <h3>Needs your attention</h3>
          <ul className="list" style={{ marginTop: 8 }}>{today.recent_failures.map((j) => <li key={j.id}><span className="tag fail">Failed</span> {j.kind === "render_revision" ? "A clip or revision did not render" : "A job did not finish"}: {j.error?.message ?? "unknown error"}</li>)}</ul>
        </section>
      )}
      <div><button className="btn primary" onClick={() => go("/review")}>Open Review</button></div>
      <FeedbackCard />
      <p className="muted" style={{ maxWidth: 640 }}>Today shows only real counts. Nothing on this page is estimated.</p>
    </div>
  );
}

export function CampaignsPage({ today }: { today: Today | null }) {
  return (
    <div className="page">
      <div><h1>Campaigns</h1><p className="ink2" style={{ marginTop: 6 }}>Campaign import, requirement extraction, comparison and source registration are not built yet (Milestone 3). This list shows only what exists.</p></div>
      <div className="card">
        <table className="table"><thead><tr><th>Campaign</th><th>Marketplace</th><th>Platforms</th><th>Clips</th></tr></thead><tbody>
          {(today?.campaigns ?? []).map((c) => <tr key={c.id}><td>{c.name}</td><td>{c.marketplace ?? "—"}</td><td>{c.platforms.join(", ") || "—"}</td><td className="num">{c.clips}</td></tr>)}
        </tbody></table>
        <p className="muted" style={{ marginTop: 10 }}>Requirements, rates and budget are not shown because they are not imported yet; nothing here is estimated.</p>
      </div>
    </div>
  );
}
