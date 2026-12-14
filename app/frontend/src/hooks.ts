import { useCallback, useEffect, useRef, useState } from "react";

/** Calls `cb` whenever the server reports a change (SSE); falls back to polling if the stream is unavailable. */
export function useLive(cb: () => void, fallbackMs = 4000) {
  const ref = useRef(cb);
  ref.current = cb;
  useEffect(() => {
    let es: EventSource | null = null, timer: number | undefined, poll: number | undefined, closed = false;
    const fire = () => { window.clearTimeout(timer); timer = window.setTimeout(() => ref.current(), 200); };
    try {
      es = new EventSource("/api/stream");
      es.addEventListener("change", fire);
      es.onerror = () => { if (!poll && !closed) poll = window.setInterval(() => ref.current(), fallbackMs); };
    } catch { poll = window.setInterval(() => ref.current(), fallbackMs); }
    return () => { closed = true; es?.close(); window.clearTimeout(timer); window.clearInterval(poll); };
  }, [fallbackMs]);
}

export function useNow(active: boolean, ms = 1000) {
  const [, setN] = useState(0);
  useEffect(() => { if (!active) return; const id = window.setInterval(() => setN((n) => n + 1), ms); return () => window.clearInterval(id); }, [active, ms]);
}

export function useHash(): [string, (h: string) => void] {
  const [h, setH] = useState(() => window.location.hash.replace(/^#/, "") || "/review");
  useEffect(() => { const f = () => setH(window.location.hash.replace(/^#/, "") || "/review"); window.addEventListener("hashchange", f); return () => window.removeEventListener("hashchange", f); }, []);
  const go = useCallback((x: string) => { window.location.hash = x; }, []);
  return [h, go];
}
