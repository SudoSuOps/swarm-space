"""Stage 3 — extract.

Heuristic extractors for v1. Every extractor is explicit and inspectable so a
future model can be slotted in without changing the rest of the pipeline.

  speakers   — from segmented blocks
  topics     — TF-IDF top noun-ish phrases per block + corpus
  claims     — assertive declarative sentences
  narratives — clusters of claim text by Jaccard / TF-IDF similarity
  objections — sentences with disagreement markers
  quotes     — punchy declarative sentences scored on length / signal markers
"""

from __future__ import annotations

import hashlib
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Optional

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from .segment import Block

# ---- shared lexicons ---------------------------------------------------------

HEDGE_WORDS = {
    "maybe", "perhaps", "might", "could", "possibly", "supposedly",
    "rumor", "rumored", "allegedly", "i heard", "they say", "kinda",
    "sort of", "i think", "i believe", "feels like", "probably", "seems",
}
EVIDENCE_WORDS = {
    # generic
    "data", "source", "link", "citation", "paper", "study", "report",
    "filing", "press release", "statement", "transcript", "screenshot",
    "receipts", "primary source", "footnote",
    # markets / macro
    "fed", "treasury", "cpi", "ppi", "bls", "bea", "m2", "dot plot",
    "etf", "10-k", "10-q", "sec",
    # crypto / on-chain
    "on-chain", "onchain", "mempool", "blockchain", "tx hash", "txid",
    "glassnode", "dune", "etherscan", "github",
    # ai / engineering
    "benchmark", "eval", "leaderboard", "repo", "commit", "pull request",
    "model card",
}
ACTION_WORDS = {
    # generic
    "buy", "sell", "short", "long", "build", "ship", "hire", "fire",
    "raise", "cut", "close", "open", "launch", "kill", "deploy",
    "publish", "post", "delete", "block", "mute",
    # markets
    "allocate", "hedge", "rotate", "exit", "trim", "add",
    # crypto / governance
    "mint", "burn", "stake", "unstake", "fork", "vote", "propose",
    "sign", "delegate",
    # ai / product
    "train", "fine-tune", "release", "rollback", "open-source",
}
DISAGREE_MARKERS = {
    "no.", "no,", "no!", "wrong", "actually", "but ", "however",
    "i disagree", "that's not", "thats not", "false", "nope",
    "you're wrong", "youre wrong", "i don't think", "i dont think",
}
ASSERTIVE_VERBS = {
    "is", "are", "was", "were", "will", "won't", "wont",
    "should", "must", "means", "drives", "causes", "kills",
    "beats", "loses", "wins", "controls", "owns", "builds",
}

_SENT_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z\"\'@])")
_TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z\-']{2,}")


def _hash_id(prefix: str, *parts: str) -> str:
    h = hashlib.sha1("|".join(parts).encode("utf-8")).hexdigest()[:12]
    return f"{prefix}_{h}"


def split_sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENT_SPLIT.split(text.strip()) if s.strip()]


# ---- speakers ----------------------------------------------------------------

@dataclass
class SpeakerExtract:
    id: str
    handle: str
    display_name: Optional[str]
    aliases: list[str] = field(default_factory=list)
    block_seqs: list[int] = field(default_factory=list)


def extract_speakers(blocks: list[Block]) -> dict[str, SpeakerExtract]:
    speakers: dict[str, SpeakerExtract] = {}
    for b in blocks:
        sp = speakers.get(b.speaker_handle)
        if sp is None:
            sp = SpeakerExtract(
                id=_hash_id("sp", b.speaker_handle),
                handle=b.speaker_handle,
                display_name=b.display_name,
            )
            speakers[b.speaker_handle] = sp
        if b.display_name and b.display_name not in sp.aliases:
            sp.aliases.append(b.display_name)
        sp.block_seqs.append(b.seq)
    return speakers


# ---- topics ------------------------------------------------------------------

@dataclass
class TopicExtract:
    id: str
    canonical_name: str
    score: float
    block_seqs: list[int] = field(default_factory=list)


def extract_topics(blocks: list[Block], top_n_per_block: int = 3, top_n_global: int = 12) -> tuple[dict[int, list[str]], dict[str, TopicExtract]]:
    """Return (per_block_topics, global_topic_index_keyed_by_canonical_name)."""
    docs = [b.raw_text for b in blocks]
    if not docs or all(not d.strip() for d in docs):
        return {}, {}

    vectorizer = TfidfVectorizer(
        stop_words="english",
        ngram_range=(1, 2),
        max_features=400,
        token_pattern=r"(?u)\b[A-Za-z][A-Za-z\-']{2,}\b",
    )
    X = vectorizer.fit_transform(docs)
    vocab = vectorizer.get_feature_names_out()

    per_block: dict[int, list[str]] = {}
    global_scores: dict[str, float] = defaultdict(float)
    global_blocks: dict[str, list[int]] = defaultdict(list)

    for i, b in enumerate(blocks):
        row = X.getrow(i).toarray().ravel()
        top_idx = row.argsort()[::-1][:top_n_per_block]
        terms = [vocab[j] for j in top_idx if row[j] > 0]
        per_block[b.seq] = terms
        for j in top_idx:
            if row[j] > 0:
                global_scores[vocab[j]] += float(row[j])
                global_blocks[vocab[j]].append(b.seq)

    ranked = sorted(global_scores.items(), key=lambda kv: kv[1], reverse=True)[:top_n_global]
    topics: dict[str, TopicExtract] = {}
    for name, score in ranked:
        canonical = name.lower().strip()
        topics[canonical] = TopicExtract(
            id=_hash_id("tp", canonical),
            canonical_name=canonical,
            score=score,
            block_seqs=sorted(set(global_blocks[name])),
        )
    return per_block, topics


# ---- claims ------------------------------------------------------------------

@dataclass
class ClaimExtract:
    id: str
    text: str
    normalized_text: str
    block_seq: int
    speaker_handle: str
    claim_type: str
    truth_risk: float
    novelty: float
    confidence: float


def _is_assertive(sentence: str) -> bool:
    s = sentence.lower()
    if len(sentence) < 25 or len(sentence) > 320:
        return False
    if sentence.endswith("?"):
        return False
    tokens = set(_TOKEN_RE.findall(s))
    if tokens & ASSERTIVE_VERBS:
        return True
    # Numerical / data driven assertions also count.
    if re.search(r"\b\d+(?:\.\d+)?%?\b", s):
        return True
    return False


def _hedge_count(s: str) -> int:
    sl = s.lower()
    return sum(1 for w in HEDGE_WORDS if w in sl)


def _evidence_count(s: str) -> int:
    sl = s.lower()
    return sum(1 for w in EVIDENCE_WORDS if w in sl)


def _normalize(text: str) -> str:
    t = re.sub(r"[^a-z0-9 ]+", " ", text.lower())
    return re.sub(r"\s+", " ", t).strip()


def extract_claims(blocks: list[Block]) -> list[ClaimExtract]:
    claims: list[ClaimExtract] = []
    seen_norm: set[str] = set()
    for b in blocks:
        for sent in split_sentences(b.raw_text):
            if not _is_assertive(sent):
                continue
            norm = _normalize(sent)
            if norm in seen_norm:
                # bumping recurrence handled in graph stage
                continue
            seen_norm.add(norm)

            hedges = _hedge_count(sent)
            evidence = _evidence_count(sent)
            truth_risk = min(1.0, 0.25 + 0.20 * hedges - 0.15 * evidence)
            truth_risk = max(0.0, truth_risk)
            confidence = max(0.05, 1.0 - 0.20 * hedges)
            claim_type = "data" if re.search(r"\b\d+(?:\.\d+)?%?\b", sent) else "assertion"

            claims.append(
                ClaimExtract(
                    id=_hash_id("cl", norm),
                    text=sent,
                    normalized_text=norm,
                    block_seq=b.seq,
                    speaker_handle=b.speaker_handle,
                    claim_type=claim_type,
                    truth_risk=round(truth_risk, 3),
                    novelty=0.5,  # filled in by tribunal vs. corpus
                    confidence=round(confidence, 3),
                )
            )
    return claims


# ---- narratives --------------------------------------------------------------

@dataclass
class NarrativeExtract:
    id: str
    label: str
    claim_ids: list[str]
    controversy_score: float
    momentum_score: float


def extract_narratives(claims: list[ClaimExtract]) -> list[NarrativeExtract]:
    if len(claims) < 2:
        return []
    texts = [c.normalized_text for c in claims]
    try:
        X = TfidfVectorizer(stop_words="english", ngram_range=(1, 2)).fit_transform(texts)
    except ValueError:
        return []
    sims = cosine_similarity(X)

    # naive single-link clustering
    clusters: list[list[int]] = []
    assigned = [False] * len(claims)
    for i in range(len(claims)):
        if assigned[i]:
            continue
        members = [i]
        assigned[i] = True
        for j in range(i + 1, len(claims)):
            if not assigned[j] and sims[i, j] >= 0.35:
                members.append(j)
                assigned[j] = True
        clusters.append(members)

    narratives: list[NarrativeExtract] = []
    for members in clusters:
        if len(members) < 2:
            continue
        # label = top noun phrase across cluster
        joined = " ".join(claims[m].text for m in members)
        tokens = [t.lower() for t in _TOKEN_RE.findall(joined) if len(t) > 4]
        common = [w for w, _ in Counter(tokens).most_common(3)]
        label = " ".join(common) or claims[members[0]].text[:60]
        speaker_set = {claims[m].speaker_handle for m in members}
        # crude controversy: more distinct speakers = more controversy potential.
        controversy = min(1.0, 0.2 * len(speaker_set))
        momentum = min(1.0, 0.15 * len(members))
        narratives.append(
            NarrativeExtract(
                id=_hash_id("nr", label),
                label=label,
                claim_ids=[claims[m].id for m in members],
                controversy_score=round(controversy, 3),
                momentum_score=round(momentum, 3),
            )
        )
    return narratives


# ---- objections + quotes -----------------------------------------------------

@dataclass
class ObjectionExtract:
    block_seq: int
    speaker_handle: str
    text: str
    target_block_seq: Optional[int]
    target_speaker_handle: Optional[str]


def extract_objections(blocks: list[Block]) -> list[ObjectionExtract]:
    out: list[ObjectionExtract] = []
    for i, b in enumerate(blocks):
        for sent in split_sentences(b.raw_text):
            sl = sent.lower()
            if not any(m in sl for m in DISAGREE_MARKERS):
                continue
            target = blocks[i - 1] if i > 0 and blocks[i - 1].speaker_handle != b.speaker_handle else None
            out.append(
                ObjectionExtract(
                    block_seq=b.seq,
                    speaker_handle=b.speaker_handle,
                    text=sent,
                    target_block_seq=target.seq if target else None,
                    target_speaker_handle=target.speaker_handle if target else None,
                )
            )
    return out


@dataclass
class QuoteExtract:
    id: str
    block_seq: int
    speaker_handle: str
    text: str
    quote_score: float
    tags: list[str]


def extract_quotes(blocks: list[Block], max_per_block: int = 2) -> list[QuoteExtract]:
    out: list[QuoteExtract] = []
    for b in blocks:
        candidates: list[tuple[float, str, list[str]]] = []
        for sent in split_sentences(b.raw_text):
            tags: list[str] = []
            length = len(sent)
            if length < 40 or length > 220:
                continue
            score = 0.3
            if sent.endswith("."):
                score += 0.05
            if any(w in sent.lower() for w in ACTION_WORDS):
                score += 0.20
                tags.append("actionable")
            if re.search(r"\b\d+(?:\.\d+)?%?\b", sent):
                score += 0.15
                tags.append("numeric")
            if any(w in sent.lower() for w in EVIDENCE_WORDS):
                score += 0.10
                tags.append("evidence")
            if any(m in sent.lower() for m in DISAGREE_MARKERS):
                score += 0.10
                tags.append("contrarian")
            score = min(1.0, score)
            candidates.append((score, sent, tags))
        candidates.sort(reverse=True)
        for score, sent, tags in candidates[:max_per_block]:
            out.append(
                QuoteExtract(
                    id=_hash_id("qt", f"{b.seq}|{sent}"),
                    block_seq=b.seq,
                    speaker_handle=b.speaker_handle,
                    text=sent,
                    quote_score=round(score, 3),
                    tags=tags,
                )
            )
    return out
