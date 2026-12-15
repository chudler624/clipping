import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { get, post } from "../api";
import { useLive } from "../hooks";
import type { ClipDetail, ClipSummary } from "../types";
import { STATE_LABEL, tc } from "../util";
import Decision from "./Decision";
import Inspector from "./Inspector";
import { ScoreBadge } from "./Score";
import { versionLabel } from "./Story";
import Stage, { type CompareMode, type StageApi } from "./Stage";

const fmt1 = (n: number) => (Number.isInteger(n) ? String(n) : n.toFixed(1));
export default function Review({ clipId, go }: { clipId?: string; go: (h: string) => void }) {
  const [clips, setClips] = useState<ClipSummary[] | null>(null);
  const [detail, setDetail] = useState<ClipDetail | null>(null);
  const [viewId, setViewId] = useState<string | null>(null);
  const [compareId, setCompareId] = useState<string | null>(null);
  const [mode, setMode] = useState<CompareMode>("openings");
  const [tab, setTab] = useState("notes");
  const [time, setTime] = useState(0);
  const [filter, setFilter] = useState<"all" | "needs_review" | "blocked" | "unscored">("all");
  const [sort, setSort] = useState("score_desc"), [policy, setPolicy] = useState(""), [scoring, setScoring] = useState<string | null>(null);
  const stage = useRef<StageApi>(null), noteRef = useRef<HTMLTextAreaElement>(null), revRef = useRef<HTMLTextAreaElement>(null);
  const sel = clipId ?? clips?.[0]?.id;

  const loadList = useCallback(() => get<{ clips: ClipSummary[]; policy: string }>(`/api/clips?sort=${sort}`).then((r) => { setClips(r.clips); setPolicy(r.policy); }), [sort]);
  const loadDetail = useCallback(() => { if (sel) get<ClipDetail>(`/api/clips/${sel}`).then(setDetail).catch(() => setDetail(null)); }, [sel]);
  const refresh = useCallback(() => { void loadList(); loadDetail(); }, [loadList, loadDetail]);
  useEffect(() => { void loadList(); }, [loadList]);
  useEffect(() => { setDetail(null); setViewId(null); setCompareId(null); loadDetail(); }, [sel]); // eslint-disable-line react-hooks/exhaustive-deps
  useLive(refresh);

  const view = useMemo(() => detail?.versions.find((v) => v.id === viewId) ?? detail?.versions.find((v) => v.id === detail.clip.current_version_id) ?? null, [detail, viewId]);
  const other = useMemo(() => detail?.versions.find((v) => v.id === compareId) ?? null, [detail, compareId]);
  const overlap = !!(view && other && Math.min(view.source_start + view.duration_s, other.source_start + other.duration_s) > Math.max(view.source_start, other.source_start));
  useEffect(() => { if (mode === "source" && !overlap) setMode("openings"); }, [mode, overlap]);

  // when a new version appears for the clip being reviewed, show it
  const lastCount = useRef(0);
  useEffect(() => {
    if (!detail) return;
    if (lastCount.current && detail.versions.length > lastCount.current) setViewId(detail.versions[detail.versions.length - 1].id);
    lastCount.current = detail.versions.length;
  }, [detail]);
  useEffect(() => { lastCount.current = 0; }, [sel]);

  const list = useMemo(() => (clips ?? []).filter((c) => filter === "all" || (filter === "needs_review" && c.state === "needs_review") || (filter === "blocked" && c.blocked) || (filter === "unscored" && !c.assessment)), [clips, filter]);
  const scoreAll = async () => { setScoring("Scoring… the local model reads each clip (about 10 s each)."); try { const r = await post<{ queued: number }>("/api/assessments/assess-all", {}); setScoring(r.queued ? `${r.queued} clip(s) queued for scoring.` : "Every clip already has a score."); } catch { setScoring("Could not start scoring."); } };
  const group = (c: ClipSummary) => (c.blocked ? "Blocked by a mandatory check" : !c.assessment ? "Not scored yet" : c.assessment.status === "complete" ? "Ranked: fully assessed" : "Ranked: provisional scores");
  const move = useCallback((d: number) => { if (!clips || !sel) return; const i = clips.findIndex((c) => c.id === sel); const n = clips[Math.min(clips.length - 1, Math.max(0, i + d))]; if (n) go(`/review/${n.id}`); }, [clips, sel, go]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement;
      // The scrubber is part of the player, so it uses the player keys (one frame per arrow, not the browser's 0.01 s). Text fields, selects and checkboxes keep their own keys,
      // and Space on a focused button presses that button instead of toggling playback.
      const typing = t.closest("input:not([type=range]), textarea, select, [contenteditable]");
      if (typing || (e.key === " " && t.closest("button, [role=tab]")) || e.altKey || e.ctrlKey || e.metaKey) return;
      if (e.key === " ") { e.preventDefault(); stage.current?.toggle(); }
      else if (e.key === "ArrowLeft") { e.preventDefault(); stage.current?.step(e.shiftKey ? -30 : -1); }
      else if (e.key === "ArrowRight") { e.preventDefault(); stage.current?.step(e.shiftKey ? 30 : 1); }
      else if (e.key === "ArrowUp") { e.preventDefault(); move(-1); }
      else if (e.key === "ArrowDown") { e.preventDefault(); move(1); }
      else if (e.key.toLowerCase() === "c") { e.preventDefault(); setTab("notes"); setTimeout(() => noteRef.current?.focus(), 30); }
      else if (e.key.toLowerCase() === "r") { e.preventDefault(); setTab("notes"); setTimeout(() => revRef.current?.focus(), 30); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [move]);

  const seek = useCallback((t: number, versionId: string) => { if (versionId !== view?.id) setViewId(versionId); setTimeout(() => stage.current?.seekView(t), 50); }, [view?.id]);
  const ask = useCallback((text: string) => { setTab("notes"); setTimeout(() => { const el = revRef.current; if (el) { const set = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value")!.set!; set.call(el, text); el.dispatchEvent(new Event("input", { bubbles: true })); el.focus(); } }, 40); }, []);
  const requestRevision = useCallback(() => { setTab("notes"); setTimeout(() => revRef.current?.focus(), 30); }, []);

  if (clips && clips.length === 0) return <div className="page"><h1>Review</h1><div className="card"><p>No clips are imported yet.</p><p className="muted" style={{ marginTop: 8 }}>Import the existing v35 clips with <span className="num">python -m backend.importer</span>.</p></div></div>;
  return (
    <div className="review">
      <section className="queue" aria-label="Clip queue">
        <header>
          <h1 style={{ fontSize: 15 }}>Review queue</h1>
          <div className="seg" style={{ marginTop: 10 }} role="group" aria-label="Filter">
            <button aria-pressed={filter === "all"} onClick={() => setFilter("all")}>All {clips?.length ?? ""}</button>
            <button aria-pressed={filter === "needs_review"} onClick={() => setFilter("needs_review")}>Need review</button>
            <button aria-pressed={filter === "blocked"} onClick={() => setFilter("blocked")}>Blocked</button>
            <button aria-pressed={filter === "unscored"} onClick={() => setFilter("unscored")}>Unscored</button>
          </div>
          <label className="muted" htmlFor="q-sort" style={{ display: "block", marginTop: 8, fontSize: 12 }}>Order by</label>
          <select id="q-sort" className="field" value={sort} onChange={(e) => setSort(e.target.value)} style={{ width: "100%" }}>
            {[["score_desc", "Highest score"], ["score_asc", "Lowest score"], ["newest", "Newest"], ["oldest", "Oldest"], ["campaign", "Campaign"], ["recently_revised", "Recently revised"], ["unscored", "Unscored first"], ["attention", "Requires attention"]].map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </select>
          <div style={{ marginTop: 8 }}><button className="btn sm" onClick={scoreAll}>Score unscored clips</button></div>
          {scoring && <p className="muted" role="status" style={{ fontSize: 12, marginTop: 4 }}>{scoring}</p>}
          {policy && sort === "score_desc" && <p className="muted" style={{ fontSize: 11.5, marginTop: 6 }}>{policy}</p>}
        </header>
        <ul aria-label="Clips">
          {list.map((c, i) => (
            <li key={c.id}>
              {sort === "score_desc" && (i === 0 || group(list[i - 1]) !== group(c)) && <h2 className="muted" style={{ fontSize: 11.5, fontWeight: 600, margin: "10px 8px 4px" }}>{group(c)}</h2>}
              <button className="qi" aria-selected={c.id === sel} aria-label={`${c.code}: ${c.headline}. ${STATE_LABEL[c.state] ?? c.state}`} onClick={() => go(`/review/${c.id}`)}>
                <video src={`/media/versions/${c.current_version_id}#t=1`} preload="metadata" muted playsInline tabIndex={-1} aria-hidden />
                <span><span className="t">{c.headline}</span>
                  <span className="m"><span className={`sdot s-${c.state}`} aria-hidden /><span>{c.code} · v{c.version_number}</span><span className="num">{tc(c.duration_s)}</span></span>
                  <span className="m"><ScoreBadge a={c.assessment} blocked={c.blocked} version={c.version_number} /></span>
                  <span className="m"><span>{STATE_LABEL[c.state] ?? c.state}{c.approval_is_test ? " (test)" : ""}</span>{c.blocked ? <span className="tag fail">blocked</span> : null}{c.summary.verified && c.summary.advisory_flags ? <span className="tag flag">{c.summary.advisory_flags} flag{c.summary.advisory_flags > 1 ? "s" : ""}</span> : null}{c.summary.verified && c.summary.mandatory_failed ? <span className="tag fail">check failed</span> : null}{!c.summary.verified ? <span className="tag plain">unverified</span> : null}</span>
                </span>
              </button>
            </li>
          ))}
        </ul>
      </section>

      <section className="center" aria-label="Clip">
        {!detail || !view ? <p className="empty">Loading the clip…</p> : (
          <>
            <div className="qpick"><label>Clip <select className="field" style={{ width: "auto" }} value={sel} onChange={(e) => go(`/review/${e.target.value}`)}>{(clips ?? []).map((c) => <option key={c.id} value={c.id}>{c.code} · {c.headline}</option>)}</select></label></div>
            <div className="vhead">
              <span className="id">{detail.clip.code}</span>
              <span className="title">{view.headline}</span>
              <div className="vers" role="group" aria-label="Version">
                {detail.versions.map((v) => <button key={v.id} aria-pressed={v.id === view.id} onClick={() => setViewId(v.id)} title={`${versionLabel(v)} · ${tc(v.duration_s)}`}>v{v.number}{v.story ? (v.story.variant === "visuals_audio" ? " ♪" : " ▣") : ""}<span className="vsc">{(() => { const a = detail.assessments?.[v.id]; return a ? fmt1(a.awarded) : "–"; })()}</span></button>)}
              </div>
              <ScoreBadge a={detail.assessments?.[view.id] ?? null} blocked={!!detail.checks[view.id]?.some((c) => c.severity === "mandatory" && c.status === "fail")} version={view.number} big />
              {detail.versions.length > 1 && (
                <div className="vers">
                  <label className="muted" htmlFor="cmp" style={{ fontSize: 12 }}>Compare with</label>
                  <select id="cmp" className="field" style={{ width: "auto", padding: "3px 8px" }} value={compareId ?? ""} onChange={(e) => setCompareId(e.target.value || null)}>
                    <option value="">nothing</option>{detail.versions.filter((v) => v.id !== view.id).map((v) => <option key={v.id} value={v.id}>v{v.number}</option>)}
                  </select>
                  {other && (
                    <div className="seg" role="group" aria-label="Comparison mode">
                      <button aria-pressed={mode === "openings"} onClick={() => setMode("openings")}>Compare openings</button>
                      <button aria-pressed={mode === "source"} disabled={!overlap} onClick={() => setMode("source")} title={overlap ? "" : "These versions share no moment of the episode"}>Align source moment</button>
                    </div>
                  )}
                </div>
              )}
            </div>
            {other && <p className="muted" style={{ padding: "6px 18px", fontSize: 12.5 }}>{mode === "openings" ? "Each version starts at its own opening: the two panes may show different moments of the interview." : `Both panes show the same moment of the original episode (original time ${tc(view.source_start)} to ${tc(view.source_start + view.duration_s)} for v${view.number}). Alignment can drift by about 0.3 s because the render tightens silences.`}{!overlap && " These versions share no moment, so source alignment is unavailable."}</p>}
            <Stage ref={stage} view={view} other={other} mode={mode} comments={detail.comments} onTime={setTime} />
          </>
        )}
      </section>

      {detail && view ? (
        <Inspector detail={detail} view={view} refresh={refresh} time={time} seek={seek} focusNote={noteRef} focusRev={revRef} tab={tab} setTab={setTab}
          openVersion={(id) => setViewId(id)} compare={(a, b) => { setViewId(a); setCompareId(b); setMode("openings"); }} ask={ask} footer={<Decision detail={detail} view={view} refresh={refresh} requestRevision={requestRevision} go={go} />} />
      ) : <aside className="inspector" />}
    </div>
  );
}
