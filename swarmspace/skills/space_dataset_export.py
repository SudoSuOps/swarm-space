"""Skill: space_dataset_export — JSONL export from filtered graph signal."""

from __future__ import annotations

from ..pipeline import export as ex
from .base import Skill, SkillContext, SkillResult, register


@register
class SpaceDatasetExport:
    name = "space_dataset_export"
    version = "0.1.0"
    profile_tags = ("main",)

    def run(self, ctx: SkillContext) -> SkillResult:
        db = ctx.state.get("db")
        if db is None:
            return SkillResult(ok=False, errors=["dataset_export requires db in state"])
        i = ctx.inputs
        try:
            path, n = ex.export_jsonl(
                db,
                mode=i["mode"],
                grades=i.get("grades", ["genesis", "honey"]),
                min_signal=i.get("min_signal", 0.0),
                max_truth_risk=i.get("max_truth_risk", 1.0),
                space_ids=i.get("space_ids"),
                speaker_ids=i.get("speaker_ids"),
                topic_ids=i.get("topic_ids"),
                limit=i.get("limit"),
            )
        except ValueError as e:
            return SkillResult(ok=False, errors=[str(e)])
        return SkillResult(
            ok=True,
            outputs={"path": str(path), "rows": n},
            receipts={"skill": self.name, "mode": i["mode"], "rows": n},
        )
