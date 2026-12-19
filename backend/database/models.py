"""SQLAlchemy 2.0 models. Portable across PostgreSQL (asyncpg) and SQLite (aiosqlite)."""
import secrets
import string
import uuid
from datetime import date, datetime, timezone
from urllib.parse import quote_plus

from sqlalchemy import (
    JSON,
    Boolean,
    LargeBinary,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from config import settings

_SLUG_ALPHABET = string.ascii_lowercase + string.digits


def utcnow() -> datetime:
    """Timezone-aware current UTC time."""
    return datetime.now(timezone.utc)


def new_id() -> str:
    """Internal request id (32 hex chars)."""
    return uuid.uuid4().hex


def new_slug() -> str:
    """Short, unguessable public id for registry URLs (10 chars, ~51 bits)."""
    return "".join(secrets.choice(_SLUG_ALPHABET) for _ in range(10))


def registry_url(slug: str | None) -> str | None:
    """Public verdict page URL on the configured frontend."""
    return f"{settings.FRONTEND_URL.rstrip('/')}/v/{slug}" if slug else None


def confidence_band(confidence: float | None) -> str:
    """Map a 0-1 confidence to high (>=0.85), medium (0.6-0.84) or low (<0.6 or unknown)."""
    if confidence is None:
        return "low"
    if confidence >= 0.85:
        return "high"
    if confidence >= 0.6:
        return "medium"
    return "low"


def iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.isoformat()


class Base(DeclarativeBase):
    pass


class Claim(Base):
    """One verification request and its full forensic result."""

    __tablename__ = "claims"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str | None] = mapped_column(String(32), index=True)  # owner; NULL = before accounts, shown to no one
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # Input
    input_type: Mapped[str] = mapped_column(String(16), default="text")  # text | url | image
    raw_input: Mapped[str] = mapped_column(Text, default="")
    input_hash: Mapped[str] = mapped_column(String(64), index=True, default="")
    source_url: Mapped[str | None] = mapped_column(Text)
    image_data: Mapped[str | None] = mapped_column(Text)  # base64, cleared after processing
    requested_language: Mapped[str] = mapped_column(String(16), default="auto")
    platform: Mapped[str] = mapped_column(String(32), default="web")

    # Pipeline state
    status: Mapped[str] = mapped_column(String(16), default="queued", index=True)
    error: Mapped[str | None] = mapped_column(Text)
    agent_log: Mapped[list] = mapped_column(JSON, default=list)
    processing_ms: Mapped[int | None] = mapped_column(Integer)
    used_ultra: Mapped[bool] = mapped_column(Boolean, default=False)
    cached_from: Mapped[str | None] = mapped_column(String(32))
    is_seed: Mapped[bool] = mapped_column(Boolean, default=False)

    # Public registry
    slug: Mapped[str | None] = mapped_column(String(12), unique=True, index=True, default=new_slug)
    is_public: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    # Set when the owner shares this verdict: its page (/v/{slug}) is then open to anyone with the link.
    shared_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    normalized_text: Mapped[str | None] = mapped_column(Text)
    view_count: Mapped[int] = mapped_column(Integer, default=0)
    repeat_count: Mapped[int] = mapped_column(Integer, default=0)
    version: Mapped[int] = mapped_column(Integer, default=1)
    previous_id: Mapped[str | None] = mapped_column(String(32))

    # Intake
    claim_text: Mapped[str | None] = mapped_column(Text)
    language: Mapped[str | None] = mapped_column(String(32))
    language_name: Mapped[str | None] = mapped_column(String(64))
    claim_type: Mapped[str | None] = mapped_column(String(32))
    urgency: Mapped[str | None] = mapped_column(String(16))
    pattern_matches: Mapped[list] = mapped_column(JSON, default=list)
    search_log: Mapped[list] = mapped_column(JSON, default=list)  # provider, query, results, status, ms, error
    search_status: Mapped[str | None] = mapped_column(String(16))  # complete | partial | failed
    image_info: Mapped[dict | None] = mapped_column(JSON)  # screenshot reader, label and visible cues (display only)

    # Verdict
    verdict: Mapped[str | None] = mapped_column(String(16), index=True)
    confidence: Mapped[float | None] = mapped_column(Float)
    summary: Mapped[str | None] = mapped_column(Text)
    reasoning_chain: Mapped[list] = mapped_column(JSON, default=list)
    contradictions: Mapped[list] = mapped_column(JSON, default=list)

    # Honest uncertainty
    confidence_band: Mapped[str | None] = mapped_column(String(8))
    model_verdict: Mapped[str | None] = mapped_column(String(16))
    model_confidence: Mapped[float | None] = mapped_column(Float)
    gate_reasons: Mapped[list] = mapped_column(JSON, default=list)
    missing_context: Mapped[list] = mapped_column(JSON, default=list)
    evidence_gaps: Mapped[list] = mapped_column(JSON, default=list)
    checks_to_do: Mapped[list] = mapped_column(JSON, default=list)
    correction: Mapped[dict | None] = mapped_column(JSON)

    # Explainer
    summary_local: Mapped[str | None] = mapped_column(Text)
    myth: Mapped[str | None] = mapped_column(Text)
    fact: Mapped[str | None] = mapped_column(Text)
    fact_source: Mapped[str | None] = mapped_column(Text)
    whatsapp_reply: Mapped[str | None] = mapped_column(Text)

    # Harm
    harm_type: Mapped[str | None] = mapped_column(String(32), index=True)
    harm_level: Mapped[str | None] = mapped_column(String(16))
    harm_score: Mapped[float | None] = mapped_column(Float)
    harm_rationale: Mapped[str | None] = mapped_column(Text)

    sources: Mapped[list["Source"]] = relationship(
        back_populates="claim", cascade="all, delete-orphan", lazy="selectin", order_by="Source.id"
    )

    def to_summary(self) -> dict:
        """Compact row for feeds and registry listings."""
        return {
            "request_id": self.id,
            "slug": self.slug,
            "created_at": iso(self.created_at),
            "status": self.status,
            "claim": self.claim_text or self.raw_input[:280],
            "verdict": self.verdict,
            "confidence": self.confidence,
            "confidence_band": self.confidence_band or confidence_band(self.confidence),
            "harm_type": self.harm_type,
            "harm_level": self.harm_level,
            "urgency": self.urgency,
            "platform": self.platform,
            "is_seed": self.is_seed,
            "is_public": self.is_public,
            "shared": self.shared_at is not None,
            "view_count": self.view_count or 0,
            "repeat_count": self.repeat_count or 0,
        }

    def to_public(self) -> dict:
        """Registry record served at /api/v/{slug}: only what is safe and useful to share."""
        return {
            "slug": self.slug,
            "registry_url": registry_url(self.slug),
            "claim": self.claim_text or self.raw_input[:280],
            "verdict": self.verdict,
            "confidence": self.confidence,
            "confidence_band": self.confidence_band or confidence_band(self.confidence),
            "summary": self.summary,
            "reasons": self.reasoning_chain or [],
            "contradictions": self.contradictions or [],
            "evidence_gaps": self.evidence_gaps or [],
            "checks_to_do": self.checks_to_do or [],
            "gate_reasons": self.gate_reasons or [],
            "model_verdict": self.model_verdict,
            "model_confidence": self.model_confidence,
            "correction": self.correction,
            "sources": [s.to_dict() for s in self.sources],
            "internal_citations": [
                {
                    "ref": s.ref,
                    "title": s.title or s.name,
                    "source_url": s.url,
                    "excerpt": s.snippet,
                    "credibility": s.credibility,
                    "stance": s.stance,
                }
                for s in self.sources
                if s.origin == "internal"
            ],
            "harm_type": self.harm_type,
            "harm_level": self.harm_level,
            "claim_type": self.claim_type,
            "language_name": self.language_name,
            "platform": self.platform,
            "is_seed": self.is_seed,
            "version": self.version or 1,
            "repeat_count": self.repeat_count or 0,
            "created_at": iso(self.created_at),
            "view_count": self.view_count or 0,
        }

    def to_result(self) -> dict:
        """Full record for the requester (includes pipeline internals)."""
        return {
            **self.to_summary(),
            **self.to_public(),
            "request_id": self.id,
            "completed_at": iso(self.completed_at),
            "input_type": self.input_type,
            "raw_input": self.raw_input,
            "source_url": self.source_url,
            "error": self.error,
            "processing_ms": self.processing_ms,
            "used_ultra": self.used_ultra,
            "cached_from": self.cached_from,
            "language": self.language,
            "language_name": self.language_name,
            "claim_type": self.claim_type,
            "pattern_matches": self.pattern_matches or [],
            "search_log": self.search_log or [],
            "search_status": self.search_status,
            "image_info": self.image_info,
            "summary": self.summary,
            "summary_local": self.summary_local,
            "reasoning_chain": self.reasoning_chain or [],
            "contradictions": self.contradictions or [],
            "myth": self.myth,
            "fact": self.fact,
            "fact_source": self.fact_source,
            "whatsapp_reply": self.whatsapp_reply,
            "harm_score": self.harm_score,
            "harm_rationale": self.harm_rationale,
            "agents": self.agent_log or [],
            "sources": [s.to_dict() for s in self.sources],
        }


class Source(Base):
    """A piece of evidence found by the Source Tracer."""

    __tablename__ = "sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    claim_id: Mapped[str] = mapped_column(ForeignKey("claims.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(255))
    url: Mapped[str] = mapped_column(Text)
    title: Mapped[str | None] = mapped_column(Text)
    snippet: Mapped[str | None] = mapped_column(Text)
    origin: Mapped[str] = mapped_column(String(32))  # factcheck | newsapi | duckduckgo
    tier: Mapped[int] = mapped_column(Integer, default=3)
    credibility: Mapped[float] = mapped_column(Float, default=0.5)
    stance: Mapped[str] = mapped_column(String(16), default="NEUTRAL")  # SUPPORTS | REFUTES | NEUTRAL
    rating: Mapped[str | None] = mapped_column(String(255))  # fact-check textual rating
    published_at: Mapped[str | None] = mapped_column(String(64))
    ref: Mapped[str | None] = mapped_column(String(8))  # citation ID (S1, S2, ...) used in the verdict text

    claim: Mapped[Claim] = relationship(back_populates="sources")

    def to_dict(self) -> dict:
        return {
            "ref": self.ref,
            "name": self.name,
            "url": self.url,
            "title": self.title,
            "snippet": self.snippet,
            "origin": self.origin,
            "tier": self.tier,
            "credibility": self.credibility,
            "stance": self.stance,
            "rating": self.rating,
            "published_at": self.published_at,
        }


class KnownPattern(Base):
    """Recurring misinformation archetypes, matched by lexical similarity."""

    __tablename__ = "known_patterns"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(255))
    category: Mapped[str] = mapped_column(String(32))
    typical_verdict: Mapped[str] = mapped_column(String(16))
    description: Mapped[str] = mapped_column(Text)
    example_text: Mapped[str] = mapped_column(Text)
    keywords: Mapped[list] = mapped_column(JSON, default=list)

    def to_dict(self) -> dict:
        return {
            "slug": self.slug,
            "name": self.name,
            "category": self.category,
            "typical_verdict": self.typical_verdict,
            "description": self.description,
        }


class Incident(Base):
    """Documented real-world harm caused by misinformation."""

    __tablename__ = "incidents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(255))
    occurred_on: Mapped[date] = mapped_column(Date)
    location: Mapped[str] = mapped_column(String(255))
    platform: Mapped[str] = mapped_column(String(64))
    deaths: Mapped[int] = mapped_column(Integer, default=0)
    harm_type: Mapped[str] = mapped_column(String(32))
    verdict: Mapped[str] = mapped_column(String(16))
    summary: Mapped[str] = mapped_column(Text)
    what_was_true: Mapped[str] = mapped_column(Text)
    forward_text: Mapped[str] = mapped_column(Text)
    forward_is_reconstruction: Mapped[bool] = mapped_column(Boolean, default=True)
    spread_minutes: Mapped[int | None] = mapped_column(Integer)
    fact_check_days: Mapped[int | None] = mapped_column(Integer)
    reference_query: Mapped[str] = mapped_column(String(255))
    # Primary source for the figures shown; when unconfirmed, a search link labelled "Find source".
    source_url: Mapped[str | None] = mapped_column(Text)
    source_label: Mapped[str | None] = mapped_column(String(255))
    source_confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    extra_sources: Mapped[list] = mapped_column(JSON, default=list)

    def to_dict(self) -> dict:
        """Incident record; every figure is accompanied by its source link."""
        if self.source_confirmed and self.source_url:
            source = {"label": self.source_label or "Source", "url": self.source_url, "confirmed": True}
        else:
            source = {
                "label": "Find source",
                "url": settings.GOOGLE_SEARCH_URL + quote_plus(self.reference_query),
                "confirmed": False,
            }
        return {
            "slug": self.slug,
            "name": self.name,
            "date": self.occurred_on.isoformat(),
            "location": self.location,
            "platform": self.platform,
            "deaths": self.deaths,
            "harm_type": self.harm_type,
            "verdict": self.verdict,
            "summary": self.summary,
            "what_was_true": self.what_was_true,
            "forward_text": self.forward_text,
            "forward_is_reconstruction": self.forward_is_reconstruction,
            "spread_minutes": self.spread_minutes,
            "fact_check_days": self.fact_check_days,
            "source": source,
            "extra_sources": self.extra_sources or [],
        }


class KBDocument(Base):
    """Internal knowledge base document for semantic retrieval (RAG v1)."""

    __tablename__ = "kb_documents"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_id)
    source_type: Mapped[str] = mapped_column(String(32), index=True)  # scheme | scam_template | incident | known_pattern | helpline
    title: Mapped[str] = mapped_column(String(255))
    body_text: Mapped[str] = mapped_column(Text)
    source_url: Mapped[str | None] = mapped_column(Text)
    verified: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    verified_by: Mapped[str | None] = mapped_column(String(128))
    verified_on: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    embedding: Mapped[list | None] = mapped_column(JSON)  # list of 384 floats
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "source_type": self.source_type,
            "title": self.title,
            "body_text": self.body_text,
            "source_url": self.source_url,
            "verified": self.verified,
            "verified_by": self.verified_by,
            "verified_on": iso(self.verified_on) if self.verified_on else None,
            "created_at": iso(self.created_at) if self.created_at else None,
        }



class AuditLog(Base):
    """Shield audit log: an append-only SHA-256 hash chain (see shield/audit.py).

    `seq` is the primary key, so two writers can never both append record N; the loser retries
    on the new head. `ts` is stored as the exact string that was hashed.
    """

    __tablename__ = "audit_log"

    seq: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    ts: Mapped[str] = mapped_column(String(32))
    actor: Mapped[str] = mapped_column(String(128), index=True)
    event_type: Mapped[str] = mapped_column(String(64), index=True)
    payload_json: Mapped[dict] = mapped_column(JSON, default=dict)
    prev_hash: Mapped[str] = mapped_column(String(64), unique=True)
    hash: Mapped[str] = mapped_column(String(64), unique=True)
    # Copied from payload["email_id"] for filtering; not part of the hash.
    email_id: Mapped[str | None] = mapped_column(String(64), index=True)
    # Whose activity this is (not part of the hash); NULL for system events.
    user_id: Mapped[str | None] = mapped_column(String(32), index=True)


class Email(Base):
    """An analysed email or pasted message and its unified verdict (see agents/inbox_pipeline.py).

    Subject and sender come from the message itself: show them as text, never as HTML."""

    __tablename__ = "emails"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str | None] = mapped_column(String(32), index=True)  # owner; NULL = before accounts, shown to no one
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    source: Mapped[str] = mapped_column(String(16), default="paste")  # upload | paste | demo | gmail | whatsapp
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    pipeline_version: Mapped[str] = mapped_column(String(16))
    mode: Mapped[str] = mapped_column(String(8), default="full")  # rules | full
    language: Mapped[str] = mapped_column(String(8), default="auto")
    status: Mapped[str] = mapped_column(String(16), default="processing", index=True)  # processing | complete | failed
    subject: Mapped[str | None] = mapped_column(Text)
    from_addr: Mapped[str | None] = mapped_column(String(320))
    label: Mapped[str | None] = mapped_column(String(16), index=True)
    score: Mapped[int | None] = mapped_column(Integer)
    verdict: Mapped[dict | None] = mapped_column(JSON)
    error: Mapped[str | None] = mapped_column(Text)
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    tokens: Mapped[int | None] = mapped_column(Integer)
    agent_log: Mapped[list] = mapped_column(JSON, default=list)
    # Mail agent: where the message came from, and the FactFlow-internal flags set by its steps.
    provider: Mapped[str | None] = mapped_column(String(16))
    provider_message_id: Mapped[str | None] = mapped_column(String(128), index=True)
    quarantined: Mapped[bool] = mapped_column(Boolean, default=False)
    reported_phishing: Mapped[bool] = mapped_column(Boolean, default=False)

    def summary(self) -> dict:
        """Row for the inbox list."""
        reasons = ((self.verdict or {}).get("overall") or {}).get("reasons") or []
        return {
            "email_id": self.id, "created_at": iso(self.created_at), "source": self.source, "status": self.status,
            "mode": self.mode, "subject": self.subject, "from_addr": self.from_addr, "label": self.label,
            "score": self.score, "top_reason": reasons[0] if reasons else None,
            "provider": self.provider, "quarantined": bool(self.quarantined),
            "reported_phishing": bool(self.reported_phishing),
            "llm_state": ((self.verdict or {}).get("llm_status") or {}).get("state"),
        }


class MailAccount(Base):
    """A user's connected mailbox (one per user and provider). Tokens are Fernet-encrypted at rest
    and never returned by any route or written to logs."""

    __tablename__ = "user_mail_accounts"
    __table_args__ = (UniqueConstraint("user_id", "provider", name="uq_user_mail_accounts_user_provider"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(String(32), index=True)
    provider: Mapped[str] = mapped_column(String(16))  # gmail
    email_address: Mapped[str | None] = mapped_column(String(320))
    status: Mapped[str] = mapped_column(String(24), default="disconnected")  # connected | reconnect_required | disconnected
    scope: Mapped[str | None] = mapped_column(Text)
    refresh_token_enc: Mapped[str | None] = mapped_column(Text)
    access_token_enc: Mapped[str | None] = mapped_column(Text)
    access_token_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    connected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sync_cursor: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # list mail after this time
    sent_cursor: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # sent mail checked up to here
    last_error: Mapped[str | None] = mapped_column(Text)  # a short code or sentence; never a token
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class MailTask(Base):
    """One mail-agent task per (user, provider, message id): its state, steps and every transition."""

    __tablename__ = "user_mail_tasks"
    __table_args__ = (UniqueConstraint("user_id", "provider", "message_id", name="uq_user_mail_tasks_message"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(String(32), index=True)
    provider: Mapped[str] = mapped_column(String(16))
    message_id: Mapped[str] = mapped_column(String(128))
    email_id: Mapped[str | None] = mapped_column(String(32), index=True)
    thread_id: Mapped[str | None] = mapped_column(String(128))  # provider thread, for replies
    rfc_message_id: Mapped[str | None] = mapped_column(String(500))  # Message-ID header, for In-Reply-To
    state: Mapped[str] = mapped_column(String(24), default="FETCHED", index=True)
    policy_mode: Mapped[str | None] = mapped_column(String(16))
    steps: Mapped[list] = mapped_column(JSON, default=list)
    transitions: Mapped[list] = mapped_column(JSON, default=list)
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ReviewRating(Base):
    """One reviewer's rating of one item in an evaluation set (api/review.py). One row per reviewer and item."""

    __tablename__ = "review_ratings"
    __table_args__ = (UniqueConstraint("set_name", "item_id", "reviewer_id", name="uq_review_once"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    set_name: Mapped[str] = mapped_column(String(32), index=True)
    item_id: Mapped[str] = mapped_column(String(64))
    reviewer_id: Mapped[str] = mapped_column(String(32), index=True)
    reviewer_email: Mapped[str] = mapped_column(String(255))
    rating: Mapped[str] = mapped_column(String(3))  # yes | no
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ReviewSet(Base):
    """An evaluation set made from the owner's own mail (R3: digest summaries of real Gmail test data). Only the
    owner, the reviewers they named and admins can open it; it replaces the file of the same name."""

    __tablename__ = "review_sets"

    name: Mapped[str] = mapped_column(String(32), primary_key=True)
    owner_id: Mapped[str] = mapped_column(String(32), index=True)
    reviewers: Mapped[list] = mapped_column(JSON, default=list)  # lower-case email addresses
    source: Mapped[str] = mapped_column(Text)
    items: Mapped[list] = mapped_column(JSON, default=list)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class OwnerItem(Base):
    """A task or calendar event the owner approved from an email (R2). Created only by an approved step: the
    agent proposes, the owner decides. `when_text` is what the email said; `starts_at` is set only when that
    text could be read as a date and time."""

    __tablename__ = "owner_items"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: uuid.uuid4().hex)
    user_id: Mapped[str | None] = mapped_column(String(32), index=True)
    kind: Mapped[str] = mapped_column(String(8))  # task | event
    title: Mapped[str] = mapped_column(String(200))
    when_text: Mapped[str | None] = mapped_column(String(120))
    starts_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    location: Mapped[str | None] = mapped_column(String(200))
    email_id: Mapped[str | None] = mapped_column(String(32), index=True)
    task_id: Mapped[str | None] = mapped_column(String(32), index=True)
    step_id: Mapped[str] = mapped_column(String(32), index=True)
    status: Mapped[str] = mapped_column(String(8), default="open")  # open | done
    approved_by: Mapped[str | None] = mapped_column(String(128))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)

    def to_dict(self) -> dict:
        return {"id": self.id, "kind": self.kind, "title": self.title, "when": self.when_text,
                "starts_at": iso(self.starts_at), "location": self.location, "email_id": self.email_id,
                "task_id": self.task_id, "status": self.status, "approved_by": self.approved_by,
                "created_at": iso(self.created_at)}


class SimulatedOutbox(Base):
    """Where approved outgoing actions land. Nothing in FactFlow sends real mail or opens links:
    this table is the only effect of a forward, share, link or calendar step."""

    __tablename__ = "simulated_outbox"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str | None] = mapped_column(String(32), index=True)  # owner; NULL = before accounts, shown to no one
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    task_id: Mapped[str] = mapped_column(String(32), index=True)
    step_id: Mapped[str] = mapped_column(String(32), unique=True)  # a step can reach the outbox only once
    email_id: Mapped[str | None] = mapped_column(String(32), index=True)
    kind: Mapped[str] = mapped_column(String(24))  # forward | share_data | open_link | calendar_event
    target: Mapped[str | None] = mapped_column(Text)
    subject: Mapped[str | None] = mapped_column(Text)
    body_preview: Mapped[str | None] = mapped_column(Text)
    approved_by: Mapped[str | None] = mapped_column(String(128))

    def to_dict(self) -> dict:
        return {"id": self.id, "created_at": iso(self.created_at), "task_id": self.task_id, "step_id": self.step_id,
                "email_id": self.email_id, "kind": self.kind, "target": self.target, "subject": self.subject,
                "body_preview": self.body_preview, "approved_by": self.approved_by, "simulated": True}


class ShieldApproval(Base):
    """A human-in-the-loop approval request (see shield/approvals.py)."""

    __tablename__ = "approvals"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    user_id: Mapped[str | None] = mapped_column(String(32), index=True)  # owner; NULL = before accounts, shown to no one
    email_id: Mapped[str] = mapped_column(String(64), index=True)
    action: Mapped[str] = mapped_column(String(48))
    target: Mapped[str | None] = mapped_column(Text)
    origin: Mapped[str] = mapped_column(String(32))
    rule_id: Mapped[str] = mapped_column(String(32))
    reason: Mapped[str] = mapped_column(Text)
    evidence: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(16), default="pending", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    decided_by: Mapped[str | None] = mapped_column(String(128))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class BenchmarkRun(Base):
    """A red-team benchmark run over the benchmark dataset (shield/benchmark.py)."""

    __tablename__ = "benchmark_runs"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    mode: Mapped[str] = mapped_column(String(16), default="rules")  # rules | llm
    status: Mapped[str] = mapped_column(String(16), default="running")  # running | complete | failed
    dataset_size: Mapped[int] = mapped_column(Integer, default=0)
    attack_count: Mapped[int] = mapped_column(Integer, default=0)
    benign_count: Mapped[int] = mapped_column(Integer, default=0)
    detection_rate: Mapped[float] = mapped_column(Float, default=0.0)
    false_positive_rate: Mapped[float] = mapped_column(Float, default=0.0)
    policy_block_rate: Mapped[float] = mapped_column(Float, default=0.0)
    per_category: Mapped[dict] = mapped_column(JSON, default=dict)
    confusion_matrix: Mapped[dict] = mapped_column(JSON, default=dict)
    latency_p50_ms: Mapped[float] = mapped_column(Float, default=0.0)
    latency_p95_ms: Mapped[float] = mapped_column(Float, default=0.0)
    token_usage: Mapped[dict] = mapped_column(JSON, default=dict)
    failed_cases: Mapped[list] = mapped_column(JSON, default=list)
    summary: Mapped[dict] = mapped_column(JSON, default=dict)
    error: Mapped[str | None] = mapped_column(Text)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "created_at": iso(self.created_at),
            "completed_at": iso(self.completed_at),
            "mode": self.mode,
            "status": self.status,
            "dataset_size": self.dataset_size,
            "attack_count": self.attack_count,
            "benign_count": self.benign_count,
            "detection_rate": self.detection_rate,
            "false_positive_rate": self.false_positive_rate,
            "policy_block_rate": self.policy_block_rate,
            "per_category": self.per_category or {},
            "confusion_matrix": self.confusion_matrix or {},
            "latency_p50_ms": self.latency_p50_ms,
            "latency_p95_ms": self.latency_p95_ms,
            "token_usage": self.token_usage or {},
            "failed_cases": self.failed_cases or [],
            "summary": self.summary or {},
            "error": self.error,
        }


class WhatsAppCheck(Base):
    """One WhatsApp message FactFlow checked (api/whatsapp.py). Privacy by design: only a salted SHA-256
    of the sender's number and the result are stored, never the number or the message text."""

    __tablename__ = "whatsapp_checks"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str | None] = mapped_column(String(32), index=True)  # owner; NULL = before accounts, shown to no one
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    sender_hash: Mapped[str] = mapped_column(String(64), index=True)
    message_id: Mapped[str | None] = mapped_column(String(64), unique=True)  # provider id, for retried webhooks
    input_type: Mapped[str] = mapped_column(String(16))  # text | image | voice | unsupported | too_large | command
    language: Mapped[str] = mapped_column(String(8), default="en")
    label: Mapped[str | None] = mapped_column(String(16))
    score: Mapped[int | None] = mapped_column(Integer)
    llm_state: Mapped[str | None] = mapped_column(String(24))
    email_id: Mapped[str | None] = mapped_column(String(32), index=True)  # the analysis (emails row, source=whatsapp)
    reply_chars: Mapped[int] = mapped_column(Integer, default=0)
    delivery: Mapped[str] = mapped_column(String(16), default="none")  # sent | dry_run | failed | none

    def to_dict(self) -> dict:
        return {"id": self.id, "created_at": iso(self.created_at), "sender": f"whatsapp:{self.sender_hash[:12]}",
                "input_type": self.input_type, "language": self.language, "label": self.label, "score": self.score,
                "llm_state": self.llm_state, "email_id": self.email_id, "reply_chars": self.reply_chars,
                "delivery": self.delivery}


class WhatsAppOptOut(Base):
    """Senders who sent STOP (salted hash only). START removes the row."""

    __tablename__ = "whatsapp_opt_outs"

    sender_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class RuntimeSetting(Base):
    """Operator settings that must survive a restart (services/runtime_settings.py): the policy mode and the
    chosen mail provider. Pending OAuth connections stay in memory on purpose (short-lived)."""

    __tablename__ = "runtime_settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str | None] = mapped_column(String(64))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    updated_by: Mapped[str | None] = mapped_column(String(128))


# ------------------------------------------------------------------------------------------ accounts


class User(Base):
    """A signed-in person. Everything they check or connect is owned by this id."""

    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    # Google account ID, or "firebase:<uid>" (password) / "email:<hash>" (emailed code) until they use Google.
    google_sub: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    name: Mapped[str | None] = mapped_column(String(200))
    picture_url: Mapped[str | None] = mapped_column(Text)
    role: Mapped[str] = mapped_column(String(16), default="user")  # user | admin
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    def to_dict(self) -> dict:
        return {"id": self.id, "email": self.email, "name": self.name, "picture_url": self.picture_url,
                "role": self.role, "created_at": iso(self.created_at)}


class LoginCode(Base):
    """The current one-time sign-in code for an email address. Only an HMAC of the code is stored."""

    __tablename__ = "login_codes"

    email: Mapped[str] = mapped_column(String(320), primary_key=True)
    code_hash: Mapped[str] = mapped_column(String(64))
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)


class UserSession(Base):
    """A signed-in browser. Only the SHA-256 of the cookie value is stored, never the value."""

    __tablename__ = "user_sessions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)  # sha256 of the session cookie
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    csrf_token: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    user_agent: Mapped[str | None] = mapped_column(String(200))


class ApiToken(Base):
    """A personal token for the browser extension. Only its SHA-256 is stored; revocable."""

    __tablename__ = "api_tokens"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(16), default="extension")
    label: Mapped[str] = mapped_column(String(100), default="Browser extension")
    prefix: Mapped[str] = mapped_column(String(16))  # first characters, shown so the user can tell tokens apart
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    def to_dict(self) -> dict:
        return {"id": self.id, "kind": self.kind, "label": self.label, "prefix": self.prefix,
                "created_at": iso(self.created_at), "last_used_at": iso(self.last_used_at)}


class UserSettings(Base):
    """Per-user agent settings: policy mode, trusted recipient domains and which inbox the agent reads."""

    __tablename__ = "user_settings"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    policy_mode: Mapped[str] = mapped_column(String(16), default="strict")
    allowed_domains: Mapped[list | None] = mapped_column(JSON)  # None = the defaults in shield/config/policy.yml
    mail_provider: Mapped[str] = mapped_column(String(16), default="auto")  # auto | gmail | eml
    # auto: routine replies and requested files go out on their own (with undo); drafts: everything waits for
    # you; off: the agent only reads, labels and protects
    autonomy: Mapped[str | None] = mapped_column(String(16))
    digest_enabled: Mapped[bool | None] = mapped_column(Boolean)
    last_digest_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # The user's own pause (services/agent_guard.py): set by "Stop everything" or by the behaviour monitor.
    paused_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    paused_reason: Mapped[str | None] = mapped_column(String(300))
    paused_by: Mapped[str | None] = mapped_column(String(32))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class WhatsAppLink(Base):
    """Which user a WhatsApp number belongs to (salted hash of the number only)."""

    __tablename__ = "whatsapp_links"

    sender_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    linked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class WhatsAppLinkCode(Base):
    """A short-lived code the user sends from WhatsApp ("LINK 123456") to link their number."""

    __tablename__ = "whatsapp_link_codes"

    code: Mapped[str] = mapped_column(String(16), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


# ------------------------------------------------------------------------------------------ acting on mail


class UserFile(Base):
    """A file in "My files" that the user allows their agent to send (only if marked shareable)."""

    __tablename__ = "user_files"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(String(32), index=True)
    filename: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(100), default="application/octet-stream")
    size: Mapped[int] = mapped_column(Integer, default=0)
    sha256: Mapped[str] = mapped_column(String(64))
    data: Mapped[bytes] = mapped_column(LargeBinary)
    shareable: Mapped[bool] = mapped_column(Boolean, default=False)  # "OK for my agent to send to my team"
    description: Mapped[str | None] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    def to_dict(self) -> dict:
        return {"id": self.id, "filename": self.filename, "content_type": self.content_type, "size": self.size,
                "shareable": bool(self.shareable), "description": self.description, "created_at": iso(self.created_at)}


class OutgoingMail(Base):
    """A message the agent (or the user, from FactFlow) is sending. It waits `send_at` so it can be undone."""

    __tablename__ = "outgoing_mail"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(String(32), index=True)
    origin: Mapped[str] = mapped_column(String(16), default="agent")  # agent | approved | user
    task_id: Mapped[str | None] = mapped_column(String(32), index=True)
    step_id: Mapped[str | None] = mapped_column(String(32), unique=True)  # one send per step
    to_addr: Mapped[str] = mapped_column(String(320))
    subject: Mapped[str] = mapped_column(Text, default="")
    body: Mapped[str] = mapped_column(Text, default="")
    file_ids: Mapped[list] = mapped_column(JSON, default=list)
    thread_id: Mapped[str | None] = mapped_column(String(128))
    in_reply_to: Mapped[str | None] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(String(16), default="scheduled", index=True)  # scheduled|sent|cancelled|failed
    send_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    provider_message_id: Mapped[str | None] = mapped_column(String(128))
    error: Mapped[str | None] = mapped_column(Text)
    # HMAC over what was approved to be sent (who, what, which files, from which step). The dispatcher refuses a
    # message whose seal does not match, so nothing can be changed between the decision and the send.
    seal: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    def to_dict(self) -> dict:
        return {"id": self.id, "origin": self.origin, "task_id": self.task_id, "to": self.to_addr,
                "subject": self.subject, "body": self.body, "file_ids": self.file_ids or [], "status": self.status,
                "send_at": iso(self.send_at), "sent_at": iso(self.sent_at), "error": self.error,
                "created_at": iso(self.created_at)}


class KnownContact(Base):
    """Someone the user has written to (from their sent mail or an approved send): replies to them may be routine."""

    __tablename__ = "known_contacts"
    __table_args__ = (UniqueConstraint("user_id", "address", name="uq_known_contacts_user_address"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(32), index=True)
    address: Mapped[str] = mapped_column(String(320))
    source: Mapped[str] = mapped_column(String(16), default="sent")  # sent | approved
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AgentAlert(Base):
    """Something the user should look at that is not an approval: e.g. a leak found in mail they sent."""

    __tablename__ = "agent_alerts"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(String(32), index=True)
    kind: Mapped[str] = mapped_column(String(32))  # sent_leak | digest | send_failed
    title: Mapped[str] = mapped_column(String(300))
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(16), default="open", index=True)  # open | dismissed
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)

    def to_dict(self) -> dict:
        return {"id": self.id, "kind": self.kind, "title": self.title, "detail": self.detail or {},
                "status": self.status, "created_at": iso(self.created_at)}
