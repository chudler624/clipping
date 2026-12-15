import { useCallback, useEffect, useState } from "react";
import { Loader2, Wand2 } from "lucide-react";
import { ApiError, get, post, put } from "../api";
import type { ReviseResult, RevisionRow, StoryEdit, StoryOp, StoryPlan, StoryPlans, StoryPref, StoryPrefs } from "../types";

export type Staged = { id: number; label: string; op?: StoryOp; text?: string };
const MOODS = ["emotional", "reflective", "upbeat", "calm", "tense", "serious"];
const ZOOMS = ["emphasis_push_in", "gradual_push_in"];
const SCOPE_LABEL: Record<string, string> = { global: "Everywhere", editorial_preset: "One editorial preset", content_category: "One kind of clip", campaign: "One campaign" };
const err = (e: unknown) => (e instanceof ApiError ? e.message : String(e));

/** Small buttons under one edit: each STAGES a change (nothing happens to the plan until "Create revised plan"). */
export function EditControls({ e, stage }: { e: StoryEdit; stage: (label: string, op: StoryOp) => void }) {
  const zoom = ZOOMS.includes(e.technique_id);
  const b = (label: string, op: StoryOp, aria?: string) => <button key={label} className="btn sm" onClick={() => stage(`${label} (${e.edit_id})`, op)} aria-label={aria ?? `${label}: ${e.edit_id}`}>{label}</button>;
  return (
    <div className="row2" style={{ flexWrap: "wrap" }} role="group" aria-label={`Change ${e.edit_id}`}>
      {b("Remove", { op: "remove_edit", edit_id: e.edit_id })}
      {b("0.5 s earlier", { op: "move_edit", edit_id: e.edit_id, shift_s: -0.5 })}
      {b("0.5 s later", { op: "move_edit", edit_id: e.edit_id, shift_s: 0.5 })}
      {b("Shorter", { op: "set_edit_duration", edit_id: e.edit_id, delta_s: -0.5 })}
      {b("Longer", { op: "set_edit_duration", edit_id: e.edit_id, delta_s: 0.5 })}
      {zoom && b("Subtler", { op: "framing_intensity", edit_id: e.edit_id, factor: 0.6 })}
      {zoom && b("Stronger", { op: "framing_intensity", edit_id: e.edit_id, factor: 1.4 })}
    </div>
  );
}

export function AudioControls({ plan, stage }: { plan: StoryPlan; stage: (label: string, op: StoryOp) => void }) {
  const [mood, setMood] = useState("emotional");
  const m = plan.audio.music;
  return (
    <div className="row2" style={{ flexWrap: "wrap" }} role="group" aria-label="Change the audio">
      {m && <>
        <button className="btn sm" onClick={() => stage("Music quieter", { op: "music_level", delta_db: -3 })}>Music quieter</button>
        <button className="btn sm" onClick={() => stage("Music louder", { op: "music_level", delta_db: 3 })}>Music louder</button>
        <button className="btn sm" onClick={() => stage("Remove the music", { op: "remove_music" })}>Remove music</button>
      </>}
      <label className="row2" style={{ gap: 4 }}><span className="muted" style={{ fontSize: 12.5 }}>{m ? "Replace with" : "Add"}</span>
        <select value={mood} onChange={(x) => setMood(x.target.value)} aria-label="Music mood">{MOODS.map((x) => <option key={x}>{x}</option>)}</select>
        <button className="btn sm" onClick={() => stage(`${m ? "Replace" : "Add"} music: ${mood}`, { op: "replace_music", mood })}>{m ? "Replace music" : "Add music"}</button></label>
      {plan.audio.sfx.map((s) => <button key={s.edit_id + s.title} className="btn sm" onClick={() => stage(`Remove ${s.title}`, { op: "remove_sfx", match: s.title.toLowerCase() })}>Remove “{s.title}”</button>)}
      {plan.audio.sfx.length > 0 && <button className="btn sm" onClick={() => stage("Sound effects quieter", { op: "sfx_level", delta_db: -4 })}>Effects quieter</button>}
    </div>
  );
}

function ReportRow({ r }: { r: RevisionRow }) {
  return <li style={{ fontSize: 13 }}><span className={r.status === "applied" ? "tag ok" : "tag flag"}>{r.status === "applied" ? "will apply" : "refused"}</span> {r.reason}</li>;
}

export function ChangePanel({ plan, staged, clear, remove, addText, onCreated }: { plan: StoryPlan; staged: Staged[]; clear: () => void; remove: (id: number) => void; addText: (t: string) => void; onCreated: (id: string) => void }) {
  const [text, setText] = useState(""), [busy, setBusy] = useState(false), [msg, setMsg] = useState<string | null>(null), [res, setRes] = useState<ReviseResult | null>(null);
  const send = async (preview: boolean) => {
    setBusy(true); setMsg(null);
    try {
      const pending = text.trim() ? [...staged, { id: -1, label: text.trim(), text: text.trim() }] : staged;
      const r = await post<ReviseResult>(`/api/story-plans/${plan.plan_id}/revise`, {
        instruction: pending.filter((s) => s.text).map((s) => s.text).join(". "), operations: pending.filter((s) => s.op).map((s) => s.op), preview });
      setRes(r);
      if (!preview && r.plan_id) { clear(); setText(""); onCreated(r.plan_id); }
    } catch (e) { setMsg(err(e)); } finally { setBusy(false); }
  };
  const n = staged.length + (text.trim() ? 1 : 0);
  return (
    <div className="card" style={{ display: "grid", gap: 8 }} aria-label="Change this plan">
      <h4 style={{ fontSize: 12.5, color: "var(--ink2)" }}>Change this plan</h4>
      <p className="muted" style={{ fontSize: 12.5 }}>Use the buttons under an edit or the audio line, or ask in your own words. Changes are checked against the same rules as the planner's own edits, then saved as a <b>new plan</b>. Nothing is rendered or approved until you render it.</p>
      <div className="row2" style={{ flexWrap: "wrap" }}><input style={{ flex: "1 1 220px", minWidth: 0 }} value={text} onChange={(e) => setText(e.target.value)} placeholder="e.g. Move that graphic two seconds earlier" aria-label="Ask for a change in your own words"
        onKeyDown={(e) => { if (e.key === "Enter" && text.trim()) { addText(text.trim()); setText(""); } }} />
        <button className="btn sm" disabled={!text.trim()} onClick={() => { addText(text.trim()); setText(""); }}>Add to changes</button></div>
      <div className="row2" style={{ flexWrap: "wrap" }}>
        <button className="btn sm" onClick={() => addText("Leave the ending clean")}>Leave the ending clean</button>
        <button className="btn sm" onClick={() => addText("Make the music quieter")}>Make the music quieter</button>
        <button className="btn sm" onClick={() => addText("Use a more subtle punch-in")}>More subtle punch-in</button>
      </div>
      {staged.length > 0 ? (
        <ul className="list" aria-label="Changes to apply">{staged.map((s) => <li key={s.id} className="row2" style={{ justifyContent: "space-between", fontSize: 13 }}><span>{s.label}</span><button className="btn sm" onClick={() => remove(s.id)} aria-label={`Drop ${s.label}`}>Drop</button></li>)}</ul>
      ) : <p className="muted" style={{ fontSize: 12.5 }}>No changes chosen yet.</p>}
      <div className="row2" style={{ flexWrap: "wrap" }}>
        <button className="btn" disabled={busy || n === 0} onClick={() => send(true)}>Preview the change</button>
        <button className="btn primary" disabled={busy || n === 0} onClick={() => send(false)}>{busy ? <Loader2 size={14} className="spin" aria-hidden /> : <Wand2 size={14} aria-hidden />}Create revised plan</button>
        {staged.length > 0 && <button className="btn sm" onClick={clear}>Clear</button>}
      </div>
      {msg && <div className="callout block" role="alert">{msg}</div>}
      {res && (
        <div aria-live="polite" style={{ display: "grid", gap: 6 }}>
          <b>{res.preview ? (res.applied ? "Preview: this is what would change. Nothing has been saved." : "Preview: nothing would change.") : res.state === "planned, not rendered" ? "Saved as a new plan: planned, not rendered" : res.state}</b>
          <ul className="list">{res.report.map((r, i) => <ReportRow key={i} r={r} />)}</ul>
          {res.interpretation.questions.map((q, i) => <div key={i} className="callout info"><b>“{q.clause}”</b> {q.question}</div>)}
          {res.interpretation.unmapped.map((q, i) => <div key={i} className="callout"><b>Not understood: “{q.clause}”</b> {q.why}</div>)}
          {res.interpretation.routed.map((q, i) => <div key={i} className="callout info"><b>“{q.clause}”</b> {q.kind === "headline_options" ? "Headlines are written on the Headline tab (three options, never applied automatically)." : q.kind === "clean_revision" ? q.note : "Ask for another plan with “Plan again”."}</div>)}
          {!res.validation.ok && <div className="callout block">{res.validation.problems.join("; ")}</div>}
          <p className="muted" style={{ fontSize: 12 }}>{res.plan_id ? "The new plan is selected below. Render it to see and hear the change; until then it has not been applied to any video." : "Nothing was stored."}</p>
          {res.proposed_preferences.length > 0 && <div className="callout info"><b>A pattern in your changes:</b> {res.proposed_preferences.map((p) => p.text).join("; ")}. See “Your preferences” below. Nothing changes until you confirm it.</div>}
        </div>
      )}
    </div>
  );
}

export function PreferencesCard({ clipId, campaignId, data, reload }: { clipId: string; campaignId: string; data: StoryPlans; reload: () => void }) {
  const [prefs, setPrefs] = useState<StoryPrefs | null>(null), [m, setM] = useState<string | null>(null), [cat, setCat] = useState(data.category ?? "");
  const [scope, setScope] = useState<Record<string, { scope: string; key: string }>>({});
  const load = useCallback(async () => { try { setPrefs(await get<StoryPrefs>("/api/story-preferences")); } catch (e) { setM(err(e)); } }, []);
  useEffect(() => { void load(); }, [load, data.plans.length]);
  useEffect(() => { setCat(data.category ?? ""); }, [data.category]);
  const sc = (p: StoryPref) => scope[p.id] ?? { scope: "campaign", key: campaignId };
  const act = async (fn: () => Promise<unknown>) => { setM(null); try { await fn(); await load(); reload(); } catch (e) { setM(err(e)); } };
  const confirm = (p: StoryPref) => act(() => { const s = sc(p); const key = s.scope === "global" ? "" : s.scope === "content_category" ? (s.key || cat) : s.key; return post(`/api/story-preferences/${p.id}/confirm`, { scope: s.scope, scope_key: key }); });
  const proposed = (prefs?.preferences ?? []).filter((p) => p.status === "proposed"), confirmed = (prefs?.preferences ?? []).filter((p) => p.status === "confirmed");
  const where = (p: StoryPref) => p.scope === "global" ? "everywhere" : `${SCOPE_LABEL[p.scope].toLowerCase()}: ${p.scope === "campaign" && p.scope_key === campaignId ? "this campaign" : p.scope_key}`;
  return (
    <div className="card" style={{ display: "grid", gap: 8 }} aria-label="Your preferences">
      <h4 style={{ fontSize: 12.5, color: "var(--ink2)" }}>Your preferences</h4>
      <p className="muted" style={{ fontSize: 12.5 }}>A change you make once stays a one-off. If you make the same kind of change on different clips, it is offered here; it only counts once you confirm it and say where it applies. Confirmed preferences set the starting point of new plans. They never alter a plan, version or approval that already exists.</p>
      {proposed.map((p) => (
        <div key={p.id} className="callout info" style={{ display: "grid", gap: 6 }}>
          <div><b>Offered: {p.text}.</b> <span className="muted">{p.basis}</span></div>
          <div className="row2" style={{ flexWrap: "wrap" }}>
            <label className="row2" style={{ gap: 4 }}>Apply to <select value={sc(p).scope} aria-label={`Scope for ${p.text}`} onChange={(e) => setScope({ ...scope, [p.id]: { scope: e.target.value, key: e.target.value === "campaign" ? campaignId : "" } })}>{(prefs?.scopes ?? []).map((s) => <option key={s} value={s}>{SCOPE_LABEL[s]}</option>)}</select></label>
            {(sc(p).scope === "content_category" || sc(p).scope === "editorial_preset") && <input value={sc(p).key} placeholder={sc(p).scope === "content_category" ? cat || "kind of clip, e.g. advice" : "preset id"} aria-label="Which one" onChange={(e) => setScope({ ...scope, [p.id]: { ...sc(p), key: e.target.value } })} />}
            <button className="btn primary sm" onClick={() => confirm(p)}>Confirm preference</button>
            <button className="btn sm" onClick={() => act(() => post(`/api/story-preferences/${p.id}/decline`))}>Not a preference</button>
          </div>
        </div>
      ))}
      {confirmed.length > 0 ? <ul className="list" aria-label="Confirmed preferences">{confirmed.map((p) => <li key={p.id} className="row2" style={{ justifyContent: "space-between", fontSize: 13 }}><span><b>{p.text}</b> · {where(p)}</span><button className="btn sm" onClick={() => act(() => post(`/api/story-preferences/${p.id}/retire`))}>Turn off</button></li>)}</ul>
        : proposed.length === 0 && <p className="muted" style={{ fontSize: 12.5 }}>No preferences yet. New plans start from the planner's defaults.</p>}
      <div className="row2" style={{ flexWrap: "wrap" }}>
        <label className="row2" style={{ gap: 4 }}><span className="muted" style={{ fontSize: 12.5 }}>This clip is</span>
          <input value={cat} onChange={(e) => setCat(e.target.value)} placeholder="a kind, e.g. advice" aria-label="Kind of clip" style={{ width: 150 }} /></label>
        <button className="btn sm" disabled={!cat.trim()} onClick={() => act(() => put(`/api/clips/${clipId}/category`, { category: cat }))}>Save kind</button>
        <span className="muted" style={{ fontSize: 12 }}>Used only to scope preferences. Preferences in use for this clip: {Object.keys(data.preferences.kinds).length || "none"} ({data.preferences.version}).</span>
      </div>
      {m && <div className="callout block" role="alert">{m}</div>}
    </div>
  );
}
