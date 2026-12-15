"""SQLAlchemy tables. Versions, checks, approvals and audit rows are insert-only (enforced below); everything else is state."""
from __future__ import annotations
import json
from datetime import datetime, timezone
from sqlalchemy import (Boolean, Column, DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint, event)
from sqlalchemy.orm import DeclarativeBase, relationship


def now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Base(DeclarativeBase):
    pass


class Campaign(Base):
    __tablename__ = "campaign"
    id = Column(String, primary_key=True)
    key = Column(String, unique=True, nullable=False)
    name = Column(String, nullable=False)
    marketplace = Column(String)
    platforms_json = Column(Text, default="[]")
    notes = Column(Text, default="")
    url = Column(String)                               # the original marketplace page; shown as "Open campaign". Never invented: null until known.
    created_at = Column(DateTime, default=now)


class Source(Base):
    __tablename__ = "source"
    id = Column(String, primary_key=True)
    campaign_id = Column(String, ForeignKey("campaign.id"), nullable=False)
    profile = Column(String, nullable=False)          # engine adapter profile id
    path = Column(String, nullable=False)
    duration_s = Column(Float)
    created_at = Column(DateTime, default=now)
    title = Column(String)
    origin = Column(String)                            # local_file | campaign_link (a link listed in the brief; the owner supplies the file)
    origin_url = Column(String)
    sha256 = Column(String)
    width = Column(Integer)
    height = Column(Integer)
    authorized = Column(Boolean, default=False)        # the OWNER confirmed this footage is authorised for this campaign. Relevance is not authorization.
    authorization_note = Column(Text)
    authorized_at = Column(DateTime)


class TranscriptLine(Base):
    __tablename__ = "transcript_line"
    source_id = Column(String, ForeignKey("source.id"), primary_key=True)
    k = Column(Integer, primary_key=True)
    start = Column(Float, nullable=False)
    end = Column(Float, nullable=False)
    speaker = Column(String)
    text = Column(Text, nullable=False)


class Clip(Base):
    __tablename__ = "clip"
    id = Column(String, primary_key=True)
    campaign_id = Column(String, ForeignKey("campaign.id"), nullable=False)
    source_id = Column(String, ForeignKey("source.id"), nullable=False)
    code = Column(String, nullable=False)              # owner-facing label, e.g. P05
    role = Column(String, default="main")
    note = Column(Text, default="")
    created_at = Column(DateTime, default=now)
    versions = relationship("ClipVersion", order_by="ClipVersion.number", back_populates="clip")
    __table_args__ = (UniqueConstraint("campaign_id", "code"),)


class ClipVersion(Base):
    __tablename__ = "clip_version"
    id = Column(String, primary_key=True)
    clip_id = Column(String, ForeignKey("clip.id"), nullable=False)
    number = Column(Integer, nullable=False)
    parent_version_id = Column(String, ForeignKey("clip_version.id"))
    kind = Column(String, nullable=False)              # import | revision
    spec_json = Column(Text, nullable=False)           # the edit specification this file was rendered from
    spec_hash = Column(String, nullable=False)
    mp4_path = Column(String, nullable=False)          # absolute path of the exact file
    engine_dir = Column(String)                        # absolute path of the engine render folder (captions, cards, visual check)
    sha256 = Column(String, nullable=False)
    bytes = Column(Integer)
    duration_s = Column(Float, nullable=False)
    source_start = Column(Float, nullable=False)
    source_end = Column(Float, nullable=False)
    headline = Column(String, nullable=False)
    meta_json = Column(Text, default="{}")             # plan, engine commits, preset sha, applied operations, revision id
    created_at = Column(DateTime, default=now)
    clip = relationship("Clip", back_populates="versions")
    __table_args__ = (UniqueConstraint("clip_id", "spec_hash"), UniqueConstraint("clip_id", "number"))

    @property
    def spec(self): return json.loads(self.spec_json)
    @property
    def meta(self): return json.loads(self.meta_json or "{}")


class CheckResult(Base):
    __tablename__ = "check_result"
    id = Column(Integer, primary_key=True, autoincrement=True)
    version_id = Column(String, ForeignKey("clip_version.id"), nullable=False, index=True)
    run_id = Column(String, nullable=False)            # one verification run = one run_id; the newest run is current
    check_id = Column(String, nullable=False)
    title = Column(String, nullable=False)
    severity = Column(String, nullable=False)          # mandatory | advisory
    status = Column(String, nullable=False)            # pass | fail | warn | unchecked
    detail = Column(Text, default="")
    evidence_json = Column(Text, default="{}")
    sha256 = Column(String, nullable=False)            # the file hash this run measured
    created_at = Column(DateTime, default=now)


class Comment(Base):
    __tablename__ = "comment"
    id = Column(String, primary_key=True)
    clip_id = Column(String, ForeignKey("clip.id"), nullable=False, index=True)
    version_id = Column(String, ForeignKey("clip_version.id"), nullable=False)
    t_start = Column(Float, nullable=False)            # seconds into the version's own timeline
    t_end = Column(Float)
    body = Column(Text, nullable=False)
    created_at = Column(DateTime, default=now)


class RevisionRequest(Base):
    __tablename__ = "revision_request"
    id = Column(String, primary_key=True)
    clip_id = Column(String, ForeignKey("clip.id"), nullable=False, index=True)
    base_version_id = Column(String, ForeignKey("clip_version.id"), nullable=False)
    instruction = Column(Text, nullable=False)
    comment_ids_json = Column(Text, default="[]")
    interpretation_json = Column(Text)
    interpreter = Column(String)
    status = Column(String, nullable=False)            # interpreting | awaiting_confirmation | needs_clarification | unsupported | queued | running | completed | failed | cancelled
    spec_hash = Column(String)
    job_id = Column(String)
    result_version_id = Column(String)
    error_json = Column(Text)
    created_at = Column(DateTime, default=now)
    confirmed_at = Column(DateTime)
    completed_at = Column(DateTime)


class Job(Base):
    __tablename__ = "job"
    id = Column(String, primary_key=True)
    kind = Column(String, nullable=False)              # render_revision | verify_version | interpret
    status = Column(String, nullable=False, index=True)  # queued | running | succeeded | failed | cancelled | interrupted
    idempotency_key = Column(String, unique=True)
    subject_type = Column(String)
    subject_id = Column(String)
    resource = Column(String, default="cpu")           # gpu | cpu: one running gpu job at a time
    priority = Column(Integer, default=0)              # lower runs first: short revision jobs before long discovery jobs
    input_json = Column(Text, nullable=False)
    result_json = Column(Text)
    error_json = Column(Text)
    attempts = Column(Integer, default=0)
    max_attempts = Column(Integer, default=2)
    lease_owner = Column(String)
    lease_expires_at = Column(DateTime)
    created_at = Column(DateTime, default=now)
    started_at = Column(DateTime)
    finished_at = Column(DateTime)


class JobEvent(Base):
    __tablename__ = "job_event"
    id = Column(Integer, primary_key=True, autoincrement=True)
    job_id = Column(String, ForeignKey("job.id"), nullable=False, index=True)
    ts = Column(DateTime, default=now)
    kind = Column(String, nullable=False)
    data_json = Column(Text, default="{}")


class Approval(Base):
    """A decision about one exact version file. Never copied to another version. Approving does not publish."""
    __tablename__ = "approval"
    id = Column(String, primary_key=True)
    version_id = Column(String, ForeignKey("clip_version.id"), nullable=False, index=True)
    decision = Column(String, nullable=False)          # approve | reject | defer
    sha256 = Column(String, nullable=False)            # file hash at the moment of the decision
    acknowledged_json = Column(Text, default="[]")     # advisory items the owner explicitly accepted (e.g. owner_preference_duration)
    note = Column(Text, default="")
    is_test = Column(Boolean, default=False)           # a clearly labelled test record, never counted as an owner approval
    decided_at = Column(DateTime, default=now)


class HeadlineSet(Base):
    """One generation of headline options for a clip (all versions of a clip share its transcript). Options are proposals: choosing one makes a revision."""
    __tablename__ = "headline_set"
    id = Column(String, primary_key=True)
    clip_id = Column(String, ForeignKey("clip.id"), nullable=False, index=True)
    version_id = Column(String, ForeignKey("clip_version.id"), nullable=False)   # the version whose headline was "current" when generated
    direction = Column(String, default="")             # the owner's optional creative direction (data)
    model = Column(String)
    status = Column(String, nullable=False)            # ok | partial | failed | model_unavailable
    payoff = Column(Text, default="")
    message = Column(Text, default="")
    rejected_json = Column(Text, default="[]")         # candidates that failed the checks, with reasons (transparency)
    job_id = Column(String)
    revision_id = Column(String)                       # set when generated for a natural-language revision request
    created_at = Column(DateTime, default=now)


class HeadlineOption(Base):
    __tablename__ = "headline_option"
    id = Column(String, primary_key=True)
    set_id = Column(String, ForeignKey("headline_set.id"), nullable=False, index=True)
    clip_id = Column(String, ForeignKey("clip.id"), nullable=False, index=True)
    position = Column(Integer, nullable=False)
    text = Column(String, nullable=False)
    approach = Column(String)
    evidence_json = Column(Text, default="[]")         # transcript line numbers that state the facts the headline relies on
    why = Column(Text, default="")
    readability = Column(String)
    warnings_json = Column(Text, default="[]")
    recommended = Column(Boolean, default=False)       # the AI's pick; the owner decides
    selected_at = Column(DateTime)                     # the owner chose it (proposed -> selected); rendered/approved are derived from versions
    selected_revision_id = Column(String)


class FeedbackEvent(Base):
    """Structured owner feedback, kept so recurring requests can be counted later. Nothing here changes production behaviour."""
    __tablename__ = "feedback_event"
    id = Column(Integer, primary_key=True, autoincrement=True)
    revision_id = Column(String, ForeignKey("revision_request.id"))
    clip_id = Column(String, ForeignKey("clip.id"))
    campaign_id = Column(String, ForeignKey("campaign.id"))
    scope = Column(String, nullable=False)             # clip | campaign | general (owner picks; default clip)
    category = Column(String, nullable=False)          # trim_start | trim_end | headline | ... | unsupported:<topic>
    supported = Column(Boolean, default=True)
    text = Column(Text, default="")
    created_at = Column(DateTime, default=now)


class AuditEvent(Base):
    __tablename__ = "audit_event"
    id = Column(Integer, primary_key=True, autoincrement=True)
    ts = Column(DateTime, default=now)
    actor = Column(String, default="owner")
    action = Column(String, nullable=False)
    subject_type = Column(String)
    subject_id = Column(String)
    data_json = Column(Text, default="{}")


class ProductionRun(Base):
    """One owner-started production: discover moments in an authorised source, render clips, register them for review. Stages run as separate persisted jobs."""
    __tablename__ = "production_run"
    id = Column(String, primary_key=True)              # run_<10 hex>; also the engine profile id
    campaign_id = Column(String, ForeignKey("campaign.id"), nullable=False, index=True)
    source_id = Column(String, ForeignKey("source.id"), nullable=False, index=True)
    status = Column(String, nullable=False, default="queued")   # queued | running | completed | failed | cancelled
    stage = Column(String)                             # prepare | select | plan | import | render
    config_json = Column(Text, nullable=False)
    label = Column(String, default="")                 # e.g. "integration test"
    prepared_reused = Column(Boolean, default=False)
    prepared_note = Column(Text)
    result_json = Column(Text)
    error_json = Column(Text)
    created_at = Column(DateTime, default=now)
    started_at = Column(DateTime)
    finished_at = Column(DateTime)


class RequirementVersion(Base):
    """One immutable snapshot of what is known about a campaign's rules. Every field carries provenance (public_listing | extracted | owner_confirmed | owner_preference | unknown).
    A refresh or re-import adds a new version; it never edits or erases an older one, and never overwrites an owner-confirmed field."""
    __tablename__ = "requirement_version"
    id = Column(String, primary_key=True)
    campaign_id = Column(String, ForeignKey("campaign.id"), nullable=False, index=True)
    number = Column(Integer, nullable=False)
    fields_json = Column(Text, nullable=False)         # {field: {value, state, source, at}}
    brief_text = Column(Text)                          # the pasted or imported brief, preserved verbatim (untrusted data)
    brief_sha256 = Column(String)
    reason = Column(String, default="")
    created_at = Column(DateTime, default=now)
    __table_args__ = (UniqueConstraint("campaign_id", "number"),)


class PostingPackage(Base):
    """Everything the owner needs to post one exact, approved version to one platform account by hand. Pinned: it never follows a later version or a changed brief."""
    __tablename__ = "posting_package"
    id = Column(String, primary_key=True)
    clip_id = Column(String, ForeignKey("clip.id"), nullable=False, index=True)
    version_id = Column(String, ForeignKey("clip_version.id"), nullable=False, index=True)
    approval_id = Column(String, ForeignKey("approval.id"), nullable=False)
    campaign_id = Column(String, ForeignKey("campaign.id"), nullable=False)
    requirement_version_id = Column(String, ForeignKey("requirement_version.id"))
    platform = Column(String, nullable=False)
    handle = Column(String, nullable=False)
    file_path = Column(String, nullable=False)
    file_sha256 = Column(String, nullable=False)
    caption = Column(Text, nullable=False)
    hashtags_json = Column(Text, default="[]")
    credit = Column(String, default="")
    cta = Column(String, default="")
    disclosure_json = Column(Text, default="{}")
    status = Column(String, default="ready")           # ready | superseded | withdrawn
    needs_revalidation = Column(Boolean, default=False)  # the campaign's requirements changed after this package was made
    copy_number = Column(Integer, nullable=False, default=1, server_default="1")   # 1 normally; higher only for an explicitly authorised additional publication of the same version to the same account
    created_at = Column(DateTime, default=now)


class PackageCheck(Base):
    """Insert-only. The latest row per (package, check) is current. technical = measured by the app; manual = confirmed by the owner."""
    __tablename__ = "package_check"
    id = Column(Integer, primary_key=True, autoincrement=True)
    package_id = Column(String, ForeignKey("posting_package.id"), nullable=False, index=True)
    check_id = Column(String, nullable=False)
    kind = Column(String, nullable=False)              # technical | manual
    status = Column(String, nullable=False)            # passed|failed|owner_confirmed|unchecked|unknown|not_applicable|requires_attention
    detail = Column(Text, default="")
    requirement_version_id = Column(String)
    created_at = Column(DateTime, default=now)


class Publication(Base):
    """What happened to one package after the owner handed it off: posted by hand, submitted by hand, decided by the campaign, paid. All figures are entered by the owner;
    a missing figure is NULL, never zero. Changes are recorded as PublicationEvent rows."""
    __tablename__ = "publication"
    id = Column(String, primary_key=True)
    package_id = Column(String, ForeignKey("posting_package.id"), nullable=False, unique=True)
    clip_id = Column(String, ForeignKey("clip.id"), nullable=False, index=True)
    version_id = Column(String, ForeignKey("clip_version.id"), nullable=False)
    campaign_id = Column(String, ForeignKey("campaign.id"), nullable=False, index=True)
    platform = Column(String, nullable=False)
    handle = Column(String, nullable=False)
    state = Column(String, nullable=False, default="ready")   # ready | posted | submitted | accepted | rejected | paid | withdrawn
    post_url = Column(String)
    posted_at = Column(DateTime)                       # UTC
    submitted_at = Column(DateTime)
    deadline_at = Column(DateTime)                     # only when a confirmed requirement defines a window
    decided_at = Column(DateTime)
    rejection_reason = Column(Text)
    public_views = Column(Integer)
    eligible_views = Column(Integer)
    estimated_cents = Column(Integer)
    approved_cents = Column(Integer)
    settled_cents = Column(Integer)
    settled_at = Column(DateTime)
    currency = Column(String, default="USD")
    final_caption = Column(Text)                       # the caption actually used when the owner posted (the package caption is only the suggestion)
    notes = Column(Text)
    submission_ref = Column(String)                    # the marketplace's own reference for the submission, when it gives one
    submitted_url = Column(String)
    evidence_notes = Column(Text)
    window_minutes = Column(Float)                     # the submission window in force when it was posted, with where it came from (NULL = unknown, no deadline)
    window_source = Column(String)
    window_requirement_version_id = Column(String)
    marketplace_ref = Column(String)
    marketplace_feedback = Column(Text)
    resubmission = Column(String)                      # yes | no | unknown, after a rejection
    payment_ref = Column(String)
    gross_cents = Column(Integer)
    fee_cents = Column(Integer)
    hands_on_minutes = Column(Float)                   # one editable total per publication; NULL = not entered
    created_at = Column(DateTime, default=now)


class PublicationEvent(Base):
    """Insert-only history of every change to a publication, including corrections (old value, new value, reason)."""
    __tablename__ = "publication_event"
    id = Column(Integer, primary_key=True, autoincrement=True)
    publication_id = Column(String, ForeignKey("publication.id"), nullable=False, index=True)
    kind = Column(String, nullable=False)              # created | posted | submitted | accepted | rejected | paid | metrics | correction
    at = Column(DateTime, default=now)
    data_json = Column(Text, default="{}")
    note = Column(Text, default="")


class CampaignObservation(Base):
    """One owner-triggered read of a campaign's public page: what it said (parsed fields, original text), when, and how it differs from the previous successful read. A failed read is
    recorded too (ok = False) and changes nothing else. Insert-only."""
    __tablename__ = "campaign_observation"
    id = Column(Integer, primary_key=True, autoincrement=True)
    campaign_id = Column(String, ForeignKey("campaign.id"), nullable=False, index=True)
    observed_at = Column(DateTime, default=now)
    ok = Column(Boolean, nullable=False)
    error_code = Column(String)
    error = Column(Text)
    source_url = Column(String)
    text_sha256 = Column(String)
    listing_json = Column(Text, default="{}")
    diff_json = Column(Text, default="[]")
    page_text = Column(Text)                           # untrusted data, kept exactly as read (size-limited)


class Opportunity(Base):
    """A campaign seen on a marketplace's PUBLIC listing, kept separate from the owner's own campaigns until imported. Unknown stays unknown (never guessed); every value says how and when it was read."""
    __tablename__ = "opportunity"
    id = Column(String, primary_key=True)
    marketplace = Column(String, nullable=False, index=True)
    external_id = Column(String, nullable=False)                         # the marketplace's own campaign id
    url = Column(String, nullable=False)                                  # direct listing URL, canonical (no tracking parameters)
    name = Column(String, nullable=False)
    brand = Column(String)
    category = Column(String)
    fields_json = Column(Text, default="{}")                              # normalised + marketplace-specific values read from the listing / detail page
    provenance_json = Column(Text, default="{}")                          # method, urls read, when, parser version
    unknowns_json = Column(Text, default="[]")
    conflicts_json = Column(Text, default="[]")
    score_json = Column(Text, default="{}")                               # explainable ranking components
    verification_status = Column(String, nullable=False, default="listed")   # listed | detail_read | closed | exhausted | unreachable
    availability = Column(String, nullable=False, default="unresolved")     # confirmed_open | unresolved | closed | exhausted
    first_discovered_at = Column(DateTime, default=now)
    last_seen_at = Column(DateTime)
    last_checked_at = Column(DateTime)
    last_verified_at = Column(DateTime)
    dismissed_at = Column(DateTime)
    dismiss_reason = Column(String)
    imported_campaign_id = Column(String)
    __table_args__ = (UniqueConstraint("marketplace", "external_id", name="uq_opportunity_marketplace_external"),)


class MarketplaceStatus(Base):
    """One row per marketplace the Today page knows about: what support exists (automated public retrieval, manual only, unsupported, restricted by its terms), the research behind that, and the
    outcome of the last attempt. 'none found' and 'could not check' are different states."""
    __tablename__ = "marketplace_status"
    marketplace = Column(String, primary_key=True)
    name = Column(String, nullable=False)
    support = Column(String, nullable=False)                              # automated | manual | unsupported | restricted
    status = Column(String, nullable=False, default="unchecked")          # unchecked | checking | checked | no_open | failed | stale
    method = Column(String)
    last_attempt_at = Column(DateTime)
    last_success_at = Column(DateTime)
    listed = Column(Integer)
    verified_open = Column(Integer)
    error = Column(Text)
    research_json = Column(Text, default="{}")
    run_json = Column(Text, default="{}")


class WorkLog(Base):
    """Active owner time, entered by the owner. Without entries, hands-on time is reported as unknown, not estimated."""
    __tablename__ = "work_log"
    id = Column(Integer, primary_key=True, autoincrement=True)
    campaign_id = Column(String, ForeignKey("campaign.id"), index=True)
    clip_id = Column(String, ForeignKey("clip.id"))
    activity = Column(String, nullable=False)
    minutes = Column(Float, nullable=False)
    note = Column(Text, default="")
    at = Column(DateTime, default=now)


class CostEntry(Base):
    """A real cost the owner paid. Revenue is not profit: profit subtracts these."""
    __tablename__ = "cost_entry"
    id = Column(Integer, primary_key=True, autoincrement=True)
    campaign_id = Column(String, ForeignKey("campaign.id"), index=True)
    kind = Column(String, nullable=False)
    cents = Column(Integer, nullable=False)
    note = Column(Text, default="")
    at = Column(DateTime, default=now)


class Assessment(Base):
    """One editorial assessment of one exact version (file hash) under one rubric version. Insert-only: a reassessment or an owner check adds a row, history is kept."""
    __tablename__ = "assessment"
    id = Column(String, primary_key=True)
    clip_id = Column(String, ForeignKey("clip.id"), nullable=False, index=True)
    version_id = Column(String, ForeignKey("clip_version.id"), nullable=False, index=True)
    file_sha256 = Column(String, nullable=False)
    rubric_version = Column(String, nullable=False)
    source = Column(String, nullable=False)            # auto | owner_check
    method = Column(String, nullable=False)            # e.g. "rules + local model gpt-oss:20b"
    awarded = Column(Float, nullable=False)
    assessed_max = Column(Float, nullable=False)
    coverage = Column(Float, nullable=False)
    status = Column(String, nullable=False)            # complete | provisional | unscored
    normalized = Column(Float)                         # provisional estimate only; never presented as a complete score
    criteria_json = Column(Text, nullable=False)       # criterion -> aspect breakdown with evidence
    missing_json = Column(Text, default="[]")
    flags_json = Column(Text, default="{}")            # editorial flags (advisory checks) and measurements used
    supersedes_id = Column(String)
    created_at = Column(DateTime, default=now)


class Asset(Base):
    """A reusable renderable asset (music, sound effect, image, graphic...). Rights are explicit and default to UNKNOWN; license permission and campaign permission are separate records."""
    __tablename__ = "asset"
    id = Column(String, primary_key=True)
    type = Column(String, nullable=False, index=True)       # music | sfx | photo | broll | graphic | overlay | reaction | campaign_asset | watermark
    title = Column(String, nullable=False)
    creator = Column(String)
    source_url = Column(String)
    source_ref = Column(String)                             # original source reference when there is no URL (e.g. "generated by scripts/audio_experiment.py")
    acquired_at = Column(String)
    file_path = Column(String, nullable=False)              # absolute or project-relative
    sha256 = Column(String, nullable=False, unique=True)
    bytes = Column(Integer)
    duration_s = Column(Float)
    format = Column(String)
    origin = Column(String, default="third_party")          # third_party | original (made by this project, with creation_method)
    creation_method = Column(Text)
    license_name = Column(String)
    license_source = Column(String)
    license_evidence = Column(Text)                         # retained locally: text of the licence statement and where it came from
    commercial_use = Column(String, default="unknown")      # yes | no | unknown
    sync_permission = Column(String, default="unknown")
    modification_permission = Column(String, default="unknown")
    attribution_required = Column(String, default="unknown")
    attribution_text = Column(Text)
    has_lyrics = Column(String, default="unknown")           # yes | no | unknown (a dialogue-first mix needs an instrumental bed)
    platform_scope = Column(String)
    geo_restrictions = Column(String)
    campaign_restrictions = Column(Text)
    content_id_info = Column(Text)
    expires_at = Column(String)
    last_verified_at = Column(DateTime)
    owner_confirmed = Column(Boolean, default=False)
    use_scope = Column(String, default="experiment")        # experiment (local previews only) | publication (owner says it is fit for real posts)
    mood = Column(String)
    purposes_json = Column(Text, default="[]")
    notes = Column(Text, default="")
    archived_at = Column(String)                            # set = hidden from default browsing and from every recommendation; the file, hash, rights record and every version that used it stay
    archive_reason = Column(Text)
    created_at = Column(DateTime, default=now)


class AssetClearance(Base):
    """Per-campaign clearance of an asset: what the CAMPAIGN permits, independent of what the licence permits."""
    __tablename__ = "asset_clearance"
    id = Column(String, primary_key=True)
    asset_id = Column(String, ForeignKey("asset.id"), nullable=False, index=True)
    campaign_id = Column(String, ForeignKey("campaign.id"), nullable=False, index=True)
    status = Column(String, nullable=False)                 # cleared | not_cleared | unknown | prohibited
    evidence = Column(Text, default="")
    created_at = Column(DateTime, default=now)               # insert-only history; the newest row per (asset, campaign) is current


class TrendReference(Base):
    """An audio or style trend the owner noticed. A reference, never a file: it cannot be rendered into a video."""
    __tablename__ = "trend_reference"
    id = Column(String, primary_key=True)
    title = Column(String, nullable=False)
    artist = Column(String)
    url = Column(String)
    platform = Column(String, default="Instagram")
    date_spotted = Column(String)
    date_checked = Column(String)
    mood = Column(String)
    suggested_use = Column(Text)
    evidence_kind = Column(String, default="unknown")       # verified_current | owner_observed | previously_observed | stylistic | unknown
    evidence_note = Column(Text)
    popularity_evidence = Column(Text)
    owner_note = Column(Text)
    rights_status = Column(String, default="unknown")       # unknown | in_app_only | licensed_by_owner | not_cleared
    campaign_ids_json = Column(Text, default="[]")
    notes = Column(Text, default="")
    created_at = Column(DateTime, default=now)
    updated_at = Column(DateTime, default=now)


class StoryPlan(Base):
    """A proposed Story Edit plan for one exact version. Insert-only: what was PROPOSED. What was APPLIED is recorded on the version a render produces."""
    __tablename__ = "story_plan"
    id = Column(String, primary_key=True)
    clip_id = Column(String, ForeignKey("clip.id"), nullable=False, index=True)
    base_version_id = Column(String, ForeignKey("clip_version.id"), nullable=False, index=True)
    catalog_version = Column(String, nullable=False)
    planner = Column(String)                                # model | rules | owner
    model = Column(String)
    plan_json = Column(Text, nullable=False)
    created_at = Column(DateTime, default=now)


class StoryPreference(Base):
    """An owner Story Edit preference. 'proposed' rows are the system's suggestion from repeated owner changes and do NOTHING until the owner confirms them with a scope;
    'confirmed' rows shape later plans (and the version of the confirmed set is recorded on every production job); 'declined' / 'retired' rows stay as history."""
    __tablename__ = "story_preference"
    id = Column(String, primary_key=True)
    scope = Column(String, nullable=False)                  # global | campaign | content_category | editorial_preset
    scope_key = Column(String, nullable=False, default="")  # campaign id | category | preset id | '' for global
    kind = Column(String, nullable=False)                   # music_level_db_offset | zoom_factor | music_off | sfx_off | cutaway_off | ending_clean
    value_json = Column(Text, nullable=False)
    status = Column(String, nullable=False)                 # proposed | confirmed | declined | retired
    basis = Column(Text, default="")
    signal_count = Column(Integer, default=0)
    created_at = Column(DateTime, default=now)
    decided_at = Column(DateTime)


class StoryPreferenceSignal(Base):
    """One owner change to a Story Edit plan that might be a recurring taste. Insert-only evidence; it never changes anything by itself."""
    __tablename__ = "story_preference_signal"
    id = Column(String, primary_key=True)
    clip_id = Column(String, ForeignKey("clip.id"), nullable=False)
    plan_id = Column(String)
    kind = Column(String, nullable=False, index=True)
    value_json = Column(Text, nullable=False)
    campaign_id = Column(String)
    category = Column(String)
    preset = Column(String)
    created_at = Column(DateTime, default=now)


class ClipCategory(Base):
    """The owner's own label for what kind of clip this is (numbers, advice, story...), used only to scope preferences."""
    __tablename__ = "clip_category"
    clip_id = Column(String, ForeignKey("clip.id"), primary_key=True)
    category = Column(String, nullable=False)
    updated_at = Column(DateTime, default=now)


class ClipAudioReference(Base):
    """A trend reference attached to an exact version for the manual in-app audio handoff. Audio is NOT in the file; the owner adds it in the platform app if the account and campaign allow."""
    __tablename__ = "clip_audio_reference"
    id = Column(String, primary_key=True)
    version_id = Column(String, ForeignKey("clip_version.id"), nullable=False, index=True)
    trend_id = Column(String, ForeignKey("trend_reference.id"), nullable=False)
    treatment = Column(String, nullable=False)              # suggested_manual | reference_only
    note = Column(Text, default="")
    created_at = Column(DateTime, default=now)


Index("ix_job_status_resource", Job.status, Job.resource)


# --- insert-only guards -------------------------------------------------------------------------------------------------------------
def _forbid(kind):
    def f(mapper, connection, target):
        raise ValueError(f"{type(target).__name__} rows are insert-only (attempted {kind})")
    return f


for _cls in (ClipVersion, Approval, AuditEvent, CheckResult, RequirementVersion, PackageCheck, PublicationEvent, Assessment, AssetClearance, ClipAudioReference, StoryPlan, StoryPreferenceSignal):
    event.listen(_cls, "before_update", _forbid("update"))
    event.listen(_cls, "before_delete", _forbid("delete"))


Index("ux_package_ready", PostingPackage.version_id, PostingPackage.platform, PostingPackage.handle, PostingPackage.copy_number, unique=True, sqlite_where=(PostingPackage.status == "ready"))


class SourceLead(Base):
    """Something a campaign points to as a place or piece of footage to clip. kind: channel | video | direct_asset | shared_file | profile | excluded_third_party.
    A channel is a LEAD, not footage ready for production. status: lead | candidate | needs_file | acquired | rejected | excluded. Nothing here is authorised: a Source row and the owner's
    note are what make footage usable."""
    __tablename__ = "source_lead"
    id = Column(String, primary_key=True)
    campaign_id = Column(String, ForeignKey("campaign.id"), nullable=False, index=True)
    kind = Column(String, nullable=False)
    platform = Column(String)
    url = Column(String, nullable=False)
    label = Column(String)
    status = Column(String, nullable=False, default="lead")
    eligibility = Column(String)                       # listed_channel | not_listed | unverified | campaign_supplied | unknown
    detail_json = Column(Text, default="{}")
    found_in = Column(String)                          # which page or paste it came from
    source_id = Column(String, ForeignKey("source.id"))
    created_at = Column(DateTime, default=now)
    __table_args__ = (UniqueConstraint("campaign_id", "url", name="uq_source_lead_url"),)


class CampaignIntake(Base):
    """What the app found when links were pasted: insert-only report, newest wins."""
    __tablename__ = "campaign_intake"
    id = Column(String, primary_key=True)
    campaign_id = Column(String, ForeignKey("campaign.id"), nullable=False, index=True)
    report_json = Column(Text, nullable=False)
    created_at = Column(DateTime, default=now)
