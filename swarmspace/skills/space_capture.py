"""Skill: space_capture — register a source artifact + ledger receipt.

Inputs (ctx.inputs):
    artifact: SourceArtifact dict (from a plugins/* adapter)

Outputs:
    space_meta: normalised space metadata dict ready for ingest
    source_hash: sha256 of the raw payload
"""

from __future__ import annotations

import hashlib

from .base import Skill, SkillContext, SkillResult, register


@register
class SpaceCapture:
    name = "space_capture"
    version = "0.1.0"
    profile_tags = ("edge", "main")

    def run(self, ctx: SkillContext) -> SkillResult:
        artifact = ctx.inputs.get("artifact")
        if not artifact:
            return SkillResult(ok=False, errors=["missing artifact"])

        payload_bytes = (artifact.get("transcript") or "").encode("utf-8")
        source_hash = hashlib.sha256(payload_bytes).hexdigest()

        space_meta = {
            "title": artifact["title"],
            "source_url": artifact.get("source_url"),
            "platform": artifact.get("platform", "unknown"),
            "host": artifact.get("host"),
            "description": artifact.get("description"),
            "tags": artifact.get("tags", []),
            "audience_listeners": artifact.get("audience_listeners"),
            "recorded_at": artifact.get("recorded_at"),
            "transcript": artifact.get("transcript", ""),
        }

        return SkillResult(
            ok=True,
            outputs={"space_meta": space_meta, "source_hash": source_hash},
            receipts={
                "skill": self.name,
                "version": self.version,
                "source_hash": source_hash,
                "platform": space_meta["platform"],
            },
        )
