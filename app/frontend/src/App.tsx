import { useCallback, useEffect, useState } from "react";
import { Banknote, Clapperboard, LayoutDashboard, LibraryBig, Send, Target } from "lucide-react";
import { get } from "./api";
import { useHash, useLive, useNow } from "./hooks";
import type { Today } from "./types";
import { elapsed } from "./util";
import Review from "./review/Review";
import { TodayPage, CampaignsPage, NotBuilt } from "./pages";

const NAV = [
  { id: "today", label: "Today", icon: LayoutDashboard, built: true },
  { id: "campaigns", label: "Campaigns", icon: Target, built: true },
  { id: "review", label: "Review", icon: Clapperboard, built: true },
  { id: "library", label: "Library", icon: LibraryBig, built: false },
  { id: "publish", label: "Publish", icon: Send, built: false },
  { id: "money", label: "Money", icon: Banknote, built: false },
];

export default function App() {
  const [hash, go] = useHash();
  const route = hash.split("/")[1] || "review";
  const [today, setToday] = useState<Today | null>(null);
  const load = useCallback(() => { get<Today>("/api/today").then(setToday).catch(() => setToday(null)); }, []);
  useEffect(load, [load]);
  useLive(load);
  const running = today?.active_jobs.find((j) => j.status === "running");
  const queued = today?.active_jobs.filter((j) => j.status === "queued").length ?? 0;
  useNow(!!running);
  return (
    <div className="app">
      <nav className="rail" aria-label="Workspaces">
        <div className="mark" aria-hidden>CO</div>
        {NAV.map(({ id, label, icon: Icon, built }) => (
          <a key={id} href={`#/${id}`} aria-current={route === id ? "page" : undefined} onClick={(e) => { e.preventDefault(); go(`/${id}`); }}>
            <Icon size={20} strokeWidth={1.7} aria-hidden /><span>{label}</span>{!built && <span className="soon">not built</span>}
          </a>
        ))}
      </nav>
      <main>
        {route === "today" && <TodayPage today={today} go={go} />}
        {route === "campaigns" && <CampaignsPage today={today} />}
        {route === "review" && <Review clipId={hash.split("/")[2]} go={go} />}
        {route === "library" && <NotBuilt name="Library" milestone="Milestone 5" text="Approved clips, platform exports, captions and hashtags will live here." />}
        {route === "publish" && <NotBuilt name="Publish" milestone="Milestone 5" text="Manual publishing packages, published-link tracking and submission checklists. Nothing is posted by this app." />}
        {route === "money" && <NotBuilt name="Money" milestone="Milestone 6" text="Submissions, payouts received, costs and revenue per active hour. Only money actually received will count." />}
      </main>
      <footer className="status" aria-live="polite">
        {running ? (
          <span className="live"><span className="dot" aria-hidden />{running.kind === "render_revision" ? "Rendering a revision" : running.kind === "verify_version" ? "Checking a clip" : running.kind}
            {running.stage ? ` · ${running.stage}` : ""} · {elapsed(running.started_at)}{queued ? ` · ${queued} waiting` : ""}</span>
        ) : (
          <span className="live" style={{ color: "var(--ink2)" }}><span className="idle" aria-hidden />Worker idle{queued ? ` · ${queued} queued` : ""}</span>
        )}
        <span className="num">GPU: {running && running.resource === "gpu" ? "in use" : "free"}</span>
        <span className="grow" />
        <span>Local only · nothing is published or submitted from this app</span>
      </footer>
    </div>
  );
}
