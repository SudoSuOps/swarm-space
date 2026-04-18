"""Skill: space_topic_map — per-block topics + canonical topic index."""

from __future__ import annotations

from ..pipeline import extract as ex
from .base import Skill, SkillContext, SkillResult, register


@register
class SpaceTopicMap:
    name = "space_topic_map"
    version = "0.1.0"
    profile_tags = ("main",)

    def run(self, ctx: SkillContext) -> SkillResult:
        blocks = ctx.inputs.get("blocks") or []
        if not blocks:
            return SkillResult(ok=False, errors=["missing blocks"])
        per_block, topics = ex.extract_topics(blocks)
        speakers = ex.extract_speakers(blocks)
        return SkillResult(
            ok=True,
            outputs={
                "per_block_topics": per_block,
                "topics": topics,
                "speakers": speakers,
            },
            receipts={
                "skill": self.name,
                "topics": len(topics),
                "speakers": len(speakers),
            },
        )
