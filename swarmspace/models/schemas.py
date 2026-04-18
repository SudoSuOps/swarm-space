"""Pydantic schemas for the API surface."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


# ---- Ingestion ----------------------------------------------------------------

class SpaceIngestRequest(BaseModel):
    title: str
    transcript: str = Field(..., description="Raw transcript text. See sample_transcript.txt for format.")
    source_url: Optional[str] = None
    platform: str = "x"
    host: Optional[str] = None
    description: Optional[str] = None
    tags: list[str] = []
    audience_listeners: Optional[int] = None
    recorded_at: Optional[datetime] = None


class IngestResult(BaseModel):
    space_id: str
    blocks: int
    speakers: int
    topics: int
    claims: int
    narratives: int
    quotes: int
    honey_blocks: int
    propolis_blocks: int


# ---- Read models --------------------------------------------------------------

class SpaceOut(BaseModel):
    id: str
    title: str
    host: Optional[str]
    source_url: Optional[str]
    recorded_at: Optional[datetime]
    tags: list[str]
    transcript_status: str
    ingestion_status: str
    block_count: int = 0
    honey_ratio: float = 0.0


class BlockOut(BaseModel):
    id: str
    seq: int
    speaker_id: Optional[str]
    speaker_handle: Optional[str]
    cleaned_text: str
    topic_guess: Optional[str]
    summary: Optional[str]
    transcript_quality: float
    signal_density: float
    novelty: float
    disagreement_richness: float
    actionability: float
    truth_risk: float
    quote_quality: float
    signal_score: float
    grade: str
    score_explain: dict


class SpeakerOut(BaseModel):
    id: str
    handle: str
    display_name: Optional[str]
    total_appearances: int
    avg_signal_score: float
    avg_novelty: float
    avg_truth_risk: float
    avg_conviction: float
    avg_influence: float
    signal_to_noise: float
    recurring_topics: list[str]


class ClaimOut(BaseModel):
    id: str
    text: str
    claim_type: str
    truth_risk: float
    novelty: float
    confidence: float
    recurrence_count: int


class QuoteOut(BaseModel):
    id: str
    text: str
    quote_score: float
    speaker_id: Optional[str]
    block_id: str


class SpaceDetail(BaseModel):
    space: SpaceOut
    blocks: list[BlockOut]
    speakers: list[SpeakerOut]
    claims: list[ClaimOut]
    quotes: list[QuoteOut]


# ---- Graph --------------------------------------------------------------------

class GraphNode(BaseModel):
    id: str
    type: str  # speaker | topic | claim | space | narrative
    label: str
    score: float = 0.0
    meta: dict = {}


class GraphEdge(BaseModel):
    source: str
    target: str
    relation: str
    weight: float = 1.0


class GraphResponse(BaseModel):
    nodes: list[GraphNode]
    edges: list[GraphEdge]


# ---- Export -------------------------------------------------------------------

class ExportRequest(BaseModel):
    mode: str = Field(..., description="qa | claim_class | objection_response | narrative_fact | stance | speaker_profile | market_memo")
    min_signal: float = 0.0
    max_truth_risk: float = 1.0
    grades: list[str] = ["genesis", "honey"]
    space_ids: Optional[list[str]] = None
    speaker_ids: Optional[list[str]] = None
    topic_ids: Optional[list[str]] = None
    limit: Optional[int] = None


class ExportResult(BaseModel):
    mode: str
    rows: int
    path: str
