import { VersionWatermarkPanel } from "../Watermark";
import { useState } from "react";
import * as Tabs from "@radix-ui/react-tabs";
import { AlertTriangle, CheckCircle2, CircleDashed, XCircle } from "lucide-react";
import { ApiError, post } from "../api";
import type { Check, ClipDetail, Line, Version } from "../types";
import { tc } from "../util";
import { RevisionPanel } from "./Revision";
import { HeadlineStudio } from "./Headlines";
import { ScoreTab } from "./Score";
import { StoryTab } from "./Story";
import { ProvenancePanel, RecommendationsPanel } from "./Provenance";

type Common = { detail: ClipDetail; view: Version; refresh: () => void };

function NotesTab({ detail, view, refresh, time, seek, focusNote, focusRev, openVersion }: Common & { time: number; seek: (t: number, versionId: string) => void; focusNote: React.RefObject<HTMLTextAreaElement | null>; focusRev: React.RefObject<HTMLTextAreaElement | null>; openVersion: (id: string) => void }) {
  const [body, setBody] = useState(""), [err, setErr] = useState<string | null>(null), [busy, setBusy] = useState(false);
  const add = async () => {
    setBusy(true); setErr(null);
    try { await post(`/api/clips/${detail.clip.id}/comments`, { version_id: view.id, t_start: Math.round(time * 100) / 100, body }); setBody(""); refresh(); }
    catch (e) { setErr(e instanceof ApiError ? e.message : String(e)); } finally { setBusy(false); }
  };
  const mine = detail.comments.filter((c) => c.version_id === view.id);
  const unused = mine.map((c) => c.body).join(". ");
  return (
    <div className="tabbody">
      <div style={{ display: "grid", gap: 8 }}>
        <h3>Notes on v{view.number}</h3>
        <label className="sr" htmlFor="note-text">Note at the current time</label>
        <textarea id="note-text" ref={focusNote} className="field" rows={2} value={body} onChange={(e) => setBody(e.target.value)} placeholder="Say what you notice at this moment"
          onKeyDown={(e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey) && body.trim()) void add(); }} />
        <div className="row2"><button className="btn" disabled={busy || !body.trim()} onClick={add}>Add note at <span className="num">{tc(time, true)}</span></button><span className="muted" style={{ fontSize: 12 }}>press <span className="kbd">C</span> to jump here</span></div>
        {err && <div className="callout block" role="alert">{err}</div>}
        {mine.length === 0 ? <p className="muted">No notes yet on this version.</p> : (
          <ul className="list">{mine.map((c) => (
            <li key={c.id}><button className="cmt" onClick={() => seek(c.t_start, c.version_id)}><span className="at num">{tc(c.t_start, true)}</span><span>{c.body}</span></button></li>
          ))}</ul>
        )}
      </div>
      <hr style={{ border: 0, borderTop: "1px solid var(--line)", width: "100%", margin: 0 }} />
      <RevisionPanel detail={detail} view={view} unusedNotes={unused} refresh={refresh} focusRef={focusRev} openVersion={openVersion} />
    </div>
  );
}

function TranscriptTab({ detail, view, time, seek, ask }: Common & { time: number; seek: (t: number, versionId: string) => void; ask: (text: string) => void }) {
  const t = time + view.source_start;
  return (
    <div className="tabbody">
      <div><h3>Transcript</h3><p className="muted" style={{ marginTop: 4, fontSize: 12.5 }}>Lines in <b className="ink2">v{view.number}</b> are bright. Click a line in this version to jump to it. “Start here” and “End here” write the request for you; you still preview it before anything renders.</p></div>
      <div role="list" style={{ display: "grid", gap: 2 }}>
        {detail.transcript.map((l: Line) => {
          const inside = l.k >= view.start_k && l.k <= view.end_k;
          const on = inside && t >= l.start && t < l.end + 0.2;
          return (
            <div role="listitem" key={l.k}>
              <button className={`line ${inside ? "in" : "out"} ${on ? "on" : ""}`} disabled={!inside} onClick={() => seek(Math.max(0, l.start - view.source_start), view.id)} aria-current={on || undefined}>
                <span className="k">{l.k}</span><span className="tm">{tc(l.start)}</span><span>{l.text}</span>
              </button>
              {inside && (
                <div className="row2" style={{ padding: "0 8px 4px 102px" }}>
                  {l.k !== view.start_k && l.k < view.end_k && <button className="btn sm" onClick={() => ask(`Start at line ${l.k}`)}>Start here</button>}
                  {l.k !== view.end_k && l.k > view.start_k && <button className="btn sm" onClick={() => ask(`End at line ${l.k}`)}>End here</button>}
                </div>
              )}
            </div>
          );
        })}
      </div>
      <p className="muted" style={{ fontSize: 12.5 }}>Dim lines are outside this version. The transcript is the engine's speech-recognition text; caption word corrections are not built yet.</p>
    </div>
  );
}

const IC = { pass: <CheckCircle2 size={16} style={{ color: "var(--ok)" }} aria-label="Passed" />, fail: <XCircle size={16} style={{ color: "var(--bad)" }} aria-label="Failed" />,
  warn: <AlertTriangle size={16} style={{ color: "var(--warn)" }} aria-label="Flagged" />, unchecked: <CircleDashed size={16} style={{ color: "var(--ink3)" }} aria-label="Not checked" /> };
const WORD = { pass: "Passed", fail: "Failed", warn: "Flagged", unchecked: "Not checked" };

function ChecksTab({ detail, view, refresh }: Common) {
  const rows: Check[] = detail.checks[view.id] ?? [];
  const [busy, setBusy] = useState(false);
  const rerun = async () => { setBusy(true); try { await post(`/api/versions/${view.id}/verify`); refresh(); } finally { setBusy(false); } };
  const group = (sev: "mandatory" | "advisory") => rows.filter((r) => r.severity === sev);
  return (
    <div className="tabbody">
      <div><h3>Technical checks · v{view.number}</h3>
        <p className="muted" style={{ marginTop: 4, fontSize: 12.5 }}>Measured on this exact file (sha256 <span className="num">{view.sha256.slice(0, 10)}…</span>). A failed required check blocks approval. Flags are advice you can accept.</p></div>
      {rows.length === 0 ? <div className="callout">Not verified yet. A version cannot be approved until its checks have run.</div> : (
        <>
          <div><h4 style={{ fontSize: 12.5, color: "var(--ink2)" }}>Required</h4>{group("mandatory").map((c) => <div className="chk" key={c.id}><span className="ic">{IC[c.status]}</span><div><b>{c.title}</b> <span className="tag plain">{WORD[c.status]}</span><div className="muted" style={{ fontSize: 12.5 }}>{c.detail}</div></div></div>)}</div>
          <div><h4 style={{ fontSize: 12.5, color: "var(--ink2)" }}>Advisory</h4>{group("advisory").map((c) => <div className="chk" key={c.id}><span className="ic">{IC[c.status]}</span><div><b>{c.title}</b> <span className="tag plain">{WORD[c.status]}</span><div className="muted" style={{ fontSize: 12.5 }}>{c.detail}</div></div></div>)}</div>
        </>
      )}
      {view.review_flags.length > 0 && (
        <div><h4 style={{ fontSize: 12.5, color: "var(--ink2)" }}>Production review flags <span className="tag ai">AI reviewer · advisory</span></h4>
          <ul className="list" style={{ marginTop: 6 }}>{view.review_flags.map((f, n) => <li key={n} className="callout" style={{ fontSize: 12.5 }}><b>{f.code.replace(/_/g, " ")}</b>: {f.text}</li>)}</ul>
          <p className="muted" style={{ fontSize: 12, marginTop: 6 }}>From the v35 review. These are an AI reviewer's opinions, not measurements.</p></div>
      )}
      <div><button className="btn sm" disabled={busy} onClick={rerun}>Run the checks again</button></div>
    </div>
  );
}

function CampaignTab({ detail, view, refresh }: Common) {
  const c = detail.clip.campaign, p = detail.owner_prefs.owner_duration_s;
  return (
    <div className="tabbody">
      <div><h3>{c.name}</h3><p className="ink2" style={{ marginTop: 4 }}>{c.marketplace ?? "Marketplace not recorded"}</p>
        {c.url ? <p style={{ marginTop: 8 }}><a className="btn sm" href={c.url} target="_blank" rel="noopener noreferrer">Open campaign (new tab)</a></p> : <p className="muted" style={{ marginTop: 8, fontSize: 12.5 }}>No campaign link is recorded. Add it on the Campaigns page.</p>}</div>
      <VersionWatermarkPanel view={view} refresh={refresh} />
      <div className="callout info">Only the watermark and disclosure above are checked against this campaign's rules here. Check the rest of the brief itself before posting.</div>
      <div className="card"><h4 style={{ fontSize: 12.5, color: "var(--ink2)" }}>Your preferences <span className="tag human">yours</span></h4><p style={{ marginTop: 6 }}>Length {p ? `${p[0]}–${p[1]} s` : "no preference"}. A clip outside it is flagged, not blocked, and it is not a campaign rule.</p></div>
      <p className="muted" style={{ fontSize: 12.5 }}>Clip note: {detail.clip.note || "none"}</p>
    </div>
  );
}

export default function Inspector(p: Common & { time: number; seek: (t: number, versionId: string) => void; focusNote: React.RefObject<HTMLTextAreaElement | null>; focusRev: React.RefObject<HTMLTextAreaElement | null>; tab: string; setTab: (t: string) => void; openVersion: (id: string) => void; compare: (viewId: string, otherId: string) => void; footer: React.ReactNode; ask: (text: string) => void }) {
  return (
    <aside className="inspector" aria-label="Inspector">
      <Tabs.Root value={p.tab} onValueChange={p.setTab} style={{ display: "flex", flexDirection: "column", minHeight: 0, flex: 1 }}>
        <Tabs.List className="tabs" aria-label="Inspector sections">
          {[["notes", "Notes"], ["headlines", "Headlines"], ["story", "Story"], ["origin", "Origin"], ["transcript", "Transcript"], ["score", "Score"], ["checks", "Checks"], ["campaign", "Campaign"]].map(([v, l]) => <Tabs.Trigger key={v} value={v}>{l}</Tabs.Trigger>)}
        </Tabs.List>
        <Tabs.Content value="notes" style={{ display: "flex", flexDirection: "column", minHeight: 0, flex: 1, overflow: "auto" }}><NotesTab {...p} /></Tabs.Content>
        <Tabs.Content value="headlines" style={{ minHeight: 0, flex: 1, overflow: "auto" }}><HeadlineStudio detail={p.detail} view={p.view} refresh={p.refresh} openRevision={() => p.setTab("notes")} /></Tabs.Content>
        <Tabs.Content value="story" style={{ minHeight: 0, flex: 1, overflow: "auto" }}><StoryTab detail={p.detail} view={p.view} refresh={p.refresh} seek={p.seek} openVersion={p.openVersion} compare={p.compare} /></Tabs.Content>
        <Tabs.Content value="origin" style={{ minHeight: 0, flex: 1, overflow: "auto" }}><div className="tabbody"><ProvenancePanel view={p.view} /><RecommendationsPanel view={p.view} /></div></Tabs.Content>
        <Tabs.Content value="transcript" style={{ minHeight: 0, flex: 1, overflow: "auto" }}><TranscriptTab {...p} /></Tabs.Content>
        <Tabs.Content value="score" style={{ minHeight: 0, flex: 1, overflow: "auto" }}><ScoreTab detail={p.detail} view={p.view} refresh={p.refresh} /></Tabs.Content>
        <Tabs.Content value="checks" style={{ minHeight: 0, flex: 1, overflow: "auto" }}><ChecksTab {...p} /></Tabs.Content>
        <Tabs.Content value="campaign" style={{ minHeight: 0, flex: 1, overflow: "auto" }}><CampaignTab {...p} /></Tabs.Content>
      </Tabs.Root>
      {p.footer}
    </aside>
  );
}
