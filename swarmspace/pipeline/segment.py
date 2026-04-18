"""Stage 2 — segment.

Take parsed turns and produce coherent BLOCKS. A block is a contiguous run of
text from one speaker on one topic. Topic shifts inside a long monologue split
the block. Two-line back-and-forth stays as separate blocks (one per speaker).

Topic-shift signal: TF-IDF cosine similarity between sliding 3-sentence
windows. When similarity drops below SHIFT_THRESHOLD, we cut.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from .ingest import Turn, turn_start_seconds

SHIFT_THRESHOLD = 0.18
MIN_SPLIT_SENTENCES = 6  # only split monologues longer than this


_SENT_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z\"\'@])")


def split_sentences(text: str) -> list[str]:
    text = text.strip()
    if not text:
        return []
    return [s.strip() for s in _SENT_SPLIT.split(text) if s.strip()]


@dataclass
class Block:
    seq: int
    speaker_handle: str
    display_name: Optional[str]
    start_seconds: Optional[float]
    end_seconds: Optional[float]
    raw_text: str
    sentences: list[str] = field(default_factory=list)


def _split_long_turn(turn: Turn) -> list[Block]:
    sents = split_sentences(turn.text)
    if len(sents) < MIN_SPLIT_SENTENCES:
        return [_block_from_turn(turn, sents)]

    # build sliding 3-sentence windows
    windows = [" ".join(sents[i : i + 3]) for i in range(len(sents) - 2)]
    try:
        tfidf = TfidfVectorizer(stop_words="english").fit_transform(windows)
    except ValueError:
        return [_block_from_turn(turn, sents)]
    sims = cosine_similarity(tfidf)

    cuts = [0]
    for i in range(1, len(windows)):
        if sims[i, i - 1] < SHIFT_THRESHOLD:
            cuts.append(i + 1)  # cut at sentence index i+1
    cuts.append(len(sents))

    out: list[Block] = []
    for a, b in zip(cuts, cuts[1:]):
        if a >= b:
            continue
        out.append(_block_from_turn(turn, sents[a:b]))
    return out or [_block_from_turn(turn, sents)]


def _block_from_turn(turn: Turn, sents: list[str]) -> Block:
    text = " ".join(sents) if sents else turn.text
    start = turn_start_seconds(turn)
    return Block(
        seq=turn.seq,
        speaker_handle=turn.speaker_handle,
        display_name=turn.display_name,
        start_seconds=start,
        end_seconds=None,
        raw_text=text,
        sentences=sents or split_sentences(turn.text),
    )


def segment(turns: list[Turn]) -> list[Block]:
    blocks: list[Block] = []
    for turn in turns:
        blocks.extend(_split_long_turn(turn))
    # Reassign sequential ids and fill end_seconds with next start_seconds
    for i, b in enumerate(blocks):
        b.seq = i
    for i in range(len(blocks) - 1):
        blocks[i].end_seconds = blocks[i + 1].start_seconds
    return blocks
