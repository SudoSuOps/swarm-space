"""Skill: space_segment — turns + blocks."""

from __future__ import annotations

from ..pipeline import ingest as ig, segment as sg
from .base import Skill, SkillContext, SkillResult, register


@register
class SpaceSegment:
    name = "space_segment"
    version = "0.1.0"
    profile_tags = ("edge", "main")

    def run(self, ctx: SkillContext) -> SkillResult:
        transcript = ctx.inputs.get("transcript")
        if not transcript:
            return SkillResult(ok=False, errors=["missing transcript"])
        turns = ig.parse_transcript(transcript)
        blocks = sg.segment(turns)
        return SkillResult(
            ok=True,
            outputs={"turns": turns, "blocks": blocks},
            receipts={"skill": self.name, "turns": len(turns), "blocks": len(blocks)},
        )
