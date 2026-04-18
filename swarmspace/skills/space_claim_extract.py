"""Skill: space_claim_extract — claims, narratives, objections, quotes."""

from __future__ import annotations

from ..pipeline import extract as ex
from .base import Skill, SkillContext, SkillResult, register


@register
class SpaceClaimExtract:
    name = "space_claim_extract"
    version = "0.1.0"
    profile_tags = ("main",)

    def run(self, ctx: SkillContext) -> SkillResult:
        blocks = ctx.inputs.get("blocks") or []
        if not blocks:
            return SkillResult(ok=False, errors=["missing blocks"])
        claims = ex.extract_claims(blocks)
        narratives = ex.extract_narratives(claims)
        objections = ex.extract_objections(blocks)
        quotes = ex.extract_quotes(blocks)
        return SkillResult(
            ok=True,
            outputs={
                "claims": claims,
                "narratives": narratives,
                "objections": objections,
                "quotes": quotes,
            },
            receipts={
                "skill": self.name,
                "claims": len(claims),
                "narratives": len(narratives),
                "objections": len(objections),
                "quotes": len(quotes),
            },
        )
