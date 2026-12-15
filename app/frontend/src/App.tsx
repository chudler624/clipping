import { useCallback, useEffect, useState } from "react";
import { Banknote, Clapperboard, LayoutDashboard, LibraryBig, Music2, Send, Target } from "lucide-react";
import { get } from "./api";
import { useHash, useLive, useNow } from "./hooks";
import type { Today } from "./types";
import { elapsed } from "./util";
import Review from "./review/Review";
import { TodayPage } from "./pages";
import { CampaignsPage } from "./Campaigns";
import { CampaignWorkspace } from "./CampaignWorkspace";
import { LibraryPage } from "./Library";
import { PublishPage } from "./Publish";
import { MoneyPage } from "./Money";
import { AssetsPage } from "./Assets";

const NAV = [
  { id: "today", label: "Today", icon: LayoutDashboard, built: true },
  { id: "campaigns", label: "Campaigns", icon: Target, built: true },
  { id: "review", label: "Review", icon: Clapperboard, built: true },
  { id: "library", label: "Library", icon: LibraryBig, built: true },
  { id: "assets", label: "Assets", icon: Music2, built: true },
  { id: "publish", label: "Publish", icon: Send, built: true },
  { id: "money", label: "Money", icon: Banknote, built: true },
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
        {route === "campaigns" && (hash.split("/")[2] ? <CampaignWorkspace id={hash.split("/")[2]} go={go} /> : <CampaignsPage go={go} />)}
        {route === "review" && <Review clipId={hash.split("/")[2]} go={go} />}
        {route === "library" && <LibraryPage go={go} />}
        {route === "assets" && <AssetsPage />}
        {route === "publish" && <PublishPage go={go} sel={hash.split("/")[2]} />}
        {route === "money" && <MoneyPage />}
      </main>
      <footer className="status" aria-live="polite">
        {running ? (
          <span className="live"><span className="dot" aria-hidden />{({ render_revision: "Rendering a clip", verify_version: "Checking a clip", headlines: "Writing headline options", produce_stage: "Production", produce_import: "Registering moments" } as Record<string, string>)[running.kind] ?? running.kind}
            {running.stage ? ` · ${running.stage}` : ""} · {elapsed(running.started_at)}{queued ? ` · ${queued} waiting` : ""}</span>
        ) : (
          <span className="live" style={{ color: "var(--ink2)" }}><span className="idle" aria-hidden />Worker idle{queued ? ` · ${queued} queued` : ""}</span>
        )}
        <span className="num">GPU: {running && running.resource === "gpu" ? "in use" : "free"}</span>
        <span className="grow" /><a href="#/today" onClick={(e) => { e.preventDefault(); go("/today"); window.setTimeout(() => document.getElementById("feedback")?.scrollIntoView(), 50); }}>Give feedback</a>
        <span>Local only · nothing is published or submitted from this app</span>
      </footer>
    </div>
  );
}
