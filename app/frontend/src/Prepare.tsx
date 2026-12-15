import { useEffect, useMemo, useState } from "react";
import { CircleHelp } from "lucide-react";
import { ApiError, get, post } from "./api";
import type { PackagePreview, PlatformOption, Pkg, PublishView } from "./types";

export const REQ_STATE: Record<string, { label: string; tag: string }> = {
  owner_confirmed: { label: "Confirmed by you", tag: "human" }, public_listing: { label: "Public page, not confirmed", tag: "plain" }, extracted: { label: "Read from text, not confirmed", tag: "flag" },
  owner_preference: { label: "Your preference, not a campaign rule", tag: "human" }, unknown: { label: "Unknown", tag: "flag" },
};
export const showValue = (v: unknown): string => v === null || v === undefined || v === "" ? "not stated" : typeof v === "string" ? v : typeof v === "boolean" ? (v ? "yes" : "no") : Array.isArray(v) ? v.map(showValue).join(" ") : typeof v === "object" ? Object.entries(v as Record<string, unknown>).map(([k, x]) => `${k}: ${showValue(x)}`).join(" · ") : String(v);
const errText = (e: unknown) => (e instanceof ApiError ? e.message : String(e));

/** Prepare one approved, exact version for one platform account. Creating a package publishes nothing. Used from Review (after approval) and from Publish. */
export function PrepareForPosting({ versionId, go, onCancel }: { versionId: string; go: (h: string) => void; onCancel?: () => void }) {
  const [options, setOptions] = useState<PlatformOption[] | null>(null), [platform, setPlatform] = useState(""), [handle, setHandle] = useState(""), [pv, setPv] = useState<PackagePreview | null>(null);
  const [caption, setCaption] = useState(""), [edited, setEdited] = useState(false), [err, setErr] = useState<string | null>(null), [busy, setBusy] = useState(false);
  const [dup, setDup] = useState<{ code: string; message: string } | null>(null), [why, setWhy] = useState(""), [handles, setHandles] = useState<string[]>([]);
  useEffect(() => {
    get<{ platforms: PlatformOption[] }>(`/api/versions/${versionId}/platforms`).then((r) => { setOptions(r.platforms); setPlatform((p) => p || r.platforms.find((x) => x.available)?.platform || ""); }).catch((e) => setErr(errText(e)));
    get<PublishView>("/api/publish").then((v) => setHandles([...new Set(v.publications.map((p) => p.handle))])).catch(() => setHandles([]));
  }, [versionId]);
  useEffect(() => {
    if (!platform) { setPv(null); return; }
    get<PackagePreview>(`/api/versions/${versionId}/package-preview?platform=${encodeURIComponent(platform)}`).then((r) => { setPv(r); setCaption(r.caption ?? ""); setEdited(false); }).catch((e) => setErr(errText(e)));
  }, [versionId, platform]);
  const anyAvailable = useMemo(() => (options ?? []).some((o) => o.available), [options]);
  const create = async (additional: boolean) => {
    setBusy(true); setErr(null);
    try {
      const pkg = await post<Pkg>(`/api/versions/${versionId}/packages`, { platform, handle, caption: edited ? caption : null, ...(additional ? { additional: true, additional_reason: why } : {}) });
      const view = await get<PublishView>("/api/publish");
      const pub = view.publications.find((p) => p.package_id === pkg.id);
      go(pub ? `/publish/${pub.id}` : "/publish");
    } catch (e) {
      if (e instanceof ApiError && (e.code === "duplicate" || e.code === "duplicate_clip")) setDup({ code: e.code, message: e.message }); else setErr(errText(e));
    } finally { setBusy(false); }
  };
  if (!options) return <p className="muted">{err ?? "Loading…"}</p>;
  return (
    <div style={{ display: "grid", gap: 12 }} aria-label="Prepare for posting" data-testid="prepare">
      <p className="ink2" style={{ margin: 0 }}>Preparing a package posts nothing. It pins this exact approved file to one platform and one account, so you can post it by hand and record what happens.</p>
      <fieldset style={{ border: "1px solid var(--line)", borderRadius: 6, padding: "8px 12px", display: "grid", gap: 6 }}>
        <legend className="lbl">Where will you post it?</legend>
        {options.map((o) => (
          <label key={o.platform} style={{ display: "flex", gap: 8, alignItems: "flex-start", opacity: o.available ? 1 : 0.7 }}>
            <input type="radio" name={`plat-${versionId}`} disabled={!o.available} checked={platform === o.platform} onChange={() => setPlatform(o.platform)} style={{ marginTop: 4 }} />
            <span><b>{o.platform}</b> {o.available ? <span className="tag ok">File available</span> : <span className="tag flag">No file for this platform</span>}
              {!o.available && <span className="muted" style={{ display: "block", fontSize: 12.5 }}>{o.reason}</span>}</span>
          </label>))}
      </fieldset>
      {!anyAvailable && <div className="callout block" role="alert">No platform has an export of this exact version, so it cannot be packaged.</div>}
      {platform && pv?.available && (
        <>
          <div><label className="lbl" htmlFor={`h-${versionId}`}>The account you will post from</label>
            <input id={`h-${versionId}`} className="field" list={`hl-${versionId}`} value={handle} onChange={(e) => setHandle(e.target.value)} placeholder="@your_account" style={{ maxWidth: 320 }} />
            <datalist id={`hl-${versionId}`}>{handles.map((h) => <option key={h} value={h} />)}</datalist></div>
          <div><label className="lbl" htmlFor={`c-${versionId}`}>Suggested caption (you can change it; the final caption is recorded when you post)</label>
            <textarea id={`c-${versionId}`} className="field" rows={6} value={caption} onChange={(e) => { setCaption(e.target.value); setEdited(true); }} />
            <div className="muted num" style={{ fontSize: 12 }}>{caption.length} / 2,200 characters{edited ? " · edited" : " · as suggested from the confirmed requirements"}</div></div>
          <details open>
            <summary><b style={{ fontSize: 13 }}>What the campaign requires ({pv.campaign.name})</b></summary>
            {pv.unconfirmed.length > 0 && <div className="callout" role="note" style={{ margin: "6px 0" }}><CircleHelp size={13} style={{ verticalAlign: -2 }} aria-hidden /> Not confirmed for this campaign: {pv.unconfirmed.join("; ")}. The app will not assume them.</div>}
            <table className="table" style={{ marginTop: 6 }}><tbody>{pv.requirements.map((r) => (
              <tr key={r.id}><td style={{ width: 230 }}>{r.label}</td><td style={{ overflowWrap: "anywhere" }}>{showValue(r.value)}</td><td><span className={`tag ${REQ_STATE[r.state]?.tag ?? "plain"}`}>{REQ_STATE[r.state]?.label ?? r.state}</span></td></tr>))}</tbody></table>
            {pv.campaign.url && <p style={{ margin: "6px 0 0" }}><a href={pv.campaign.url} target="_blank" rel="noopener noreferrer">Open the campaign page</a></p>}
          </details>
        </>
      )}
      {dup && (
        <div className="callout" role="alert" data-testid="dup-callout"><b>This looks like a duplicate.</b> {dup.message}
          <div style={{ display: "grid", gap: 6, marginTop: 6 }}><label className="lbl" htmlFor={`w-${versionId}`}>Only if you mean to post it again: say why</label>
            <input id={`w-${versionId}`} className="field" value={why} onChange={(e) => setWhy(e.target.value)} placeholder="For example: second run on purpose after a week" />
            <div><button className="btn sm" disabled={busy || why.trim().length < 10} onClick={() => create(true)}>Authorise an additional publication</button></div></div></div>)}
      {err && <div className="callout block" role="alert">{err}</div>}
      <div className="row2">
        <button className="btn primary" disabled={busy || !platform || !pv?.available || !handle.trim() || !caption.trim()} onClick={() => create(false)}>Create posting package</button>
        {onCancel && <button className="btn" onClick={onCancel}>Cancel</button>}
      </div>
    </div>
  );
}
