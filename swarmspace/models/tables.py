"""SQLAlchemy tables — the Honey Graph store.

Nodes live in their own tables. Edges live in a single typed `edges` table so the
graph layer can query them uniformly. This keeps the v1 schema small without
preventing a Neo4j swap later — the `edges` table maps 1:1 to a property graph.
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import (
    JSON,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


def _now() -> datetime:
    return datetime.utcnow()


class Space(Base):
    __tablename__ = "spaces"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    title: Mapped[str] = mapped_column(String, nullable=False)
    source_url: Mapped[Optional[str]] = mapped_column(String)
    platform: Mapped[str] = mapped_column(String, default="x")
    recorded_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    host: Mapped[Optional[str]] = mapped_column(String)
    description: Mapped[Optional[str]] = mapped_column(Text)
    tags: Mapped[list] = mapped_column(JSON, default=list)
    audience_listeners: Mapped[Optional[int]] = mapped_column(Integer)
    transcript_status: Mapped[str] = mapped_column(String, default="pending")
    ingestion_status: Mapped[str] = mapped_column(String, default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)

    blocks: Mapped[list["Block"]] = relationship(back_populates="space", cascade="all, delete-orphan")


class Speaker(Base):
    __tablename__ = "speakers"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    handle: Mapped[str] = mapped_column(String, unique=True, nullable=False)
    display_name: Mapped[Optional[str]] = mapped_column(String)
    aliases: Mapped[list] = mapped_column(JSON, default=list)
    profile_url: Mapped[Optional[str]] = mapped_column(String)
    recurring_topics: Mapped[list] = mapped_column(JSON, default=list)
    total_appearances: Mapped[int] = mapped_column(Integer, default=0)
    avg_signal_score: Mapped[float] = mapped_column(Float, default=0.0)
    avg_novelty: Mapped[float] = mapped_column(Float, default=0.0)
    avg_truth_risk: Mapped[float] = mapped_column(Float, default=0.0)
    avg_conviction: Mapped[float] = mapped_column(Float, default=0.0)
    avg_influence: Mapped[float] = mapped_column(Float, default=0.0)
    signal_to_noise: Mapped[float] = mapped_column(Float, default=0.0)
    narrative_bias: Mapped[Optional[str]] = mapped_column(String)
    notes: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class Topic(Base):
    __tablename__ = "topics"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    canonical_name: Mapped[str] = mapped_column(String, unique=True, nullable=False)
    aliases: Mapped[list] = mapped_column(JSON, default=list)
    category: Mapped[Optional[str]] = mapped_column(String)
    description: Mapped[Optional[str]] = mapped_column(Text)
    emergence_score: Mapped[float] = mapped_column(Float, default=0.0)
    recurrence_score: Mapped[float] = mapped_column(Float, default=0.0)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class Claim(Base):
    __tablename__ = "claims"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_text: Mapped[str] = mapped_column(Text, nullable=False)
    claim_type: Mapped[str] = mapped_column(String, default="assertion")
    verifiability: Mapped[float] = mapped_column(Float, default=0.5)
    truth_risk: Mapped[float] = mapped_column(Float, default=0.5)
    novelty: Mapped[float] = mapped_column(Float, default=0.5)
    confidence: Mapped[float] = mapped_column(Float, default=0.5)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    recurrence_count: Mapped[int] = mapped_column(Integer, default=1)


class Narrative(Base):
    __tablename__ = "narratives"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    label: Mapped[str] = mapped_column(String, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)
    recurrence_count: Mapped[int] = mapped_column(Integer, default=1)
    controversy_score: Mapped[float] = mapped_column(Float, default=0.0)
    momentum_score: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class Block(Base):
    __tablename__ = "blocks"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    space_id: Mapped[str] = mapped_column(ForeignKey("spaces.id"))
    speaker_id: Mapped[Optional[str]] = mapped_column(ForeignKey("speakers.id"))
    seq: Mapped[int] = mapped_column(Integer, default=0)
    start_time: Mapped[Optional[float]] = mapped_column(Float)
    end_time: Mapped[Optional[float]] = mapped_column(Float)
    raw_text: Mapped[str] = mapped_column(Text, nullable=False)
    cleaned_text: Mapped[str] = mapped_column(Text, nullable=False)
    topic_guess: Mapped[Optional[str]] = mapped_column(String)
    summary: Mapped[Optional[str]] = mapped_column(Text)

    transcript_quality: Mapped[float] = mapped_column(Float, default=0.0)
    signal_density: Mapped[float] = mapped_column(Float, default=0.0)
    novelty: Mapped[float] = mapped_column(Float, default=0.0)
    disagreement_richness: Mapped[float] = mapped_column(Float, default=0.0)
    actionability: Mapped[float] = mapped_column(Float, default=0.0)
    truth_risk: Mapped[float] = mapped_column(Float, default=0.0)
    quote_quality: Mapped[float] = mapped_column(Float, default=0.0)
    signal_score: Mapped[float] = mapped_column(Float, default=0.0)
    grade: Mapped[str] = mapped_column(String, default="cell")
    score_explain: Mapped[dict] = mapped_column(JSON, default=dict)

    space: Mapped[Space] = relationship(back_populates="blocks")


class Quote(Base):
    __tablename__ = "quotes"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    block_id: Mapped[str] = mapped_column(ForeignKey("blocks.id"))
    speaker_id: Mapped[Optional[str]] = mapped_column(ForeignKey("speakers.id"))
    text: Mapped[str] = mapped_column(Text, nullable=False)
    quote_score: Mapped[float] = mapped_column(Float, default=0.0)
    tags: Mapped[list] = mapped_column(JSON, default=list)


class Edge(Base):
    """Single typed-edges table for the Honey Graph.

    relation values:
      spoke_in, appeared_in, discussed, made, belongs_to,
      supports, challenged, agrees_with, covered, contains,
      includes, pushes, questions, contradicts
    """

    __tablename__ = "edges"
    __table_args__ = (
        UniqueConstraint(
            "src_type", "src_id", "relation", "dst_type", "dst_id",
            name="uq_edge",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    src_type: Mapped[str] = mapped_column(String, nullable=False)
    src_id: Mapped[str] = mapped_column(String, nullable=False)
    relation: Mapped[str] = mapped_column(String, nullable=False)
    dst_type: Mapped[str] = mapped_column(String, nullable=False)
    dst_id: Mapped[str] = mapped_column(String, nullable=False)
    weight: Mapped[float] = mapped_column(Float, default=1.0)
    evidence: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class LedgerEntry(Base):
    """Provenance receipts."""

    __tablename__ = "ledger"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    space_id: Mapped[str] = mapped_column(ForeignKey("spaces.id"))
    stage: Mapped[str] = mapped_column(String, nullable=False)
    payload_hash: Mapped[str] = mapped_column(String, nullable=False)
    meta: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
