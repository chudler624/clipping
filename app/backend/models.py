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


Index("ix_job_status_resource", Job.status, Job.resource)


# --- insert-only guards -------------------------------------------------------------------------------------------------------------
def _forbid(kind):
    def f(mapper, connection, target):
        raise ValueError(f"{type(target).__name__} rows are insert-only (attempted {kind})")
    return f


for _cls in (ClipVersion, Approval, AuditEvent, CheckResult):
    event.listen(_cls, "before_update", _forbid("update"))
    event.listen(_cls, "before_delete", _forbid("delete"))
