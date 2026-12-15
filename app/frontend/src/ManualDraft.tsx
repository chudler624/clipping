import { useState } from "react";
import { ApiError, post } from "./api";
import type { SourceRow } from "./types";

export function ManualDraftCard({ id, sources }: { id: string; sources: SourceRow[]; go: (h: string) => void }) {
  const usable = sources.filter((s) => s.authorized);
  const [sid, setSid] = useState(""), [start, setStart] = useState("0"), [end, setEnd] = useState(""), [hook, setHook] = useState(""), [hookEnd, setHookEnd] = useState("2.6");
  const [busy, setBusy] = useState(false), [err, setErr] = useState<string | null>(null), [msg, setMsg] = useState<string | null>(null);
  const src = sid || usable[0]?.id || "";
  if (usable.length === 0) return null;
  const go = async () => {
    setBusy(true); setErr(null); setMsg(null);
    try { const r = await post<{ job_id: string }>(`/api/campaigns/${id}/manual-drafts`, { source_id: src, start_s: Number(start), end_s: Number(end), hook, hook_end_s: Number(hookEnd), label: "manual range" }); setMsg(`Rendering (job ${r.job_id}). The draft appears in Review as a clearly labelled manual range; nothing is approved.`); }
    catch (e) { setErr(e instanceof ApiError ? e.message : String(e)); } finally { setBusy(false); }
  };
  return (
    <details style={{ marginTop: 12 }} data-testid="manual-draft">
      <summary>Make a draft from a range you choose (footage without speech, such as a product film)</summary>
      <div style={{ display: "grid", gap: 8, marginTop: 8, maxWidth: 560 }}>
        <p className="muted" style={{ margin: 0, fontSize: 12.5 }}>Automatic discovery finds moments in speech. For footage with no speech, you choose the range. The draft is labelled “chosen by hand”, never presented as automatic, and is not approved.</p>
        {usable.length > 1 && <><label className="lbl" htmlFor="md-src">Footage</label><select id="md-src" className="field" value={src} onChange={(e) => setSid(e.target.value)}>{usable.map((s) => <option key={s.id} value={s.id}>{s.title}</option>)}</select></>}
        <div className="row2" style={{ gap: 12 }}>
          <div><label className="lbl" htmlFor="md-s">Start (seconds)</label><input id="md-s" className="field num" type="number" min={0} step="0.1" value={start} onChange={(e) => setStart(e.target.value)} style={{ width: 110 }} /></div>
          <div><label className="lbl" htmlFor="md-e">End (seconds)</label><input id="md-e" className="field num" type="number" min={0} step="0.1" value={end} onChange={(e) => setEnd(e.target.value)} style={{ width: 110 }} /></div>
          <div><label className="lbl" htmlFor="md-he">Hook visible until (s into the clip)</label><input id="md-he" className="field num" type="number" min={0.5} max={6} step="0.1" value={hookEnd} onChange={(e) => setHookEnd(e.target.value)} style={{ width: 110 }} /></div>
        </div>
        <label className="lbl" htmlFor="md-hook">Hook text (shown from the first frame)</label>
        <input id="md-hook" className="field" maxLength={120} value={hook} onChange={(e) => setHook(e.target.value)} placeholder="Your words; they must be supported by what the clip shows" />
        <div><button className="btn" disabled={busy || !hook.trim() || !end} onClick={go}>Render draft</button></div>
        {err && <div className="callout block" role="alert">{err}</div>}{msg && <div className="callout" role="status">{msg}</div>}
      </div>
    </details>
  );
}
