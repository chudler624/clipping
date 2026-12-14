import type { Today } from "./types";
import { elapsed } from "./util";

export function NotBuilt({ name, milestone, text }: { name: string; milestone: string; text: string }) {
  return (
    <div className="page">
      <div><h1>{name}</h1><p className="ink2" style={{ marginTop: 6 }}>Not built yet · planned for {milestone}</p></div>
      <div className="card" style={{ maxWidth: 560 }}><p>{text}</p><p className="muted" style={{ marginTop: 10 }}>This workspace is deliberately empty: it shows no sample data. Use Review for the working part of the app.</p></div>
    </div>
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
      <section className="card">
        <h3>Running now</h3>
        {today.active_jobs.length === 0 ? <p className="ink2" style={{ marginTop: 8 }}>No jobs are running or queued.</p> : (
          <table className="table" style={{ marginTop: 8 }}><thead><tr><th>Job</th><th>State</th><th>Stage reported by the engine</th><th>Elapsed</th></tr></thead><tbody>
            {today.active_jobs.map((j) => <tr key={j.id}><td>{j.kind === "render_revision" ? "Render revision" : j.kind === "verify_version" ? "Check clip" : j.kind}</td><td>{j.status === "queued" ? "Waiting" : "Running"}</td><td>{j.stage ?? "—"}</td><td className="num">{j.started_at ? elapsed(j.started_at) : "—"}</td></tr>)}
          </tbody></table>
        )}
      </section>
      {today.recent_failures.length > 0 && (
        <section className="card" style={{ borderColor: "var(--bad)" }}>
          <h3>Needs your attention</h3>
          <ul className="list" style={{ marginTop: 8 }}>{today.recent_failures.map((j) => <li key={j.id}><span className="tag fail">Failed</span> {j.kind === "render_revision" ? "A revision did not render" : "A check did not run"}: {j.error?.message ?? "unknown error"}</li>)}</ul>
        </section>
      )}
      <div><button className="btn primary" onClick={() => go("/review")}>Open Review</button></div>
      <p className="muted" style={{ maxWidth: 640 }}>Today shows only real counts. The full operations board (campaign comparison, money, exceptions across jobs) arrives with Milestones 3–6.</p>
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
