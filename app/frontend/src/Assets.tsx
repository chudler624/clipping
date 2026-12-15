import { useCallback, useEffect, useState } from "react";
import { Search } from "lucide-react";
import { ApiError, del, get, post } from "./api";
import type { Library as Lib } from "./types";

type Rights = { state: "blocked" | "local_preview_only" | "publication_ok"; label: string; license_problems: string[]; publication_problems: string[]; hash_ok: boolean | null; campaign_status: string };
type AssetRow = {
  archived?: boolean; archived_at?: string | null; archive_reason?: string | null;
  id: string; type: string; title: string; creator: string | null; mood: string | null; purposes: string[]; duration_s: number | null; format: string; origin: string; sha256: string;
  license_name: string | null; use_scope: string; owner_confirmed: boolean; rights: Rights; clearance: { status: string; evidence: string; at: string | null }; media_url: string | null;
  license_evidence?: string; license_source?: string; source_url?: string; creation_method?: string; commercial_use?: string; sync_permission?: string; modification_permission?: string;
  has_lyrics?: string; attribution_required?: string; content_id_info?: string; notes?: string; last_verified_at?: string | null; acquired_at?: string;
  clearances?: { campaign_id: string; status: string; evidence: string; at: string }[]; by_campaign?: { campaign_id: string; campaign: string; rights: Rights }[];
};
type Trend = { id: string; title: string; artist: string | null; url: string | null; platform: string; date_spotted: string | null; mood: string | null; suggested_use: string | null; evidence_kind: string; evidence_label: string;
  evidence_note: string | null; popularity_evidence: string | null; owner_note: string | null; campaign_ids: string[]; note: string };
type Camp = { id: string; name: string };

const RIGHTS_TAG: Record<string, string> = { blocked: "tag fail", local_preview_only: "tag flag", publication_ok: "tag ok" };
const RIGHTS_TEXT: Record<string, string> = { blocked: "Cannot be used", local_preview_only: "Local preview only", publication_ok: "Cleared for this campaign" };
const YN = ["unknown", "yes", "no"];

function AssetCard({ a, campaign, campaigns, reload }: { a: AssetRow; campaign: string; campaigns: Camp[]; reload: () => void }) {
  const [open, setOpen] = useState(false), [d, setD] = useState<AssetRow | null>(null), [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [cc, setCc] = useState(campaign), [st, setSt] = useState("cleared"), [ev, setEv] = useState("");
  useEffect(() => { setCc(campaign); }, [campaign]);
  const loadDetail = useCallback(() => get<AssetRow>(`/api/assets/${a.id}${campaign ? `?campaign_id=${campaign}` : ""}`).then(setD), [a.id, campaign]);
  useEffect(() => { if (open) loadDetail().catch(() => undefined); }, [open, loadDetail, a.rights.state]);
  const act = async (fn: () => Promise<unknown>, ok: string) => {
    try { await fn(); setMsg({ ok: true, text: ok }); reload(); if (open) await loadDetail(); } catch (e) { setMsg({ ok: false, text: e instanceof ApiError ? e.message : String(e) }); }
  };
  const tryUse = async (purpose: "preview" | "publication") => {
    try { await get(`/api/assets/${a.id}/rights-check?purpose=${purpose}${campaign ? `&campaign_id=${campaign}` : ""}`); setMsg({ ok: true, text: purpose === "preview" ? "Allowed: it may be mixed into a local preview." : "Allowed: it may stay in a version prepared for posting." }); }
    catch (e) { setMsg({ ok: false, text: e instanceof ApiError ? `Refused: ${e.message}` : String(e) }); }
  };
  return (
    <article className="card" style={{ display: "grid", gap: 8 }} aria-label={a.title}>
      <div className="row2" style={{ justifyContent: "space-between" }}><b>{a.title}</b><span>{a.archived && <span className="tag plain" style={{ marginRight: 6 }} title={a.archive_reason ?? ""}>Archived</span>}<span className={RIGHTS_TAG[a.rights.state]} title={a.rights.label}>{RIGHTS_TEXT[a.rights.state]}</span></span></div>
      {a.archived && a.archive_reason && <div className="muted" style={{ fontSize: 12.5 }}>Archived: {a.archive_reason}. The file, its hash and every version that used it are kept.</div>}
      <div className="muted num" style={{ fontSize: 12.5 }}>{a.type === "sfx" ? "Sound effect" : a.type} · {a.duration_s ? `${a.duration_s.toFixed(1)} s · ` : ""}{a.origin === "original" ? "made by this project" : a.creator ?? "creator unknown"}{a.mood ? ` · ${a.mood}` : ""}</div>
      {a.purposes.length > 0 && <div style={{ fontSize: 13 }}>{a.purposes.join(" · ")}</div>}
      {a.media_url && (a.type === "music" || a.type === "sfx") && <audio controls preload="none" src={a.media_url} style={{ width: "100%" }} aria-label={`Preview ${a.title}`} />}
      {a.media_url && a.type === "broll" && <video controls muted preload="metadata" src={a.media_url} style={{ width: "100%", maxHeight: 220, background: "#111", borderRadius: 4 }} aria-label={`Preview ${a.title}`} />}
      {a.rights.license_problems.length > 0 && <div className="muted" style={{ fontSize: 12.5 }}>Licence: {a.rights.license_problems.join("; ")}.</div>}
      {a.rights.state === "local_preview_only" && <div className="muted" style={{ fontSize: 12.5 }}>Not cleared for posting: {a.rights.publication_problems.join("; ")}.</div>}
      <div className="row2">
        <button className="btn sm" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? "Hide rights" : "Rights and licence"}</button>
        <button className="btn sm" onClick={() => tryUse("preview")}>Try in a preview</button>
        <button className="btn sm" onClick={() => tryUse("publication")}>Try for a post</button>
        {a.archived
          ? <button className="btn sm" onClick={() => act(() => post(`/api/assets/${a.id}/archive`, { archived: false }), "Restored: it is offered again.")}>Restore</button>
          : <button className="btn sm" onClick={() => act(() => post(`/api/assets/${a.id}/archive`, { archived: true, reason: "Archived by you from the library" }), "Archived: hidden from browsing and recommendations. Nothing was deleted.")}>Archive</button>}
      </div>
      <div className="row2">
        {deleting ? <>
          <span>Remove this item from the library? Your files and existing clips stay intact.</span>
          <button className="btn sm" onClick={() => setDeleting(false)}>Cancel</button>
          <button className="btn sm" onClick={async () => { try {
            await del("/api/assets/" + a.id); reload();
          } catch (e) { setDeleting(false); setMsg({ ok: false, text: e instanceof Error ? e.message : String(e) }); } }}>Delete from library</button>
        </> : <button className="btn sm" onClick={() => setDeleting(true)}>Delete</button>}
      </div>
      {msg && <div role="status" className={msg.ok ? "tag ok" : "tag flag"} style={{ whiteSpace: "normal", justifySelf: "start" }}>{msg.text}</div>}
      {open && d && (
        <div style={{ display: "grid", gap: 8, fontSize: 13 }}>
          <table className="table"><tbody>
            <tr><td>Licence</td><td>{d.license_name ?? <span className="muted">not recorded</span>}</td></tr>
            <tr><td>Evidence kept</td><td style={{ wordBreak: "break-word" }}>{d.license_evidence || <span className="muted">none</span>}</td></tr>
            <tr><td>Source</td><td style={{ wordBreak: "break-all" }}>{d.origin === "original" ? `Made here: ${d.creation_method ?? "method not recorded"}` : d.origin === "campaign_footage" ? `${d.creation_method ?? "campaign footage"}. ${(d as unknown as { source_ref?: string }).source_ref ?? ""}` : d.source_url ?? d.license_source ?? "not recorded"}</td></tr>
            <tr><td>Use with video</td><td>{d.sync_permission}</td></tr><tr><td>Editing and mixing</td><td>{d.modification_permission}</td></tr>
            <tr><td>Commercial use</td><td>{d.commercial_use}</td></tr><tr><td>Attribution needed</td><td>{d.attribution_required}</td></tr>
            <tr><td>Restrictions</td><td>{(d as unknown as { campaign_restrictions?: string }).campaign_restrictions || "none recorded"}</td></tr>
            <tr><td>Content ID risk</td><td>{d.content_id_info || "not recorded"}</td></tr>
            <tr><td>File</td><td className="num" style={{ wordBreak: "break-all", fontSize: 11.5 }}>sha256 {d.sha256}{d.last_verified_at ? ` · verified ${d.last_verified_at.slice(0, 16)}` : " · not verified yet"}</td></tr>
            <tr><td>Your confirmation</td><td>{d.owner_confirmed ? "You confirmed this record." : "Not confirmed by you."} Scope: {d.use_scope === "publication" ? "fit for posts" : "experiments only"}</td></tr>
          </tbody></table>
          {d.notes && <div className="muted" style={{ fontSize: 12.5 }}>{d.notes}</div>}
          <div className="row2">
            {a.type === "music" && d.origin === "meta_sound_collection" && d.has_lyrics !== "no" &&
              <button className="btn sm" onClick={() => act(() => fetch("/api/assets/" + a.id, {
                method: "PATCH", headers: { "Content-Type": "application/json", "X-ClipOps": "1" },
                body: JSON.stringify({ has_lyrics: "no" }),
              }).then(r => { if (!r.ok) throw new Error("Could not save."); }), "Marked as instrumental.")}>I confirm this is instrumental</button>}
            <button className="btn sm" onClick={() => act(() => post(`/api/assets/${a.id}/verify`).then((r) => { if (!(r as { hash_ok: boolean }).hash_ok) throw new Error("The file no longer matches its recorded hash."); }), "File matches its recorded hash.")}>Verify file</button>
            <button className="btn sm" onClick={() => act(() => fetch(`/api/assets/${a.id}`, { method: "PATCH", headers: { "Content-Type": "application/json", "X-ClipOps": "1" }, body: JSON.stringify({ owner_confirmed: !d.owner_confirmed }) }).then((r) => { if (!r.ok) throw new Error("Could not save."); }), d.owner_confirmed ? "Confirmation removed." : "Marked as confirmed by you.")}>{d.owner_confirmed ? "Remove my confirmation" : "I confirm this record"}</button>
            <button className="btn sm" onClick={() => act(() => fetch(`/api/assets/${a.id}`, { method: "PATCH", headers: { "Content-Type": "application/json", "X-ClipOps": "1" }, body: JSON.stringify({ use_scope: d.use_scope === "publication" ? "experiment" : "publication" }) }).then((r) => { if (!r.ok) throw new Error("Could not save."); }), "Scope changed.")}>{d.use_scope === "publication" ? "Limit to experiments" : "Mark fit for posts"}</button>
          </div>
          <div className="card" style={{ display: "grid", gap: 6 }}>
            <b style={{ fontSize: 13 }}>Campaign permission</b>
            <div className="muted" style={{ fontSize: 12.5 }}>What the campaign allows is separate from what the licence allows. Record where you saw it.</div>
            <div className="row2">
              <select className="field" style={{ width: "auto" }} aria-label="Campaign" value={cc} onChange={(e) => setCc(e.target.value)}><option value="">Choose a campaign</option>{campaigns.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</select>
              <select className="field" style={{ width: "auto" }} aria-label="Clearance" value={st} onChange={(e) => setSt(e.target.value)}><option value="cleared">Cleared</option><option value="not_cleared">Not cleared</option><option value="prohibited">Prohibited</option><option value="unknown">Unknown</option></select>
            </div>
            <input className="field" aria-label="Where the campaign says so" placeholder="Where does the campaign say so? (rule, message, brief line)" value={ev} onChange={(e) => setEv(e.target.value)} />
            <button className="btn sm" disabled={!cc} onClick={() => act(() => post(`/api/assets/${a.id}/clearance`, { campaign_id: cc, status: st, evidence: ev }), "Campaign permission recorded.")}>Record campaign permission</button>
            {(d.clearances ?? []).length > 0 && <ul className="list" style={{ fontSize: 12.5 }}>{d.clearances!.map((c, i) => <li key={i}>{campaigns.find((x) => x.id === c.campaign_id)?.name ?? c.campaign_id}: {c.status.replace("_", " ")} · {c.at.slice(0, 10)}{c.evidence ? ` · ${c.evidence}` : ""}</li>)}</ul>}
          </div>
        </div>
      )}
    </article>
  );
}

type Watch = { token: string; kind: "music" | "sfx" };
const WATCH_KEY = "clipops-meta-watch";
const META_CATALOG = "https://www.facebook.com/sound/collection/";

function SoundCollectionDownload({ kind, reload }: { kind: "music" | "sfx"; reload: () => void }) {
  const [watch, setWatch] = useState<Watch | null>(() => {
    try { return JSON.parse(sessionStorage.getItem(WATCH_KEY) ?? "null"); } catch { return null; }
  });
  const [msg, setMsg] = useState(""), [opening, setOpening] = useState(false);
  const setSession = (next: Watch | null) => {
    setWatch(next);
    if (next) sessionStorage.setItem(WATCH_KEY, JSON.stringify(next)); else sessionStorage.removeItem(WATCH_KEY);
  };
  useEffect(() => {
    if (!watch) return;
    let busy = false, gone = false;
    const check = async () => {
      if (busy || gone) return;
      busy = true;
      try {
        const r = await post<{active: boolean; added: {title: string; type: string}[]; problem: string}>(
          "/api/assets/meta-download-watch/poll?token=" + encodeURIComponent(watch.token)
        );
        if (gone) return;
        if (!r.active) {
          setSession(null);
          setMsg(r.problem || "Download listening ended. Open Sound Collection again to start another session.");
        } else if (r.added.length) {
          setMsg("Added to " + (watch.kind === "music" ? "Music" : "Sound effects") + ": " + r.added.map(a => a.title).join(", ") + ".");
          reload();
        } else if (r.problem) setMsg(r.problem);
      } catch {
        if (!gone) setMsg("Could not check Downloads. The app will try again while Assets is open.");
      } finally { busy = false; }
    };
    const timer = window.setInterval(() => { void check(); }, 3500);
    const onFocus = () => { if (!document.hidden) void check(); };
    document.addEventListener("visibilitychange", onFocus);
    void check();
    return () => { gone = true; window.clearInterval(timer); document.removeEventListener("visibilitychange", onFocus); };
  }, [watch, reload]);

  const start = async () => {
    const tab = window.open("about:blank", "_blank");
    if (!tab) { setMsg("Allow pop-ups for the local app to open Sound Collection."); return; }
    tab.opener = null;
    setOpening(true);
    try {
      const next = await post<Watch>("/api/assets/meta-download-watch/start?kind=" + kind);
      setSession(next); setMsg("");
      tab.location.replace(META_CATALOG);
    } catch (error) { tab.close(); setMsg(error instanceof Error ? error.message : String(error)); }
    finally { setOpening(false); }
  };

  return <div className="card" style={{ display: "grid", gap: 8 }}>
    <div className="row2">
      <button className="btn primary" disabled={opening} onClick={start}>Open Sound Collection ↗</button>
      {watch && <button className="btn sm" onClick={() => { setSession(null); setMsg("Stopped checking Downloads."); }}>Stop listening</button>}
    </div>
    <div className="muted" style={{ fontSize: 12.5 }}>
      {watch ? "Listening for new official " + (watch.kind === "music" ? "music" : "sound effect") + " downloads. Return here after clicking Download in Meta."
        : "Opens Meta in a new tab and listens in your default Downloads folder for 15 minutes. Start in Music for songs or Sound effects for effects. Files without a verified Meta download mark are not imported automatically."}
    </div>
    {msg && <span role="status">{msg}</span>}
  </div>;
}

function ImportMetaTrack({ reload }: { reload: () => void }) {
  const [file, setFile] = useState<File | null>(null);
  const [title, setTitle] = useState(""), [creator, setCreator] = useState(""), [track, setTrack] = useState("");
  const [optedIn, setOptedIn] = useState(false), [instrumental, setInstrumental] = useState(false);
  const [busy, setBusy] = useState(false), [msg, setMsg] = useState("");
  const id = track.trim().match(/^\d{5,24}$/)?.[0] ?? track.trim().match(/^https:\/\/lookaside\.facebook\.com\/sound\/download\/\?audio_resource_id=(\d{5,24})$/)?.[1];
  const submit = async () => {
    if (!file || !id || busy || !optedIn) return;
    if (file.size > 32 * 1024 * 1024) { setMsg("Choose an audio file smaller than 32 MiB."); return; }
    setBusy(true); setMsg("");
    try {
      const metadata = { filename: file.name, title: title.trim(), creator: creator.trim(), track_id: id, opted_in: optedIn, instrumental };
      const response = await fetch("/api/assets/import-meta-track", {
        method: "POST", credentials: "same-origin", body: file,
        headers: { "Content-Type": "application/octet-stream", "X-ClipOps": "1", "X-ClipOps-Track": encodeURIComponent(JSON.stringify(metadata)) },
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error?.message ?? "The track could not be imported.");
      setMsg(result.created ? "Track imported. Campaign clearance is still required before posting." : "This exact track is already in the library.");
      reload();
    } catch (err) { setMsg(err instanceof Error ? err.message : String(err)); }
    finally { setBusy(false); }
  };
  return <details className="card">
    <summary style={{ cursor: "pointer" }}>Import a Meta Sound Collection track</summary>
    <div style={{ display: "grid", gap: 8, marginTop: 10 }}>
      <p className="muted">Download the official file from <a href="https://www.facebook.com/sound/collection/" target="_blank" rel="noreferrer">Meta Sound Collection</a>, then choose it here. This imports the music, not just a reference. For Instagram and Facebook only; not TikTok or YouTube. This app does not fetch audio from links.</p>
      <label>Downloaded music file<input className="field" type="file" accept=".mp3,.wav,.m4a,.flac,.ogg,.mp4" onChange={(e) => setFile(e.target.files?.[0] ?? null)} /></label>
      <label>Track title<input className="field" maxLength={160} value={title} onChange={(e) => setTitle(e.target.value)} /></label>
      <label>Artist<input className="field" maxLength={160} value={creator} onChange={(e) => setCreator(e.target.value)} /></label>
      <label>Official download link or track ID<input className="field" maxLength={300} value={track} onChange={(e) => setTrack(e.target.value)} /></label>
      <label><input type="checkbox" checked={optedIn} onChange={(e) => setOptedIn(e.target.checked)} /> This is the official download and I accepted <a href="https://www.facebook.com/sound/collection/terms" target="_blank" rel="noreferrer">Meta’s terms</a>.</label>
      <label><input type="checkbox" checked={instrumental} onChange={(e) => setInstrumental(e.target.checked)} /> This is the instrumental recording (no lyrics).</label>
      <div className="row2"><button className="btn primary" disabled={!file || !id || !title.trim() || !creator.trim() || !optedIn || busy} onClick={submit}>{busy ? "Importing…" : "Import track"}</button>{msg && <span role="status">{msg}</span>}</div>
    </div>
  </details>;
}

function AddAsset({ reload }: { reload: () => void }) {
  const [f, setF] = useState<Record<string, string>>({ type: "music", commercial_use: "unknown", sync_permission: "unknown", modification_permission: "unknown", attribution_required: "unknown" });
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const set = (k: string, v: string) => setF({ ...f, [k]: v });
  const submit = async () => {
    try { const r = await post<{ created: boolean }>("/api/assets", { ...f, purposes: (f.purposes ?? "").split(",").map((x) => x.trim()).filter(Boolean) }); setMsg({ ok: true, text: r.created ? "Added to the library." : "That file is already in the library." }); reload(); }
    catch (e) { setMsg({ ok: false, text: e instanceof ApiError ? e.message : String(e) }); }
  };
  return (
    <details className="card"><summary style={{ cursor: "pointer" }}>Add a file you are licensed to use</summary>
      <div style={{ display: "grid", gap: 8, marginTop: 10 }}>
        <p className="muted" style={{ fontSize: 12.5 }}>Only files on this computer. Links to Instagram, TikTok or YouTube sounds cannot be added here; use Trend references for those. Anything you leave as unknown stays unknown and blocks use in a render.</p>
        <div className="row2"><select className="field" style={{ width: "auto" }} aria-label="Asset type" value={f.type} onChange={(e) => set("type", e.target.value)}><option value="music">Music</option><option value="sfx">Sound effect</option><option value="photo">Photo</option><option value="graphic">Graphic</option><option value="broll">B-roll</option></select>
          <input className="field" style={{ flex: 1 }} aria-label="Title" placeholder="Title" value={f.title ?? ""} onChange={(e) => set("title", e.target.value)} /></div>
        <input className="field" aria-label="File path" placeholder="Full path to the file on this computer" value={f.path ?? ""} onChange={(e) => set("path", e.target.value)} />
        <div className="row2"><input className="field" style={{ flex: 1 }} aria-label="Creator" placeholder="Creator" value={f.creator ?? ""} onChange={(e) => set("creator", e.target.value)} /><input className="field" style={{ flex: 1 }} aria-label="Licence name" placeholder="Licence (for example CC0 1.0)" value={f.license_name ?? ""} onChange={(e) => set("license_name", e.target.value)} /></div>
        <input className="field" aria-label="Source link" placeholder="Where you got it (link to the licence page)" value={f.source_url ?? ""} onChange={(e) => set("source_url", e.target.value)} />
        <textarea className="field" aria-label="Licence evidence" rows={2} placeholder="Paste the licence statement you relied on" value={f.license_evidence ?? ""} onChange={(e) => set("license_evidence", e.target.value)} />
        <div className="row2">{(["sync_permission", "modification_permission", "commercial_use", "attribution_required"] as const).map((k) => (
          <label key={k} className="row2 muted" style={{ fontSize: 12.5 }}>{{ sync_permission: "Use with video", modification_permission: "Editing", commercial_use: "Commercial", attribution_required: "Attribution needed" }[k]}
            <select className="field" style={{ width: "auto" }} value={f[k]} onChange={(e) => set(k, e.target.value)}>{YN.map((x) => <option key={x}>{x}</option>)}</select></label>))}</div>
        <div className="row2"><input className="field" style={{ flex: 1 }} aria-label="Mood" placeholder="Mood" value={f.mood ?? ""} onChange={(e) => set("mood", e.target.value)} /><input className="field" style={{ flex: 2 }} aria-label="Purposes" placeholder="Good for (comma separated)" value={f.purposes ?? ""} onChange={(e) => set("purposes", e.target.value)} /></div>
        <div className="row2"><button className="btn primary" onClick={submit}>Add asset</button>{msg && <span role="status" className={msg.ok ? "tag ok" : "tag flag"} style={{ whiteSpace: "normal" }}>{msg.text}</span>}</div>
      </div></details>
  );
}

function TrendPanel({ campaigns, lib }: { campaigns: Camp[]; lib: Lib | null }) {
  const [rows, setRows] = useState<Trend[]>([]), [kinds, setKinds] = useState<Record<string, string>>({}), [q, setQ] = useState(""), [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [f, setF] = useState<Record<string, string>>({ evidence_kind: "owner_observed", platform: "Instagram" });
  const set = (k: string, v: string) => setF({ ...f, [k]: v });
  const load = useCallback(() => { get<{ trends: Trend[]; evidence_kinds: Record<string, string> }>(`/api/trends${q.trim() ? `?q=${encodeURIComponent(q.trim())}` : ""}`).then((r) => { setRows(r.trends); setKinds(r.evidence_kinds); }); }, [q]);
  useEffect(load, [load]);
  const save = async () => {
    try { await post("/api/trends", { ...f, campaign_ids: f.campaign ? [f.campaign] : [] }); setMsg({ ok: true, text: "Saved as a reference. No audio was downloaded." }); setF({ evidence_kind: "owner_observed", platform: "Instagram" }); load(); }
    catch (e) { setMsg({ ok: false, text: e instanceof ApiError ? e.message : String(e) }); }
  };
  return (
    <div style={{ display: "grid", gap: 14 }}>
      <div className="card" style={{ display: "grid", gap: 8 }}>
        <b>Note a trending sound</b>
        <p className="muted" style={{ fontSize: 12.5 }}>This is a note to yourself. The app does not fetch, download or play platform sounds, and a reference can never be mixed into a video. You add the sound in the platform app when you post.</p>
        <div className="row2"><input className="field" style={{ flex: 2 }} aria-label="Track title" placeholder="Track title" value={f.title ?? ""} onChange={(e) => set("title", e.target.value)} /><input className="field" style={{ flex: 1 }} aria-label="Artist" placeholder="Artist" value={f.artist ?? ""} onChange={(e) => set("artist", e.target.value)} /></div>
        <input className="field" aria-label="Link" placeholder="Link to the sound or reel where you saw it (optional)" value={f.url ?? ""} onChange={(e) => set("url", e.target.value)} />
        <div className="row2"><label className="row2 muted" style={{ fontSize: 12.5 }}>Date spotted<input className="field" type="date" style={{ width: "auto" }} value={f.date_spotted ?? ""} onChange={(e) => set("date_spotted", e.target.value)} /></label>
          <input className="field" style={{ flex: 1 }} aria-label="Mood" placeholder="Mood" value={f.mood ?? ""} onChange={(e) => set("mood", e.target.value)} />
          <select className="field" style={{ width: "auto" }} aria-label="How you know it is trending" value={f.evidence_kind} onChange={(e) => set("evidence_kind", e.target.value)}>{Object.entries(kinds).map(([k, v]) => <option key={k} value={k}>{v}</option>)}{Object.keys(kinds).length === 0 && <option value="owner_observed">Owner-observed recommendation</option>}</select></div>
        <input className="field" aria-label="Suggested use" placeholder="Where it could fit (for example opening reveal, upbeat clips)" value={f.suggested_use ?? ""} onChange={(e) => set("suggested_use", e.target.value)} />
        <input className="field" aria-label="Evidence" placeholder="What you saw (where, when). Required for “Verified current”" value={f.evidence_note ?? ""} onChange={(e) => set("evidence_note", e.target.value)} />
        <div className="row2"><select className="field" style={{ width: "auto" }} aria-label="Campaign" value={f.campaign ?? ""} onChange={(e) => set("campaign", e.target.value)}><option value="">Any campaign</option>{campaigns.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</select>
          <button className="btn primary" disabled={!(f.title ?? "").trim()} onClick={save}>Save reference</button>{msg && <span role="status" className={msg.ok ? "tag ok" : "tag flag"} style={{ whiteSpace: "normal" }}>{msg.text}</span>}</div>
      </div>
      <label className="row2"><Search size={14} aria-hidden /><span className="sr">Search trend references</span><input className="field" style={{ width: 280 }} value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search title, artist, mood or note" /></label>
      {rows.length === 0 ? <div className="card"><p>No trend references yet.</p></div> : (
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(300px, 1fr))", gap: 14 }}>{rows.map((t) => <TrendCard key={t.id} t={t} lib={lib} campaigns={campaigns} />)}</div>)}
    </div>
  );
}

function TrendCard({ t, lib, campaigns }: { t: Trend; lib: Lib | null; campaigns: Camp[] }) {
  const [ver, setVer] = useState(""), [tr, setTr] = useState("suggested_manual"), [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const attach = async () => {
    try { await post(`/api/versions/${ver}/audio-references`, { trend_id: t.id, treatment: tr }); setMsg({ ok: true, text: "Attached. It appears as instructions on that clip's package; nothing is added to the video." }); }
    catch (e) { setMsg({ ok: false, text: e instanceof ApiError ? e.message : String(e) }); }
  };
  const items = (lib?.items ?? []).flatMap((it) => it.versions.map((v) => ({ id: v.id, label: `${it.code} v${v.number}` })));
  return (
    <article className="card" style={{ display: "grid", gap: 6 }} aria-label={t.title}>
      <div className="row2" style={{ justifyContent: "space-between" }}><b>{t.title}</b><span className="tag plain">Reference only</span></div>
      <div className="muted" style={{ fontSize: 12.5 }}>{t.artist ?? "artist not noted"} · {t.platform}{t.date_spotted ? ` · spotted ${t.date_spotted}` : ""}{t.mood ? ` · ${t.mood}` : ""}</div>
      <div><span className={t.evidence_kind === "verified_current" ? "tag ok" : "tag plain"}>{t.evidence_label}</span></div>
      {t.suggested_use && <div style={{ fontSize: 13 }}>{t.suggested_use}</div>}
      {t.evidence_note && <div className="muted" style={{ fontSize: 12.5 }}>{t.evidence_note}</div>}
      {t.url && <div className="muted" style={{ fontSize: 12, wordBreak: "break-all" }}>{t.url}</div>}
      {t.campaign_ids.length > 0 && <div className="muted" style={{ fontSize: 12.5 }}>For: {t.campaign_ids.map((c) => campaigns.find((x) => x.id === c)?.name ?? c).join(", ")}</div>}
      <div className="muted" style={{ fontSize: 12 }}>{t.note}</div>
      <div className="row2">
        <select className="field" style={{ width: "auto", maxWidth: 150 }} aria-label={`Clip version for ${t.title}`} value={ver} onChange={(e) => setVer(e.target.value)}><option value="">Attach to a clip…</option>{items.map((i) => <option key={i.id} value={i.id}>{i.label}</option>)}</select>
        <select className="field" style={{ width: "auto" }} aria-label="Treatment" value={tr} onChange={(e) => setTr(e.target.value)}><option value="suggested_manual">Suggest I add it in the app</option><option value="reference_only">Style reference only</option></select>
        <button className="btn sm" disabled={!ver} onClick={attach}>Attach</button>
      </div>
      {msg && <div role="status" className={msg.ok ? "tag ok" : "tag flag"} style={{ whiteSpace: "normal", justifySelf: "start" }}>{msg.text}</div>}
    </article>
  );
}

export function AssetsPage() {
  const [tab, setTab] = useState<"music" | "sfx" | "visual" | "trends">("music"), [rows, setRows] = useState<AssetRow[]>([]), [campaigns, setCampaigns] = useState<Camp[]>([]), [campaign, setCampaign] = useState("");
  const [q, setQ] = useState(""), [rights, setRights] = useState(""), [arch, setArch] = useState<"hide" | "include" | "only">("hide"), [archivedCount, setArchivedCount] = useState(0), [lib, setLib] = useState<Lib | null>(null), [msg, setMsg] = useState("");
  const load = useCallback(() => {
    const p = new URLSearchParams(); if (q.trim()) p.set("q", q.trim()); if (rights) p.set("rights", rights); if (campaign) p.set("campaign_id", campaign); p.set("archived", arch);
    get<{ assets: AssetRow[]; archived_count?: number }>(`/api/assets?${p}`).then((r) => { setRows(r.assets); setArchivedCount(r.archived_count ?? 0); }).catch(() => setRows([]));
  }, [q, rights, campaign, arch]);
  useEffect(load, [load]);
  useEffect(() => { get<{ campaigns: Camp[] }>("/api/campaigns").then((r) => setCampaigns(r.campaigns ?? [])).catch(() => undefined); get<Lib>("/api/library").then(setLib).catch(() => undefined); }, []);
  const shown = rows.filter((r) => (tab === "music" ? r.type === "music" : tab === "sfx" ? r.type === "sfx" : !["music", "sfx"].includes(r.type)));
  const count = (t: string) => rows.filter((r) => (t === "music" ? r.type === "music" : t === "sfx" ? r.type === "sfx" : !["music", "sfx"].includes(r.type))).length;
  return (
    <div className="page">
      <div><h1>Assets</h1><p className="ink2" style={{ marginTop: 6 }}>Music, sound effects and visuals the editor may use, each with its licence and what each campaign allows. Anything with an unknown licence is kept out of renders. Everything here is $0 and local.</p></div>
      <div className="row2">
        <div className="seg" role="group" aria-label="Asset kind">
          {([["music", "Music"], ["sfx", "Sound effects"], ["visual", "Visuals"], ["trends", "Trend references"]] as const).map(([id, l]) => <button key={id} aria-pressed={tab === id} onClick={() => setTab(id)}>{l}{id !== "trends" ? ` ${count(id)}` : ""}</button>)}
        </div>
        <label className="row2 muted" style={{ fontSize: 12.5, marginLeft: "auto" }}>Judge rights for<select className="field" style={{ width: "auto" }} aria-label="Judge rights for campaign" value={campaign} onChange={(e) => setCampaign(e.target.value)}><option value="">No campaign (licence only)</option>{campaigns.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</select></label>
      </div>
      {tab === "trends" ? <TrendPanel campaigns={campaigns} lib={lib} /> : (
        <>
          <div className="row2">
            <label className="row2"><Search size={14} aria-hidden /><span className="sr">Search assets</span><input className="field" style={{ width: 260 }} value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search title, mood or purpose" /></label>
            <select className="field" style={{ width: "auto" }} aria-label="Filter by rights" value={rights} onChange={(e) => setRights(e.target.value)}><option value="">Any rights state</option><option value="publication_ok">Cleared for this campaign</option><option value="local_preview_only">Local preview only</option><option value="blocked">Cannot be used</option></select>
            <select className="field" style={{ width: "auto" }} aria-label="Archived items" value={arch} onChange={(e) => setArch(e.target.value as "hide" | "include" | "only")}><option value="hide">Hide archived</option><option value="include">Show archived too</option><option value="only">Only archived</option></select>
            {archivedCount > 0 && arch === "hide" && <span className="muted" style={{ fontSize: 12.5 }}>{archivedCount} archived item{archivedCount === 1 ? "" : "s"} hidden</span>}
            <button className="btn" onClick={() => post<{ added: number; skipped: number; problems: string[] }>("/api/assets/seed").then((r) => { setMsg(`Imported ${r.added} project file${r.added === 1 ? "" : "s"}${r.skipped ? `; ${r.skipped} already there` : ""}${r.problems.length ? `; ${r.problems.length} problem${r.problems.length === 1 ? "" : "s"}: ${r.problems[0]}` : ""}.`); load(); })}>Import project audio and footage</button>
            {msg && <span role="status" className="muted" style={{ fontSize: 12.5 }}>{msg}</span>}
          </div>
          {(tab === "music" || tab === "sfx") && <SoundCollectionDownload kind={tab} reload={load} />}
          {tab === "music" && <ImportMetaTrack reload={load} />}
          <AddAsset reload={load} />
          {shown.length === 0 ? <div className="card"><p>{rows.length === 0 && archivedCount > 0 && arch === "hide" ? `Everything here is archived (${archivedCount}). Import the project's current audio, or choose “Show archived too”.` : rows.length === 0 ? "The library is empty. Import the project's own audio and authorised footage, or add a file you are licensed to use." : "Nothing matches these filters."}</p></div> : (
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(300px, 1fr))", gap: 14 }}>{shown.map((a) => <AssetCard key={a.id} a={a} campaign={campaign} campaigns={campaigns} reload={load} />)}</div>)}
        </>
      )}
    </div>
  );
}
