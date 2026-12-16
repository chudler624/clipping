export type Check = { id: string; title: string; severity: "mandatory" | "advisory"; status: "pass" | "fail" | "warn" | "unchecked"; detail: string };
export type Summary = { verified: boolean; mandatory_failed: number | null; advisory_flags: number | null; approvable: boolean; unchecked?: number };
export type Approval = { state: "approved" | "rejected" | "deferred" | "undecided"; is_test: boolean; published: false; acknowledged: string[]; note: string; decided_at: string | null; sha256: string | null };
export type Version = {
  id: string; number: number; kind: "import" | "revision" | "story_edit"; story?: StoryVersion | null; parent_version_id: string | null; headline: string; duration_s: number; source_start: number; source_end: number;
  start_k: number; end_k: number; sha256: string; created_at: string; media_url: string; approval: Approval; summary: Summary; operations: Op[]; review_flags: { code: string; text: string }[];
  change_note: string; first_line: string | null; last_line: string | null; revision_id: string | null; watermark?: VersionWatermark;
  provenance?: Provenance | null; recommendations?: Recommendation[] | null; editorial_notes?: Record<string, string> | null; render_wall_s?: number | null;
};
export type Provenance = {
  contract: string; transcription?: { component: string; model?: string; device?: string; reused?: boolean }; candidates?: { component: string; n?: number; note?: string };
  selection: { by: "claude" | "local" | "owner"; runner?: string; model?: string; model_declared?: string; prompt_version?: string; origin?: string; local_candidate_id?: number | null; candidate_id?: number | null; attempt?: number; rank?: number;
    reused_from?: { run_id: string; attempt: number }; reported_duration_s?: number | null; reported_tokens?: number | null };
  boundaries?: { proposed?: Record<string, number>; validated_plan?: { start_s: number; end_s: number; duration_s: number }; adjusted_by?: string };
  headline?: { by: string; model?: string; model_declared?: string; favorite_used?: boolean; substituted?: { claude_favorite: string | null; reason: string; used: string } };
  render?: { preset?: string }; verification?: { component: string }; assessment?: { model: string; rubric: string }; revised_by?: { revision_id?: string | null; operations?: unknown[]; kind?: string };
};
export type Recommendation = { kind: string; what: string; at_s: number | null; why: string; status: "applied" | "awaiting_owner" | "unsupported" | "blocked"; detail: string; technique_id?: string; asset_id?: string };
export type Op = { op: string; args: Record<string, unknown>; source: string; resolved: { note?: string } };
export type Warning = { code: string; kind: string; blocking: boolean; text: string };
export type Issue = { kind: string; text: string; suggestions: string[]; clause: string };
export type Interpretation = {
  status: "ready" | "needs_clarification" | "unsupported" | "needs_choice"; interpreter: string; instruction: string; operations: Op[]; unsupported: { topic: string; text: string; reason: string }[];
  issues: Issue[]; pending: { kind: string; direction?: string; source?: string; set_id?: string }[]; partial: boolean; notes: string[];
  questions: string[]; changes: { field: string; from: string; to: string }[]; warnings: Warning[]; blockers: Warning[]; preserved: string[];
  expected: { duration_s: number; previous_duration_s: number; start: number; end: number; first_line: string; last_line: string; headline: string; start_k: number; end_k: number } | null;
};
export type JobEvent = { ts: string; kind: string; data: Record<string, unknown> };
export type Job = { id: string; kind: string; status: string; resource: string; attempts: number; created_at: string; started_at: string | null; finished_at: string | null; error: { code: string; message: string; stage?: string } | null; events?: JobEvent[]; stage?: string | null };
export type HeadlineOption = { id: string; text: string; approach: string; evidence: number[]; why: string; readability: string | null; warnings: string[]; recommended: boolean; state: "proposed" | "selected" | "rendered" | "approved"; rendered_in: number[]; approved_in: number[] };
export type HeadlineSet = { id: string; status: "ok" | "partial" | "failed" | "model_unavailable"; model: string | null; direction: string; payoff: string; message: string; created_at: string; version_id: string; revision_id: string | null; rejected: { text?: string; reasons?: string[] }[]; options: HeadlineOption[] };
export type Revision = { headline_set?: HeadlineSet | null; id: string; base_version_id: string; instruction: string; status: string; interpreter: string; interpretation: Interpretation | null; result_version_id: string | null; error: { code: string; message: string } | null; created_at: string; job: Job | null };
export type Comment = { id: string; version_id: string; t_start: number; t_end: number | null; body: string; created_at: string };
export type Line = { k: number; start: number; end: number; speaker: string; text: string };
export type AspectView = { key: string; label: string; max: number; awarded: number | null; status: "assessed" | "not_assessed" | "requires_human_review"; method: string; evidence: string[]; explanation: string; deductions: string[]; confidence: string };
export type CriterionView = { key: string; label: string; max: number; awarded: number | null; assessed_max: number; status: string; aspects: AspectView[] };
export type AssessmentView = { id: string; version_id: string; file_sha256: string; rubric_version: string; source: string; method: string; awarded: number; assessed_max: number; coverage: number; status: "complete" | "provisional" | "unscored"; normalized_estimate: number | null; created_at: string; label: string; criteria?: CriterionView[]; missing?: { criterion: string; aspect: string; status: string; reason: string; max: number }[]; flags?: { advisory_flags?: string[]; mandatory_failed?: string[]; model_note?: string } };
export type ClipSummary = { assessment: AssessmentView | null; blocked: boolean; blocked_reasons: { id: string; title: string; detail: string }[]; creative_flags: string[]; id: string; code: string; role: string; headline: string; duration_s: number; version_number: number; version_count: number; state: string; summary: Summary; current_version_id: string; approval_is_test: boolean };
export type ClipDetail = {
  clip: { id: string; code: string; role: string; note: string; state: string; current_version_id: string; campaign: { id: string; name: string; marketplace: string | null; url: string | null } };
  versions: Version[]; assessments?: Record<string, AssessmentView | null>; assessment_history?: AssessmentView[]; checks: Record<string, Check[]>; comments: Comment[]; revisions: Revision[]; transcript: Line[]; owner_prefs: { owner_duration_s: [number, number] | null }; headlines: HeadlineSet[]; headline_job: Job | null;
};
export type Today = {
  counts: Record<string, number>; total_clips: number; owner_approved: number; active_jobs: Job[]; recent_failures: Job[];
  campaigns: { id: string; name: string; marketplace: string | null; platforms: string[]; clips: number }[];
  pipeline?: Record<string, number>; productions?: ProductionRunView[];
  publish?: PublishSummary & { campaigns_to_confirm: { id: string; name: string; no_requirements: boolean; unconfirmed: number; missing: string[] }[] };
};

export type CampaignRow = { id: string; key: string; name: string; marketplace: string | null; platforms: string[]; url: string | null; clips: number; notes: string };
export type LibraryVersion = { id: string; number: number; kind: string; headline: string; duration_s: number; sha256: string; created_at: string; media_url: string; approval: Approval; is_current: boolean };
export type LibraryItem = {
  id: string; code: string; role: string; status: string; status_label: string; campaign: { id: string; name: string; url: string | null } | null; current: LibraryVersion; versions: LibraryVersion[]; version_count: number;
  approved_versions: { version_id: string; number: number; is_test: boolean; decided_at: string | null; sha256: string }[]; owner_approved: boolean; summary: Summary;
};
export type Library = { items: LibraryItem[]; counts: Record<string, number>; statuses: { id: string; label: string }[] };

export type PkgCheck = { id: string; kind: "technical" | "manual"; status: "passed" | "failed" | "owner_confirmed" | "unchecked" | "unknown" | "not_applicable" | "requires_attention"; detail: string; at: string | null };
export type Pkg = {
  id: string; clip_id: string; clip_code: string; version_id: string; version_number: number; headline: string; duration_s: number; platform: string; handle: string; caption: string; hashtags: string[];
  credit: string; cta: string; file_sha256: string; status: string; needs_revalidation: boolean; requirement_version_id: string | null; approval_is_test: boolean; media_url: string; campaign_id: string;
  checks: PkgCheck[]; readiness: { ready: boolean; blockers: string[]; to_confirm: string[]; unknown: string[] };
  audio?: AudioHandoff; disclosure_plan?: DisclosurePlanT; copy_number: number; instructions: string; caption_history: { at: string; old: string; new: string; reason: string }[];
  campaign: { id: string; name: string; url: string | null };
};
export type AudioHandoff = {
  mode: string; label: string; instructions: string; blockers: string[]; needs_confirmation: boolean; nothing_published: string;
  baked: { asset_id: string; title: string; state: string; problems: string[] }[]; references: { id: string; treatment: string; note: string; trend: { title: string; artist: string | null; evidence_label: string; date_spotted: string | null } }[];
};
export type Countdown = {
  state: "not_started" | "confirmation_needed" | "running" | "due_soon" | "overdue" | "met" | "late"; deadline_at: string | null; seconds_remaining: number | null; message: string;
  timing: "on_time" | "late" | "unknown" | null; window_minutes: number | null; window_source: string | null;
};
export type PubEvent = { kind: string; at: string; data: Record<string, unknown>; note: string };
export type PubState = "ready" | "posted" | "submitted" | "accepted" | "rejected" | "paid" | "withdrawn";
export type Publication = {
  id: string; package_id: string; clip_id: string; clip_code: string; version_id: string; version_number: number; headline: string; campaign: { id: string; name: string; url: string | null }; platform: string; handle: string;
  state: PubState; post_url: string | null; posted_at: string | null; submitted_at: string | null; decided_at: string | null; rejection_reason: string | null;
  public_views: number | null; eligible_views: number | null; estimated_cents: number | null; approved_cents: number | null; settled_cents: number | null; settled_at: string | null; currency: string;
  countdown: Countdown; submission_status: string; is_test: boolean; package_status: string; events: PubEvent[]; needs_attention: string | null; created_at: string;
  final_caption: string | null; notes: string | null; submission_ref: string | null; submitted_url: string | null; evidence_notes: string | null; marketplace_ref: string | null; marketplace_feedback: string | null;
  resubmission: string | null; payment_ref: string | null; gross_cents: number | null; fee_cents: number | null; hands_on_minutes: number | null;
};
export type PlatformOption = { platform: string; available: boolean; reason: string };
export type ApprovedRow = { version_id: string; clip_id: string; clip_code: string; number: number; headline: string; duration_s: number; is_test: boolean; export_platform: string | null; has_package: boolean; media_url: string; campaign_id: string; campaign_name: string | null; platforms: PlatformOption[] };
export type PublishSummary = {
  to_prepare: number; ready: number; posted: number; submitted: number; accepted: number; rejected: number; paid: number; withdrawn: number; overdue: number; due_soon: number; window_unknown: number;
  outstanding_approved_cents: number; attention: { publication_id: string; clip_code: string; platform: string; state: string; reason: string }[];
};
export type PublishView = { approved: ApprovedRow[]; publications: Publication[]; packages: Record<string, Pkg>; summary: PublishSummary };
export type PackagePreview = {
  version_id: string; platform: string; available: boolean; reason: string; caption: string | null; unconfirmed: string[]; duration_s: number; campaign: { id: string; name: string; url: string | null };
  requirements: { id: string; label: string; value: unknown; state: string; source: string }[];
};
export type Estimate = { cents: number | null; precise: boolean; assumptions: string[]; unknown: string[]; currency: string; basis: string };
export type Money = {
  totals: { public_views: number | null; eligible_views: number | null; estimated_cents: number | null; approved_cents: number | null; settled_cents: number | null };
  realized_revenue_cents: number; costs_cents: number; profit_cents: number; active_minutes: number | null; profit_per_active_hour_cents: number | null; publication_count: number; by_state: Record<string, number>; note: string;
  recorded_minutes_publications: number | null; recorded_minutes_other: number | null; recorded_minutes_total: number | null; revenue_per_recorded_hour_cents: number | null; revenue_per_hour_note: string;
  other_currencies: { currency: string; settled_cents: number; publications: number }[]; posted_count: number; submitted_count: number; accepted_count: number; rejected_count: number; paid_count: number;
  acceptance_rate: number | null; funnel_scope: string; outstanding_accepted_cents: number | null; outstanding_accepted_count: number;
  costs: { id: number; campaign_id: string | null; kind: string; cents: number; note: string; at: string }[]; work: { id: number; campaign_id: string | null; activity: string; minutes: number; note: string; at: string }[];
};
export type Requirements = { version: number | null; version_id: string | null; rows: { field: string; label: string; value: unknown; state: string; source: string; at: string | null }[]; has_brief: boolean; missing: string[]; created_at: string | null };

export type SourceRow = { id: string; title: string; path: string; duration_s: number | null; width: number | null; height: number | null; sha256: string | null; origin: string | null; origin_url: string | null; authorized: boolean; authorization_note: string | null; authorized_at: string | null };
export type PubWarning = { id: string; label: string; text: string };
export type Readiness = { can_start: boolean; editorial?: string; missing: string[]; warnings?: PubWarning[]; source_id?: string | null; cached_transcript?: boolean; cached_note?: string | null; note?: string };
export type EditorialView = { mode: "claude"; status: string; command: string | null; repo: string | null; data_dir: string | null; pack_sha256: string | null; attempts: number; accepted_attempt: number | null;
  last_attempt: { n: number; at: string; model_declared: string; valid: boolean; errors: string[]; warnings: string[]; reused_from?: { run_id: string; attempt: number } | null; reported_duration_s?: number | null; reported_tokens?: number | null } | null;
  reusable?: { run_id: string; attempt: number; model: string } | null; sharing?: { confirmed: boolean; basis: string } | null };
export type RunStage = { id: string; label: string; status: string; started_at: string | null; elapsed_s: number | null; note?: string | null; error?: { message?: string } | null };
export type RunClip = { clip_id: string; code: string; job_id: string; version_id?: string | null; status: string; error?: { message?: string } | null; has_headline_options: boolean; headline?: string; story?: { state: "planning" | "rendering" | "ready" | "nothing" | "no_plan" | "failed"; detail: string; plan_id?: string; version_id?: string } | null; near_miss?: { path?: string; recommendation?: string; flags?: { code: string; detail?: string }[]; original_reason?: string } | null };
export type ProductionRunView = {
  id: string; campaign_id: string; status: string; stage: string | null; label: string; config: Record<string, unknown>; created_at: string; finished_at: string | null;
  prepared_reused: boolean; prepared_note: string | null; stages: RunStage[]; clips: RunClip[]; skipped: { candidate_id?: number; reason?: string; detail?: string }[];
  error: { code?: string; message?: string; stage?: string } | null; source: SourceRow; plan: { evaluated: number | null; pool_size: number | null; rejected: { candidate_id: number; reason: string }[] }; outcome: "no_clips" | "near_misses_only" | null;
  editorial?: EditorialView | null; history?: { at?: string; event: string; stage?: string; reason?: string }[];
  near_misses?: { offered: number; rendered: number; deferred: number; excluded: number; note: string; fix_required: { candidate_id: number; headline: string; mandatory: { code: string; detail?: string }[] }[]; infrastructure: { candidate_id: number; why: string }[] } | null;
};

export type StoryEdit = {
  edit_id: string; technique_id: string; start_s: number; end_s: number; beat: string; rationale: string; confidence: "low" | "medium" | "high"; params: Record<string, unknown>;
  evidence: { quote: string; cue_index: number; quote_start_s: number; quote_end_s: number; timing: string }; verification: { status: string; [k: string]: unknown };
};
export type StoryAudio = {
  music: { asset_id: string; title: string; start_s: number; level_db_under_dialogue: number; rights_state: string; why: string } | null;
  sfx: { asset_id: string; title: string; edit_id: string; t: number; db: number; rights_state?: string }[]; dialogue_only: boolean; why: string;
};
export type BrollDecision = { quote: string; kind: "illustrative" | "specific"; concept: string; when: [number, number]; why: string; decision: "footage" | "graphic" | "skip"; role: string | null; asset_id: string | null;
  chosen_sha256: string | null; reason: string | null; generation_note?: string; considered: { asset_id: string; title: string; verdict: string; reason: string; origin?: string; source_t?: number | null }[] };
export type BrollRecord = { model: string; vision_model: string; policy: { real_footage_only: boolean; generated_footage: boolean; graphics_allowed: boolean }; story_window_s: number[]; cache_dir: string; decisions: BrollDecision[];
  index: { shots: number; without_person: number; searched_window_s: number[] | null; note: string }; declined: { quote: string; reason: string }[]; proposed: number; restrained_away: { quote: string; reason: string }[]; reproducible_from: string };
export type StoryPlan = {
  plan_id: string; created_at: string; target_version_id: string; catalog_version: string; duration_s: number; planner: { kind: string; model?: string };
  edits: StoryEdit[]; dropped: { technique_id: string; quote: string; reason: string }[]; audio: StoryAudio; absence: { reason: string } | null;
  validation: { ok: boolean; problems: string[]; warnings: string[] };
  revision?: { from_plan_id: string; instruction: string; state: string; applied: number; report: RevisionRow[] };
  broll?: BrollRecord;
  preferences?: { version: string; applied: { kind: string; scope: string; scope_key: string; effect: string }[] };
};
export type RevisionRow = { op: string; args: Record<string, unknown>; status: "applied" | "refused"; reason: string };
export type StoryOp = { op: string; [k: string]: unknown };
export type ReviseResult = {
  interpretation: { operations: StoryOp[]; routed: { kind: string; clause: string; note?: string }[]; unmapped: { clause: string; why: string }[]; questions: { clause: string; question: string }[]; interpreter: string };
  report: RevisionRow[]; applied: number; validation: { ok: boolean; problems: string[]; warnings: string[] }; state: string; plan_id: string | null; preview?: boolean; plan?: StoryPlan | null;
  proposed_preferences: StoryPref[];
};
export type StoryPref = { id: string; scope: string; scope_key: string; kind: string; label: string; value: number | boolean; text: string; status: "proposed" | "confirmed" | "declined" | "retired"; basis: string; signal_count: number };
export type StoryPrefs = { preferences: StoryPref[]; scopes: string[]; kinds: Record<string, string>; version: string; note: string };
export type StoryRender = Job & { plan_id: string; variant: "visuals" | "audio" | "visuals_audio"; version_id: string };
export type StoryPlans = { plans: StoryPlan[]; job: Job | null; renders: StoryRender[]; category: string | null; preferences: { version: string; kinds: Record<string, { value: number | boolean; pref_id: string; scope: string; scope_key: string }> } };
export type StoryVersion = {
  plan_id: string; variant: "visuals" | "audio" | "visuals_audio"; catalog_version: string; applied_edits: (Partial<StoryEdit> & { edit_id: string; technique_id: string; verified?: boolean | null; verification_reason?: string })[]; music_used: { asset_id: string; title: string; rights_state?: string }[]; sfx_used: unknown[];
  audio_measurement: Record<string, unknown> | null; rights_log: unknown[]; verification: { method: string; all_verified: boolean | null; edits: { edit_id: string; verified: boolean | null; reason: string }[] } | null;
};
export type Technique = { id: string; name: string; status: string; purpose: string };

export type SourceLeadRow = { id: string; kind: "channel" | "video" | "direct_asset" | "shared_file" | "profile"; platform: string | null; url: string; label: string | null; status: string; eligibility: string | null; detail: Record<string, unknown>; found_in: string | null; source_id: string | null };
export type IntakeReport = {
  campaign: { id: string; name: string; url: string | null }; pages: Record<string, { url: string; state: string; detail: string } | null>; requested: Record<string, boolean>; suggest_requirements_url: string | null;
  rules: { field: string; label: string; value: unknown; state: string; source: string }[]; requirement_version: number | null; leads: SourceLeadRow[]; sources: { id: string; title: string; authorized: boolean }[];
  third_party_clips_seen: number; reference_materials: { count: number; visible: boolean } | null; conflicts: unknown[]; problems: { url: string; message: string }[]; next: { code: string; text: string }; notes: string[]; has_intake?: boolean; at?: string | null;
};

export type DisclosureComponent = {
  id: "overlay" | "caption" | "native" | "spoken" | "thumbnail"; label: string; requirement: string; who: string; guide: string; status: string; text?: string | null; seconds?: number; where?: string; how?: string[]; ui_note?: string; note?: string; condition?: string;
};
export type DisclosurePlanT = {
  platform: string; wording: { text: string | null; overlay_text?: string; overlay_seconds?: number; why?: string; legacy?: boolean; state: string; source?: string };
  components: DisclosureComponent[]; blockers: string[]; overlay_in_file: { text: string; start_s: number; end_s: number } | null; overlay_problems: string[]; overlay_layout?: string[]; caption_problem: string | null; source: string; guide_url: string; ready_to_plan: boolean;
};
export type DisclosureView = {
  choice: DisclosurePlanT["wording"]; wordings: Record<string, { label: string; needs_partner: boolean; guide: string }>; not_accepted: string[]; guide_url: string; source: string;
  overlay_seconds: { min: number; max: number; default: number }; plans: Record<string, DisclosurePlanT>;
};

export type RankComponent = { key: string; label: string; points: number; max: number; evidence: string };
export type Rank = { score: number | null; points: number; assessed_max: number; coverage: number; components: RankComponent[]; unknowns: string[]; why: string; note: string };
export type OppDetail = { status_text?: string; platforms?: string[]; platform_rates?: Record<string, { rate_per_1k_usd?: number; up_to?: boolean; min_payout_usd?: number; max_payout_usd?: number }>; category?: string; organizer?: string; launched?: string; min_payout_usd?: number; max_payout_usd?: number; health?: string[] };
export type Opportunity = {
  id: string; marketplace: string; external_id: string; url: string; name: string; brand: string | null; category: string | null;
  fields: { rate_text?: string; pool_text?: string; budget_total_cents?: number; budget_remaining_cents?: number; budget_spent_cents?: number; age_text?: string; budget_verified_on_page?: boolean };
  detail: OppDetail | null; availability: "confirmed_open" | "unresolved" | "closed" | "exhausted"; verification_status: string; first_discovered_at: string | null; last_seen_at: string | null;
  last_checked_at: string | null; last_verified_at: string | null; provenance: Record<string, { url?: string; read_at?: string; method?: string; parser?: string; title?: string }>; unknowns: string[];
  conflicts: { field: string; was?: unknown; now?: unknown; note?: string }[]; dismissed_at: string | null; dismiss_reason: string | null; imported_campaign_id: string | null; rank: Rank;
  marketplace_research?: Record<string, string | null>;
};
export type MarketplaceRow = {
  marketplace: string; name: string; support: "automated" | "manual" | "restricted" | "unsupported"; support_label: string; status: string; status_note: string; last_attempt_at: string | null; last_success_at: string | null;
  freshness: "fresh" | "stale" | "never"; listed: number | null; verified_open: number | null; error: string | null; manual_url: string | null; site: string | null;
  research: Record<string, string | null>; run: { listed?: number; new?: number; detail_read?: number; confirmed_open?: number; displayed?: number; failures?: { stage: string; error: string; name?: string }[]; excluded?: { id: string; name: string | null; reason: string }[] };
};
export type Promising = { opportunities: Opportunity[]; total: number; dismissed: Opportunity[]; dismissed_count: number; marketplaces: MarketplaceRow[]; now: string; note: string; auto_refresh_started?: boolean };

export type WmEvidence = { state: string; scope?: string; excerpt?: string; source?: string; method?: string; observed_at?: string; extracted?: boolean; confirmed?: boolean };
export type WmStatus = {
  state: "required" | "optional" | "prohibited" | "unknown" | "conflict"; confirmed: boolean; platform: string | null; scope: string; evidence: WmEvidence[]; conflicts: { kind: string; detail: string }[]; source: string;
  requirement_version: number | null; explicit: boolean; label: string; blocks_publication: boolean; needs_check: boolean;
  asset: { platform: string; path?: string; available: boolean; sha256?: string | null; built_in?: boolean }; assets: { platform: string; path: string; available: boolean; sha256?: string | null; built_in?: boolean }[];
};
export type WatermarkView = { campaign: WmStatus; overall: WmStatus; platforms: Record<string, WmStatus>; stored_rule: { value: { default?: string; platforms?: Record<string, string>; evidence?: WmEvidence[] }; state: string; source?: string } | null; warnings: PubWarning[]; states: string[]; labels: Record<string, string>; disclosure: { choice: { text?: string | null; overlay_text?: string | null } } };
export type VersionWatermark = {
  treatment: "mark" | "none"; legacy: boolean; rendered_for: string | null; destination: string | null; rule: string; rule_confirmed: boolean; state: string; ok: boolean; blocks_ready_to_post: boolean; label: string; detail: string;
  measurement: { status: string; detail: string } | null; proof: { video_md5_final?: string; video_md5_engine_render?: string } | null; disclosure: { state: string; label: string; blocks: boolean; detail: string };
};
