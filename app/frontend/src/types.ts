export type Check = { id: string; title: string; severity: "mandatory" | "advisory"; status: "pass" | "fail" | "warn" | "unchecked"; detail: string };
export type Summary = { verified: boolean; mandatory_failed: number | null; advisory_flags: number | null; approvable: boolean; unchecked?: number };
export type Approval = { state: "approved" | "rejected" | "deferred" | "undecided"; is_test: boolean; published: false; acknowledged: string[]; note: string; decided_at: string | null; sha256: string | null };
export type Version = {
  id: string; number: number; kind: "import" | "revision"; parent_version_id: string | null; headline: string; duration_s: number; source_start: number; source_end: number;
  start_k: number; end_k: number; sha256: string; created_at: string; media_url: string; approval: Approval; summary: Summary; operations: Op[]; review_flags: { code: string; text: string }[];
  change_note: string; first_line: string | null; last_line: string | null; revision_id: string | null;
};
export type Op = { op: string; args: Record<string, unknown>; source: string; resolved: { note?: string } };
export type Warning = { code: string; kind: string; blocking: boolean; text: string };
export type Interpretation = {
  status: "ready" | "needs_clarification" | "unsupported"; interpreter: string; instruction: string; operations: Op[]; unsupported: { topic: string; text: string; reason: string }[];
  questions: string[]; changes: { field: string; from: string; to: string }[]; warnings: Warning[]; blockers: Warning[]; preserved: string[];
  expected: { duration_s: number; previous_duration_s: number; start: number; end: number; first_line: string; last_line: string; headline: string; start_k: number; end_k: number } | null;
};
export type JobEvent = { ts: string; kind: string; data: Record<string, unknown> };
export type Job = { id: string; kind: string; status: string; resource: string; attempts: number; created_at: string; started_at: string | null; finished_at: string | null; error: { code: string; message: string; stage?: string } | null; events?: JobEvent[]; stage?: string | null };
export type Revision = { id: string; base_version_id: string; instruction: string; status: string; interpreter: string; interpretation: Interpretation | null; result_version_id: string | null; error: { code: string; message: string } | null; created_at: string; job: Job | null };
export type Comment = { id: string; version_id: string; t_start: number; t_end: number | null; body: string; created_at: string };
export type Line = { k: number; start: number; end: number; speaker: string; text: string };
export type ClipSummary = { id: string; code: string; role: string; headline: string; duration_s: number; version_number: number; version_count: number; state: string; summary: Summary; current_version_id: string; approval_is_test: boolean };
export type ClipDetail = {
  clip: { id: string; code: string; role: string; note: string; state: string; current_version_id: string; campaign: { id: string; name: string; marketplace: string | null } };
  versions: Version[]; checks: Record<string, Check[]>; comments: Comment[]; revisions: Revision[]; transcript: Line[]; owner_prefs: { owner_duration_s: [number, number] | null };
};
export type Today = {
  counts: Record<string, number>; total_clips: number; owner_approved: number; active_jobs: Job[]; recent_failures: Job[];
  campaigns: { id: string; name: string; marketplace: string | null; platforms: string[]; clips: number }[];
};
