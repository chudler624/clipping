import { useCallback, useEffect, useRef, useState } from "react";
import { Film, Loader2, Sparkles } from "lucide-react";
import { ApiError, get, post } from "../api";
import type { ClipDetail, StoryEdit, StoryOp, StoryPlan, StoryPlans, StoryRender, Technique, Version } from "../types";
import { tc } from "../util";
import { AudioControls, ChangePanel, EditControls, PreferencesCard, type Staged } from "./StoryControls";
import { BackgroundMusic } from "./BackgroundMusic";

const TECH_FALLBACK: Record<string, string> = { emphasis_push_in: "Emphasis push-in", gradual_push_in: "Gradual push-in", stat_chip: "Figure chip", fact_card_cutaway: "Fact card cutaway", location_card: "Location card", source_cutaway: "Source-footage cutaway", wide_view: "Wider view of the same moment" };
const RIGHTS: Record<string, { label: string; cls: string }> = {
  publication_ok: { label: "Cleared for this campaign", cls: "tag ok" },
  local_preview_only: { label: "Preview only: not cleared for a campaign post", cls: "tag flag" },
  blocked: { label: "Blocked", cls: "tag fail" },
};
const ACTIVE = ["queued", "running"];

export function versionLabel(v: Version): string {
  if (v.story) return v.story.variant === "visuals_audio" ? "Story Edit: pictures and audio" : v.story.variant === "audio" ? "Story Edit: audio only" : "Story Edit: pictures only";
  return v.kind === "import" ? "Clean production render" : "Revision";
}

function paramText(p: Record<string, unknown>): string {
  return ["figure", "label", "heading", "body"].map((k) => p[k]).filter(Boolean).map(String).join(" · ");
}
const shotText = (p: Record<string, unknown>): string | null => (p.shot_id ? `Shows: ${String(p.shot_title ?? "a shot from the episode")}${p.subject ? ` (${String(p.subject)})` : ""}` : null);

function EditRow({ e, names, onSeek, stage }: { e: StoryEdit; names: Record<string, string>; onSeek: (t: number) => void; stage: (label: string, op: StoryOp) => void }) {
  return (
    <li className="card" style={{ padding: "10px 12px", display: "grid", gap: 6 }}>
      <div className="row2" style={{ justifyContent: "space-between", alignItems: "flex-start" }}>
        <b>{names[e.technique_id] ?? e.technique_id}</b>
        <button className="btn sm" onClick={() => onSeek(e.start_s)} aria-label={`Go to ${tc(e.start_s, true)}`}><span className="num">{tc(e.start_s, true)}–{tc(e.end_s, true)}</span></button>
      </div>
      {paramText(e.params) && <div className="num" style={{ fontSize: 13 }}>On screen: {paramText(e.params)}</div>}
      {shotText(e.params) && <div style={{ fontSize: 13 }}>{shotText(e.params)}. The speaker's voice carries on; the picture returns to them.<div className="muted" style={{ fontSize: 12 }}>{String(e.params.disclosure ?? "")}</div></div>}
      <p style={{ fontSize: 13 }}>{e.rationale}</p>
      <blockquote className="muted" style={{ fontSize: 12.5, margin: 0, paddingLeft: 8, borderLeft: "2px solid var(--line)" }}>“{e.evidence.quote}”</blockquote>
      <div className="row2" style={{ flexWrap: "wrap" }}>
        <span className="tag plain">{e.beat}</span><span className="tag plain">confidence {e.confidence}</span>
        <span className="tag plain" title={e.evidence.timing}>timing from the captions</span>
        <span className={e.verification.status === "verified" ? "tag ok" : "tag plain"}>{e.verification.status === "verified" ? "checked on the rendered file" : "not yet rendered"}</span>
      </div>
      {((e as StoryEdit & { owner_changes?: string[] }).owner_changes ?? []).map((c, i) => <div key={i} className="muted" style={{ fontSize: 12 }}>Your change: {c}</div>)}
      <EditControls e={e} stage={stage} />
    </li>
  );
}

export function StoryTab({ detail, view, refresh, seek, openVersion, compare }: { detail: ClipDetail; view: Version; refresh: () => void; seek: (t: number, versionId: string) => void; openVersion: (id: string) => void; compare: (viewId: string, otherId: string) => void }) {
  const [data, setData] = useState<StoryPlans | null>(null), [err, setErr] = useState<string | null>(null), [busy, setBusy] = useState(false);
  const [names, setNames] = useState<Record<string, string>>(TECH_FALLBACK);
  const wasActive = useRef(false);
  const [selected, setSelected] = useState<string | null>(null), [staged, setStaged] = useState<Staged[]>([]);
  const seq = useRef(1);
  const stage = (label: string, op: StoryOp) => setStaged((s) => [...s, { id: seq.current++, label, op }]);
  const addText = (t: string) => setStaged((s) => [...s, { id: seq.current++, label: `“${t}”`, text: t }]);
  const clipId = detail.clip.id;
  const load = useCallback(async () => { try { setData(await get<StoryPlans>(`/api/clips/${clipId}/story-plans`)); } catch (e) { setErr(e instanceof ApiError ? e.message : String(e)); } }, [clipId]);
  useEffect(() => { void load(); }, [load]);
  useEffect(() => { get<{ techniques: Technique[] }>("/api/story/catalog").then((c) => setNames(Object.fromEntries(c.techniques.map((t) => [t.id, t.name])))).catch(() => undefined); }, []);
  const active = !!data && (!!data.job || data.renders.some((r) => ACTIVE.includes(r.status)));
  useEffect(() => {
    if (!active) { if (wasActive.current) { wasActive.current = false; refresh(); } return; }
    wasActive.current = true;
    const id = window.setInterval(() => void load(), 2500);
    return () => window.clearInterval(id);
  }, [active, load, refresh]);

  const isStory = !!view.story;
  const plans = (data?.plans ?? []).filter((p) => p.target_version_id === view.id);
  const defaultPlan: StoryPlan | undefined = isStory ? (data?.plans ?? []).find((p) => p.plan_id === view.story!.plan_id) : plans[0];   // on a Story Edit version, show the plan it was made from
  const plan: StoryPlan | undefined = (selected && (data?.plans ?? []).find((p) => p.plan_id === selected)) || defaultPlan;
  const planFamily = plan ? (data?.plans ?? []).filter((p) => p.target_version_id === plan.target_version_id) : [];
  const planRenders = (p: StoryPlan): StoryRender[] => (data?.renders ?? []).filter((r) => r.plan_id === p.plan_id);
  const broll = async () => { setBusy(true); setErr(null); try { await post(`/api/versions/${view.id}/broll-plan`); await load(); } catch (e) { setErr(e instanceof ApiError ? e.message : String(e)); } finally { setBusy(false); } };
  const propose = async () => { setBusy(true); setErr(null); try { await post(`/api/versions/${view.id}/story-plans`); await load(); } catch (e) { setErr(e instanceof ApiError ? e.message : String(e)); } finally { setBusy(false); } };
  const render = async (p: StoryPlan, variant: "visuals" | "audio" | "visuals_audio") => {
    setBusy(true); setErr(null);
    try { await post(`/api/story-plans/${p.plan_id}/render`, { variant }); await load(); } catch (e) { setErr(e instanceof ApiError ? e.message : String(e)); } finally { setBusy(false); }
  };
  const byId = (id: string | undefined) => detail.versions.find((v) => v.id === id);
  const base = plan ? byId(plan.target_version_id) : undefined;
  const made = detail.versions.filter((v) => v.story && base && v.parent_version_id === base.id);          // every Story Edit version made from this clean version, whichever plan
  const hasVisuals = !!plan && plan.edits.length > 0;
  const hasAudio = !!plan && (!!plan.audio.music || plan.audio.sfx.length > 0);

  return (
    <div className="tabbody">
      <div><h3>Story Edit</h3>
        <p className="muted" style={{ marginTop: 4, fontSize: 12.5 }}>A local model suggests a few restrained edits, each tied to words the speaker says. Software places them, checks every figure against the quote, and may well suggest nothing. A render always makes a new version; the clean version and its approval are never changed.</p></div>
      <div className="card"><div className="muted" style={{ fontSize: 12 }}>{isStory ? "Viewing" : "Planning against"}</div><b>v{view.number} · {versionLabel(view)}</b></div>
      <BackgroundMusic key={view.id} clipId={clipId} view={view} refresh={refresh} openVersion={openVersion} />
      {isStory && <div className="callout info">This version has Story Edit applied, so the plan it was made from is shown. Choose the clean version to plan again.</div>}
      {data?.job ? (
        <div className="card" aria-live="polite"><div className="row2"><Loader2 size={15} className="spin" aria-hidden style={{ color: "var(--tally)" }} /><b>{data.job.status === "queued" ? "Waiting for the local model" : "Planning edits"}</b></div>
          <p className="muted" style={{ fontSize: 12.5, marginTop: 6 }}>The model reads the captions and proposes edits; this usually takes under a minute and continues if you leave this page.</p></div>
      ) : (
        <div className="row"><button className="btn primary" disabled={busy || isStory} onClick={propose}><Sparkles size={14} aria-hidden />{plan ? "Plan again" : "Plan a Story Edit"}</button>
          <button className="btn" disabled={busy || isStory} onClick={broll} title="The app decides whether a picture helps each line, searches the authorised recording and cleared library for a relevant shot, and says why when it finds none">Find B-roll</button></div>
      )}
      {err && <div className="callout block" role="alert">{err}</div>}
      {plan ? (
        <>
          <div className="muted" style={{ fontSize: 12 }}>{plan.planner.model ?? plan.planner.kind} · technique catalog {plan.catalog_version} · planned {plan.created_at.slice(0, 16).replace("T", " ")}</div>
          {planFamily.length > 1 && (
            <label className="row2" style={{ gap: 6 }}><span className="muted" style={{ fontSize: 12.5 }}>Plan</span>
              <select aria-label="Choose a plan" value={plan.plan_id} onChange={(e) => { setSelected(e.target.value); setStaged([]); }}>
                {planFamily.map((p, i) => <option key={p.plan_id} value={p.plan_id}>{`Plan ${planFamily.length - i}: ${p.revision ? `your change, ${p.revision.state}` : p.planner.model ?? p.planner.kind}${data?.renders.some((r) => r.plan_id === p.plan_id && r.status === "succeeded") ? " · rendered" : ""}`}</option>)}
              </select></label>
          )}
          {plan.revision && <div className="callout info"><b>Your change:</b> {plan.revision.instruction || "structured change"}. {data?.renders.some((r) => r.plan_id === plan.plan_id && r.status === "succeeded") ? "Rendered below." : "Planned, not rendered: it has not been applied to any video yet."}</div>}
          {plan.preferences && plan.preferences.applied.length > 0 && <div className="callout info">Your confirmed preferences shaped this plan: {plan.preferences.applied.map((a) => a.effect).join("; ")} ({plan.preferences.version}).</div>}
          {plan.validation.ok ? <div><span className="tag ok">Plan checks passed</span></div> : <div className="callout block" role="alert"><b>This plan does not pass its checks:</b> {plan.validation.problems.join("; ")}</div>}
          {plan.validation.warnings.map((w, n) => <div key={n} className="callout">{w}</div>)}
          {plan.edits.length === 0 && <div className="callout info"><b>No visual edit suggested.</b> {plan.absence?.reason ?? "Nothing was clearly motivated by the words."} Leaving a clip as it is counts as a valid result.</div>}
          {plan.edits.length > 0 && <ul className="list" aria-label="Planned edits">{plan.edits.map((e) => <EditRow key={e.edit_id} e={e} names={names} onSeek={(t) => seek(t, view.id)} stage={stage} />)}</ul>}
          <div className="card" style={{ display: "grid", gap: 6 }}>
            <h4 style={{ fontSize: 12.5, color: "var(--ink2)" }}>Audio</h4>
            {plan.audio.music ? (
              <div><b>{plan.audio.music.title}</b> <span className={(RIGHTS[plan.audio.music.rights_state] ?? RIGHTS.blocked).cls}>{(RIGHTS[plan.audio.music.rights_state] ?? RIGHTS.blocked).label}</span>
                <p className="muted" style={{ fontSize: 12.5, marginTop: 4 }}>{plan.audio.music.why} Sits {Math.abs(plan.audio.music.level_db_under_dialogue)} dB under the speaker and ducks further while they talk.</p></div>
            ) : <p className="muted">No music planned. {plan.audio.why}</p>}
            {plan.audio.sfx.map((s) => <p key={s.edit_id} style={{ fontSize: 13 }}>Sound accent “{s.title}” at <span className="num">{tc(s.t, true)}</span>, {Math.abs(s.db)} dB below full level.</p>)}
            <AudioControls plan={plan} stage={stage} />
          </div>
          <ChangePanel plan={plan} staged={staged} clear={() => setStaged([])} remove={(id) => setStaged((s) => s.filter((x) => x.id !== id))} addText={addText} onCreated={(id) => { setSelected(id); void load(); }} />
          {plan.broll && <BrollReport r={plan.broll} />}
          {plan.dropped.length > 0 && (
            <details><summary className="muted" style={{ cursor: "pointer", fontSize: 12.5 }}>Left out ({plan.dropped.length})</summary>
              <ul className="list" style={{ marginTop: 6 }}>{plan.dropped.map((d, n) => <li key={n} style={{ fontSize: 12.5 }}><b>{names[d.technique_id] ?? d.technique_id}</b>{d.quote ? <> on “{d.quote}”</> : null}: {d.reason}</li>)}</ul></details>
          )}
          <div className="card" style={{ display: "grid", gap: 8 }}>
            <h4 style={{ fontSize: 12.5, color: "var(--ink2)" }}>Make a version to compare</h4>
            <div className="row2" style={{ flexWrap: "wrap" }}>
              <button className="btn" disabled={busy || !plan.validation.ok || !hasVisuals} onClick={() => render(plan, "visuals")}><Film size={14} aria-hidden />Render with pictures only</button>
              <button className="btn" disabled={busy || !plan.validation.ok || !hasAudio} onClick={() => render(plan, "audio")}><Film size={14} aria-hidden />Render with audio only</button>
              <button className="btn" disabled={busy || !plan.validation.ok || (!hasVisuals && !hasAudio)} onClick={() => render(plan, "visuals_audio")}><Film size={14} aria-hidden />Render with pictures and audio</button>
            </div>
            <p className="muted" style={{ fontSize: 12 }}>Same words, cut, captions, headline and watermark in every version; only the Story Edit layer differs. Music marked “preview only” can be played here but cannot go to Ready to Post.</p>
            {planRenders(plan).map((r) => (
              <div key={r.id} className="row2" aria-live="polite">
                {ACTIVE.includes(r.status) ? <Loader2 size={14} className="spin" aria-hidden /> : null}
                <span>{r.variant === "visuals" ? "Pictures only" : r.variant === "audio" ? "Audio only" : "Pictures and audio"}: {r.status === "succeeded" ? "ready" : r.status === "failed" ? "did not render" : r.status === "queued" ? "waiting" : "rendering"}</span>
                {r.status === "failed" && r.error && <span className="callout block" style={{ fontSize: 12.5 }}>{r.error.message}</span>}
                {r.status === "succeeded" && byId(r.version_id) && <button className="btn sm" onClick={() => openVersion(r.version_id)}>Open v{byId(r.version_id)!.number}</button>}
              </div>
            ))}
          </div>
        </>
      ) : !data?.job && <p className="muted">No Story Edit plan for this version yet.</p>}
      {isStory && view.story && (
        <div className="card" style={{ display: "grid", gap: 6 }} aria-label="Checked on this version">
          <h4 style={{ fontSize: 12.5, color: "var(--ink2)" }}>Checked on this version's own frames</h4>
          {view.story.applied_edits.length === 0 ? <p className="muted" style={{ fontSize: 12.5 }}>This version has no picture edits to check.</p> : (
            <ul className="list">{view.story.applied_edits.map((e) => <li key={e.edit_id} style={{ fontSize: 13 }}><span className={e.verified === true ? "tag ok" : e.verified === false ? "tag fail" : "tag plain"}>{e.verified === true ? "seen in the frames" : e.verified === false ? "problem" : "not checked"}</span> <b>{names[e.technique_id] ?? e.technique_id}</b> {e.start_s !== undefined ? <span className="num">{tc(e.start_s, true)}–{tc(e.end_s ?? e.start_s, true)}</span> : null} {e.verification_reason ? <span className="muted">{e.verification_reason}</span> : null}</li>)}</ul>
          )}
          {(() => { const mx = (view.story.audio_measurement as { mix?: { music_below_dialogue_db?: number; ducking_db?: number; music_in_pauses_below_dialogue_db?: number } } | null)?.mix;
            return mx ? <p style={{ fontSize: 13 }}>Music measured on its own: <b>{mx.music_below_dialogue_db} dB</b> below the speaker's voice while they talk, <b>{mx.music_in_pauses_below_dialogue_db} dB</b> below in the pauses, ducking about <b>{mx.ducking_db} dB</b>. This is a measurement, not a listening test: please listen with the sound on.</p> : view.story.music_used.length > 0 ? <p className="muted" style={{ fontSize: 12.5 }}>This version was made before the music's own level was measured, so its balance has not been measured.</p> : null; })()}
        </div>
      )}
      {data && <PreferencesCard clipId={clipId} campaignId={detail.clip.campaign.id} data={data} reload={() => void load()} />}
      {made.length > 0 && base && (
        <div className="card" style={{ display: "grid", gap: 8 }} aria-label="Compare versions">
          <h4 style={{ fontSize: 12.5, color: "var(--ink2)" }}>Compare</h4>
          <ul className="list">
            <li className="row2" style={{ justifyContent: "space-between" }}><span><b>v{base.number}</b> {versionLabel(base)} (the original)</span><button className="btn sm" onClick={() => openVersion(base.id)}>Play</button></li>
            {made.map((v) => (
              <li key={v.id} className="row2" style={{ justifyContent: "space-between" }}>
                <span><b>v{v.number}</b> {versionLabel(v)}</span>
                <span className="row2"><button className="btn sm" onClick={() => openVersion(v.id)}>Play</button><button className="btn sm" onClick={() => compare(v.id, base.id)}>Side by side with v{base.number}</button></span>
              </li>
            ))}
          </ul>
          <p className="muted" style={{ fontSize: 12 }}>These are editing choices to judge by eye and ear. Nothing here claims they will earn more views or retention.</p>
        </div>
      )}
    </div>
  );
}


function BrollReport({ r }: { r: NonNullable<StoryPlan["broll"]> }) {
  const word: Record<string, string> = { footage: "Footage used", graphic: "Accurate graphic instead", skip: "Left as the clean shot" };
  return (
    <div className="card" role="region" aria-label="B-roll decisions">
      <b>B-roll: what the app decided, and why</b>
      <p className="muted" style={{ fontSize: 12.5, marginTop: 4 }}>The model proposed {r.proposed} possible picture{r.proposed === 1 ? "" : "s"}; software placed each on the captions, searched {r.index.searched_window_s ? `${Math.round(r.index.searched_window_s[1] - r.index.searched_window_s[0])} s of the authorised recording around this story (${r.index.shots} shots, ${r.index.without_person} without a person)` : "no recording"}, and checked rights and the campaign's rules.
        {r.policy.real_footage_only ? " Only real campaign footage is allowed here; nothing is generated." : ""}{r.index.note ? ` Note: ${r.index.note}.` : ""}</p>
      {r.decisions.length === 0 && r.declined.length === 0 && <p style={{ fontSize: 13 }}>The model judged that no picture helps this clip, so it is left as it is.</p>}
      <ul className="list" style={{ marginTop: 6 }}>{r.decisions.map((d, i) => (
        <li key={i} style={{ fontSize: 13 }}><b>{word[d.decision]}</b> · {d.kind === "specific" ? "names a specific subject" : "a general idea"} · “{d.quote}” at <span className="num">{d.when[0].toFixed(1)}-{d.when[1].toFixed(1)} s</span><br />
          <span className="muted">{d.reason}{d.role ? ` (role: ${d.role})` : ""}</span>
          <details><summary className="muted" style={{ cursor: "pointer", fontSize: 12 }}>Shots considered ({d.considered.length})</summary><ul className="list">{d.considered.map((c) => <li key={c.asset_id} style={{ fontSize: 12 }}><span className={`tag ${c.verdict === "chosen" ? "ok" : "plain"}`}>{c.verdict}</span> {c.title}: {c.reason}</li>)}</ul></details></li>))}
        {r.declined.map((x, i) => <li key={"x" + i} style={{ fontSize: 13 }}><b>Not proposed</b> · “{x.quote}”: <span className="muted">{x.reason}</span></li>)}
      </ul>
      <p className="muted" style={{ fontSize: 12 }}>Kept for reproducibility: the chosen excerpt’s hash, the candidates considered and the policy, in <span className="num">{r.cache_dir}</span>.</p>
    </div>
  );
}
