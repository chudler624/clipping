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
  set_headline: "Change headline", trim_start: "Trim the start", trim_end: "Trim the end", set_start: "Start on a different line", set_end: "End on a different line",
  shift_start: "Move the start", shift_end: "Move the end",
};
