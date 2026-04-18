"""Stage 4 — Tribunal.

Compute per-block scores and per-speaker rolling deltas. All scores live in
[0, 1] and ship with an `explain` dict so the UI can show *why* a number is
what it is. The tribunal is heuristic by design — every cue lives in one
function so a future model can replace any single signal without rewriting
the orchestrator.
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Optional

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from .extract import (
    ASSERTIVE_VERBS,
    ACTION_WORDS,
    DISAGREE_MARKERS,
    EVIDENCE_WORDS,
    HEDGE_WORDS,
    ClaimExtract,
    ObjectionExtract,
    QuoteExtract,
    split_sentences,
)
from .segment import Block

GRADE_THRESHOLDS = [
    (0.85, "genesis"),
    (0.70, "honey"),
    (0.50, "cluster"),
    (0.30, "cell"),
]


@dataclass
class BlockScore:
    seq: int
    transcript_quality: float
    signal_density: float
    novelty: float
    disagreement_richness: float
    actionability: float
    truth_risk: float
    quote_quality: float
    signal_score: float
    grade: str
    explain: dict = field(default_factory=dict)


@dataclass
class SpeakerScore:
    handle: str
    total_blocks: int
    avg_signal_score: float
    avg_novelty: float
    avg_truth_risk: float
    avg_conviction: float
    avg_influence: float
    signal_to_noise: float


def _word_count(text: str) -> int:
    return len(re.findall(r"\w+", text))


def _transcript_quality(text: str) -> float:
    wc = _word_count(text)
    if wc == 0:
        return 0.0
    # punctuation density (sane prose has 1 punct per ~12 words)
    punct = len(re.findall(r"[.!?,;:]", text))
    pdens = min(1.0, (punct / max(wc, 1)) * 12)
    # garbage tokens (long uppercase blobs, ascii noise)
    garbage = len(re.findall(r"[A-Z]{6,}|[^\w\s.,;:!?'\"\-@%$]", text))
    garbage_ratio = max(0.0, 1.0 - garbage / max(wc, 1))
    length_term = min(1.0, wc / 80)  # tiny blocks are penalised
    return round(0.45 * pdens + 0.35 * garbage_ratio + 0.20 * length_term, 3)


def _signal_density(text: str, claims_in_block: int) -> float:
    wc = _word_count(text)
    if wc == 0:
        return 0.0
    # normalise to claims per ~80 words
    density = (claims_in_block / max(wc, 1)) * 80
    return round(min(1.0, density / 2.0), 3)


def _disagreement_richness(text: str, objections_in_block: int) -> float:
    sl = text.lower()
    cue_hits = sum(1 for m in DISAGREE_MARKERS if m in sl)
    raw = (cue_hits + 2 * objections_in_block) / max(_word_count(text) / 60, 1.0)
    return round(min(1.0, raw / 2.0), 3)


def _actionability(text: str) -> float:
    sl = text.lower()
    action_hits = sum(1 for w in ACTION_WORDS if re.search(rf"\b{w}\b", sl))
    has_number = bool(re.search(r"\b\d+(?:\.\d+)?%?\b", sl))
    has_time = bool(re.search(r"\b(?:today|tomorrow|q[1-4]|by\s+\d|in\s+\d+\s+(?:days|weeks|months))\b", sl))
    raw = 0.20 * min(action_hits, 5) + 0.25 * has_number + 0.20 * has_time
    return round(min(1.0, raw), 3)


def _truth_risk(text: str, claims: list[ClaimExtract]) -> float:
    """Block-level: average claim truth_risk, nudged by hedge density."""
    sl = text.lower()
    hedge_hits = sum(1 for h in HEDGE_WORDS if h in sl)
    hedge_ratio = min(1.0, hedge_hits / max(_word_count(text) / 60, 1.0))
    if claims:
        avg_claim_risk = sum(c.truth_risk for c in claims) / len(claims)
    else:
        avg_claim_risk = 0.4  # no claims = neutral
    return round(min(1.0, 0.65 * avg_claim_risk + 0.35 * hedge_ratio), 3)


def _quote_quality(quotes: list[QuoteExtract]) -> float:
    if not quotes:
        return 0.0
    return round(max(q.quote_score for q in quotes), 3)


def _novelty_against_corpus(blocks: list[Block]) -> dict[int, float]:
    """1 - max similarity to any *prior* block. Order-sensitive."""
    if len(blocks) < 2:
        return {b.seq: 1.0 for b in blocks}
    docs = [b.raw_text for b in blocks]
    try:
        X = TfidfVectorizer(stop_words="english").fit_transform(docs)
    except ValueError:
        return {b.seq: 1.0 for b in blocks}
    sims = cosine_similarity(X)
    out: dict[int, float] = {}
    for i, b in enumerate(blocks):
        if i == 0:
            out[b.seq] = 1.0
            continue
        prior_max = float(max(sims[i, :i]))
        out[b.seq] = round(max(0.0, 1.0 - prior_max), 3)
    return out


def _grade(signal: float) -> str:
    for threshold, label in GRADE_THRESHOLDS:
        if signal >= threshold:
            return label
    return "propolis"


def score_blocks(
    blocks: list[Block],
    claims: list[ClaimExtract],
    objections: list[ObjectionExtract],
    quotes: list[QuoteExtract],
) -> list[BlockScore]:
    claims_by_block: dict[int, list[ClaimExtract]] = defaultdict(list)
    for c in claims:
        claims_by_block[c.block_seq].append(c)
    obj_by_block: dict[int, int] = defaultdict(int)
    for o in objections:
        obj_by_block[o.block_seq] += 1
    quotes_by_block: dict[int, list[QuoteExtract]] = defaultdict(list)
    for q in quotes:
        quotes_by_block[q.block_seq].append(q)

    novelty_map = _novelty_against_corpus(blocks)

    out: list[BlockScore] = []
    for b in blocks:
        c_list = claims_by_block.get(b.seq, [])
        q_list = quotes_by_block.get(b.seq, [])
        tq = _transcript_quality(b.raw_text)
        sd = _signal_density(b.raw_text, len(c_list))
        nv = novelty_map.get(b.seq, 1.0)
        dr = _disagreement_richness(b.raw_text, obj_by_block.get(b.seq, 0))
        ac = _actionability(b.raw_text)
        tr = _truth_risk(b.raw_text, c_list)
        qq = _quote_quality(q_list)

        # Composite signal_score: weight signal density, novelty, actionability,
        # quote quality, disagreement richness — penalise truth risk and bad
        # transcript quality.
        signal = (
            0.30 * sd
            + 0.20 * nv
            + 0.15 * ac
            + 0.15 * qq
            + 0.10 * dr
            + 0.10 * tq
            - 0.20 * tr
        )
        signal = round(max(0.0, min(1.0, signal)), 3)

        explain = {
            "claims_in_block": len(c_list),
            "objections_in_block": obj_by_block.get(b.seq, 0),
            "quotes_in_block": len(q_list),
            "word_count": _word_count(b.raw_text),
            "weights": {
                "signal_density": 0.30,
                "novelty": 0.20,
                "actionability": 0.15,
                "quote_quality": 0.15,
                "disagreement_richness": 0.10,
                "transcript_quality": 0.10,
                "truth_risk_penalty": 0.20,
            },
        }

        out.append(
            BlockScore(
                seq=b.seq,
                transcript_quality=tq,
                signal_density=sd,
                novelty=nv,
                disagreement_richness=dr,
                actionability=ac,
                truth_risk=tr,
                quote_quality=qq,
                signal_score=signal,
                grade=_grade(signal),
                explain=explain,
            )
        )
    return out


def score_speakers(
    blocks: list[Block],
    block_scores: list[BlockScore],
    objections: list[ObjectionExtract],
) -> list[SpeakerScore]:
    by_handle: dict[str, list[BlockScore]] = defaultdict(list)
    handle_for_seq = {b.seq: b.speaker_handle for b in blocks}
    for bs in block_scores:
        by_handle[handle_for_seq[bs.seq]].append(bs)

    challenges_received: dict[str, int] = defaultdict(int)
    challenges_made: dict[str, int] = defaultdict(int)
    for o in objections:
        challenges_made[o.speaker_handle] += 1
        if o.target_speaker_handle:
            challenges_received[o.target_speaker_handle] += 1

    speakers: list[SpeakerScore] = []
    for handle, scores in by_handle.items():
        n = len(scores)
        avg_sig = sum(s.signal_score for s in scores) / n
        avg_nov = sum(s.novelty for s in scores) / n
        avg_tr = sum(s.truth_risk for s in scores) / n
        # Conviction: how decisive the speaker is. Proxy: actionability + low hedge.
        avg_conv = sum(s.actionability for s in scores) / n
        # Influence: how often others challenge them OR how high their signal goes.
        challenged = challenges_received.get(handle, 0)
        influence = min(1.0, 0.4 * avg_sig + 0.15 * challenged)
        snr = round(avg_sig / max(0.05, avg_tr), 3)
        speakers.append(
            SpeakerScore(
                handle=handle,
                total_blocks=n,
                avg_signal_score=round(avg_sig, 3),
                avg_novelty=round(avg_nov, 3),
                avg_truth_risk=round(avg_tr, 3),
                avg_conviction=round(avg_conv, 3),
                avg_influence=round(influence, 3),
                signal_to_noise=snr,
            )
        )
    return speakers
