"""Skill: space_graph_update — write everything to the Honey Graph.

Requires `ctx.state["db"]` (a SQLAlchemy session) and `ctx.state["space_row"]`
(the persisted Space row for this episode).
"""

from __future__ import annotations

from ..pipeline import graph as gr
from .base import Skill, SkillContext, SkillResult, register


@register
class SpaceGraphUpdate:
    name = "space_graph_update"
    version = "0.1.0"
    profile_tags = ("main",)

    def run(self, ctx: SkillContext) -> SkillResult:
        db = ctx.state.get("db")
        space = ctx.state.get("space_row")
        if db is None or space is None:
            return SkillResult(ok=False, errors=["graph_update requires db + space_row in state"])

        i = ctx.inputs
        gr.persist(
            db,
            space=space,
            blocks=i["blocks"],
            speakers=i["speakers"],
            topics=i["topics"],
            per_block_topics=i["per_block_topics"],
            claims=i["claims"],
            narratives=i["narratives"],
            objections=i["objections"],
            quotes=i["quotes"],
            block_scores=i["block_scores"],
            speaker_scores=i["speaker_scores"],
        )

        # Persist voice features if the voice_score skill ran.
        voice_per_block = i.get("voice_per_block") or {}
        voice_per_speaker = i.get("voice_per_speaker") or {}
        if voice_per_block or voice_per_speaker:
            from sqlalchemy import select

            from ..models.tables import Block as BlockRow, Speaker as SpeakerRow

            for seq, vf in voice_per_block.items():
                blk = db.scalar(
                    select(BlockRow).where(BlockRow.space_id == space.id, BlockRow.seq == seq)
                )
                if blk is not None:
                    explain = dict(blk.score_explain or {})
                    explain["voice"] = vf
                    blk.score_explain = explain
            for handle, vf in voice_per_speaker.items():
                sp = db.scalar(select(SpeakerRow).where(SpeakerRow.handle == handle))
                if sp is not None:
                    notes_existing = sp.notes or ""
                    summary = (
                        f"voice: conviction {vf['avg_conviction']:.2f}, "
                        f"hype {vf['avg_hype']:.2f}, dominance {vf['avg_dominance']:.2f}, "
                        f"calmness {vf['avg_calmness']:.2f}"
                    )
                    sp.notes = summary if not notes_existing else summary
            db.flush()

        return SkillResult(
            ok=True,
            outputs={"space_id": space.id},
            receipts={"skill": self.name, "space_id": space.id},
        )
