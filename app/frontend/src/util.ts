export function tc(t: number, frames = false): string {
  if (!isFinite(t) || t < 0) t = 0;
  const m = Math.floor(t / 60), s = t - m * 60;
  return `${m}:${s.toFixed(frames ? 2 : 1).padStart(frames ? 5 : 4, "0")}`;
}
export function elapsed(from: string | null, to?: string | null): string {
  if (!from) return "";
  const a = new Date(from + "Z").getTime(), b = to ? new Date(to + "Z").getTime() : Date.now();
  const s = Math.max(0, Math.round((b - a) / 1000));
  return s < 60 ? `${s} s` : `${Math.floor(s / 60)} min ${s % 60} s`;
}
export const STATE_LABEL: Record<string, string> = { needs_review: "Needs review", revising: "Revision running", approved: "Approved", rejected: "Rejected", deferred: "Deferred" };
export const OP_LABEL: Record<string, string> = {
  set_headline: "Change headline", trim_start: "Trim the start", trim_end: "Trim the end", extend_start: "Extend the start", extend_end: "Extend the end",
  snap_start: "Start on the next sentence", snap_end: "End on the previous sentence", set_start: "Start on a different line", set_end: "End on a different line",
  shift_start: "Move the start", shift_end: "Move the end", fix_caption: "Fix a caption word", add_emphasis: "Emphasise a word", remove_emphasis: "Stop emphasising a word",
  nudge_style: "Adjust the layout",
};
export const ISSUE_LABEL: Record<string, string> = {
  unsupported: "Not available yet", ambiguous: "Needs a detail", invalid_range: "Out of range", invalid_timestamp: "Time not understood", campaign_restriction: "Campaign rule",
  missing_context: "Not found in this clip", creative: "Creative request", model_unavailable: "Local model not reachable", rendering_limit: "Rendering limit",
  cuts_into_speech_start: "Cuts into speech", cuts_into_speech_end: "Cuts into speech", headline_not_grounded: "Headline not supported by the clip",
};
export const APPROACH_LABEL: Record<string, string> = {
  curiosity: "Curiosity", story: "Story", specific_result: "Specific result", contrarian: "Contrarian", conflict: "Conflict", transformation: "Transformation", practical: "Practical",
};
