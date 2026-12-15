import { useEffect, useState } from "react";
import { ApiError, get, post } from "../api";
import type { StoryPlans, Version } from "../types";

type Track = { asset_id: string; title: string; creator: string | null; rights_state: string; media_url: string };
type Choices = { base_version_id: string; base_number: number; platform: string | null; tracks: Track[] };
type Render = { status: string; job_id?: string; version_id: string; plan_id: string };
const message = (e: unknown) => e instanceof ApiError ? e.message : String(e);
const normalized = (s: string) => s.toLowerCase().replace(/[“”"']/g, "").replace(/\s+/g, " ").trim();
export function requestedBackgroundTrack(text: string): string | null {
  const m = text.trim().match(/^(?:please\s+)?(?:use|add|play|put)\s+(.+?)\s+(?:as (?:the )?background music|in the background|as (?:the )?music)[.!]?$/i);
  return m ? m[1] : null;
}

export function BackgroundMusic({ clipId, view, hint, refresh, openVersion }: {
  clipId: string; view: Version; hint?: string; refresh: () => void; openVersion: (id: string) => void;
}) {
  const [choices, setChoices] = useState<Choices | null>(null), [id, setId] = useState("");
  const [busy, setBusy] = useState(false), [err, setErr] = useState(""), [note, setNote] = useState("");
  const [job, setJob] = useState<Render | null>(null);
  useEffect(() => {
    let cancelled = false;
    setChoices(null); setId(""); setNote(""); setErr(""); setJob(null);
    const load = () => get<Choices>("/api/versions/" + view.id + "/background-music")
      .then(next => { if (!cancelled) setChoices(next); })
      .catch(e => { if (!cancelled) setErr(message(e)); });
    void load();
    window.addEventListener("focus", load);
    return () => { cancelled = true; window.removeEventListener("focus", load); };
  }, [view.id]);
  useEffect(() => {
    if (!hint || !choices) return;
    const needle = normalized(hint);
    const exact = choices.tracks.filter(t => normalized(t.title) === needle);
    const matches = exact.length ? exact : choices.tracks.filter(t => normalized(t.title.replace(/\s*\(instrumental\)$/i, "")) === needle);
    if (matches.length === 1) {
      setId(matches[0].asset_id);
      setNote("Selected " + matches[0].title + ". Click Render music preview when ready.");
    } else {
      setNote(matches.length ? "More than one track matches. Choose the recording below." : "No eligible track matches that title. Choose a track below or check its rights in Assets.");
    }
  }, [hint, choices]);
  useEffect(() => {
    if (!job || !job.job_id || !["queued", "running"].includes(job.status)) return;
    let gone = false;
    const tick = async () => {
      try {
        const data = await get<StoryPlans>("/api/clips/" + clipId + "/story-plans");
        const current = data.renders.find(r => r.id === job.job_id);
        if (!current || gone) return;
        if (!["queued", "running"].includes(current.status)) {
          setJob({...job, status: current.status});
          if (current.status === "succeeded") refresh();
          else setErr(current.error?.message ?? "The music preview did not render.");
        }
      } catch (e) { if (!gone) setErr(message(e)); }
    };
    const timer = window.setInterval(() => void tick(), 2200);
    return () => { gone = true; window.clearInterval(timer); };
  }, [job, clipId, refresh]);
  const selected = choices?.tracks.find(t => t.asset_id === id);
  const pending = !!job && ["queued", "running"].includes(job.status);
  const render = async () => {
    if (!selected || busy || pending) return;
    setBusy(true); setErr(""); setNote("");
    try {
      const result = await post<Render>("/api/versions/" + view.id + "/background-music", {asset_id: selected.asset_id});
      setJob(result);
      if (result.status === "succeeded") refresh();
    } catch (e) { setErr(message(e)); } finally { setBusy(false); }
  };
  return <section className="card" aria-label="Background music" style={{ display: "grid", gap: 8 }}>
    <h3>Background music</h3>
    <p className="muted" style={{ fontSize: 12.5 }}>Choose the exact instrumental track from Assets. The preview uses the clean cut{choices ? " (v" + choices.base_number + ")" : ""}, keeps the dialogue in front, and never replaces or approves an existing version.</p>
    <label>Saved track <select className="field" aria-label="Saved background track" value={id}
      disabled={!choices || busy || pending} onChange={e => { setId(e.target.value); setNote(""); setErr(""); }}>
      <option value="">{choices?.tracks.length ? "Choose a track" : choices ? "No eligible tracks for this clip" : "Loading music…"}</option>
      {choices?.tracks.map(t => <option key={t.asset_id} value={t.asset_id}>{t.title}{t.creator ? " · " + t.creator : ""}</option>)}
    </select></label>
    {selected && <><audio controls preload="none" src={selected.media_url} aria-label={"Preview " + selected.title} style={{ width: "100%" }} />
      <p className="muted" style={{ fontSize: 12.5 }}>{selected.rights_state === "publication_ok" ? "Asset is cleared for this campaign; the new version still needs approval." : "Preview only. Not cleared for posting."}</p></>}
    {note && <p role="status">{note}</p>}
    <button className="btn primary" disabled={!selected || busy || pending} onClick={() => void render()}>{pending ? "Music preview queued or rendering…" : "Render music preview"}</button>
    {job?.status === "succeeded" && <button className="btn sm" onClick={() => openVersion(job.version_id)}>Open music preview</button>}
    {err && <p className="callout block" role="alert">{err}</p>}
  </section>;
}
