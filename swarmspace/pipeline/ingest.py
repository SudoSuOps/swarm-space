"""Stage 1 — ingest.

Accepts raw transcript text. Normalises whitespace, line endings, and
speaker labels. Recognises lines like:

    @handle: text
    Display Name: text
    [00:12:34] @handle: text

Anything that does not match is appended to the previous turn (continuation).
Returns a flat list of `Turn` dicts:

    {seq, speaker_handle, display_name, ts, text}
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

# Optional leading [HH:MM:SS] or (HH:MM:SS) timestamp.
_TS = r"(?:[\[\(]\s*(?P<ts>\d{1,2}:\d{2}(?::\d{2})?)\s*[\]\)]\s*)?"
# Speaker label is either @handle or a Title Case Name (1-4 words).
_SPEAKER = (
    r"(?P<speaker>"
    r"@[A-Za-z0-9_]{2,32}"
    r"|"
    r"[A-Z][\w.'-]+(?:\s+[A-Z][\w.'-]+){0,3}"
    r")"
)
TURN_RE = re.compile(rf"^\s*{_TS}{_SPEAKER}\s*[:\-—]\s*(?P<text>.+)$")


@dataclass
class Turn:
    seq: int
    speaker_handle: str
    display_name: Optional[str]
    ts: Optional[str]
    text: str
    aliases: list[str] = field(default_factory=list)


def _ts_to_seconds(ts: Optional[str]) -> Optional[float]:
    if not ts:
        return None
    parts = [int(p) for p in ts.split(":")]
    if len(parts) == 2:
        return parts[0] * 60 + parts[1]
    return parts[0] * 3600 + parts[1] * 60 + parts[2]


def normalize_handle(raw: str) -> tuple[str, Optional[str]]:
    """Return (handle, display_name). @-prefixed gets a normalised handle."""
    raw = raw.strip()
    if raw.startswith("@"):
        return raw.lower(), None
    # Display name -> @synthetic_handle
    handle = "@" + re.sub(r"[^A-Za-z0-9]+", "_", raw).strip("_").lower()
    return handle, raw


def parse_transcript(transcript: str) -> list[Turn]:
    turns: list[Turn] = []
    seq = 0
    for raw_line in transcript.splitlines():
        line = raw_line.rstrip()
        if not line.strip():
            continue
        m = TURN_RE.match(line)
        if m:
            handle, display = normalize_handle(m.group("speaker"))
            turns.append(
                Turn(
                    seq=seq,
                    speaker_handle=handle,
                    display_name=display,
                    ts=m.group("ts"),
                    text=m.group("text").strip(),
                )
            )
            seq += 1
        elif turns:
            # continuation line
            turns[-1].text += " " + line.strip()
    return turns


def turn_start_seconds(turn: Turn) -> Optional[float]:
    return _ts_to_seconds(turn.ts)
