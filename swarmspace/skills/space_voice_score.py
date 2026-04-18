"""Skill: space_voice_score — voice / conviction / hype features per turn + speaker.

Heuristic v1 (deliberately explainable). Cues:

  conviction    — assertive verbs + low hedge density + declarative endings
  hype          — intensifiers ("massive", "huge", "insane", "absolute", "literally", ALL CAPS bursts)
  uncertainty   — hedge density
  dominance     — long uninterrupted blocks + addressing other handles by name
  calmness      — inverse of hype + intensifier density

Outputs are written into the orchestrator state so `space_graph_update` can
persist them onto Speaker.voice_features and Block.score_explain.voice.
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field

from ..pipeline.extract import ASSERTIVE_VERBS, HEDGE_WORDS, _TOKEN_RE
from .base import Skill, SkillContext, SkillResult, register

INTENSIFIERS = {
    "massive", "huge", "insane", "absolute", "literally", "obviously",
    "clearly", "exactly", "completely", "totally", "always", "never",
    "everyone", "no one", "every", "the only", "nothing",
}

CALL_OUT = re.compile(r"@[A-Za-z0-9_]{2,32}")
CAPS_BURST = re.compile(r"\b[A-Z]{4,}\b")


@dataclass
class VoiceFeatures:
    conviction: float = 0.0
    hype: float = 0.0
    uncertainty: float = 0.0
    dominance: float = 0.0
    calmness: float = 0.0
    notes: list[str] = field(default_factory=list)


def _word_count(text: str) -> int:
    return max(1, len(re.findall(r"\w+", text)))


def _block_voice(text: str, block_word_count_p90: int) -> VoiceFeatures:
    wc = _word_count(text)
    sl = text.lower()
    tokens = set(_TOKEN_RE.findall(sl))

    hedges = sum(1 for h in HEDGE_WORDS if h in sl)
    intensifiers = sum(1 for w in INTENSIFIERS if re.search(rf"\b{re.escape(w)}\b", sl))
    caps_bursts = len(CAPS_BURST.findall(text))
    callouts = len(CALL_OUT.findall(text))
    assertive_hits = len(tokens & ASSERTIVE_VERBS)

    hedge_density = hedges / (wc / 60)
    intens_density = (intensifiers + 0.5 * caps_bursts) / (wc / 60)

    conviction = max(0.0, min(1.0, 0.20 + 0.18 * assertive_hits - 0.15 * hedges))
    hype = max(0.0, min(1.0, 0.10 + 0.30 * intens_density))
    uncertainty = max(0.0, min(1.0, 0.10 + 0.30 * hedge_density))
    # Dominance: long block (vs corpus p90) + addressing others
    length_score = min(1.0, wc / max(block_word_count_p90, 1))
    dominance = max(0.0, min(1.0, 0.5 * length_score + 0.20 * min(callouts, 3)))
    calmness = max(0.0, min(1.0, 1.0 - 0.6 * hype - 0.2 * uncertainty))

    notes: list[str] = []
    if intens_density > 1.0:
        notes.append("high intensifier density")
    if hedge_density > 1.0:
        notes.append("hedged delivery")
    if callouts >= 2:
        notes.append("addresses room directly")
    if caps_bursts:
        notes.append(f"{caps_bursts} caps burst(s)")

    return VoiceFeatures(
        conviction=round(conviction, 3),
        hype=round(hype, 3),
        uncertainty=round(uncertainty, 3),
        dominance=round(dominance, 3),
        calmness=round(calmness, 3),
        notes=notes,
    )


@register
class SpaceVoiceScore:
    name = "space_voice_score"
    version = "0.1.0"
    profile_tags = ("main",)

    def run(self, ctx: SkillContext) -> SkillResult:
        blocks = ctx.inputs.get("blocks") or []
        if not blocks:
            return SkillResult(ok=False, errors=["missing blocks"])

        word_counts = sorted(_word_count(b.raw_text) for b in blocks)
        # rough p90 to scale dominance
        p90 = word_counts[max(0, int(len(word_counts) * 0.9) - 1)] if word_counts else 1

        per_block: dict[int, dict] = {}
        per_speaker: dict[str, list[VoiceFeatures]] = defaultdict(list)
        for b in blocks:
            v = _block_voice(b.raw_text, p90)
            per_block[b.seq] = v.__dict__
            per_speaker[b.speaker_handle].append(v)

        speaker_summary: dict[str, dict] = {}
        for handle, vs in per_speaker.items():
            n = len(vs)
            speaker_summary[handle] = {
                "avg_conviction": round(sum(v.conviction for v in vs) / n, 3),
                "avg_hype": round(sum(v.hype for v in vs) / n, 3),
                "avg_uncertainty": round(sum(v.uncertainty for v in vs) / n, 3),
                "avg_dominance": round(sum(v.dominance for v in vs) / n, 3),
                "avg_calmness": round(sum(v.calmness for v in vs) / n, 3),
                "blocks_scored": n,
            }

        return SkillResult(
            ok=True,
            outputs={"voice_per_block": per_block, "voice_per_speaker": speaker_summary},
            receipts={"skill": self.name, "blocks": len(per_block), "speakers": len(speaker_summary)},
        )
