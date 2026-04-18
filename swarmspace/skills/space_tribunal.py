"""Skill: space_tribunal — block + speaker scoring + grading."""

from __future__ import annotations

from ..pipeline import tribunal as tr
from .base import Skill, SkillContext, SkillResult, register


@register
class SpaceTribunal:
    name = "space_tribunal"
    version = "0.1.0"
    profile_tags = ("main",)

    def run(self, ctx: SkillContext) -> SkillResult:
        blocks = ctx.inputs.get("blocks") or []
        claims = ctx.inputs.get("claims") or []
        objections = ctx.inputs.get("objections") or []
        quotes = ctx.inputs.get("quotes") or []
        if not blocks:
            return SkillResult(ok=False, errors=["missing blocks"])

        block_scores = tr.score_blocks(blocks, claims, objections, quotes)
        speaker_scores = tr.score_speakers(blocks, block_scores, objections)

        # claim novelty := block novelty (consistent with prior runner)
        novelty_by_seq = {bs.seq: bs.novelty for bs in block_scores}
        for c in claims:
            c.novelty = novelty_by_seq.get(c.block_seq, c.novelty)

        grades = {bs.grade for bs in block_scores}

        return SkillResult(
            ok=True,
            outputs={
                "block_scores": block_scores,
                "speaker_scores": speaker_scores,
                "claims": claims,  # mutated in place — re-emit for clarity
            },
            receipts={
                "skill": self.name,
                "blocks_scored": len(block_scores),
                "speakers_scored": len(speaker_scores),
                "grades_seen": sorted(grades),
            },
        )
