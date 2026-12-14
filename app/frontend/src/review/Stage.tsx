import { forwardRef, useCallback, useEffect, useImperativeHandle, useMemo, useRef, useState } from "react";
import { ChevronLeft, ChevronRight, Pause, Play, Volume2, VolumeX } from "lucide-react";
import type { Comment, Version } from "../types";
import { tc } from "../util";

export type StageApi = { toggle: () => void; step: (frames: number) => void; seekView: (t: number) => void; viewTime: () => number };
export type CompareMode = "openings" | "source";
type Props = { view: Version; other: Version | null; mode: CompareMode; comments: Comment[]; onTime: (t: number) => void };

const FRAME = 1 / 30;

const Stage = forwardRef<StageApi, Props>(function Stage({ view, other, mode, comments, onTime }, ref) {
  const vA = useRef<HTMLVideoElement>(null), vB = useRef<HTMLVideoElement>(null);
  const compare = !!other;
  const [cursor, setCursor] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [muted, setMuted] = useState(false);
  const cur = useRef(0), play = useRef(false);

  // The cursor lives in one time domain: the viewed version's own time (single), time since each opening (openings), or original-episode time (source).
  const toLocal = useCallback((v: Version, c: number) => (compare && mode === "source" ? c - v.source_start : c), [compare, mode]);
  const fromLocal = useCallback((v: Version, t: number) => (compare && mode === "source" ? t + v.source_start : t), [compare, mode]);
  const [lo, hi] = useMemo(() => {
    if (!compare) return [0, view.duration_s];
    if (mode === "openings") return [0, Math.max(view.duration_s, other!.duration_s)];
    return [Math.min(view.source_start, other!.source_start), Math.max(view.source_start + view.duration_s, other!.source_start + other!.duration_s)];
  }, [compare, mode, view, other]);
  const inRange = (v: Version, local: number) => local >= 0 && local < v.duration_s;
  const panes = useMemo(() => [{ v: view, el: vA }, ...(other ? [{ v: other, el: vB }] : [])], [view, other]);

  const apply = useCallback((c: number, playingNow: boolean) => {
    for (const { v, el } of panes) {
      const e = el.current; if (!e) continue;
      const local = toLocal(v, c);
      if (inRange(v, local)) {
        if (Math.abs(e.currentTime - local) > (playingNow ? 0.3 : 0.001)) e.currentTime = local;
        if (playingNow && e.paused) void e.play().catch(() => {});
        if (!playingNow && !e.paused) e.pause();
      } else if (!e.paused) e.pause();
    }
  }, [panes, toLocal]);

  const setC = useCallback((c: number) => { cur.current = c; setCursor(c); }, []);
  const stop = useCallback(() => { play.current = false; setPlaying(false); panes.forEach(({ el }) => el.current?.pause()); }, [panes]);

  // reset when the version(s) or the mode change
  useEffect(() => { stop(); setC(lo); apply(lo, false); /* eslint-disable-next-line */ }, [view.id, other?.id, mode]);

  // playback loop: native audio/video time is the clock when a pane is in range, otherwise a wall clock
  useEffect(() => {
    if (!playing) return;
    let raf = 0, last = performance.now();
    const tick = (now: number) => {
      const dt = (now - last) / 1000; last = now;
      let c = cur.current;
      const main = panes.find(({ v, el }) => el.current && !el.current.paused && inRange(v, toLocal(v, c)));
      c = main && main.el.current ? fromLocal(main.v, main.el.current.currentTime) : c + dt;
      if (c >= hi - 0.02) { setC(hi); stop(); return; }
      setC(c); apply(c, true);
      raf = requestAnimationFrame(tick);
    };
    apply(cur.current, true);
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [playing, panes, toLocal, fromLocal, hi, apply, setC, stop]);

  const toggle = useCallback(() => {
    if (play.current) { stop(); return; }
    if (cur.current >= hi - 0.05) setC(lo);
    play.current = true; setPlaying(true);
  }, [hi, lo, setC, stop]);
  const seek = useCallback((c: number) => { const x = Math.max(lo, Math.min(hi - 0.001, c)); setC(x); apply(x, play.current); }, [lo, hi, setC, apply]);
  const viewTime = useCallback(() => Math.max(0, Math.min(view.duration_s, toLocal(view, cur.current))), [toLocal, view]);
  useEffect(() => { onTime(viewTime()); }, [cursor, viewTime, onTime]);
  useImperativeHandle(ref, () => ({
    toggle, step: (n) => { stop(); seek(cur.current + n * FRAME); },
    seekView: (t) => seek(fromLocal(view, t)), viewTime,
  }), [toggle, stop, seek, fromLocal, view, viewTime]);
  useEffect(() => { [vA.current, vB.current].forEach((e) => { if (e) e.muted = muted || e === vB.current; }); }, [muted, other]);

  const label = compare && mode === "source" ? `original episode ${tc(cursor)}` : tc(cursor, true);
  return (
    <>
      <div className="stage" aria-label="Video player">
        {panes.map(({ v, el }, i) => {
          const local = toLocal(v, cursor), out = compare && !inRange(v, local);
          return (
            <div className="pane" key={v.id}>
              <div className="cap"><b>{`v${v.number}`}</b>{i === 0 ? <span className="tag human">viewing</span> : <span className="tag plain">compared</span>}<span className="num muted">{tc(Math.max(0, Math.min(v.duration_s, local)), true)} / {tc(v.duration_s)}</span></div>
              <div className="player">
                <video ref={el} src={v.media_url} preload="auto" playsInline aria-label={`Version ${v.number} video`} onClick={toggle} />
                {out && <div className="out" role="status">{mode === "source" ? `v${v.number} does not include this moment of the episode.` : `v${v.number} has ended.`}</div>}
              </div>
            </div>
          );
        })}
      </div>
      <div className="transport">
        <div className="scrub">
          <input type="range" min={lo} max={hi} step={0.01} value={cursor} onChange={(e) => seek(parseFloat(e.target.value))} aria-label={compare && mode === "source" ? "Position in the original episode" : "Position"} aria-valuetext={label} />
          {!compare && <div className="marks" aria-hidden>{comments.filter((c) => c.version_id === view.id).map((c) => <span key={c.id} className="mk" style={{ left: `calc(${(c.t_start / Math.max(view.duration_s, 0.1)) * 100}% * .985 + 7px)` }} />)}</div>}
        </div>
        <div className="trow">
          <button className="tbtn" onClick={() => { stop(); seek(cur.current - FRAME); }} aria-label="Back one frame" title="Back one frame (←)"><ChevronLeft size={16} /></button>
          <button className="tbtn play" onClick={toggle} aria-label={playing ? "Pause" : "Play"} title="Play / pause (Space)">{playing ? <Pause size={16} fill="currentColor" /> : <Play size={16} fill="currentColor" />}</button>
          <button className="tbtn" onClick={() => { stop(); seek(cur.current + FRAME); }} aria-label="Forward one frame" title="Forward one frame (→)"><ChevronRight size={16} /></button>
          <span className="num" style={{ minWidth: 150 }}>{label}</span>
          <button className="tbtn" onClick={() => setMuted((m) => !m)} aria-label={muted ? "Unmute" : "Mute"} aria-pressed={muted}>{muted ? <VolumeX size={16} /> : <Volume2 size={16} />}</button>
          <span className="muted" style={{ marginLeft: "auto", fontSize: 12 }}>
            {comments.filter((c) => c.version_id === view.id && !compare).length > 0 && !compare && <>Blue ticks are your notes · </>}
            <span className="kbd">Space</span> play · <span className="kbd">←</span><span className="kbd">→</span> frame · <span className="kbd">↑</span><span className="kbd">↓</span> clip
          </span>
        </div>
      </div>
    </>
  );
});
export default Stage;
